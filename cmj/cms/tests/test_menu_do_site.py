"""Menu do site (docs/specs/cms/menu-do-site.md)."""

from unittest import mock

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from cmj.cms.models import (
    Atalho,
    Caminho,
    ExecucaoDoMigrador,
    ItemDeNavegacao,
    Navegacao,
    RegraDeAcesso,
    Secao,
    Visibilidade,
)
from cmj.cms.services.s_menu_do_site import FonteDoMenuDoSite, GrupoDeLeitura
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.v8.services import s_global, s_menu
from cmj.v8.services.s_menu import FonteDeMenuPadrao, MenuVisivel, PortaDeMenu
from cmj.v8.services.s_menu_item import ItemMenu

pytestmark = pytest.mark.django_db

CACHE_REAL = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


class MenuGeral:
    """A navegação ``menu`` montada direto no cms, com os quatro tipos de item."""

    def __init__(self):
        self.navegacao = Navegacao.objects.create(chave="menu", titulo="Menu geral")
        self.ordem = 0
        self.interna = Secao.objects.create(
            titulo="Intranet",
            visibilidade=Visibilidade.RESTRITA,
            visibilidade_efetiva=Visibilidade.RESTRITA,
        )
        Caminho.objects.create(endereco="intranet", secao=self.interna)

    def item(self, tipo="atalho", pai=None, rotulo="", ativo=True, **atalho):
        self.ordem += 1
        return ItemDeNavegacao.objects.create(
            navegacao=self.navegacao,
            pai=pai,
            ordem=self.ordem,
            tipo=tipo,
            rotulo="" if atalho else rotulo,
            ativo=ativo,
            atalho=Atalho.objects.create(rotulo=rotulo, **atalho) if atalho else None,
        )

    def montar(self):
        self.noticias = self.item(rotulo="Notícias <b>", caminho="/noticias")
        self.grupo = self.item("grupo", rotulo="Atos Normativos")
        self.cabecalho = self.item("cabecalho", self.grupo, "Leis Municipais")
        self.leis = self.item(pai=self.grupo, rotulo="Leis", caminho="/leis")
        self.separador = self.item("separador", self.grupo)
        self.externo = self.item(
            pai=self.grupo, rotulo="Diário", externo="https://diario.exemplo.leg.br/"
        )
        self.atividade = self.item(
            rotulo="Atividade", caminho="/atividade", icone="fas fa-search-dollar"
        )
        self.materias = self.item(
            pai=self.atividade, rotulo="Matérias", caminho="/materias"
        )
        self.intranet = self.item(rotulo="Intranet", secao=self.interna)
        self.inativo = self.item(rotulo="Desligado", caminho="/desligado", ativo=False)
        # sobras que a poda e a fonte tiram
        self.item("separador")
        self.item("grupo", rotulo="Grupo vazio")
        return self


@pytest.fixture
def menu():
    return MenuGeral().montar()


@pytest.fixture
def fonte_do_cms():
    """A fonte que o cms registra, garantida na porta durante o teste."""
    anterior = PortaDeMenu.fonte()
    PortaDeMenu.registrar(FonteDoMenuDoSite.from_settings())
    yield PortaDeMenu.fonte()
    PortaDeMenu.registrar(anterior)


@pytest.fixture
def cache_real(settings):
    from django.core.cache import cache

    settings.CACHES = CACHE_REAL
    cache.clear()
    yield cache
    cache.clear()


@pytest.fixture
def leitor(django_user_model):
    usuario = django_user_model.objects.create_user(email="l@cms.teste", password="x")
    usuario.groups.add(Group.objects.get(name=GROUP_SIGAD_VIEW_STATUS_RESTRITOS))
    return django_user_model.objects.get(pk=usuario.pk)


@pytest.fixture
def comum(django_user_model):
    return django_user_model.objects.create_user(email="c@cms.teste", password="x")


def nova_geracao(numero):
    agora = timezone.now()
    return ExecucaoDoMigrador.objects.bulk_create(
        [
            ExecucaoDoMigrador(
                inicio=agora,
                fim=agora,
                geracao=numero,
                versao_do_transformador=1,
                resultado="concluida",
                pedido_por="task",
            )
        ]
    )[0]


def abrir(usuario=None, endereco="/v8/"):
    cliente = Client(HTTP_HOST="localhost")
    if usuario is not None:
        cliente.force_login(usuario)
    return cliente.get(endereco).content.decode()


