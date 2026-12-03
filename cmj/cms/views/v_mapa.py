"""Tela do mapa do site no v8 (docs/specs/cms/mapa-do-site.md)."""

from cmj.cms.services.s_mapa import MontadorDoMapa
from cmj.cms.views.v_listagem import SecaoDoCmsView


class MapaDoSiteView(SecaoDoCmsView):
    """Abre o mapa do site, derivado das navegações que o usuário lê."""

    template = "v8/cms/mapa.html"
    paginada = False

    def contexto(self, secao, usuario, numero, endereco):
        montador = self.montador or MontadorDoMapa()
        return {"mapa": montador.montar(usuario), "secao": secao}
