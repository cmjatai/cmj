"""Testes da spec docs/specs/v8/shell.md.

Cada teste está ligado a uma regra pelo marker ``spec``.
"""

import re
from types import SimpleNamespace

import pytest
import yaml
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Permission
from django.core.cache.utils import make_template_fragment_key
from django.urls import NoReverseMatch, reverse

from cmj.v8 import urls_raiz
from cmj.v8.services import s_casa, s_global, s_menu, s_portal
from cmj.v8.services.s_menu import ItemMenu
from cmj.v8.templatetags.v8_tags import v8_primeiro_nome
from cmj.v8.tests.conftest import (
    COM_SIDEBAR,
    CONTEXTO_DE_TESTE,
    DIR_CSS_OFICIAL,
    DIR_TEMPLATES_V8,
    cliente_http,
    criar_usuario,
    html_de,
    ler_json_script,
    pagina_no_layout,
    trecho,
)
from sapl.base.models import CasaLegislativa

pytestmark = pytest.mark.django_db


def menu_de(html):
    return trecho(html, '<nav id="v8-menu-principal"', "</nav>")


def topbar_de(html):
    return trecho(html, '<header class="v8-topbar">', "</header>")


def servico_de(html):
    """A barra de serviço: acessibilidade, troca de portal e usuário (V8-SHELL-064)."""
    return trecho(html, '<div class="v8-servico">', '<div class="v8-faixa"')


def painel_do_usuario(html):
    return trecho(html, '<div class="v8-usuario-painel">', "</div>")


def ids(itens):
    return [(item["id"], ids(item["filhos"])) for item in itens]


def permissao(n=0):
    """Uma permissão qualquer do banco e o nome dela em ``app.codename``."""
    perm = Permission.objects.select_related("content_type").order_by("pk")[n]
    return perm, f"{perm.content_type.app_label}.{perm.codename}"


def com_permissao(nome, *perms):
    usuario = criar_usuario(nome)
    usuario.user_permissions.add(*perms)
    return get_user_model().objects.get(pk=usuario.pk)


@pytest.fixture
def menu_de_teste(monkeypatch):
    """Árvore com os tipos de exigência: nenhuma, uma, lista e superusuário."""
    perm_a, nome_a = permissao(0)
    perm_b, nome_b = permissao(1)
    arvore = (
        ItemMenu("livre", "Livre", "/v8/", "casa"),
        ItemMenu("uma", "Exige A", "/v8/a/", permissao=nome_a),
        ItemMenu("lista", "Exige A ou B", "/v8/ab/", permissao=(nome_a, nome_b)),
        ItemMenu(
            "grupo",
            "Grupo",
            icone="grade",
            filhos=(
                ItemMenu("grupo-b", "Exige B", "/v8/b/", permissao=nome_b),
                ItemMenu(
                    "subgrupo",
                    "Subgrupo",
                    filhos=(
                        ItemMenu(
                            "raiz", "Só raiz", "/v8/r/", permissao=s_global.SUPERUSUARIO
                        ),
                    ),
                ),
            ),
        ),
    )
    monkeypatch.setattr(s_menu, "MENU", arvore)
    for contexto in (s_global.CONTEXTO_PRINCIPAL, s_global.CONTEXTO_DEMONSTRACAO):
        monkeypatch.setitem(s_menu.MENUS, contexto, arvore)
    return {"a": perm_a, "b": perm_b}


# --- Menu ----------------------------------------------------------------------


@pytest.mark.spec("V8-SHELL-001")
def test_menu_e_uma_arvore_declarada_no_servico():
    def conferir(itens, vistos):
        for item in itens:
            assert isinstance(item, ItemMenu)
            assert item.id and item.rotulo
            assert item.id not in vistos
            vistos.add(item.id)
            assert isinstance(item.url, str) and isinstance(item.icone, str)
            assert isinstance(item.rota, str)
            assert item.permissao is None or isinstance(item.permissao, (str, tuple))
            assert isinstance(item.filhos, tuple)
            # Folha tem URL do v8 ou nome de rota do portal; grupo tem filhos.
            assert item.filhos or item.url.startswith("/v8/") or item.rota
            assert not (item.url and item.rota)
            conferir(item.filhos, vistos)

    # Uma árvore por contexto, cada uma com ids únicos (o conftest registra uma de teste).
    assert set(s_menu.MENUS) - {CONTEXTO_DE_TESTE} == {
        s_global.CONTEXTO_PRINCIPAL,
        s_global.CONTEXTO_USUARIO,
        s_global.CONTEXTO_DEMONSTRACAO,
        s_global.CONTEXTO_ADMINISTRACAO,
    }
    for arvore in s_menu.MENUS.values():
        conferir(arvore, set())
    assert s_menu.MENUS[s_global.CONTEXTO_PRINCIPAL] is s_menu.MENU
    assert s_menu.MENUS[s_global.CONTEXTO_USUARIO] is s_menu.MENU_USUARIO
    assert isinstance(s_menu.VERSAO_MENU, int)
    with pytest.raises(AttributeError):
        s_menu.MENU[0].rotulo = "outro"


@pytest.mark.spec("V8-SHELL-002")
def test_menu_para_devolve_so_o_que_o_usuario_pode_ver(menu_de_teste, superusuario):
    livre = ("livre", [])
    assert ids(s_menu.menu_para(AnonymousUser())) == [livre]
    assert ids(s_menu.menu_para(criar_usuario("sem"))) == [livre]

    com_a = com_permissao("com.a", menu_de_teste["a"])
    assert ids(s_menu.menu_para(com_a)) == [livre, ("uma", []), ("lista", [])]

    # Na lista basta uma. O subgrupo, sem filho visível, some.
    com_b = com_permissao("com.b", menu_de_teste["b"])
    assert ids(s_menu.menu_para(com_b)) == [
        livre,
        ("lista", []),
        ("grupo", [("grupo-b", [])]),
    ]

    assert ids(s_menu.menu_para(superusuario)) == [
        livre,
        ("uma", []),
        ("lista", []),
        ("grupo", [("grupo-b", []), ("subgrupo", [("raiz", [])])]),
    ]

    item = s_menu.menu_para(AnonymousUser())[0]
    assert set(item) == {
        "id",
        "rotulo",
        "url",
        "icone",
        "tipo",
        "externo",
        "ativo",
        "aberto",
        "filhos",
    }


@pytest.mark.spec("V8-SHELL-003")
def test_item_ativo_e_grupos_acima_dele_abertos(menu_de_teste, superusuario):
    def marcados(itens, chave):
        achados = []
        for item in itens:
            if item[chave]:
                achados.append(item["id"])
            achados += marcados(item["filhos"], chave)
        return achados

    menu = s_menu.menu_para(superusuario, "raiz")
    assert marcados(menu, "ativo") == ["raiz"]
    assert marcados(menu, "aberto") == ["grupo", "subgrupo"]

    menu = s_menu.menu_para(superusuario)
    assert marcados(menu, "ativo") == [] and marcados(menu, "aberto") == []
    menu = s_menu.menu_para(superusuario, "nao-existe")
    assert marcados(menu, "ativo") == [] and marcados(menu, "aberto") == []


@pytest.mark.spec("V8-SHELL-003")
def test_html_do_menu_marca_o_ativo_e_abre_o_grupo(superusuario):
    cliente = cliente_http(superusuario)

    # Na página da demonstração, o item sai ativo na sidebar e no menu do usuário, que
    # abre o grupo dele.
    html = html_de(cliente.get("/v8/demo/clientes/"))
    ativo = 'href="/v8/demo/clientes/" aria-current="page">'
    assert f'<a class="v8-menu-link" {ativo}' in sidebar_de(html)
    usuario = painel_do_usuario(html)
    assert usuario.count('aria-current="page"') == 1
    assert f'<a class="v8-usuario-opcao" {ativo}' in usuario
    assert usuario.count('<details class="v8-usuario-grupo" open>') == 1

    usuario = painel_do_usuario(html_de(cliente.get("/v8/demo/spa/clientes/3")))
    assert (
        '<a class="v8-usuario-opcao" href="/v8/demo/spa/" aria-current="page">'
        in usuario
    )
    assert '<details class="v8-usuario-grupo" open>' in usuario

    html = html_de(cliente.get("/v8/"))
    menu = menu_de(html)
    assert '<a class="v8-menu-link" href="/" aria-current="page">' in menu
    assert menu.count('aria-current="page"') == 1
    usuario = painel_do_usuario(html)
    assert "aria-current" not in usuario
    assert '<details class="v8-usuario-grupo">' in usuario
    assert '<details class="v8-usuario-grupo" open>' not in usuario


