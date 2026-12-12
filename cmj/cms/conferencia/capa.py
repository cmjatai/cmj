"""Conferência da capa (docs/specs/cms/capa-destaques.md, camada ``capa``).

- ``ConferidorDaCapa``: para cada chave de caixa que migra, compara a ordem dos
  documentos da caixa que são páginas do cms com a dos itens do destaque, lendo só o
  banco; e, com o tipo da capa ligado no servidor, confere que a raiz do v8 mostra os
  destaques principais que o anônimo lê, na mesma ordem. As notícias dos parlamentares
  (docs/specs/cms/capa-parlamentares.md, CMS-CPL-020): a lista do quadro do portal atual
  e a do bloco do cms para o anônimo, pela origem das páginas, e os títulos na tela. Os
  vídeos (docs/specs/cms/capa-videos.md, CMS-CVI-030): os quatro do quadro "TV Câmara" do
  portal atual e os do bloco do cms para o anônimo, na mesma ordem, pela origem das
  páginas; a transmissão do cms, quando há, entre os registros em transmissão do portal
  atual, e a que só o portal atual mostra; e os títulos do bloco "TV Câmara" na tela. As
  sessões da quinzena (docs/specs/cms/capa-sessoes.md, CMS-CSE-020): a lista do filtro do
  portal atual e a do bloco do cms para o dia de hoje, pelos ids, na mesma ordem, com o
  bloco montado por um relógio fixo no momento lido uma vez; e os nomes na tela.

Não grava nada, nem no cache: no ambiente de desenvolvimento o cache é o nulo do Django.
"""

import re
from html import unescape

from django.contrib.auth.models import AnonymousUser
from django.utils import timezone

from cmj.cms.migrador.destaques import ChavesDeDestaque
from cmj.cms.models import ItemDeDestaque, Pagina
from cmj.cms.services.s_capa import (
    BlocoDeDestaquesPrincipais,
    BlocoDeNoticiasDosParlamentares,
    ItensDoDestaque,
    NoticiasDosParlamentares,
)
from cmj.cms.services.s_capa_sessoes import BlocoDeSessoes, SessoesDaQuinzena
from cmj.cms.services.s_capa_videos import BlocoDaTvCamara, TransmissaoAoVivo
from cmj.core.templatetags.common_cmj_tags import (
    sessaoplenaria_quinzena,
    transmissao_ao_vivo,
)
from cmj.sigad.models import CaixaPublicacao, CaixaPublicacaoRelationship
from cmj.sigad.views import PaginaInicialView


