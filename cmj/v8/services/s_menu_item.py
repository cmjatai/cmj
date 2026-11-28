"""Item dos menus do shell do v8 (docs/specs/v8/shell.md, V8-SHELL-001)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ItemMenu:
    """Value Object: item da árvore de um menu.

    ``permissao`` é ``None`` (todos, inclusive anônimo), uma permissão, uma
    tupla de permissões em que basta uma, ou ``SUPERUSUARIO``. O destino é a
    ``url``, ou ``rota``, um nome de rota do Django resolvido na hora de montar o
    menu, para as telas do portal.
    """

    id: str
    rotulo: str
    url: str = ""
    icone: str = ""
    permissao: object = None
    filhos: tuple = ()
    rota: str = ""