@pytest.mark.spec("V8-SHELL-004")
@pytest.mark.spec("V8-DS-012")
def test_principal_so_tem_o_inicio_e_os_grupos_ficam_no_menu_do_usuario(
    comum, superusuario
):
    # O principal, no cabeçalho, só tem o início, para todos.
    for usuario in (AnonymousUser(), comum, superusuario):
        menu = s_menu.menu_para(usuario)
        assert ids(menu) == [("inicio", [])]
        assert [(i["rotulo"], i["url"], i["icone"]) for i in menu] == [
            ("Início", "/", "casa")
        ]

    def do_usuario(usuario):
        return s_menu.menu_para(usuario, contexto=s_global.CONTEXTO_USUARIO)

    # No do usuário, o design system basta ter entrado; a demonstração é do superusuário.
    ds = ("ds", [("ds-vitrine", []), ("ds-temas", [])])
    assert do_usuario(AnonymousUser()) == []
    assert ids(do_usuario(comum)) == [ds]
    menu = do_usuario(superusuario)
    assert ids(menu) == [
        (
            "demo",
            [
                ("demo-clientes", []),
                ("demo-spa", []),
                ("demo-layout-landing", []),
                ("demo-layout-app_topbar", []),
                ("demo-layout-app_sidebar", []),
                ("demo-layout-minimal", []),
            ],
        ),
        ds,
    ]
    assert [(i["rotulo"], i["url"], i["icone"]) for i in menu] == [
        ("Demonstração", "", "grade"),
        ("Design system", "", "paleta"),
    ]
    assert [(f["rotulo"], f["url"]) for f in menu[1]["filhos"]] == [
        ("Vitrine", "/v8/ds/"),
        ("Temas", "/v8/ds/temas/"),
    ]
    assert [(f["rotulo"], f["url"]) for f in menu[0]["filhos"]] == [
        ("Clientes (página com ilhas)", "/v8/demo/clientes/"),
        ("Clientes (zona SPA)", "/v8/demo/spa/"),
        ("Layout landing", "/v8/demo/layouts/landing/"),
        ("Layout app_topbar", "/v8/demo/layouts/app_topbar/"),
        ("Layout app_sidebar", "/v8/demo/layouts/app_sidebar/"),
        ("Layout minimal", "/v8/demo/layouts/minimal/"),
    ]


# --- Cache do menu ----------------------------------------------------------------


@pytest.mark.spec("V8-SHELL-010")
def test_cache_do_menu_tem_versao_permissoes_e_ativo_na_chave(
    cache_real, comum, superusuario
):
    outro_comum = criar_usuario("outro.comum", first_name="Outro")
    assert s_global.hash_permissoes(comum) == s_global.hash_permissoes(outro_comum)
    assert s_global.hash_permissoes(comum) != s_global.hash_permissoes(superusuario)

    def chave(usuario, ativo, versao=s_menu.VERSAO_MENU):
        # /v8/ é landing (menu principal); /v8/demo/clientes/ tem a sidebar da demonstração.
        contexto = (
            s_global.CONTEXTO_PRINCIPAL
            if ativo == "inicio"
            else s_global.CONTEXTO_DEMONSTRACAO
        )
        # a parte da fonte do menu principal entra na chave (CMS-MEN-020)
        fonte = (
            s_menu.PortaDeMenu.chave(usuario)
            if contexto == s_global.CONTEXTO_PRINCIPAL
            else ""
        )
        return make_template_fragment_key(
            "v8_menu",
            [versao, s_global.hash_permissoes(usuario), fonte, contexto, ativo],
        )

    assert cache_real.get(chave(comum, "inicio")) is None
    html = html_de(cliente_http(comum).get("/v8/"))
    em_cache = cache_real.get(chave(comum, "inicio"))
    assert em_cache is not None
    assert em_cache.strip() in html
    # Mesmas permissões, mesma entrada.
    assert chave(outro_comum, "inicio") == chave(comum, "inicio")
    assert em_cache.strip() in html_de(cliente_http(outro_comum).get("/v8/"))

    # Outras permissões, outro item ativo ou outra versão: outra entrada.
    assert cache_real.get(chave(superusuario, "inicio")) is None
    cliente_http(superusuario).get("/v8/")
    cliente_http(superusuario).get("/v8/demo/clientes/")
    da_raiz = cache_real.get(chave(superusuario, "inicio"))
    da_raiz_na_demo = cache_real.get(chave(superusuario, "demo-clientes"))
    assert da_raiz and da_raiz_na_demo
    # O menu principal pode sair igual para permissões diferentes; a entrada é outra.
    chaves = {
        chave(comum, "inicio"),
        chave(superusuario, "inicio"),
        chave(superusuario, "demo-clientes"),
    }
    assert len(chaves) == 3
    assert chave(comum, "inicio", versao=s_menu.VERSAO_MENU + 1) != chave(
        comum, "inicio"
    )


@pytest.mark.spec("V8-SHELL-011")
def test_mudanca_de_permissao_aparece_na_requisicao_seguinte(cache_real, menu_de_teste):
    usuario = criar_usuario("muda")
    cliente = cliente_http(usuario)

    menu = menu_de(html_de(cliente.get("/v8/")))
    assert "Exige A" not in menu and "Só raiz" not in menu

    usuario.user_permissions.add(menu_de_teste["a"])
    menu = menu_de(html_de(cliente.get("/v8/")))
    assert 'href="/v8/a/"' in menu and 'href="/v8/ab/"' in menu
    assert "Exige B" not in menu and "Só raiz" not in menu

    usuario.user_permissions.remove(menu_de_teste["a"])
    menu = menu_de(html_de(cliente.get("/v8/")))
    assert "Exige A" not in menu

    get_user_model().objects.filter(pk=usuario.pk).update(is_superuser=True)
    menu = menu_de(html_de(cliente.get("/v8/")))
    assert 'href="/v8/b/"' in menu and 'href="/v8/r/"' in menu


@pytest.mark.spec("V8-SHELL-012")
def test_trecho_em_cache_nao_tem_dado_proprio_de_usuario(cache_real, superusuario):
    cliente = cliente_http(superusuario)
    cliente.post("/v8/demo/clientes/arquivar/", {"ids": ["1"]})
    html = html_de(cliente.get("/v8/demo/clientes/"))
    assert "Sofia Super" in html and "arquivado" in html

    chave = make_template_fragment_key(
        "v8_menu",
        [
            s_menu.VERSAO_MENU,
            s_global.hash_permissoes(superusuario),
            s_menu.PortaDeMenu.chave(superusuario),
            s_global.CONTEXTO_PRINCIPAL,
            "demo-clientes",
        ],
    )
    em_cache = cache_real.get(chave)
    assert "Início" in em_cache
    for proprio in [
        "Sofia",
        "Super",
        superusuario.email,
        "super",
        "csrf",
        cliente.cookies["csrftoken"].value,
        "arquivado",
        "v8-avatar",
        "v8-usuario",
        "<form",
        "<script",
    ]:
        assert proprio not in em_cache, proprio


# --- Topbar e breadcrumbs -----------------------------------------------------------


