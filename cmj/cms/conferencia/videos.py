"""Conferência da lista de vídeos (docs/specs/cms/videos.md).

``ConferidorDeVideos`` pede a primeira, a do meio e a última página de cada seção de
vídeos, ao portal atual e ao v8, e compara a ordem dos vídeos. A seção restrita tem de
responder como inexistente no v8.

Não grava nada.
"""

from cmj.cms.conferencia.listagem import ConferidorDeListagem, LinksDaLista
from cmj.cms.models import Caminho, Secao
from cmj.cms.services.s_videos import ListaDeVideosDaSecao


class ConferidorDeVideos(ConferidorDeListagem):
    """A conferência da listagem de seção, com as seções, a lista e os cartões dos
    vídeos."""

    CAMADA = "videos"
    COMPARADOS = "videos_comparados"
    CARTAO_DO_PORTAL_ATUAL = ".video-list .item a.titulo[href]"
    CARTAO_DO_V8 = "[data-cms=cartao-de-video] h2 a[href]"

    def __init__(self, coletor, listas=None, acertos=None, alvos=None):
        super().__init__(
            coletor,
            listas or {Secao.Apresentacao.VIDEOS: ListaDeVideosDaSecao()},
            acertos,
            alvos,
        )
        self.atual = LinksDaLista(self.CARTAO_DO_PORTAL_ATUAL)
        self.v8 = LinksDaLista(self.CARTAO_DO_V8)

    def secoes(self):
        """As seções de vídeos sem capa, com o endereço canônico."""
        return (
            Caminho.objects.filter(
                secao__apresentacao=Secao.Apresentacao.VIDEOS,
                secao__capa__isnull=True,
                canonico=True,
            )
            .select_related("secao")
            .order_by("endereco")
        )