def menu_principal(html):
    inicio = html.index('<nav id="v8-menu-principal"')
    return html[inicio : html.index("</nav>", inicio)]


def rotulos(itens):
    return [(item.tipo_efetivo, item.rotulo) for item in itens]


# --- Porta e fonte -----------------------------------------------------------------


@pytest.mark.spec("CMS-MEN-001")
@pytest.mark.spec("CMS-MEN-003")
@pytest.mark.spec("CMS-MEN-004")
def test_porta_usa_a_fonte_registrada_e_o_padrao_na_falha():
    padrao = FonteDeMenuPadrao()
    assert [item.id for item in padrao.itens(AnonymousUser())] == ["inicio"]
    assert (padrao.chave(None), padrao.ativo(7)) == ("", None)

    class FonteQueFalha:
        def itens(self, usuario):
            raise RuntimeError("segredo@exemplo.leg.br")

        chave = ativo = itens

    class FonteDeTeste:
        def itens(self, usuario):
            return (ItemMenu("x", "Do teste", "/x"),)

        def chave(self, usuario):
            return "g1"

        def ativo(self, ancora):
            return f"x-{ancora}"

    anterior = PortaDeMenu.fonte()
    try:
        PortaDeMenu.registrar(FonteDeTeste())
        assert [i["rotulo"] for i in s_menu.menu_para(AnonymousUser())] == ["Do teste"]
        assert (PortaDeMenu.chave(None), PortaDeMenu.ativo(3)) == ("g1", "x-3")
        # os outros menus não passam pela porta
        visivel = MenuVisivel(s_menu.MENUS, porta=PortaDeMenu)
        assert visivel.arvore(s_global.CONTEXTO_USUARIO) is s_menu.MENU_USUARIO

        PortaDeMenu.registrar(FonteQueFalha())
        with mock.patch.object(s_menu.logger, "error") as log:
            assert [i["id"] for i in s_menu.menu_para(AnonymousUser())] == ["inicio"]
            assert (PortaDeMenu.chave(None), PortaDeMenu.ativo(3)) == ("", None)
        registrado = str(log.call_args_list)
        assert "RuntimeError" in registrado
        assert "segredo" not in registrado
    finally:
        PortaDeMenu.registrar(anterior)

    # o v8 não importa o cms
    import cmj.v8.services.s_menu as modulo

    assert "cmj.cms" not in open(modulo.__file__).read()


@pytest.mark.spec("CMS-MEN-002")
def test_cms_registra_a_fonte_do_menu_do_site():
    from django.apps import apps

    apps.get_app_config("cms").ready()
    assert isinstance(PortaDeMenu.fonte(), FonteDoMenuDoSite)
    # sem a navegação, fica só o início
    assert rotulos(PortaDeMenu.itens(AnonymousUser())) == [("link", "Início")]


# --- O que o menu mostra -----------------------------------------------------------


@pytest.mark.spec("CMS-MEN-002")
@pytest.mark.spec("CMS-MEN-010")
@pytest.mark.spec("CMS-MEN-011")
@pytest.mark.spec("CMS-MEN-012")
@pytest.mark.spec("CMS-MEN-013")
@pytest.mark.spec("CMS-MEN-015")
@pytest.mark.spec("CMS-MEN-030")
@pytest.mark.spec("CMS-MEN-034")
def test_fonte_converte_a_navegacao_para_quem_a_le(menu, leitor):
    fonte = FonteDoMenuDoSite()
    with CaptureQueriesContext(connection) as consultas:
        itens = fonte.itens(AnonymousUser())
    antes = len(consultas)
    assert rotulos(itens) == [
        ("link", "Início"),
        ("link", "Notícias <b>"),
        ("grupo", "Atos Normativos"),
        ("grupo", "Atividade"),
    ]
    inicio, noticias, atos, atividade = itens
    assert (noticias.id, noticias.url) == (f"nav-{menu.noticias.pk}", "/noticias")
    assert rotulos(atos.filhos) == [
        ("cabecalho", "Leis Municipais"),
        ("link", "Leis"),
        ("separador", ""),
        ("link", "Diário"),
    ]
    assert [filho.externo for filho in atos.filhos] == [False, False, False, True]
    # o atalho com itens abaixo vira grupo, com o endereço dele como primeiro link
    assert atividade.id == f"nav-{menu.atividade.pk}-grupo"
    assert [(f.id, f.rotulo, f.url) for f in atividade.filhos] == [
        (f"nav-{menu.atividade.pk}", "Atividade", "/atividade"),
        (f"nav-{menu.materias.pk}", "Matérias", "/materias"),
    ]
    assert all(item.icone == "" for item in (noticias, atos, atividade))
    assert all(filho.icone == "" for filho in atividade.filhos)

    # o alvo restrito só aparece para quem o lê, e o inativo, para ninguém
    do_leitor = fonte.itens(leitor)
    assert rotulos(do_leitor)[-1] == ("link", "Intranet")
    assert do_leitor[-1].url == "/intranet"
    assert "Desligado" not in str(do_leitor)

    # número fixo de consultas, qualquer que seja o número de itens
    for n in range(30):
        menu.item(pai=menu.grupo, rotulo=f"Mais {n}", caminho=f"/mais/{n}")
    with CaptureQueriesContext(connection) as consultas:
        assert len(fonte.itens(AnonymousUser())[2].filhos) == 34
    assert len(consultas) == antes <= 8