@pytest.mark.spec("V8-SHELL-020")
def test_topbar_tem_marca_menu_e_pesquisa(cache_real, superusuario):
    anonimo = topbar_de(html_de(cliente_http().get("/v8/?a=1&b=dois")))
    # Sem casa cadastrada no banco de teste, a marca é a padrão, sem brasão (V8-SHELL-062).
    assert (
        '<a class="v8-topbar-marca" href="/">'
        '<span class="v8-topbar-marca-nome">PortalCMJ</span></a>' in anonimo
    )
    # O cabeçalho tem um botão de menu só, o do principal; o da sidebar fica nela.
    assert 'data-v8-acao="sidebar"' not in anonimo
    com_sidebar = topbar_de(pagina_no_layout("app_sidebar", contexto=COM_SIDEBAR))
    assert 'data-v8-acao="sidebar"' not in com_sidebar
    assert com_sidebar.count('data-v8-acao="menu"') == 1
    assert re.search(
        r'data-v8-acao="menu"[^>]*>\s*<svg.*?</svg>Menu\s*</button>', anonimo
    )
    # A pesquisa é um link comum, no fim, depois do menu.
    pesquisa = anonimo.index('<a class="v8-topbar-pesquisa" href="/pesquisar/">')
    assert anonimo.index('<nav id="v8-menu-principal"') < pesquisa
    # O modo, o portal e o usuário ficam na barra de serviço, e não aqui.
    for fora in ('data-v8-acao="modo"', "v8-usuario", "Entrar", "data-v8-portal"):
        assert fora not in anonimo, fora


@pytest.mark.spec("V8-SHELL-064")
def test_barra_de_servico_tem_a_acessibilidade_e_a_area_do_usuario(
    cache_real, superusuario
):
    html = html_de(cliente_http().get("/v8/?a=1&b=dois"))
    anonimo = servico_de(html)
    # À esquerda, como a pessoa vê o portal; à direita, quem ela é.
    assert (
        anonimo.index('<nav class="v8-acess"')
        < anonimo.index('data-v8-acao="modo"')
        < anonimo.index('<div class="v8-servico-conta">')
        < anonimo.index('<div class="v8-usuario">')
    )
    assert re.search(
        r'data-v8-acao="modo" aria-pressed="false" title="Modo escuro">.*?'
        r'#v8-i-sol.*?#v8-i-lua.*?<span class="v8-acess-rotulo">Modo escuro</span>',
        anonimo,
    )
    assert (
        '<a class="v8-btn v8-btn-fantasma v8-servico-entrar" '
        'href="/login/?next=%2Fv8%2F%3Fa%3D1%26b%3Ddois">' in anonimo
    )
    assert "Entrar</a>" in anonimo and "Sair" not in anonimo

    cliente = cliente_http(superusuario)
    cliente.cookies["v8_modo"] = "escuro"
    cliente.cookies["v8_sidebar"] = "recolhida"
    pagina = html_de(cliente.get("/v8/demo/clientes/"))
    autenticado = servico_de(pagina)
    assert "Sofia Super" in autenticado
    # sem avatar, as iniciais do nome (docs/specs/v8/avatar.md, V8-AVT-004)
    assert (
        '<span class="v8-avatar-base-iniciais" aria-hidden="true">SS</span>'
        in autenticado
    )
    assert re.search(
        r'<form method="post" action="/logout/">'
        r'<input type="hidden" name="csrfmiddlewaretoken" value="[^"]+">'
        r'<button type="submit" class="v8-btn v8-btn-fantasma">Sair</button></form>',
        autenticado,
    )
    assert "Entrar" not in autenticado
    # A sidebar recolhida, pelo cookie: o botão dela fica na primeira linha da sidebar.
    assert 'aria-expanded="false"' in sidebar_de(pagina)
    assert 'data-v8-acao="modo" aria-pressed="true"' in autenticado

    # Fora de cache: outro usuário, na mesma página, vê os próprios dados.
    outro = criar_usuario("outra", superusuario=True, first_name="Olga")
    outra_barra = servico_de(html_de(cliente_http(outro).get("/v8/")))
    assert "Olga" in outra_barra and "Sofia" not in outra_barra


def opcoes_do_menu_do_usuario(topbar):
    """Os itens de primeiro nível do menu do usuário, como HTML, na ordem."""
    lista = trecho(topbar, '<ul class="v8-usuario-opcoes">', "</div>")
    itens, nivel, inicio = [], 0, 0
    for marca in re.finditer(r"</?li>", lista):
        if marca.group() == "<li>":
            nivel += 1
            if nivel == 1:
                inicio = marca.end()
            continue
        if nivel == 1:
            itens.append(lista[inicio : marca.start()].strip())
        nivel -= 1
    return itens


def rotulos_do_menu_do_usuario(topbar):
    """O rótulo de cada item de primeiro nível; "Sair" para o botão."""
    rotulo = re.compile(r'<span class="v8-usuario-rotulo">([^<]+)</span>')
    return [
        "Sair" if "Sair</button>" in opcao else rotulo.search(opcao).group(1)
        for opcao in opcoes_do_menu_do_usuario(topbar)
    ]


@pytest.mark.spec("V8-SHELL-024")
def test_menu_do_usuario_mostra_o_primeiro_nome_e_tem_sair_por_ultimo(superusuario):
    topbar = servico_de(html_de(cliente_http(superusuario).get("/v8/")))

    gatilho = trecho(topbar, '<summary class="v8-usuario-gatilho">', "</summary>")
    assert '<span class="v8-usuario-nome">Sofia</span>' in gatilho
    assert "Super" not in gatilho
    assert 'class="v8-avatar-base" data-tamanho="sm"' in gatilho
    # a primeira linha do menu é o nome inteiro
    assert re.search(
        r'<details class="v8-usuario-menu">.*?<div class="v8-usuario-painel">\s*'
        r'<p class="v8-usuario-nome-completo">Sofia Super</p>\s*'
        r'<ul class="v8-usuario-opcoes">',
        topbar,
        re.S,
    )
    # sem a troca de portal, /admin não é página: os grupos e "Sair", por último
    assert rotulos_do_menu_do_usuario(topbar) == [
        "Demonstração",
        "Design system",
        "Sair",
    ]
    assert "Administração" not in topbar

    assert "v8-usuario-menu" not in servico_de(html_de(cliente_http().get("/v8/")))


@pytest.mark.spec("V8-SHELL-024")
def test_administracao_entra_no_menu_com_a_troca_de_portal_e_a_permissao(comum):
    emissor = criar_usuario("emissor", superusuario=True)
    cookie = s_portal.cookie_ativar(emissor)["value"]

    def topbar():
        cliente = cliente_http(comum)
        cliente.cookies[s_portal.COOKIE_PORTAL] = cookie
        return servico_de(html_de(cliente.get("/v8/")))

    # sem a permissão, a página recusaria: o item não aparece
    assert rotulos_do_menu_do_usuario(topbar()) == ["Design system", "Sair"]

    comum.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="core", codename="menu_administracao"
        )
    )
    com_permissao = topbar()
    assert rotulos_do_menu_do_usuario(com_permissao) == [
        "Administração",
        "Design system",
        "Sair",
    ]
    # o primeiro, com o ícone de engrenagem
    assert opcoes_do_menu_do_usuario(com_permissao)[0] == (
        '<a class="v8-usuario-opcao" href="/admin">'
        '<svg class="v8-icone" aria-hidden="true"><use href="#v8-i-engrenagem"></use>'
        '</svg><span class="v8-usuario-rotulo">Administração</span></a>'
    )
    administracao = s_menu.MENU_USUARIO[0]
    assert (administracao.rota, administracao.permissao) == (
        "portal_admin",
        "core.menu_administracao",
    )


@pytest.mark.spec("V8-SHELL-024")
def test_grupos_do_menu_do_usuario_sao_submenus_que_abrem_sem_javascript(
    comum, superusuario
):
    def grupo(topbar, rotulo):
        marca = f'<span class="v8-usuario-rotulo">{rotulo}</span>'
        return next(o for o in opcoes_do_menu_do_usuario(topbar) if marca in o)

    def links(html):
        return re.findall(r'<a class="v8-usuario-opcao" href="([^"]+)"', html)

    topbar = servico_de(html_de(cliente_http(superusuario).get("/v8/")))
    demo = grupo(topbar, "Demonstração")
    assert demo.startswith(
        '<details class="v8-usuario-grupo">'
        '\n        <summary class="v8-usuario-opcao">'
        '<svg class="v8-icone" aria-hidden="true"><use href="#v8-i-grade"></use></svg>'
        '<span class="v8-usuario-rotulo">Demonstração</span>'
        '<svg class="v8-icone v8-usuario-seta" aria-hidden="true">'
        '<use href="#v8-i-seta"></use></svg></summary>'
        '\n        <ul class="v8-usuario-subopcoes">'
    )
    assert links(demo) == [
        "/v8/demo/clientes/",
        "/v8/demo/spa/",
        "/v8/demo/layouts/landing/",
        "/v8/demo/layouts/app_topbar/",
        "/v8/demo/layouts/app_sidebar/",
        "/v8/demo/layouts/minimal/",
    ]
    ds = grupo(topbar, "Design system")
    assert 'href="#v8-i-paleta"' in ds
    assert links(ds) == ["/v8/ds/", "/v8/ds/temas/"]

    # Quem entrou sem ser superusuário vê só o design system.
    comum_topbar = servico_de(html_de(cliente_http(comum).get("/v8/")))
    assert links(grupo(comum_topbar, "Design system")) == ["/v8/ds/", "/v8/ds/temas/"]
    assert "Demonstração" not in comum_topbar and "/v8/demo/" not in comum_topbar


