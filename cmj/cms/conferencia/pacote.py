"""Conferência do pacote de fotos (docs/specs/cms/pacote-galeria.md, CMS-PAC-060 a 062).

- ``ConferidorDePacotes``: para uma amostra das páginas com galeria que o anônimo lê,
  compara a lista de imagens que o pacote do cms levaria com as imagens citadas pelas
  galerias da página no portal atual, na ordem, lendo só o banco; e, com o tipo do pacote
  ligado no servidor, confere que o endereço do pacote responde com a espera ou com o
  arquivo, e que o da página restrita responde como inexistente.

Não grava nada, não gera pacote e não pede o arquivo compactado do portal atual.
"""

from django.contrib.auth.models import AnonymousUser

from cmj.cms.models import Bloco, Caminho, ItemDeGaleria, Pagina
from cmj.sigad.models import Documento, ReferenciaEntreDocumentos


class ConferidorDePacotes:
    CAMADA = "pacote"
    AMOSTRA = 30
    MARCAS_DO_CMS = ('data-cms="pacote-espera"', 'data-cms="pacote-limite"')

    def __init__(self, coletor):
        self.coletor = coletor

    def comparar(self, resultado):
        publicas = Pagina.service.visiveis(AnonymousUser(), Pagina.objects.all())
        com_galeria = (
            publicas.filter(blocos__tipo=Bloco.Tipo.GALERIA)
            .distinct()
            .order_by("id")
            .values_list("id", "origem_id")
        )
        amostra = self._amostra(list(com_galeria))
        enderecos = dict(
            Caminho.objects.filter(
                canonico=True, pagina_id__in=[pk for pk, _origem in amostra]
            ).values_list("pagina_id", "endereco")
        )
        for pagina_id, origem_id in amostra:
            resultado.contar("pacote_paginas_conferidas")
            do_cms, do_atual = self._do_cms(pagina_id), self._do_portal_atual(origem_id)
            if do_cms != do_atual:
                resultado.diferir(
                    self.CAMADA,
                    enderecos.get(pagina_id, str(pagina_id)),
                    "imagens",
                    f"{len(do_atual)} no portal atual, {len(do_cms)} no cms",
                )
        if amostra:
            self._tela(resultado, enderecos.get(amostra[0][0]), publicas)

    def _amostra(self, linhas):
        if len(linhas) <= self.AMOSTRA:
            return linhas
        passo = len(linhas) / self.AMOSTRA
        return [linhas[int(n * passo)] for n in range(self.AMOSTRA)]

    def _do_cms(self, pagina_id):
        """As imagens citadas, na ordem dos blocos e dos itens, sem repetir a mídia, pela
        citação de origem de cada item."""
        vistas, citacoes = set(), []
        for midia_id, origem_id in (
            ItemDeGaleria.objects.filter(bloco__pagina_id=pagina_id)
            .order_by("bloco__ordem", "bloco_id", "ordem", "id")
            .values_list("midia_id", "origem_id")
        ):
            if midia_id not in vistas:
                vistas.add(midia_id)
                citacoes.append(origem_id)
        referenciados = dict(
            ReferenciaEntreDocumentos.objects.filter(pk__in=citacoes).values_list(
                "pk", "referenciado_id"
            )
        )
        return [referenciados.get(citacao) for citacao in citacoes]

    def _do_portal_atual(self, raiz_id):
        raiz = Documento.objects.filter(pk=raiz_id).first()
        if raiz is None:
            return []
        galerias = [
            parte.pk
            for parte in raiz.treechilds2list()
            if parte.tipo == Documento.TPD_GALLERY
        ]
        posicao = {pk: n for n, pk in enumerate(galerias)}
        vistos, imagens = set(), []
        for referente_id, referenciado_id in sorted(
            ReferenciaEntreDocumentos.objects.filter(referente_id__in=galerias)
            .order_by("ordem", "id")
            .values_list("referente_id", "referenciado_id"),
            key=lambda par: posicao[par[0]],
        ):
            if referenciado_id not in vistos:
                vistos.add(referenciado_id)
                imagens.append(referenciado_id)
        return imagens

    def _tela(self, resultado, endereco, publicas):
        if not endereco:
            return
        resposta = self.coletor.pedir(f"{endereco}.zip", v8=True)
        do_cms = resposta.status_code == 200 and resposta.headers.get(
            "Content-Type", ""
        ).startswith("application/zip")
        do_cms = do_cms or any(marca in resposta.text for marca in self.MARCAS_DO_CMS)
        if not do_cms:
            resultado.contar("pacote_desligado")
            return
        resultado.contar("pacote_telas_conferidas")
        restrita = (
            Caminho.objects.filter(canonico=True, pagina__isnull=False)
            .exclude(pagina__in=publicas)
            .order_by("id")
            .values_list("endereco", flat=True)
            .first()
        )
        if (
            restrita
            and self.coletor.pedir(f"{restrita}.zip", v8=True).status_code != 404
        ):
            resultado.diferir(self.CAMADA, restrita, "acesso", "o restrito respondeu")
