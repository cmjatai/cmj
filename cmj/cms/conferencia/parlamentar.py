"""Conferência da página do parlamentar (docs/specs/cms/parlamentar.md).

``ConferidorDeParlamentar`` pede a primeira, a do meio e a última página de notícias de
cada seção de página de parlamentar, ao portal atual e ao v8, e compara a ordem das
notícias. O portal atual leva cada notícia ao endereço dela sob a página do
parlamentar, e o v8, ao canônico: a comparação tira o endereço da seção do começo do
link. O primeiro link do portal atual, pedido ao v8, tem de levar ao canônico
(CMS-PAR-003). A seção restrita tem de responder como inexistente no v8.

Não grava nada.
"""

from cmj.cms.conferencia.listagem import ConferidorDeListagem, LinksDaLista
from cmj.cms.models import Caminho, Secao
from cmj.cms.services.s_parlamentar import NoticiasDoParlamentar


class LinksSobASecao(LinksDaLista):
    """Os links da lista, sem o endereço da seção no começo."""

    def __init__(self, seletor, prefixo):
        super().__init__(seletor)
        self.prefixo = prefixo.rstrip("/").lower() + "/"

    def extrair(self, html):
        return [
            (
                href[len(self.prefixo) - 1 :]
                if href.lower().startswith(self.prefixo)
                else href
            )
            for href in super().extrair(html)
        ]


class ConferidorDeParlamentar(ConferidorDeListagem):
    CAMADA = "parlamentar"
    COMPARADOS = "parlamentar_noticias_comparadas"

    def __init__(self, coletor, listas=None, acertos=None, alvos=None):
        super().__init__(
            coletor,
            listas or {Secao.Apresentacao.PARLAMENTAR: NoticiasDoParlamentar()},
            acertos,
            alvos,
        )

    def secoes(self):
        """As seções de página de parlamentar, com o endereço canônico."""
        return (
            Caminho.objects.filter(
                secao__apresentacao=Secao.Apresentacao.PARLAMENTAR, canonico=True
            )
            .select_related("secao")
            .order_by("endereco")
        )

    def links_do_portal_atual(self, endereco):
        return LinksSobASecao(self.atual.seletor, f"/{endereco}")

    def _pagina(self, endereco, numero, resultado):
        atual = super()._pagina(endereco, numero, resultado)
        if numero == 1 and atual is not None:
            self._endereco_sob_a_secao(endereco, atual, resultado)
        return atual

    def _endereco_sob_a_secao(self, endereco, atual, resultado):
        """O endereço da primeira notícia sob a seção leva, no v8, ao canônico dela."""
        sob_a_secao = self.atual.extrair(atual.text)
        if not sob_a_secao:
            return
        canonico = self.links_do_portal_atual(endereco).extrair(atual.text)[0]
        v8 = self.coletor.pedir(sob_a_secao[0].lstrip("/"), v8=True)
        resultado.contar(f"{self.CAMADA}_enderecos_sob_a_secao")
        if v8.status_code != 301 or v8.headers.get("Location") != canonico:
            resultado.diferir(
                self.CAMADA,
                sob_a_secao[0].lstrip("/"),
                "redirecionamento",
                f"{v8.status_code} {v8.headers.get('Location', '')}",
            )