@pytest.mark.spec("V8-SHELL-024")
def test_primeiro_nome_e_a_primeira_palavra_do_nome_de_exibicao():
    assert v8_primeiro_nome("Sofia Super") == "Sofia"
    assert v8_primeiro_nome("  Ana   Maria  da Silva ") == "Ana"
    assert v8_primeiro_nome("sem.nome") == "sem.nome"
    assert v8_primeiro_nome("") == ""
    assert v8_primeiro_nome(None) == ""


@pytest.mark.spec("V8-SHELL-020")
def test_topbar_mostra_o_avatar_quando_ha(superusuario, monkeypatch):
    monkeypatch.setattr(s_global, "_avatar", lambda usuario: "/media/avatar&1.jpg")
    topbar = servico_de(html_de(cliente_http(superusuario).get("/v8/")))
    assert (
        '<img class="v8-avatar-base-imagem" src="/media/avatar&amp;1.jpg" alt=""'
        ' width="256" height="256">' in topbar
    )
    assert "v8-avatar-base-iniciais" not in topbar


@pytest.mark.spec("V8-SHELL-021")
def test_trilha_vem_da_view_e_o_ultimo_item_nao_e_link(superusuario):
    cliente = cliente_http(superusuario)

    def trilha(url):
        return trecho(html_de(cliente.get(url)), '<nav class="v8-trilha"', "</nav>")

    def itens(html):
        return [
            re.sub(r"\s+", " ", li).strip()
            for li in re.findall(r"<li.*?</li>", html, re.S)
        ]

    lista = trilha("/v8/demo/clientes/")
    assert '<nav class="v8-trilha" aria-label="Trilha">' in lista
    assert "<ol data-v8-trilha>" in lista
    assert itens(lista) == [
        '<li><a href="/">Início</a></li>',
        '<li aria-current="page">Clientes</li>',
    ]
    unico = trecho(
        pagina_no_layout("app_topbar", contexto={"v8": {"trilha": [("Só", None)]}}),
        '<nav class="v8-trilha"',
        "</nav>",
    )
    assert itens(unico) == ['<li aria-current="page">Só</li>']

    assert itens(trilha("/v8/demo/clientes/2/")) == [
        '<li><a href="/">Início</a></li>',
        '<li><a href="/v8/demo/clientes/">Clientes</a></li>',
        '<li aria-current="page">Bento Exemplo</li>',
    ]
    assert itens(trilha("/v8/demo/spa/")) == [
        '<li><a href="/">Início</a></li>',
        '<li aria-current="page">Demonstração SPA</li>',
    ]

    # A página de erro tem a trilha fixa, só com o Início, que não depende do endereço
    # (docs/specs/cms/apelidos-erros.md, CMS-APE-012).
    assert itens(trilha("/v8/nao-existe/")) == ['<li aria-current="page">Início</li>']


@pytest.mark.spec("V8-SHELL-023")
@pytest.mark.parametrize("layout", ["landing", "app_topbar", "app_sidebar"])
def test_shell_usa_marcos_semanticos_e_link_de_pular(layout):
    html = pagina_no_layout(
        layout, contexto={"v8": {**COM_SIDEBAR["v8"], "trilha": [("Início", None)]}}
    )
    corpo = html[html.index("<body") :]

    assert '<header class="v8-topbar">' in corpo
    assert (
        '<nav id="v8-menu-principal" class="v8-menu" aria-label="Menu principal">'
        in corpo
    )
    assert corpo.count("<main") == 1
    assert '<main id="conteudo" class="v8-main" tabindex="-1">' in corpo
    if layout == "landing":
        assert "<footer" in corpo and "v8-trilha" not in corpo
    else:
        assert '<nav class="v8-trilha" aria-label="Trilha">' in corpo
    if layout == "app_sidebar":
        assert '<aside id="v8-sidebar" class="v8-sidebar">' in corpo

    # O link de pular é o primeiro elemento focável do corpo.
    pular = '<a class="v8-pular" href="#conteudo">Ir para o conteúdo</a>'
    focaveis = re.findall(r"<(?:a|button|input|select|textarea|summary)\b[^>]*>", corpo)
    assert corpo.index(pular) == corpo.index(focaveis[0])


# --- Sidebar e modo ---------------------------------------------------------------


@pytest.mark.spec("V8-SHELL-030")
def test_estado_da_sidebar_vem_do_cookie(superusuario):
    cliente = cliente_http(superusuario)
    assert (
        '<html lang="pt-br" data-tema="oficial" data-sidebar="expandida">'
        in html_de(cliente.get("/v8/demo/clientes/"))
    )

    cliente.cookies["v8_sidebar"] = "recolhida"
    html = html_de(cliente.get("/v8/demo/clientes/"))
    assert '<html lang="pt-br" data-tema="oficial" data-sidebar="recolhida">' in html
    assert (
        'data-v8-acao="sidebar" aria-controls="v8-sidebar" aria-expanded="false"'
        in html
    )
    assert ler_json_script(html, "v8-global")["sidebar"] == "recolhida"

    cliente.cookies["v8_sidebar"] = "expandida"
    assert 'data-sidebar="expandida"' in html_de(cliente.get("/v8/demo/clientes/"))

    # Só o layout com sidebar emite o atributo; o JSON global informa o estado sempre.
    cliente.cookies["v8_sidebar"] = "recolhida"
    for url in ("/v8/", "/v8/demo/layouts/app_topbar/", "/v8/nao-existe/"):
        html = html_de(cliente.get(url))
        assert "data-sidebar" not in html, url
        assert ler_json_script(html, "v8-global")["sidebar"] == "recolhida"


@pytest.mark.spec("V8-SHELL-033")
def test_menu_funciona_sem_javascript(superusuario):
    cliente = cliente_http(superusuario)
    for pagina in (
        "/v8/",
        "/v8/demo/layouts/app_topbar/",
        "/v8/demo/layouts/app_sidebar/",
    ):
        html = html_de(cliente.get(pagina))
        menu = menu_de(html)
        # Links comuns, com href, e nenhum botão.
        assert '<a class="v8-menu-link" href="/"' in menu
        assert "<button" not in menu
        # O menu do usuário e os submenus dele são <details>, que abrem sem script.
        assert '<details class="v8-usuario-menu">' in servico_de(html)
        usuario = painel_do_usuario(html)
        for url in ["/v8/demo/clientes/", "/v8/demo/spa/", "/v8/ds/"]:
            assert f'<a class="v8-usuario-opcao" href="{url}"' in usuario
        assert '<details class="v8-usuario-grupo"' in usuario
        assert '<summary class="v8-usuario-opcao">' in usuario

    # Sem script o menu fica visível em qualquer largura, na sidebar e no cabeçalho.
    css = (DIR_CSS_OFICIAL / "shell.css").read_text(encoding="utf-8")
    sem_script = "".join(
        re.findall(r"@media \(scripting: none\)[^{]*{(?:[^{}]*{[^}]*})*\s*}", css)
    )
    assert re.search(
        r"\.v8-sidebar,\s*\.v8-sidebar > \.v8-menu\s*{\s*display: block;", sem_script
    )
    assert re.search(r"\.v8-topbar \.v8-menu\s*{\s*display: block;", sem_script)
    assert re.search(r"\.v8-topbar \.v8-botao-menu\s*{\s*display: none;", sem_script)


