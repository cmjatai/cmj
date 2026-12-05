"""Item dos menus do shell do v8 (docs/specs/v8/shell.md, V8-SHELL-001)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ItemMenu:
    """Value Object: item da árvore de um menu.

    ``permissao`` é ``None`` (todos, inclusive anônimo), uma permissão, uma
    tupla de permissões em que basta uma, ou ``SUPERUSUARIO``. O destino é a
    ``url``, ou ``rota``, um nome de rota do Django resolvido na hora de montar o
    menu, para as telas do portal.

    ``tipo`` vazio é link ou, com filhos, grupo. ``CABECALHO`` é um título sem link e
    ``SEPARADOR``, uma linha, os dois só dentro de um grupo. ``externo`` marca o link
    que leva para fora do portal (docs/specs/cms/menu-do-site.md, CMS-MEN-013 e 014).
    ``descricao`` é texto puro, sem marcação, e só o painel de Acesso à Informação a
    mostra (docs/specs/cms/acesso-informacao.md, CMS-AIN-024).
    """

    LINK = "link"
    GRUPO = "grupo"
    CABECALHO = "cabecalho"
    SEPARADOR = "separador"

    id: str
    rotulo: str
    url: str = ""
    icone: str = ""
    permissao: object = None
    filhos: tuple = ()
    rota: str = ""
    tipo: str = ""
    externo: bool = False
    descricao: str = ""

    @property
    def tipo_efetivo(self):
        return self.tipo or (self.GRUPO if self.filhos else self.LINK)