@pytest.mark.spec("CMS-MEN-011")
@pytest.mark.spec("CMS-MEN-013")
@pytest.mark.spec("CMS-MEN-014")
@pytest.mark.spec("CMS-MEN-033")
def test_html_do_menu_tem_grupos_titulos_linhas_e_links(menu, fonte_do_cms):
    html = menu_principal(abrir())
    assert html.index(">Início<") < html.index("Notícias &lt;b&gt;")
    assert "<b>" not in html
    assert 'href="/noticias"' in html
    assert '<li class="v8-menu-cabecalho">Leis Municipais</li>' in html
    assert '<li class="v8-menu-separador" role="separator"></li>' in html
    assert (
        'href="https://diario.exemplo.leg.br/" target="_blank" '
        'rel="noopener noreferrer"' in html
    )
    assert 'href="/leis" target' not in html
    assert html.count('<details class="v8-menu-grupo"') == 2
    assert "Intranet" not in html and "Desligado" not in html
    assert "fa-search-dollar" not in html
    # nenhum valor da requisição entra no menu
    assert "paginate" not in menu_principal(abrir(endereco="/v8/?paginate=1&x=%3Cy%3E"))


@pytest.mark.spec("CMS-MEN-016")
def test_item_da_pagina_atual_e_o_da_ancora_da_trilha(menu, fonte_do_cms):
    assert fonte_do_cms.ativo(menu.leis.pk) == f"nav-{menu.leis.pk}"
    assert fonte_do_cms.ativo(None) is None
    outra = Navegacao.objects.create(chave="servicos", titulo="Serviços")
    de_fora = ItemDeNavegacao.objects.create(
        navegacao=outra,
        ordem=1,
        atalho=Atalho.objects.create(rotulo="Fora", caminho="/fora"),
    )
    assert fonte_do_cms.ativo(de_fora.pk) is None

    itens = s_menu.menu_para(AnonymousUser(), ativo=f"nav-{menu.leis.pk}")
    atos = next(item for item in itens if item["rotulo"] == "Atos Normativos")
    assert atos["aberto"] is True
    assert [f["ativo"] for f in atos["filhos"]] == [False, True, False, False]
    # o atalho com itens abaixo: marca o link próprio e abre o grupo dele
    itens = s_menu.menu_para(AnonymousUser(), ativo=f"nav-{menu.atividade.pk}")
    atividade = next(item for item in itens if item["rotulo"] == "Atividade")
    assert atividade["aberto"] is True and atividade["ativo"] is False
    assert atividade["filhos"][0]["ativo"] is True

    # a tela pendurada num item do menu sai com ele marcado, sem a view informar
    from cmj.v8.services.s_trilha import PortaDeTrilha, TrilhaPronta
    from cmj.v8.views import TrilhaDaPagina

    class PortaDeTeste(PortaDeTrilha):
        @classmethod
        def trilha(cls, pedido):
            return TrilhaPronta((("Início", "/"),), ancora=menu.leis.pk)

    class Requisicao:
        resolver_match = None
        GET = {}
        path = "/leis"
        user = AnonymousUser()

    v8 = TrilhaDaPagina(PortaDeTeste).resolver(Requisicao(), {"niveis": []})
    assert v8["menu_ativo"] == f"nav-{menu.leis.pk}"
    informado = {"niveis": [], "menu_ativo": "inicio"}
    assert (
        TrilhaDaPagina(PortaDeTeste).resolver(Requisicao(), informado)["menu_ativo"]
        == "inicio"
    )