@pytest.mark.spec("V8-SHELL-037")
def test_rolagem_fina_vale_sem_marca_e_sem_script_ficam_as_barras_nativas():
    # Nenhum template marca a área: quem decide é o overflow dela.
    html = pagina_no_layout("app_sidebar", contexto=COM_SIDEBAR)
    assert "data-v8-rolagem" not in html

    # As barras nativas só saem com o atributo que o JavaScript põe no <html>.
    css = re.sub(
        r"/\*.*?\*/", "", (DIR_CSS_OFICIAL / "shell.css").read_text("utf-8"), flags=re.S
    )
    escondem = re.findall(
        r"([^{}]+)\{[^{}]*(?:scrollbar-width: none|display: none)[^{}]*\}", css
    )
    seletores = [s.strip() for s in escondem if "scrollbar" in s or "rolagem" in s]
    assert seletores == [
        ":where(html[data-v8-rolagem-fina]) :where(body *)",
        ":where(html[data-v8-rolagem-fina] body *)::-webkit-scrollbar",
    ]
    # A da página inteira fica, na cor da linha.
    assert re.search(
        r"html \{\s*scrollbar-color: var\(--cor-rolagem\) var\(--cor-fundo\);", css
    )
    pino = re.search(r"\n  \.v8-rolagem-pino \{([^}]*)\}", css).group(1)
    assert "position: fixed;" in pino and "z-index: var(--z-rolagem);" in pino
    regra = re.search(r"\.v8-sidebar \{([^}]*)\}", css).group(1)
    assert "overflow-y: auto;" in regra and "scrollbar" not in regra


@pytest.mark.spec("V8-SHELL-040")
def test_tema_vem_do_cookie_e_sem_cookie_nao_ha_atributo():
    cliente = cliente_http()
    html = html_de(cliente.get("/v8/"))
    assert "data-modo" not in html
    assert ler_json_script(html, "v8-global")["modo"] is None
    assert 'data-v8-acao="modo" aria-pressed="false"' in html

    cliente.cookies["v8_modo"] = "escuro"
    html = html_de(cliente.get("/v8/"))
    assert '<html lang="pt-br" data-tema="oficial" data-modo="escuro">' in html
    assert 'data-v8-acao="modo" aria-pressed="true"' in html
    assert ler_json_script(html, "v8-global")["modo"] == "escuro"

    cliente.cookies["v8_modo"] = "claro"
    html = html_de(cliente.get("/v8/"))
    assert '<html lang="pt-br" data-tema="oficial" data-modo="claro">' in html
    assert 'data-v8-acao="modo" aria-pressed="false"' in html
    assert (
        '<html lang="pt-br" data-tema="oficial" data-modo="claro" data-sidebar="expandida">'
        in pagina_no_layout(
            "app_sidebar", contexto=COM_SIDEBAR, cookies={"v8_modo": "claro"}
        )
    )

    # Vale também no layout sem shell.
    assert 'data-modo="claro"' in html_de(cliente.get("/v8/nao-existe/"))


# --- Requisitos de segurança ---------------------------------------------------------


@pytest.mark.spec("V8-SHELL-051")
def test_cache_real_nao_mistura_menus_de_usuarios_diferentes(
    cache_real, menu_de_teste, superusuario
):
    com_a = com_permissao("tem.a", menu_de_teste["a"])
    com_b = com_permissao("tem.b", menu_de_teste["b"])
    sem = criar_usuario("sem.nada")

    def links(usuario):
        menu = menu_de(html_de(cliente_http(usuario).get("/v8/")))
        return re.findall(r'<a class="v8-menu-link" href="([^"]+)"', menu)

    esperado = {
        superusuario: ["/v8/", "/v8/a/", "/v8/ab/", "/v8/b/", "/v8/r/"],
        com_a: ["/v8/", "/v8/a/", "/v8/ab/"],
        com_b: ["/v8/", "/v8/ab/", "/v8/b/"],
        sem: ["/v8/"],
        None: ["/v8/"],
    }
    # Duas voltas: na segunda, todas as entradas já estão em cache.
    for _ in range(2):
        for usuario, urls in esperado.items():
            assert links(usuario) == urls, usuario


@pytest.mark.spec("V8-SHELL-052")
@pytest.mark.parametrize(
    "valor",
    ["zzqxinvalido", 'zzqx"><b>', "escuro zzqx", "ESCURO", "recolhida-zzqx", "auto"],
)
def test_valor_invalido_de_cookie_nunca_chega_ao_html(valor):
    cliente = cliente_http()
    cliente.cookies["v8_modo"] = valor
    cliente.cookies["v8_sidebar"] = valor
    paginas = [html_de(cliente.get(url)) for url in ("/v8/", "/v8/nao-existe/")]
    paginas.append(
        pagina_no_layout(
            "app_sidebar",
            contexto=COM_SIDEBAR,
            cookies={"v8_modo": valor, "v8_sidebar": valor},
        )
    )
    for html in paginas:
        assert "data-modo" not in html
        assert "zzqx" not in html and "ESCURO" not in html
        dados = ler_json_script(html, "v8-global")
        assert dados["modo"] is None and dados["sidebar"] == "expandida"
    # No layout com sidebar, o atributo sai com o valor padrão.
    assert (
        '<html lang="pt-br" data-tema="oficial" data-sidebar="expandida">'
        in paginas[-1]
    )


@pytest.mark.spec("V8-SHELL-053")
def test_entrar_leva_so_caminho_e_query_e_sair_usa_o_logout_existente(superusuario):
    resposta = cliente_http().get(
        "/v8/?volta=https://exemplo.invalid/&x=<b>", headers={"Host": "testserver"}
    )
    topbar = servico_de(html_de(resposta))
    href = re.search(r'href="(/login/\?next=[^"]*)"><svg', topbar).group(1)
    retorno = href.split("?next=", 1)[1]
    # Codificado por inteiro: nenhum separador de URL sobra no valor.
    assert re.fullmatch(r"[A-Za-z0-9%._~-]+", retorno)
    assert retorno.startswith(
        "%2Fv8%2F%3Fvolta%3Dhttps%3A%2F%2Fexemplo.invalid%2F%26x%3D"
    )
    assert "testserver" not in href and "http://" not in href

    from urllib.parse import unquote

    assert unquote(retorno).startswith("/v8/?volta=")

    cliente = cliente_http(superusuario)
    topbar = servico_de(html_de(cliente.get("/v8/")))
    assert '<form method="post" action="/logout/">' in topbar
    # A rota de logout existente encerra a sessão.
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', topbar).group(1)
    resposta = cliente.post("/logout/", {"csrfmiddlewaretoken": token})
    assert resposta.status_code in (200, 302)
    dados = ler_json_script(html_de(cliente.get("/v8/")), "v8-global")
    assert dados["autenticado"] is False


# --- Menu por contexto -------------------------------------------------------------


def com_portal(cliente):
    emissor = get_user_model().objects.filter(
        email="emissor.portal@teste.local"
    ).first() or criar_usuario("emissor.portal", superusuario=True)
    cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(emissor)["value"]
    return cliente


def sidebar_de(html):
    return trecho(html, '<aside id="v8-sidebar" class="v8-sidebar">', "</aside>")


@pytest.mark.spec("V8-SHELL-005")
def test_app_sidebar_sem_menu_do_contexto_fica_sem_barra_lateral(comum):
    for contexto in (None, {"v8": {}}, {"v8": {"contexto": "nao-existe"}}):
        html = pagina_no_layout("app_sidebar", contexto=contexto)
        cabecalho = topbar_de(html)
        assert "<aside" not in html and "data-sidebar" not in html
        assert 'data-v8-acao="sidebar"' not in html
        assert (
            '<button type="button" class="v8-btn v8-botao-menu" '
            'data-v8-acao="menu" aria-controls="v8-menu-principal"' in cabecalho
        )
        assert '<nav id="v8-menu-principal"' in cabecalho
        assert 'href="/"' in menu_de(cabecalho)
        assert '<div class="v8-shell" data-v8-layout="app_sidebar">' in html

    # Contexto cujo menu o usuário não vê nenhum item: o mesmo que não ter menu.
    sem_item = pagina_no_layout(
        "app_sidebar",
        usuario=comum,
        contexto={"v8": {"contexto": s_global.CONTEXTO_ADMINISTRACAO}},
    )
    assert "<aside" not in sem_item and 'data-v8-acao="menu"' in sem_item

    # O design system não tem contexto: o menu principal fica no cabeçalho.
    vitrine = html_de(cliente_http().get("/v8/ds/"))
    assert 'id="v8-sidebar"' not in vitrine
    assert '<nav id="v8-menu-principal"' in topbar_de(vitrine)