class ConferidorDaCapa:
    CAMADA = "capa"
    MARCA_DO_CMS = 'data-cms="capa"'
    FAIXA = re.compile(r'data-cms="faixa-de-destaques".*?</ol>', re.S)
    PARLAMENTARES = re.compile(r'data-cms="capa-parlamentares".*?</section>', re.S)
    TV_CAMARA = re.compile(r'data-cms="capa-tv-camara".*?</section>', re.S)
    SESSOES = re.compile(r'data-cms="capa-sessoes".*?</section>', re.S)
    TITULO = re.compile(r"<h3><a href=\"[^\"]+\">(.*?)</a></h3>", re.S)
    PAPEL_DO_DOCUMENTO = "sigad.documento"

    def __init__(
        self,
        coletor,
        chaves=None,
        itens=None,
        parlamentares=None,
        do_portal_atual=None,
        tv_camara=None,
        transmissao=None,
        videos_do_portal_atual=None,
        ao_vivo_do_portal_atual=None,
        sessoes=None,
        sessoes_do_portal_atual=None,
        bloco_de_sessoes=None,
        relogio=timezone.now,
    ):
        self.coletor = coletor
        self.chaves = chaves or ChavesDeDestaque()
        self.itens = itens or ItensDoDestaque()
        self.parlamentares = parlamentares or NoticiasDosParlamentares()
        self.do_portal_atual = (
            do_portal_atual or PaginaInicialView().get_noticias_dos_parlamentares
        )
        self.tv_camara = tv_camara or BlocoDaTvCamara()
        self.transmissao = transmissao or TransmissaoAoVivo()
        self.videos_do_portal_atual = (
            videos_do_portal_atual or PaginaInicialView().get_ultimos_videos
        )
        self.ao_vivo_do_portal_atual = ao_vivo_do_portal_atual or transmissao_ao_vivo
        # a fábrica da consulta das sessões, que recebe o relógio fixo
        self.sessoes = sessoes or SessoesDaQuinzena
        self.sessoes_do_portal_atual = (
            sessoes_do_portal_atual or sessaoplenaria_quinzena
        )
        # o bloco que monta os nomes que a tela deve mostrar
        self.bloco_de_sessoes = bloco_de_sessoes or BlocoDeSessoes()
        self.relogio = relogio

    def comparar(self, resultado):
        for chave in self.chaves.chaves:
            self._dados(chave, resultado)
        self._parlamentares(resultado)
        self._tv_camara(resultado)
        self._ao_vivo(resultado)
        sessoes = self._sessoes(resultado)
        self._tela(resultado, sessoes)

    def _origens(self, paginas):
        """A origem de cada página, na ordem dada."""
        origens = dict(
            Pagina.objects.filter(pk__in=[pagina.pk for pagina in paginas]).values_list(
                "pk", "origem_id"
            )
        )
        return [origens.get(pagina.pk) for pagina in paginas]

    def _sessoes(self, resultado):
        """As duas listas do dia, pelos ids, na mesma ordem (CMS-CSE-020). O momento é
        lido uma vez, e o bloco é montado com ele fixo; o filtro lê a mesma data local.
        Devolve os nomes que a tela deve mostrar."""
        momento = self.relogio()
        consulta = self.sessoes(relogio=lambda: momento)
        hoje, registros = consulta.escolher()
        do_atual = [sessao.pk for sessao in self.sessoes_do_portal_atual(0)]
        do_cms = [registro.pk for registro in registros]
        resultado.contar("capa_sessoes_conferidas", len(do_atual))
        if do_atual != do_cms:
            resultado.diferir(
                self.CAMADA,
                "",
                "sessoes",
                f"{len(do_atual)} no portal atual, {len(do_cms)} no cms",
            )
        prontas = self.bloco_de_sessoes.prontas(hoje, registros)
        return [sessao.nome for sessao in prontas.sessoes]

    def _tv_camara(self, resultado):
        """Os quatro vídeos dos dois portais, na mesma ordem (CMS-CVI-030)."""
        do_atual = [documento.pk for documento in self.videos_do_portal_atual()]
        _candidatos, escolhidos = self.tv_camara.escolhidos(AnonymousUser())
        do_cms = self._origens(escolhidos)
        resultado.contar("capa_videos_conferidos", len(do_atual))
        if do_atual != do_cms:
            resultado.diferir(
                self.CAMADA,
                "",
                "tv_camara",
                f"{len(do_atual)} no portal atual, {len(do_cms)} no cms",
            )

    def _ao_vivo(self, resultado):
        """A transmissão do cms, quando há, está entre os registros em transmissão do
        portal atual; a que só o portal atual mostra é diferença. Com mais de um registro
        em transmissão, a escolha pode ser outra (D5)."""
        do_atual = list(self.ao_vivo_do_portal_atual(None).values_list("pk", flat=True))
        transmissao = self.transmissao.de(AnonymousUser())
        do_cms = transmissao.video_id if transmissao else None
        resultado.contar("capa_transmissoes_conferidas", len(do_atual))
        if do_cms is not None and do_cms not in do_atual:
            resultado.diferir(
                self.CAMADA, "", "transmissao_ao_vivo", "só o cms mostra a transmissão"
            )
        elif do_cms is None and do_atual:
            resultado.diferir(
                self.CAMADA,
                "",
                "transmissao_ao_vivo",
                "só o portal atual mostra a transmissão",
            )

    def _parlamentares(self, resultado):
        """Os dois lados na mesma ordem, a da publicação e, no empate, a da origem: no
        portal atual a ordem entre notícias do mesmo instante não é fixa."""
        # sem legislatura atual, o portal atual devolve uma lista vazia
        atuais = {
            documento.pk: documento.public_date for documento in self.do_portal_atual()
        }
        copiadas = set(
            Pagina.objects.filter(
                origem_papel=self.PAPEL_DO_DOCUMENTO, origem_id__in=atuais
            ).values_list("origem_id", flat=True)
        )
        do_atual = sorted(
            ((atuais[d], d) for d in copiadas),
            key=lambda par: (-par[0].timestamp(), -par[1]),
        )
        do_cms = sorted(
            (
                (pagina.inicio, pagina.origem_id)
                for pagina in Pagina.objects.filter(
                    pk__in=[p.pk for p in self.parlamentares.de(AnonymousUser())]
                ).only("inicio", "origem_id")
            ),
            key=lambda par: (-par[0].timestamp(), -par[1]),
        )
        resultado.contar("capa_parlamentares_conferidos", len(atuais))
        if [d for _, d in do_atual] != [d for _, d in do_cms]:
            resultado.diferir(
                self.CAMADA,
                "",
                "noticias_dos_parlamentares",
                f"{len(do_atual)} no portal atual, {len(do_cms)} no cms",
            )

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

    def _tela(self, resultado, sessoes):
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
        # na tela, os da Mesa vêm primeiro (CMS-CPL-014)
        do_bloco = BlocoDeNoticiasDosParlamentares(noticias=self.parlamentares)
        esperados = [c.titulo for c in do_bloco.dados(AnonymousUser()).cartoes]
        bloco = self.PARLAMENTARES.search(resposta.text)
        vistos = (
            [unescape(t).strip() for t in self.TITULO.findall(bloco.group(0))]
            if bloco
            else []
        )
        if vistos != esperados:
            resultado.diferir(
                self.CAMADA,
                "",
                "noticias_dos_parlamentares_na_tela",
                f"{len(esperados)} esperadas, {len(vistos)} na tela",
            )
        _candidatos, escolhidos = self.tv_camara.escolhidos(AnonymousUser())
        esperados = [candidato.titulo for candidato in escolhidos]
        bloco = self.TV_CAMARA.search(resposta.text)
        vistos = (
            [unescape(t).strip() for t in self.TITULO.findall(bloco.group(0))]
            if bloco
            else []
        )
        if vistos != esperados:
            resultado.diferir(
                self.CAMADA,
                "",
                "tv_camara_na_tela",
                f"{len(esperados)} esperados, {len(vistos)} na tela",
            )
        bloco = self.SESSOES.search(resposta.text)
        vistos = (
            [unescape(t).strip() for t in self.TITULO.findall(bloco.group(0))]
            if bloco
            else []
        )
        if vistos != sessoes:
            resultado.diferir(
                self.CAMADA,
                "",
                "sessoes_na_tela",
                f"{len(sessoes)} esperadas, {len(vistos)} na tela",
            )
