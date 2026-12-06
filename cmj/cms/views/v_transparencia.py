"""Tela das seções de Transparência no v8 (docs/specs/cms/transparencia.md)."""

from cmj.cms.services.s_acesso_rapido import MioloDeAcessoRapido, MontadorDoAcessoRapido
from cmj.cms.services.s_transparencia import (
    ConteudosDaTransparencia,
    MontadorDaTransparencia,
    TextoDaBusca,
)
from cmj.cms.views.v_listagem import SecaoDoCmsView


class TransparenciaDoCmsView(SecaoDoCmsView):
    """Abre a seção de Transparência: o menu de categorias, os cartões e a busca. Da
    requisição lê só o parâmetro ``search``, conferido pelo ``TextoDaBusca``; o
    parâmetro ``categoria`` do portal atual é ignorado (CMS-TRA-015 e 033).

    É aqui que as peças se juntam: a página da raiz do Acesso Rápido mostra o bloco de
    abas dele (docs/specs/cms/acesso-rapido.md, CMS-ARS-020), sem que a tela conheça o
    Acesso Rápido."""

    template = "v8/cms/transparencia.html"
    paginada = False
    PARAMETRO_DA_BUSCA = "search"

    def get(self, request, alvo):
        self.busca = TextoDaBusca.de(request.GET.get(self.PARAMETRO_DA_BUSCA))
        return super().get(request, alvo)

    def montador_padrao(self):
        conteudos = ConteudosDaTransparencia().registrar(
            MontadorDoAcessoRapido.CHAVE, MioloDeAcessoRapido()
        )
        return MontadorDaTransparencia(conteudos=conteudos)

    def contexto(self, secao, usuario, numero, endereco):
        montador = self.montador or self.montador_padrao()
        return {
            "transparencia": montador.montar(
                secao, usuario, busca=self.busca, endereco=endereco
            )
        }