@pytest.mark.spec("V8-SHELL-005")
def test_contexto_com_menu_vai_a_sidebar_e_o_principal_continua_no_cabecalho(
    superusuario,
):
    html = pagina_no_layout("app_sidebar", contexto=COM_SIDEBAR)
    lateral = sidebar_de(html)
    assert (
        '<nav id="v8-menu-lateral" class="v8-menu" aria-label="Menu da seção">'
        in lateral
    )
    assert 'href="/v8/secao/"' in lateral and "v8-menu-principal" not in lateral
    cabecalho = topbar_de(html)
    assert 'href="/"' in menu_de(cabecalho)
    assert 'data-v8-acao="menu"' in cabecalho and 'data-v8-acao="sidebar"' in lateral
    assert html.count('id="v8-menu-principal"') == 1
    assert html.count('id="v8-menu-lateral"') == 1

    # As páginas da demonstração têm na sidebar só os itens dela.
    demo = html_de(cliente_http(superusuario).get("/v8/demo/clientes/"))
    lateral = sidebar_de(demo)
    assert 'href="/v8/demo/spa/"' in lateral
    assert 'href="/v8/ds/"' not in lateral and "v8-menu-grupo" not in lateral
    assert 'href="/"' in menu_de(topbar_de(demo))
    zona = html_de(cliente_http(superusuario).get("/v8/demo/spa/clientes"))
    assert 'href="/v8/demo/clientes/"' in sidebar_de(zona)

    # app_topbar e landing não têm sidebar, qualquer que seja o contexto.
    for layout in ("app_topbar", "landing"):
        outro = pagina_no_layout(
            layout,
            usuario=superusuario,
            contexto={"v8": {"contexto": s_global.CONTEXTO_ADMINISTRACAO}},
        )
        assert "<aside" not in outro
        assert 'href="/"' in menu_de(topbar_de(outro)), layout
        assert "Endereços" not in outro, layout

    # O minimal é o único sem o menu principal.
    assert "v8-menu" not in pagina_no_layout("minimal", contexto=COM_SIDEBAR)


@pytest.mark.spec("V8-SHELL-005")
def test_item_com_rota_que_nao_existe_fica_fora_do_menu(superusuario):
    def resolver(rota):
        if rota == "existe":
            return "/existe"
        raise NoReverseMatch(rota)

    arvores = {
        "teste": (
            ItemMenu(
                "grupo",
                "Grupo",
                filhos=(
                    ItemMenu("sim", "Sim", rota="existe"),
                    ItemMenu("nao", "Não", rota="nao-existe"),
                ),
            ),
            ItemMenu("vazio", "Vazio", filhos=(ItemMenu("x", "X", rota="nao"),)),
        )
    }
    menu = s_menu.MenuVisivel(arvores, resolver_rota=resolver).itens(
        superusuario, "teste"
    )
    assert ids(menu) == [("grupo", [("sim", [])])]
    assert menu[0]["filhos"][0]["url"] == "/existe"
    assert (
        s_menu.MenuVisivel(arvores, resolver_rota=resolver).itens(superusuario, "outro")
        == []
    )


def folhas(itens, grupo=None):
    for item in itens:
        if item.filhos:
            yield from folhas(item.filhos, item)
        else:
            yield grupo, item


class FontesDoV2018:
    """As duas fontes das tabelas auxiliares do v2018, lidas como a página /sistema/
    as mostra: os grupos do cmj_sistema.html e, depois, os do yaml. Cada grupo sai com
    o título e os pares (rótulo, rota); no cmj_sistema.html o rótulo é o plural do
    model."""

    PASTA = DIR_TEMPLATES_V8.parent / "v2018"

    def grupos(self):
        return self.do_cmj_sistema() + self.do_yaml()

    def do_cmj_sistema(self):
        html = (self.PASTA / "cmj_sistema.html").read_text(encoding="utf-8")
        cmj = html.split("Tabelas Auxiliares do SAPL")[0]
        grupos = []
        for titulo, corpo in re.findall(
            r"<h2>(.*?)</h2>(.*?)(?=<h2>|</fieldset>)", cmj, re.S
        ):
            itens = re.findall(
                r"url '([^']+)'.*?model_verbose_name_plural \"([^\"]+)\"", corpo
            )
            grupos.append(
                (titulo, [(self.plural(modelo), rota) for rota, modelo in itens])
            )
        return grupos

    def do_yaml(self):
        texto = (self.PASTA / "menu_tabelas_auxiliares.yaml").read_text(
            encoding="utf-8"
        )
        texto = re.sub(r"\{% trans +'(.*?)' %\}", r"\1", texto)
        texto = re.sub(r"\{%.*?%\}\n?", "", texto)
        return [
            (grupo["title"], [(f["title"], f["url"]) for f in grupo["children"]])
            for grupo in yaml.safe_load(texto)
        ]

    @staticmethod
    def plural(caminho):
        app, _models, nome = caminho.rsplit(".", 2)
        modelo = apps.get_model(app.rsplit(".", 1)[-1], nome)
        return str(modelo._meta.verbose_name_plural)


@pytest.mark.spec("V8-SHELL-006")
def test_arvore_da_administracao_e_a_juncao_das_duas_fontes_do_v2018():
    completa = s_menu.MENUS[s_global.CONTEXTO_ADMINISTRACAO]
    # Depois das tabelas auxiliares vêm os grupos próprios do v8, cada um com a
    # permissão dele: o do CMS, com as trilhas de rota, e o do zoneamento.
    arvore = [
        grupo for grupo in completa if not grupo.id.startswith(("cms-", "zoneamento"))
    ]
    proprios = completa[len(arvore) :]
    assert [(g.id, g.permissao) for g in proprios] == [
        ("cms-estrutura", "cms.list_trilhaderota"),
        ("zoneamento", "zoneamento.list_arquivodezoneamento"),
    ]
    assert [(f.id, f.rota) for f in proprios[0].filhos] == [
        ("cms-trilhaderota", "autocrud:cms:trilhaderota_list"),
        ("cms-trilhas-conferencia", "cms_trilhas_conferencia"),
    ]
    assert [(f.id, f.rota) for f in proprios[1].filhos] == [
        ("zoneamento-arquivos", "zoneamento_arquivos"),
        ("zoneamento-conferencias", "zoneamento_conferencias"),
        ("zoneamento-zona", "autocrud:zoneamento:zona_list"),
        ("zoneamento-tipodezona", "autocrud:zoneamento:tipodezona_list"),
    ]
    # A tela migrada troca a rota do legado pela nova; LexML não tem rota no projeto.
    migradas = {"cmj.core:trecho_list": "autocrud:core:trecho_list"}
    esperado = [
        (
            re.sub(r"^Módulo (de )?", "", titulo),
            [(rotulo, migradas.get(rota, rota)) for rotulo, rota in itens],
        )
        for titulo, itens in FontesDoV2018().grupos()
        if titulo != "Módulo LexML"
    ]

    assert [(g.rotulo, [(f.rotulo, f.rota) for f in g.filhos]) for g in arvore] == (
        esperado
    )
    assert len(esperado) == 15 and sum(len(itens) for _, itens in esperado) == 71
    assert not any("Módulo" in g.rotulo for g in arvore)
    assert all(g.permissao == "core.menu_tabelas_auxiliares" for g in arvore)


@pytest.mark.spec("V8-SHELL-006")
def test_toda_rota_dos_menus_existe_nas_rotas_da_raiz():
    for contexto, arvore in s_menu.MENUS.items():
        for _, folha in folhas(arvore):
            if folha.rota:
                assert reverse(folha.rota, urlconf=urls_raiz), (contexto, folha.id)
    assert reverse("autocrud:core:trecho_list", urlconf=urls_raiz) == (
        "/admin/core/trecho"
    )


