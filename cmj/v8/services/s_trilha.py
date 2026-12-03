"""Porta de trilha do v8 (docs/specs/cms/trilhas.md, CMS-TRI-060 e 061;
docs/specs/v8/shell.md, V8-SHELL-021).

A trilha é a linha que vai do Início até a tela. Toda página do v8 a pede aqui,
informando só o que ela mesma sabe: a rota que a atendeu, os argumentos, o título e os
níveis dela. Quem responde é a fonte registrada; sem nenhuma, a fonte padrão.

- ``PedidoDeTrilha`` e ``TrilhaPronta`` (Value Objects).
- ``FonteDeTrilhaPadrao`` (Null Object): Início, os níveis da tela e a tela.
- ``PortaDeTrilha`` (Porta): guarda a fonte e nunca deixa a falha dela derrubar a página.

O v8 não conhece quem registra a fonte.
"""

import logging
from dataclasses import dataclass, field

from cmj.v8.services import s_global

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PedidoDeTrilha:
    """O que a tela sabe de si. ``niveis`` são pares de rótulo e endereço, entre a
    âncora e a tela; ``objeto`` é o registro que a tela exibe, quando a fonte precisa
    dele. Não leva a requisição."""

    rota: str = ""
    argumentos: dict = field(default_factory=dict)
    caminho: str = ""
    titulo: str = ""
    niveis: tuple = ()
    usuario: object = None
    objeto: object = None


@dataclass(frozen=True)
class TrilhaPronta:
    """Os pares de rótulo e endereço que o shell exibe, e o item de navegação em que
    a tela se pendura, quando há."""

    niveis: tuple = ()
    ancora: int = None


class FonteDeTrilhaPadrao:
    INICIO = s_global.TRILHA_INICIO

    def trilha(self, pedido):
        return TrilhaPronta((self.INICIO, *pedido.niveis, (pedido.titulo, None)))


class PortaDeTrilha:
    padrao = FonteDeTrilhaPadrao()
    _fonte = padrao

    @classmethod
    def registrar(cls, fonte):
        cls._fonte = fonte

    @classmethod
    def fonte(cls):
        return cls._fonte

    @classmethod
    def trilha(cls, pedido):
        try:
            return cls._fonte.trilha(pedido)
        except Exception as erro:
            # a falha da fonte não derruba a página: do erro fica o nome da classe
            logger.error("v8: a fonte de trilha falhou (%s)", type(erro).__name__)
            return cls.padrao.trilha(pedido)
