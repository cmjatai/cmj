"""O painel de Acesso à Informação (docs/specs/cms/acesso-informacao.md).

O painel é a navegação ``acesso-a-informacao`` pronta para o usuário: as categorias,
distribuídas em colunas, com os itens e os subitens abaixo. Chega ao shell do v8 pela
porta de menu, na fonte que o cms registra.

- ``DistribuicaoEmColunas`` (Strategy): a coluna de cada categoria e a ordem das colunas.
- ``PainelDoAcessoAInformacao`` (Adapter): da navegação pronta para o painel do v8.

Nada aqui recebe a requisição.
"""

from collections import defaultdict

from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_navegacao import ATALHO, MontadorDeNavegacao
from cmj.v8.services.s_menu import PainelDeAcesso
from cmj.v8.services.s_menu_item import ItemMenu


class DistribuicaoEmColunas:
    """A coluna é o algarismo das unidades do número de coluna, de 1 a 9; o zero vale
    como 10, a última. As colunas vazias não ocupam lugar, e as demais ficam na ordem do
    número delas; dentro da coluna, vale a ordem recebida (CMS-AIN-022)."""

    PADRAO = 1
    BASE = 10

    def colunas(self, categorias):
        """``categorias`` são pares de número de coluna e categoria, na ordem."""
        por_coluna = defaultdict(list)
        for numero, categoria in categorias:
            por_coluna[self.coluna(numero)].append(categoria)
        return tuple(tuple(por_coluna[coluna]) for coluna in sorted(por_coluna))

    def coluna(self, numero):
        return (numero or self.PADRAO) % self.BASE or self.BASE


class PainelDoAcessoAInformacao:
    """Monta o painel para um usuário, com uma regra só em todos os níveis: os itens que
    a navegação pronta entrega a ele (CMS-AIN-020). A categoria é texto sem link, e a
    que fica sem item não entra (CMS-AIN-021 e 023). A descrição sai como texto puro; o
    ícone e o código de transparência não saem (CMS-AIN-024)."""

    NAVEGACAO = "acesso-a-informacao"
    PREFIXO = "acesso-"
    NIVEIS = 3

    def __init__(self, montador=None, distribuicao=None, politica=None):
        self.montador = montador or MontadorDeNavegacao()
        self.distribuicao = distribuicao or DistribuicaoEmColunas()
        self.politica = politica or PoliticaDeHtml.from_settings()

    def montar(self, usuario):
        navegacao = self.montador.montar(self.NAVEGACAO, usuario)
        categorias = []
        for categoria in navegacao.itens:
            itens = self._itens(categoria.filhos, nivel=2)
            if itens:
                categorias.append(
                    (
                        categoria.coluna,
                        ItemMenu(
                            f"{self.PREFIXO}{categoria.id}",
                            categoria.rotulo,
                            filhos=itens,
                        ),
                    )
                )
        return PainelDeAcesso(
            titulo=navegacao.titulo, colunas=self.distribuicao.colunas(categorias)
        )

    def _itens(self, itens, nivel):
        return tuple(
            ItemMenu(
                f"{self.PREFIXO}{item.id}",
                item.rotulo,
                url=item.url,
                externo=item.externo,
                descricao=self.politica.texto(item.descricao).strip(),
                filhos=(
                    self._itens(item.filhos, nivel + 1) if nivel < self.NIVEIS else ()
                ),
            )
            for item in itens
            if item.tipo == ATALHO and item.url
        )
