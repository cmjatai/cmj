"""Conferência da capa (docs/specs/cms/capa-destaques.md, camada ``capa``).

- ``ConferidorDaCapa``: para cada chave de caixa que migra, compara a ordem dos
  documentos da caixa que são páginas do cms com a dos itens do destaque, lendo só o
  banco; e, com o tipo da capa ligado no servidor, confere que a raiz do v8 mostra os
  destaques principais que o anônimo lê, na mesma ordem.

Não grava nada.
"""

import re
from html import unescape

from django.contrib.auth.models import AnonymousUser

from cmj.cms.migrador.destaques import ChavesDeDestaque
from cmj.cms.models import ItemDeDestaque, Pagina
from cmj.cms.services.s_capa import BlocoDeDestaquesPrincipais, ItensDoDestaque
from cmj.sigad.models import CaixaPublicacao, CaixaPublicacaoRelationship


class ConferidorDaCapa:
    CAMADA = "capa"
    MARCA_DO_CMS = 'data-cms="capa"'
    FAIXA = re.compile(r'data-cms="faixa-de-destaques".*?</ol>', re.S)
    TITULO = re.compile(r"<h3><a href=\"[^\"]+\">(.*?)</a></h3>", re.S)

    def __init__(self, coletor, chaves=None, itens=None):
        self.coletor = coletor
        self.chaves = chaves or ChavesDeDestaque()
        self.itens = itens or ItensDoDestaque()

    def comparar(self, resultado):
        for chave in self.chaves.chaves:
            self._dados(chave, resultado)
        self._tela(resultado)

    def _dados(self, chave, resultado):
        caixas = list(
            CaixaPublicacao.objects.filter(key=chave)
            .order_by("id")
            .values_list("id", flat=True)
        )
        if not caixas:
            return
        com_documento = set(
            CaixaPublicacaoRelationship.objects.filter(
                caixapublicacao_id__in=caixas
            ).values_list("caixapublicacao_id", flat=True)
        )
        caixa = next((c for c in caixas if c in com_documento), caixas[0])
        da_caixa = list(
            CaixaPublicacaoRelationship.objects.filter(caixapublicacao_id=caixa)
            .order_by("ordem", "-documento_id")
            .values_list("documento_id", flat=True)
        )
        paginas = set(
            Pagina.objects.filter(origem_id__in=da_caixa).values_list(
                "origem_id", flat=True
            )
        )
        do_atual = [documento for documento in da_caixa if documento in paginas]
        do_cms = list(
            ItemDeDestaque.objects.filter(destaque__chave=chave)
            .order_by("ordem", "id")
            .values_list("pagina__origem_id", flat=True)
        )
        resultado.contar("capa_destaques_conferidos")
        if do_atual != do_cms:
            resultado.diferir(
                self.CAMADA,
                chave,
                "itens",
                f"{len(do_atual)} na caixa, {len(do_cms)} no cms",
            )

    def _tela(self, resultado):
        resposta = self.coletor.pedir("", v8=True)
        if self.MARCA_DO_CMS not in resposta.text:
            resultado.contar("capa_desligada")
            return
        resultado.contar("capa_telas_conferidas")
        esperados = [
            pagina.titulo
            for pagina in self.itens.de(
                BlocoDeDestaquesPrincipais.CHAVE, AnonymousUser()
            )
        ]
        faixa = self.FAIXA.search(resposta.text)
        vistos = (
            [unescape(t).strip() for t in self.TITULO.findall(faixa.group(0))]
            if faixa
            else []
        )
        if vistos != esperados:
            resultado.diferir(
                self.CAMADA,
                "",
                "destaques",
                f"{len(esperados)} esperados, {len(vistos)} na tela",
            )
