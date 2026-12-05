"""Tela do subsite no v8 (docs/specs/cms/subsite.md)."""

from cmj.cms.services.s_subsite import MontadorDoSubsite
from cmj.cms.views.v_listagem import SecaoDoCmsView


class SubsiteDoCmsView(SecaoDoCmsView):
    """Abre a seção de subsite: a moldura, o miolo e as notícias relacionadas. A
    subclasse troca o template e as peças do montador (CMS-SUB-017)."""

    template = "v8/cms/subsite.html"

    def montador_padrao(self):
        return MontadorDoSubsite()

    def contexto(self, secao, usuario, numero, endereco):
        montador = self.montador or self.montador_padrao()
        pronto = montador.montar(secao, usuario, numero, endereco=endereco)
        return {"subsite": pronto, "listagem": pronto.listagem}
