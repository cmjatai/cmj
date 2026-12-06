"""Tela da lista de álbuns no v8 (docs/specs/cms/albuns.md)."""

from cmj.cms.services.s_albuns import MontadorDeAlbuns
from cmj.cms.views.v_listagem import SecaoDoCmsView


class AlbunsDoCmsView(SecaoDoCmsView):
    """Abre a lista dos álbuns de fotos do portal que o usuário lê."""

    template = "v8/cms/albuns.html"

    def contexto(self, secao, usuario, numero, endereco):
        montador = self.montador or MontadorDeAlbuns()
        return {"albuns": montador.montar(secao, usuario, numero, endereco=endereco)}
