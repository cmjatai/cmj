"""Menus do shell do v8, por contexto, e o filtro por permissão.

O menu só esconde o que o usuário não usaria. Quem protege cada tela é a view
dela. Cada contexto tem a sua árvore (V8-SHELL-005): a sidebar do layout
``app_sidebar`` mostra a do contexto da página, o cabeçalho, a principal, e o
painel do avatar, a do usuário (V8-SHELL-024).
"""

from django.urls import NoReverseMatch, reverse

from cmj.v8.services.s_global import (
    AUTENTICADO,
    CONTEXTO_ADMINISTRACAO,
    CONTEXTO_DEMONSTRACAO,
    CONTEXTO_PRINCIPAL,
    CONTEXTO_USUARIO,
    SUPERUSUARIO,
    atende,
)
from cmj.v8.services.s_menu_administracao import MENU_ADMINISTRACAO
from cmj.v8.services.s_menu_item import ItemMenu

# Entra na chave de cache do HTML do menu. Aumente ao mudar uma árvore ou o
# template do menu.
VERSAO_MENU = 9

# Itens da demonstração: o grupo dela no menu do usuário e a sidebar das páginas dela.
MENU_DEMONSTRACAO = (
    ItemMenu(
        "demo-clientes",
        "Clientes (página com ilhas)",
        "/v8/demo/clientes/",
        permissao=SUPERUSUARIO,
    ),
    ItemMenu(
        "demo-spa",
        "Clientes (zona SPA)",
        "/v8/demo/spa/",
        permissao=SUPERUSUARIO,
    ),
    ItemMenu(
        "demo-layout-landing",
        "Layout landing",
        "/v8/demo/layouts/landing/",
        permissao=SUPERUSUARIO,
    ),
    ItemMenu(
        "demo-layout-app_topbar",
        "Layout app_topbar",
        "/v8/demo/layouts/app_topbar/",
        permissao=SUPERUSUARIO,
    ),
    ItemMenu(
        "demo-layout-app_sidebar",
        "Layout app_sidebar",
        "/v8/demo/layouts/app_sidebar/",
        permissao=SUPERUSUARIO,
    ),
    ItemMenu(
        "demo-layout-minimal",
        "Layout minimal",
        "/v8/demo/layouts/minimal/",
        permissao=SUPERUSUARIO,
    ),
)

# Menu principal, o do cabeçalho. Até o menu do site ser definido, só tem o início,
# que leva à página inicial do portal, na raiz (D5 do shell.md).
MENU = (
    ItemMenu("inicio", "Início", icone="casa", rota="cmj.sigad:pagina_inicial_view"),
)

# Menu do usuário, no painel do avatar, só para quem entrou (V8-SHELL-024). "Sair"
# não é item: fica no template, sempre por último.
MENU_USUARIO = (
    # /admin só existe nas rotas da troca de portal (V8-PORTAL-013): sem ela, a rota
    # não resolve, e o item sai do menu.
    ItemMenu(
        "administracao",
        "Administração",
        icone="engrenagem",
        permissao="core.menu_administracao",
        rota="portal_admin",
    ),
    ItemMenu(
        "demo",
        "Demonstração",
        icone="grade",
        permissao=SUPERUSUARIO,
        filhos=MENU_DEMONSTRACAO,
    ),
    # As páginas são públicas (docs/specs/v8/ds.md, D1); no menu, basta ter entrado.
    ItemMenu(
        "ds",
        "Design system",
        icone="paleta",
        permissao=AUTENTICADO,
        filhos=(
            ItemMenu("ds-vitrine", "Vitrine", "/v8/ds/"),
            ItemMenu("ds-temas", "Temas", "/v8/ds/temas/"),
        ),
    ),
)


# Título da primeira linha da sidebar de cada contexto (V8-SHELL-007): o mesmo texto
# que a trilha da página do contexto mostra. Contexto sem título usa o padrão.
TITULOS = {
    CONTEXTO_DEMONSTRACAO: "Demonstração",
    CONTEXTO_ADMINISTRACAO: "Administração",
}
TITULO_PADRAO = "Menu"

# Registro das árvores, uma por contexto. O principal vai sempre ao cabeçalho, e o do
# usuário, ao painel do avatar; as demais, à sidebar do app_sidebar.
MENUS = {
    CONTEXTO_PRINCIPAL: MENU,
    CONTEXTO_USUARIO: MENU_USUARIO,
    CONTEXTO_DEMONSTRACAO: MENU_DEMONSTRACAO,
    CONTEXTO_ADMINISTRACAO: MENU_ADMINISTRACAO,
}


class MenuVisivel:
    """Strategy: a árvore de um contexto como o usuário a vê (V8-SHELL-002 e 003).

    Recebe o registro das árvores, o dos títulos e quem resolve o nome de rota de
    um item (``ItemMenu.rota``), para os testes trocarem os três. Item cuja rota não
    existe no conjunto de rotas da requisição fica de fora, como o que o usuário não
    pode ver: o menu não leva a página que não responde.
    """

    def __init__(self, arvores, titulos=None, resolver_rota=reverse):
        self.arvores = arvores
        self.titulos = titulos or {}
        self.resolver_rota = resolver_rota

    def arvore(self, contexto):
        """A árvore declarada do contexto; vazia para contexto sem árvore."""
        return self.arvores.get(contexto, ())

    def titulo(self, contexto):
        """O título da primeira linha da sidebar do contexto."""
        return self.titulos.get(contexto, TITULO_PADRAO)

    def tem_itens(self, usuario, contexto):
        """Diz se o usuário vê algum item do contexto, sem resolver as rotas."""
        return any(self._visivel(item, usuario) for item in self.arvore(contexto))

    def itens(self, usuario, contexto, ativo=None):
        """O item de ``id`` igual a ``ativo`` sai com ``ativo=True``, e os grupos
        acima dele, com ``aberto=True``."""
        return self._filtrar(self.arvore(contexto), usuario, ativo)

    def _visivel(self, item, usuario):
        if not atende(usuario, item.permissao):
            return False
        return not item.filhos or any(self._visivel(f, usuario) for f in item.filhos)

    def _url(self, item):
        """A URL do item, ``""`` para grupo e ``None`` se a rota não existe."""
        if item.url or not item.rota:
            return item.url
        try:
            return self.resolver_rota(item.rota)
        except NoReverseMatch:
            return None

    def _filtrar(self, itens, usuario, ativo):
        visiveis = []
        for item in itens:
            if not atende(usuario, item.permissao):
                continue
            url = self._url(item)
            if url is None:
                continue
            filhos = self._filtrar(item.filhos, usuario, ativo)
            if item.filhos and not filhos:
                # Grupo sem filho visível some.
                continue
            visiveis.append(
                {
                    "id": item.id,
                    "rotulo": item.rotulo,
                    "url": url,
                    "icone": item.icone,
                    "ativo": ativo is not None and item.id == ativo,
                    "aberto": any(f["ativo"] or f["aberto"] for f in filhos),
                    "filhos": filhos,
                }
            )
        return visiveis


def menu_para(usuario, ativo=None, contexto=CONTEXTO_PRINCIPAL):
    """Árvore do menu do contexto que o usuário pode ver, com o item ativo marcado."""
    return MenuVisivel(MENUS).itens(usuario, contexto, ativo)
