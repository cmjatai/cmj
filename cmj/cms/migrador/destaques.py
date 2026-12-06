"""Cópia das caixas de publicação para destaques (docs/specs/cms/capa-destaques.md,
CMS-CAP-010 a 014; docs/specs/cms/migrador.md, CMS-MIG-100).

- ``ChavesDeDestaque`` (Specification): as chaves de caixa que alguma tela do cms lê.
- ``TransformadorDeDestaques`` (Strategy): das caixas e dos documentos delas para o
  plano de destaques.
- ``GravadorDeDestaques`` (Repository): grava o plano, achando o destaque pela chave e o
  item pela origem; só escreve o que mudou e, com ``simular``, não escreve nada. O destaque
  de uma chave que saiu da lista é apagado.
"""

from django.utils import timezone

from cmj.cms.migrador.projecao import (
    PlanoDeDestaques,
    ProjecaoDeDestaque,
    ProjecaoDeItemDeDestaque,
)
from cmj.cms.models import Destaque, ItemDeDestaque, Pagina

PAPEL_DESTAQUE = "sigad.caixapublicacao"
PAPEL_ITEM = "sigad.caixapublicacaorelationship"


class ChavesDeDestaque:
    """A lista fechada das chaves que migram: as que alguma tela do cms lê. As demais
    caixas ficam para trás (D9). A ``popup_destaque`` saiu em 2026-12-05: o popup não
    será migrado (docs/specs/cms/capa-destaques.md, D7)."""

    CHAVES = ("noticias_destaque", "noticias_secundarias")

    def __init__(self, chaves=CHAVES):
        self.chaves = tuple(chaves)

    def aceita(self, chave):
        return chave in self.chaves


class TransformadorDeDestaques:
    """Uma caixa por chave aceita. Se a chave tiver mais de uma, vale a de menor número
    entre as que têm documento, e as outras saem como divergência (CMS-MIG-100)."""

    PAPEIS = (PAPEL_DESTAQUE, PAPEL_ITEM)

    def __init__(self, relator, chaves=None):
        self.relator = relator
        self.chaves = chaves or ChavesDeDestaque()

    def caixas_validas(self, caixas, com_documento):
        por_chave = {}
        for caixa in sorted(caixas, key=lambda caixa: caixa["id"]):
            if self.chaves.aceita(caixa["key"]):
                por_chave.setdefault(caixa["key"], []).append(caixa)
        escolhidas = []
        for chave, candidatas in por_chave.items():
            cheias = [c for c in candidatas if c["id"] in com_documento]
            escolhida = (cheias or candidatas)[0]
            escolhidas.append(escolhida)
            for outra in candidatas:
                if outra is not escolhida:
                    self.relator.divergir(
                        "caixa_repetida",
                        PAPEL_DESTAQUE,
                        outra["id"],
                        "Há outra caixa com a mesma chave.",
                    )
        return escolhidas

    def projetar(self, caixas, documentos):
        com_documento = {documento["caixapublicacao_id"] for documento in documentos}
        destaques, itens = [], []
        for caixa in self.caixas_validas(caixas, com_documento):
            destaques.append(
                ProjecaoDeDestaque(
                    chave=caixa["key"], titulo=caixa["nome"], origem_id=caixa["id"]
                )
            )
            da_caixa = [d for d in documentos if d["caixapublicacao_id"] == caixa["id"]]
            for posicao, documento in enumerate(da_caixa, 1):
                itens.append(
                    ProjecaoDeItemDeDestaque(
                        origem_id=documento["id"],
                        chave=caixa["key"],
                        documento_id=documento["documento_id"],
                        posicao=posicao,
                    )
                )
        return PlanoDeDestaques(destaques=tuple(destaques), itens=tuple(itens))