@pytest.mark.spec("V8-SHELL-006")
def test_administracao_e_crud_gerado_mostram_o_menu_da_administracao(
    superusuario, comum
):
    cliente = com_portal(cliente_http(superusuario))
    admin = html_de(cliente.get("/admin"))
    lateral = sidebar_de(admin)
    assert "Endereços" in lateral and "Configurações Gerais" in lateral
    assert 'href="/admin/core/trecho"' in lateral
    assert 'href="/sistema/core/cep"' in lateral
    assert '<nav id="v8-menu-lateral"' in lateral
    assert '<nav id="v8-menu-principal"' in topbar_de(admin)

    # Na tela do CRUD gerado, o item dela fica ativo e o grupo, aberto.
    lista = sidebar_de(html_de(cliente.get("/admin/core/trecho")))
    assert (
        '<a class="v8-menu-link" href="/admin/core/trecho" aria-current="page">'
        in lista
    )
    assert lista.count('aria-current="page"') == 1
    assert '<details class="v8-menu-grupo" open>' in lista

    # Sem a permissão das tabelas auxiliares, a Administração fica sem sidebar.
    comum.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="core", codename="menu_administracao"
        )
    )
    so_admin = html_de(com_portal(cliente_http(comum)).get("/admin"))
    assert "<aside" not in so_admin
    assert '<nav id="v8-menu-principal"' in topbar_de(so_admin)


@pytest.mark.spec("V8-SHELL-007")
def test_primeira_linha_da_sidebar_e_o_titulo_do_contexto_que_a_recolhe(
    superusuario, monkeypatch
):
    def primeira_linha(html):
        return trecho(
            sidebar_de(html),
            '<button type="button" class="v8-sidebar-titulo"',
            "</button>",
        )

    admin = html_de(com_portal(cliente_http(superusuario)).get("/admin"))
    linha = primeira_linha(admin)
    assert '<span class="v8-menu-rotulo">Administração</span>' in linha
    assert 'data-v8-acao="sidebar" aria-controls="v8-sidebar"' in linha
    assert 'href="#v8-i-seta"' in linha
    # O título é o mesmo texto da trilha da página do contexto.
    assert '<li aria-current="page">Administração</li>' in admin

    demo = html_de(cliente_http(superusuario).get("/v8/demo/clientes/"))
    assert '<span class="v8-menu-rotulo">Demonstração</span>' in primeira_linha(demo)

    # Contexto sem título registrado usa "Menu".
    monkeypatch.delitem(s_menu.TITULOS, CONTEXTO_DE_TESTE)
    html = pagina_no_layout("app_sidebar", contexto=COM_SIDEBAR)
    assert '<span class="v8-menu-rotulo">Menu</span>' in primeira_linha(html)

    # Recolhida, o título some e fica a seta; em tela estreita, a linha é uma barra.
    css = (DIR_CSS_OFICIAL / "shell.css").read_text(encoding="utf-8")
    assert re.search(
        r'html\[data-sidebar="recolhida"\] \.v8-sidebar \.v8-menu-rotulo \{\s*'
        r"position: absolute;",
        css,
    )
    assert re.search(r"\.v8-sidebar > \.v8-menu \{\s*display: none;", css)


@pytest.mark.spec("V8-SHELL-006")
def test_grupos_da_administracao_tem_icone_do_sprite():
    sprite = (DIR_TEMPLATES_V8 / "v8" / "shell" / "icones.html").read_text("utf-8")
    simbolos = set(re.findall(r'<symbol id="v8-i-([a-z-]+)"', sprite))

    def icones(itens):
        for item in itens:
            if item.icone:
                yield item.icone
            yield from icones(item.filhos)

    # Todo ícone citado num menu existe no sprite.
    for contexto, arvore in s_menu.MENUS.items():
        assert set(icones(arvore)) <= simbolos, contexto
    # Cada grupo da Administração tem o seu, para a sidebar recolhida.
    grupos = s_menu.MENUS[s_global.CONTEXTO_ADMINISTRACAO]
    assert all(g.icone for g in grupos)
    assert len({g.icone for g in grupos}) == len(grupos)


# --- Faixa da marca e marca compacta ------------------------------------------------

MINIATURA = "/media/sapl/public/casa/logotipo/brasao.png.128x0_q85_detail.png"


@pytest.fixture
def casa_de_jatai(monkeypatch):
    """A casa do cadastro, como o ``casa_cache()`` a entrega (o context processor do
    SAPL também a lê), e a miniatura do brasão, sem gerar arquivo. Conta as miniaturas
    pedidas."""
    miniaturas = []

    def miniatura(self, arquivo):
        miniaturas.append(str(arquivo))
        return MINIATURA

    monkeypatch.setattr(
        CasaLegislativa,
        "casa_cache",
        lambda: CasaLegislativa(
            nome="Câmara Municipal de Jataí - GO",
            municipio="Jataí",
            logotipo="sapl/public/casa/logotipo/brasao.png",
        ),
    )
    monkeypatch.setattr(s_casa.MiniaturaDoBrasao, "url", miniatura)
    return miniaturas


@pytest.mark.spec("V8-SHELL-060")
def test_faixa_da_marca_nos_tres_layouts_com_o_brasao_do_cadastro(casa_de_jatai):
    for layout in ("landing", "app_topbar", "app_sidebar"):
        casa_de_jatai.clear()
        html = pagina_no_layout(layout, contexto=COM_SIDEBAR)
        faixa = trecho(html, '<div class="v8-faixa" data-v8-faixa>', "</div>")
        assert (
            '<a class="v8-faixa-marca" href="/">'
            f'<img class="v8-faixa-brasao" src="{MINIATURA}" alt="">'
            '<span class="v8-faixa-textos">'
            '<span class="v8-faixa-nome">Câmara Municipal de Jataí</span>'
            '<span class="v8-faixa-subtitulo">Poder Legislativo</span></span></a>'
        ) in faixa, layout
        # A faixa vem antes do cabeçalho, fora dele, e é a primeira coisa depois do link
        # de pular.
        assert (
            html.index("v8-pular")
            < html.index("v8-faixa")
            < html.index('<header class="v8-topbar">')
        )
        # A faixa, a marca compacta e o rodapé usam a mesma identidade: uma miniatura
        # por página.
        rodape = trecho(html, '<a class="v8-rodape-marca" href="/">', "</a>")
        assert (
            f'<img class="v8-rodape-brasao" src="{MINIATURA}" alt="">'
            '<span class="v8-rodape-marca-nome"><span>Câmara Municipal de</span>'
            '<span class="v8-rodape-marca-cidade">Jataí</span>'
            '<span class="v8-rodape-marca-subtitulo">Poder Legislativo</span></span>'
        ) in rodape
        assert casa_de_jatai == ["sapl/public/casa/logotipo/brasao.png"], layout

    # O minimal não tem cabeçalho nem faixa.
    assert "v8-faixa" not in pagina_no_layout("minimal")

    # A faixa e a topbar ficam sobre a mesma superfície, sem textura.
    css = (DIR_CSS_OFICIAL / "shell.css").read_text("utf-8")
    for seletor in (r"\.v8-faixa", r"\.v8-topbar"):
        regra = re.search(rf"\n  {seletor} \{{([^}}]*)\}}", css).group(1)
        assert "background: var(--cor-topo);" in regra, seletor
        assert "color: var(--cor-sobre-topo);" in regra, seletor
    tokens = (DIR_CSS_OFICIAL / "tokens.css").read_text("utf-8")
    assert tokens.count("--cor-topo: var(--cor-superficie);") == 3


@pytest.mark.spec("V8-SHELL-064")
def test_barra_de_servico_fica_na_cor_profunda_e_so_nos_layouts_com_shell():
    css = (DIR_CSS_OFICIAL / "shell.css").read_text("utf-8")
    regra = re.search(r"\n  \.v8-servico \{([^}]*)\}", css).group(1)
    assert "background: var(--cor-profunda);" in regra
    assert "color: var(--cor-sobre-profunda);" in regra
    assert "min-height: var(--altura-servico);" in regra
    # rola com a página: só a topbar fica presa
    assert "position: sticky" not in regra
    assert 'class="v8-servico"' not in pagina_no_layout("minimal")


