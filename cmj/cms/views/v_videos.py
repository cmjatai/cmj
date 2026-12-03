"""Tela da lista de vídeos no v8 (docs/specs/cms/videos.md)."""

from cmj.cms.services.s_videos import MontadorDeVideos
from cmj.cms.views.v_listagem import SecaoDoCmsView


class VideosDoCmsView(SecaoDoCmsView):
    """Abre a lista das páginas de vídeo de uma seção sem página de capa."""

    template = "v8/cms/videos.html"

    def contexto(self, secao, usuario, numero, endereco):
        montador = self.montador or MontadorDeVideos()
        return {"videos": montador.montar(secao, usuario, numero, endereco=endereco)}