class GravadorDeDestaques:
    """Segunda passada, depois das páginas. O documento que não é página do cms não vira
    item e sai como divergência; os itens são renumerados de um em um. A lista de itens
    de um destaque é regravada inteira quando muda, e a segunda execução sem mudança na
    origem não grava nada. O destaque cuja caixa sumiu fica, vazio, e sai como
    divergência; o de uma chave que saiu da lista é apagado, com os itens
    (CMS-CAP-011 a 015)."""

    PAPEL_PAGINA = "sigad.documento"
    CAMPOS_DO_DESTAQUE = (
        "titulo",
        "origem_papel",
        "origem_id",
        "projecao_digital",
        "modified",
    )

    def __init__(self, relator, simular=False, relogio=timezone.now, chaves=None):
        self.relator = relator
        self.simular = simular
        self.relogio = relogio
        self.chaves = chaves or ChavesDeDestaque()

    def gravar(self, plano):
        documentos = {item.documento_id for item in plano.itens}
        paginas = dict(
            Pagina.objects.filter(
                origem_papel=self.PAPEL_PAGINA, origem_id__in=documentos
            ).values_list("origem_id", "pk")
        )
        gravados = {destaque.chave: destaque for destaque in Destaque.objects.all()}
        projetados = set()
        for projecao in plano.destaques:
            projetados.add(projecao.chave)
            destaque = self._destaque(gravados.get(projecao.chave), projecao)
            self._itens(
                destaque, self._desejados(plano.itens_de(projecao.chave), paginas)
            )
        for chave, destaque in gravados.items():
            if chave in projetados or destaque.origem_papel != PAPEL_DESTAQUE:
                continue
            if not self.chaves.aceita(chave):
                self._excluir(destaque)
                continue
            self.relator.divergir(
                "destaque_sem_caixa",
                PAPEL_DESTAQUE,
                destaque.origem_id,
                "A caixa do destaque não existe mais.",
            )
            self._itens(destaque, [])

    def _excluir(self, destaque):
        """A chave saiu da lista: o destaque copiado dela e os itens são apagados
        (CMS-CAP-015)."""
        itens = ItemDeDestaque._base_manager.filter(destaque=destaque)
        self.relator.contar("destaques_excluidos")
        self.relator.contar("itens_de_destaque_excluidos", itens.count())
        if self.simular:
            return
        itens._raw_delete(itens.db)
        apagar = Destaque._base_manager.filter(pk=destaque.pk)
        apagar._raw_delete(apagar.db)

    def _desejados(self, itens, paginas):
        desejados = []
        for item in itens:
            pagina_id = paginas.get(item.documento_id)
            if pagina_id is None:
                self.relator.divergir(
                    "item_de_destaque_sem_pagina",
                    PAPEL_ITEM,
                    item.origem_id,
                    "O documento da caixa não é página do cms.",
                )
                continue
            desejados.append((item, pagina_id, len(desejados) + 1))
        return desejados

    def _destaque(self, destaque, projecao):
        digital = projecao.digital()
        if destaque is not None and destaque.projecao_digital == digital:
            return destaque
        self.relator.contar("destaques_gravados")
        if self.simular:
            return destaque
        novo = destaque is None
        destaque = destaque or Destaque(chave=projecao.chave)
        destaque.titulo = projecao.titulo
        destaque.origem_papel = PAPEL_DESTAQUE
        destaque.origem_id = projecao.origem_id
        destaque.projecao_digital = digital
        destaque.modified = self.relogio()
        if novo:
            Destaque._base_manager.bulk_create([destaque])
        else:
            Destaque._base_manager.bulk_update([destaque], self.CAMPOS_DO_DESTAQUE)
        return destaque

    def _itens(self, destaque, desejados):
        atuais = (
            list(
                ItemDeDestaque.objects.filter(
                    destaque=destaque, origem_papel=PAPEL_ITEM
                ).order_by("ordem", "id")
            )
            if destaque is not None and destaque.pk
            else []
        )
        antes = [
            (item.origem_id, item.pagina_id, item.ordem, item.projecao_digital)
            for item in atuais
        ]
        depois = [
            (item.origem_id, pagina_id, ordem, item.digital())
            for item, pagina_id, ordem in desejados
        ]
        if antes == depois:
            return
        self.relator.contar("itens_de_destaque_excluidos", len(atuais))
        self.relator.contar("itens_de_destaque_gravados", len(desejados))
        if self.simular or destaque is None:
            return
        apagar = ItemDeDestaque._base_manager.filter(pk__in=[i.pk for i in atuais])
        apagar._raw_delete(apagar.db)
        agora = self.relogio()
        ItemDeDestaque._base_manager.bulk_create(
            [
                ItemDeDestaque(
                    destaque=destaque,
                    pagina_id=pagina_id,
                    ordem=ordem,
                    origem_papel=PAPEL_ITEM,
                    origem_id=item.origem_id,
                    projecao_digital=item.digital(),
                    created=agora,
                    modified=agora,
                )
                for item, pagina_id, ordem in desejados
            ]
        )