@pytest.mark.spec("V8-SHELL-066")
def test_topo_preso_e_um_vidro_fosco_e_opaco_para_quem_pede():
    css = re.sub(
        r"/\*.*?\*/", "", (DIR_CSS_OFICIAL / "shell.css").read_text("utf-8"), flags=re.S
    )
    # Sem backdrop-filter no navegador, vale a regra de baixo: o topo opaco.
    com_suporte = css[css.index("@supports (backdrop-filter: blur(1px)) {") :]
    com_suporte = com_suporte[: com_suporte.index("\n  }\n")]
    seletor = r'\.v8-vidro,\s*html\[data-v8-topo="compacto"\] \.v8-topbar \{([^}]*)\}'
    vidro, opaco = re.findall(seletor, com_suporte)
    assert "background: var(--cor-topo-vidro);" in vidro
    assert "backdrop-filter: blur(var(--desfoque))" in vidro
    assert "background: var(--cor-topo);" in opaco and "backdrop-filter: none;" in opaco
    for preferencia in (
        "(prefers-reduced-transparency: reduce)",
        "(prefers-contrast: more)",
        "(forced-colors: active)",
    ):
        assert preferencia in com_suporte, preferencia
    assert css.count("backdrop-filter: blur(var(") == 1

    # Sobre o vidro, os nomes coloridos voltam à cor do texto.
    nomes = re.search(
        r'([^{}]*html\[data-v8-topo="compacto"\] \.v8-topbar-pesquisa > span,[^{]*)'
        r"\{([^}]*)\}",
        css,
    )
    assert '[aria-current="page"]' in nomes.group(1)
    assert "color: var(--cor-sobre-topo);" in nomes.group(2)


@pytest.mark.spec("V8-SHELL-065")
def test_linha_do_brise_sao_dois_fios_solidos_embaixo_da_topbar():
    css = (DIR_CSS_OFICIAL / "shell.css").read_text("utf-8")
    linha = re.search(r"\.v8-brise,\s*\.v8-topbar::after \{([^}]*)\}", css).group(1)
    assert "height: var(--altura-brise);" in linha
    assert "background: var(--cor-brise);" in linha and "gradient" not in linha
    assert "border-bottom: 1px solid var(--cor-brise-sombra);" in linha
    tokens = (DIR_CSS_OFICIAL / "tokens.css").read_text("utf-8")
    assert "--altura-brise: 2px;" in tokens
    # o topo reserva a altura dela, e a sidebar começa depois
    topbar = re.search(r"\n  \.v8-topbar \{([^}]*)\}", css).group(1)
    assert "margin-bottom: var(--altura-brise);" in topbar
    sidebar = re.search(r"\.v8-sidebar \{([^}]*)\}", css).group(1)
    assert "top: calc(var(--altura-topbar) + var(--altura-brise));" in sidebar


@pytest.mark.spec("V8-SHELL-061")
def test_marca_compacta_na_topbar_so_abre_quando_a_faixa_sai_da_tela(casa_de_jatai):
    topbar = topbar_de(pagina_no_layout("app_topbar"))
    assert (
        '<a class="v8-topbar-marca" href="/">'
        f'<img class="v8-topbar-brasao" src="{MINIATURA}" alt="">'
        '<span class="v8-topbar-marca-nome">Câmara de Jataí</span></a>'
    ) in topbar

    # Fechada por padrão, fora do foco e da leitura; aberta com o topo compacto e sem script.
    css = re.sub(
        r"/\*.*?\*/", "", (DIR_CSS_OFICIAL / "shell.css").read_text("utf-8"), flags=re.S
    )
    padrao = re.search(r"\n  \.v8-body \.v8-topbar-marca \{([^}]*)\}", css).group(1)
    for declaracao in ("max-width: 0;", "opacity: 0;", "visibility: hidden;"):
        assert declaracao in padrao, declaracao
    aberta = re.search(
        r'html\[data-v8-topo="compacto"\] \.v8-body \.v8-topbar-marca \{([^}]*)\}', css
    ).group(1)
    sem_script = re.search(
        r"@media \(scripting: none\) \{\s*\.v8-body \.v8-topbar-marca \{([^}]*)\}", css
    ).group(1)
    for regra in (aberta, sem_script):
        assert "opacity: 1;" in regra and "visibility: visible;" in regra
    # A transição usa os tokens de movimento, zerados com prefers-reduced-motion.
    assert "max-width var(--duracao) var(--curva)" in padrao

    # O nome só some em tela bem estreita: com o menu na linha, quem aperta é o menu.
    escondem = re.findall(
        r"@media \(([^{]+)\) \{\s*[^{}]*\.v8-topbar-marca-nome \{\s*display: none;", css
    )
    assert escondem == ["width < 40rem"]


@pytest.mark.spec("V8-SHELL-062")
def test_identidade_vem_do_cadastro_da_casa_com_padrao_sem_cadastro():
    def fonte(casa, miniatura=lambda arquivo: f"/mini/{arquivo}"):
        return s_casa.FonteDaIdentidade(lambda: casa, miniatura).identidade()

    casa = SimpleNamespace(municipio=" Jataí ", logotipo="logo.png")
    assert fonte(casa) == s_casa.IdentidadeDaCasa(
        nome="Câmara Municipal de Jataí",
        nome_curto="Câmara de Jataí",
        subtitulo="Poder Legislativo",
        brasao="/mini/logo.png",
        prefixo="Câmara Municipal de",
        municipio="Jataí",
    )
    # Sem cadastro, ou sem município, vale a identidade padrão.
    assert fonte(None) == s_casa.FonteDaIdentidade.PADRAO
    assert fonte(SimpleNamespace(municipio="", logotipo="logo.png")).nome == "PortalCMJ"
    # Sem logotipo, ou se a miniatura falhar, não há brasão.
    assert fonte(SimpleNamespace(municipio="Jataí", logotipo="")).brasao == ""

    def falha(arquivo):
        raise OSError("sem arquivo")

    assert fonte(casa, falha).brasao == ""

    # A fonte padrão lê o casa_cache e pede a miniatura de 128 px de largura, com a
    # altura proporcional, sem recorte.
    padrao = s_casa.FonteDaIdentidade.from_settings()
    assert padrao.ler_casa == CasaLegislativa.casa_cache
    pedidos = []

    class Backend:
        def get_thumbnail_url(self, arquivo, opcoes):
            pedidos.append((arquivo, opcoes))
            return "/mini.png"

    assert s_casa.MiniaturaDoBrasao(Backend()).url("logo.png") == "/mini.png"
    assert pedidos == [("logo.png", {"size": (128, 0), "detail": True})]


@pytest.mark.spec("V8-SHELL-067")
def test_botao_de_voltar_ao_topo_nos_layouts_com_shell():
    for layout in ("landing", "app_topbar", "app_sidebar"):
        html = pagina_no_layout(layout, contexto=COM_SIDEBAR)
        # um só, dentro do main, depois do conteúdo
        assert html.count("data-v8-ao-topo") == 1, layout
        principal = html[html.index('<main id="conteudo"') : html.index("</main>")]
        botao = principal[principal.rindex("<button") :]
        assert botao.startswith(
            '<button type="button" class="v8-ao-topo" data-v8-ao-topo '
            'aria-label="Voltar ao topo" title="Voltar ao topo">'
        ), layout
        # quem o mostra é o JavaScript: o HTML chega com ele escondido
        assert "data-v8-visivel" not in botao
    assert "data-v8-ao-topo" not in pagina_no_layout("minimal")

    css = (DIR_CSS_OFICIAL / "shell.css").read_text("utf-8")
    regra = re.search(r"\n  \.v8-ao-topo \{([^}]*)\}", css).group(1)
    for declaracao in (
        "position: sticky;",
        "bottom: var(--v8-folga);",
        # embaixo da topbar, dos painéis, dos drawers e dos modals
        "z-index: calc(var(--z-sticky) - 1);",
        "visibility: hidden;",
    ):
        assert declaracao in regra, declaracao
    visivel = re.search(r"\.v8-ao-topo\[data-v8-visivel\] \{([^}]*)\}", css).group(1)
    assert "visibility: visible;" in visivel
    # em tela estreita ou baixa, fixo, com o rodapé abrindo espaço para ele
    estreita = css[css.index("@media (width < 48rem), (height < 40rem) {") :]
    estreita = estreita[: estreita.index("\n  }\n")]
    assert re.search(r"\.v8-ao-topo \{\s*position: fixed;", estreita)
    assert "padding-bottom: 4rem;" in estreita