# --- Cache -------------------------------------------------------------------------


@pytest.mark.spec("CMS-MEN-020")
@pytest.mark.spec("CMS-MEN-021")
@pytest.mark.spec("CMS-MEN-031")
def test_chave_tem_a_geracao_e_o_grupo_de_leitura(
    menu, leitor, comum, django_user_model
):
    grupo = GrupoDeLeitura()
    superusuario = django_user_model.objects.create_superuser(
        email="s@cms.teste", password="x"
    )
    com_regra = django_user_model.objects.create_user(email="r@cms.teste", password="x")
    RegraDeAcesso.objects.create(usuario=com_regra, secao=menu.interna, papel="leitor")
    assert grupo.de(AnonymousUser()) == grupo.de(comum) == "p"
    assert grupo.de(leitor) == grupo.de(superusuario) == "r"
    assert grupo.de(com_regra) == f"u{com_regra.pk}"
    assert grupo.chave(AnonymousUser()) == "0:p"

    nova_geracao(5)
    assert grupo.chave(AnonymousUser()) == "5:p"
    assert grupo.chave(com_regra) == f"5:u{com_regra.pk}"


@pytest.mark.spec("CMS-MEN-020")
@pytest.mark.spec("CMS-MEN-022")
@pytest.mark.spec("CMS-MEN-031")
@pytest.mark.spec("CMS-MEN-032")
def test_cache_separa_os_grupos_de_leitura_e_segue_a_geracao(
    menu, fonte_do_cms, cache_real, leitor, comum, django_user_model
):
    com_regra = django_user_model.objects.create_user(email="r@cms.teste", password="x")
    RegraDeAcesso.objects.create(usuario=com_regra, secao=menu.interna, papel="leitor")

    assert "Intranet" not in menu_principal(abrir())
    assert "Intranet" not in menu_principal(abrir(comum))
    assert "Intranet" in menu_principal(abrir(leitor))
    do_usuario = menu_principal(abrir(com_regra))
    assert "Intranet" in do_usuario
    # o trecho em cache não identifica o usuário
    assert "r@cms.teste" not in do_usuario and f"u{com_regra.pk}" not in do_usuario
    assert "Intranet" not in menu_principal(abrir())

    # com o cache preenchido, o menu principal só gasta as consultas da chave
    def consultas_do_menu(usuario=None):
        with CaptureQueriesContext(connection) as consultas:
            abrir(usuario)
        return [c["sql"] for c in consultas if '"cms_' in c["sql"]]

    assert len(consultas_do_menu()) <= 2
    assert len(consultas_do_menu(comum)) <= 4

    # mudança no menu: o cache segura até a geração mudar
    Atalho.objects.filter(pk=menu.leis.atalho_id).update(rotulo="Legislação")
    assert "Legislação" not in menu_principal(abrir())
    nova_geracao(6)
    assert "Legislação" in menu_principal(abrir())


@pytest.mark.spec("CMS-MEN-017")
def test_tela_do_cms_se_pendura_no_item_do_menu_mais_proximo(menu):
    from cmj.cms.services.s_trilhas import AncoraPelaTrilha

    ancoras = AncoraPelaTrilha()
    publica = Secao.objects.create(
        titulo="Atos",
        visibilidade=Visibilidade.PUBLICA,
        visibilidade_efetiva=Visibilidade.PUBLICA,
    )
    Caminho.objects.create(endereco="atos", secao=publica)
    da_secao = menu.item(rotulo="Atos", secao=publica)
    niveis = [("Início", "/"), ("Atos", "/atos"), ("Leis", "/leis"), ("Lei 1", None)]
    with CaptureQueriesContext(connection) as consultas:
        # o nível mais próximo da tela ganha
        assert ancoras.de(niveis, "/leis/lei-1") == menu.leis.pk
    assert len(consultas) == 1
    assert ancoras.de(niveis[:2], "/atos/outra") == da_secao.pk
    # a própria tela, quando o menu a aponta
    assert ancoras.de([("Início", "/")], "/noticias") == menu.noticias.pk
    assert ancoras.de([("Início", "/")], "/sem-item") is None
    assert ancoras.de([("Início", "/")], "/") is None
    # o item inativo não ancora
    assert ancoras.de([("Início", "/")], "/desligado") is None
