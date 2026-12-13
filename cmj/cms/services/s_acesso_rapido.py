"""O bloco de Acesso Rápido (docs/specs/cms/acesso-rapido.md).

O bloco é a navegação ``acesso-rapido`` em grupos e cartões: cada item de primeiro nível
é um grupo, e os atalhos logo abaixo dele são os cartões. Não tem registro próprio nem
lê classe do sigad.

- ``CartaoDeAcesso``, ``GrupoDeAcesso`` e ``AcessoRapidoPronto`` (Value Objects): os
  dados prontos para o template e para a ilha.
- ``MontadorDoAcessoRapido`` (Builder): da navegação pronta para os grupos e os cartões.
- ``BlocoDeAcessoRapido`` (Strategy): o bloco com a interface de bloco da capa (E1).
- ``MioloDeAcessoRapido`` (Strategy): o conteúdo da página da raiz da navegação, que a
  tela de Transparência recebe pelo ponto de troca dela (CMS-TRA-017).

Nada aqui recebe a requisição.
"""

from dataclasses import dataclass

from cmj.cms.services.s_navegacao import ATALHO, MontadorDeNavegacao
from cmj.v8.services.s_fontawesome import IconesFontAwesome


@dataclass(frozen=True)
class CartaoDeAcesso:
    """O cartão é identificado pelo item da navegação, e não pelo atalho, que pode
    estar em mais de um grupo (CMS-ARS-004)."""

    id: int
    rotulo: str
    url: str
    externo: bool = False
    # o ícone do atalho, já resolvido (docs/specs/v8/fontawesome.md, V8-FA-010)
    icone: object = None

    def props(self):
        return {
            "id": self.id,
            "rotulo": self.rotulo,
            "url": self.url,
            "externo": self.externo,
            "icone": self.icone.dados() if self.icone else None,
        }


@dataclass(frozen=True)
class GrupoDeAcesso:
    id: int
    rotulo: str
    cartoes: tuple

    def props(self):
        return {
            "id": self.id,
            "rotulo": self.rotulo,
            "cartoes": [cartao.props() for cartao in self.cartoes],
        }


@dataclass(frozen=True)
class AcessoRapidoPronto:
    """Falso quando não há grupo para o usuário: o bloco não aparece (CMS-ARS-003)."""

    titulo: str = ""
    grupos: tuple = ()

    def __bool__(self):
        return bool(self.grupos)

    def props(self):
        """As propriedades da ilha: os mesmos dados do HTML, nada a mais
        (CMS-ARS-012)."""
        return {
            "titulo": self.titulo,
            "grupos": [grupo.props() for grupo in self.grupos],
        }


class MontadorDoAcessoRapido:
    """Monta o bloco para um usuário, pela peça que entrega a navegação pronta, com o
    número fixo de consultas dela (CMS-ARS-001 e 046). A chave é fixa: nenhum valor da
    requisição escolhe a navegação (CMS-ARS-042)."""

    CHAVE = "acesso-rapido"

    def __init__(self, navegacao=None, icones=None):
        self.navegacao = navegacao or MontadorDeNavegacao()
        self.icones = icones or IconesFontAwesome()

    def montar(self, usuario):
        pronta = self.navegacao.montar(self.CHAVE, usuario)
        return AcessoRapidoPronto(
            titulo=pronta.titulo, grupos=self.grupos(pronta.itens)
        )

    def grupos(self, itens):
        """Cada item de primeiro nível com atalhos logo abaixo vira um grupo. Os itens
        de nível mais fundo e os que não são atalho ficam de fora (CMS-ARS-002 e
        003)."""
        grupos = []
        for item in itens:
            cartoes = tuple(
                CartaoDeAcesso(
                    id=filho.id,
                    rotulo=filho.rotulo,
                    url=filho.url,
                    externo=filho.externo,
                    icone=self.icones.icone(filho.icone),
                )
                for filho in item.filhos
                if filho.tipo == ATALHO and filho.url
            )
            if cartoes:
                grupos.append(
                    GrupoDeAcesso(id=item.id, rotulo=item.rotulo, cartoes=cartoes)
                )
        return tuple(grupos)


class BlocoDeAcessoRapido:
    """O bloco com a interface de bloco da capa: nome, ordem e os dados para o usuário
    (CMS-ARS-021). Na ordem de CMS-CAP-034, é o primeiro, logo depois da abertura da capa,
    antes da transmissão ao vivo e dos destaques principais."""

    NOME = "acesso-rapido"
    ORDEM = 8
    PARCIAL = "v8/partials/cms/acesso_rapido.html"

    def __init__(self, montador=None):
        self.montador = montador or MontadorDoAcessoRapido()

    def dados(self, usuario):
        return self.montador.montar(usuario)


class MioloDeAcessoRapido:
    """O conteúdo da página da raiz da navegação ``acesso-rapido``: o bloco, montado
    dos itens que a tela de Transparência já leu, sem consulta a mais (CMS-ARS-020)."""

    PARCIAL = "v8/partials/cms/transparencia_acesso_rapido.html"

    def __init__(self, montador=None):
        self.montador = montador or MontadorDoAcessoRapido()

    def de(self, raiz, cartao):
        return AcessoRapidoPronto(
            titulo=raiz.navegacao.titulo, grupos=self.montador.grupos(raiz.itens)
        )
