"""Telas do CRUD gerado no v8 (docs/specs/crud/telas-v8.md)."""

import datetime
import re
import sys
import types
from copy import deepcopy
from textwrap import dedent

import django_filters
import pytest
from django import forms
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ImproperlyConfigured
from django.template.response import TemplateResponse
from django.test import RequestFactory
from django.urls import clear_url_caches, include, re_path, resolve, reverse
from django.utils.html import format_html
from django.utils.text import capfirst

import cmj.urls
from autobase.services import ServicoDoModel
from autocrud.autocrud import AutoCrudConstructor, CrudActions, customize_crud
from autocrud.layouts import Cell, Diagram
from autocrud.widgets import InputClasses
from cmj.core.models import Bairro, Cep, Municipio, RegiaoMunicipal, Trecho
from cmj.middleware.breadcrumb import BreadCrumbMiddleware
from cmj.v8 import urls_raiz
from cmj.v8.autocrud import V8CrudMixin, V8CrudType
from cmj.v8.services import s_global, s_menu, s_portal
from cmj.v8.tests.conftest import (
    cliente_http,
    criar_usuario,
    html_de,
    ler_json_script,
    trecho,
)
from sapl.parlamentares.models import Bloco, Partido

pytestmark = pytest.mark.django_db

HOSTIL = "<script>alert(1)</script>"

# um arquivo por model, como no projeto (CRUD-LAY-001)
LAYOUTS = {
    "yamls/core/bairro_layout.yaml": dedent("""
        Bairro:
          version: 3
          ListView:
            busca:
              12:
                Pesquisar:
                  12:
                  - nome__icontains
            tabela:
            - nome
            - codigo outros_nomes
          DetailView:
            12 1:
              Dados do bairro:
                8:
                - nome
                4:
                - codigo
            12 2:
              Outros:
                12:
                - outros_nomes
        """).lstrip("\n"),
    "yamls/core/trecho_layout.yaml": dedent("""
        Trecho:
          version: 3
          ListView:
            tabela:
            - bairro__nome
            - lado
          DetailView:
            12:
              Trecho:
                12:
                - bairro lado
                - bairro__nome numero_inicial
                - delete __str__
        """).lstrip("\n"),
    "yamls/parlamentares/bloco_layout.yaml": dedent("""
        Bloco:
          version: 3
          ListView:
            busca:
              12:
                Pesquisar:
                  12:
                  - data_criacao__gte data_criacao__lte
          DetailView:
            12:
              Bloco:
                12:
                - nome data_criacao
                - partidos
        """).lstrip("\n"),
}


class RotasDeTeste:
    """Rotas como as do ``urls_raiz``: as do CRUD gerado antes do portal inteiro, em
    ``autocrud:<app_label>``, montadas depois do registro e das customizações do teste.
    """

    nome = "cmj_v8_autocrud_rotas_de_teste"

    def __init__(self, settings):
        self.settings = settings

    def montar(self, *apps):
        autocrud = [
            re_path(rf"^t/{app}/", include((AutoCrudConstructor.get_urls(app), app)))
            for app in apps
        ]
        modulo = types.ModuleType(self.nome)
        modulo.urlpatterns = [
            re_path(r"", include((autocrud, "autocrud"))),
            re_path(r"", include(cmj.urls)),
        ]
        modulo.handler403 = cmj.urls.handler403
        sys.modules[self.nome] = modulo
        self.settings.ROOT_URLCONF = self.nome
        clear_url_caches()

    def desmontar(self):
        sys.modules.pop(self.nome, None)
        clear_url_caches()


class TemplatesComLayouts:
    """Os templates do projeto, mais os layouts do teste num carregador em memória."""

    def __init__(self, settings, layouts=None):
        templates = deepcopy(settings.TEMPLATES)
        opcoes = templates[0].setdefault("OPTIONS", {})
        opcoes["loaders"] = [
            ("django.template.loaders.locmem.Loader", layouts or LAYOUTS),
            "django.template.loaders.filesystem.Loader",
            "django.template.loaders.app_directories.Loader",
        ]
        templates[0]["APP_DIRS"] = False
        settings.TEMPLATES = templates


class Permissoes:
    """Dá a um usuário permissões do model, criando-as se o banco de teste não as tem."""

    @staticmethod
    def dar(usuario, model, *radicais):
        tipo = ContentType.objects.get_for_model(model)
        for radical in radicais:
            codename = f"{radical}{model._meta.model_name}"
            permissao, _ = Permission.objects.get_or_create(
                content_type=tipo, codename=codename, defaults={"name": codename}
            )
            usuario.user_permissions.add(permissao)
        return type(usuario).objects.get(pk=usuario.pk)


class ServicoQueEscondeOculto(ServicoDoModel):
    def visiveis(self, usuario, queryset):
        return queryset.exclude(nome__startswith="Oculto")


class UrlsDeTeste:
    """Endereço fictício de cada ação, para conferir as regras sem rota."""

    def __call__(self, acao, **kwargs):
        return f"{acao}:{kwargs.get('pk', '')}"


class ServicoQueRecusaAlterar(ServicoDoModel):
    def pode(self, usuario, acao, obj=None):
        return not (acao == "update" and obj is not None and obj.codigo == 2)


@pytest.fixture
def registro(monkeypatch):
    monkeypatch.setattr(AutoCrudConstructor, "_built_sets", {})
    return AutoCrudConstructor


@pytest.fixture
def rotas(settings, registro):
    TemplatesComLayouts(settings)
    montador = RotasDeTeste(settings)
    yield montador
    montador.desmontar()


@pytest.fixture
def montado(registro, rotas):
    registro.build_class([Bairro, Trecho, Bloco, RegiaoMunicipal])
    rotas.montar("core", "parlamentares")
    return registro


# "Limpar" e "Filtrar", nesta ordem, na barra alinhada à direita (CRUD-TEL-010)
ACOES_DA_BUSCA = (
    '<div class="v8-barra-acoes v8-barra-acoes-fim">\n'
    '  <a class="v8-btn v8-btn-fantasma" href="{caminho}">Limpar</a>\n'
    '  <button type="submit" class="v8-btn v8-btn-primario">Filtrar</button>\n'
    "</div>"
)


def bairro(nome="Centro", codigo=1, **campos):
    return Bairro.objects.create(nome=nome, codigo=codigo, **campos)


def rotulo(model, campo):
    return str(capfirst(model._meta.get_field(campo).verbose_name))


# Integração com o v8


@pytest.mark.spec("CRUD-TEL-001")
def test_rotas_no_urls_raiz_so_com_o_cookie(superusuario):
    caminho = "/admin/core/trecho"
    assert resolve(caminho, urlconf=urls_raiz).view_name == "autocrud:core:trecho_list"
    assert not resolve(caminho, urlconf=cmj.urls).view_name.startswith("autocrud")

    com_cookie = cliente_http(superusuario)
    com_cookie.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
        "value"
    ]
    resposta = com_cookie.get(caminho)
    assert resposta.status_code == 200
    assert "v8/autocrud/list.html" in [t.name for t in resposta.templates]

    sem_cookie = cliente_http(superusuario).get(caminho)
    assert "v8/autocrud/list.html" not in [t.name for t in sem_cookie.templates]


@pytest.mark.spec("CRUD-TEL-007")
def test_namespace_proprio_nao_muda_o_reverse_do_legado():
    assert reverse("autocrud:core:trecho_list", urlconf=urls_raiz) == (
        "/admin/core/trecho"
    )
    for nome in ("cmj.core:cep_list", "cmj.core:bairro_list", "cmj.core:trecho_list"):
        assert reverse(nome, urlconf=urls_raiz) == reverse(nome, urlconf=cmj.urls)


@pytest.mark.spec("CRUD-TEL-047")
def test_admin_do_django_em_django_admin_e_admin_para_o_crud_gerado():
    assert resolve("/django-admin/").view_name == "admin:index"
    assert resolve("/django-admin/", urlconf=urls_raiz).view_name == "admin:index"
    for urlconf in (cmj.urls, urls_raiz):
        assert not resolve("/admin/", urlconf=urlconf).view_name.startswith("admin:")
    assert resolve("/admin/core/trecho", urlconf=urls_raiz).view_name == (
        "autocrud:core:trecho_list"
    )
    # o CRUD do legado do mesmo model continua no caminho dele
    assert resolve("/sistema/core/trecho", urlconf=urls_raiz).view_name == (
        "cmj.core:trecho_list"
    )


@pytest.mark.spec("CRUD-TEL-002")
def test_rotas_sem_barra_final(montado, superusuario):
    regexes = [
        rota.pattern.regex.pattern
        for rota in montado.get_crud_for_model(Bairro).get_urls()
    ]
    assert regexes == [
        "^$",
        "^/novo$",
        "^/(?P<pk>\\d+)$",
        "^/(?P<pk>\\d+)/editar$",
        "^/(?P<pk>\\d+)/apagar$",
    ]
    assert reverse("autocrud:core:bairro_create") == "/t/core/bairro/novo"


@pytest.mark.spec("CRUD-TEL-003")
def test_tipo_de_crud_vem_das_settings(registro, settings):
    registro.build_class([Cep])
    assert issubclass(registro.get_crud_for_model(Cep), V8CrudType)
    assert issubclass(registro.get_crud_for_model(Cep).ListView, V8CrudMixin)

    settings.AUTOCRUD = {**settings.AUTOCRUD, "CRUD_TYPE": "cmj.v8.views.PaginaV8View"}
    with pytest.raises(ImproperlyConfigured, match="não herda de CrudType"):
        registro.build_class([Cep])


@pytest.mark.spec("CRUD-TEL-004", "CRUD-TEL-045")
def test_telas_no_layout_do_v8_com_titulo_trilha_e_cache_privado(montado, superusuario):
    registro_ = bairro()
    cliente = cliente_http(superusuario)

    lista = cliente.get("/t/core/bairro")
    assert 'data-v8-layout="app_sidebar"' in html_de(lista)
    assert lista.context["v8"]["titulo"] == "Bairros"
    assert lista.context["v8"]["trilha"] == [("Início", "/"), ("Bairros", None)]
    assert "private" in lista["Cache-Control"]
    assert "csrftoken" in lista.cookies

    editar = cliente.get(f"/t/core/bairro/{registro_.pk}/editar")
    assert editar.context["v8"]["titulo"] == "Editar Centro"
    assert editar.context["v8"]["trilha"] == [
        ("Início", "/"),
        ("Bairros", "/t/core/bairro"),
        ("Centro", f"/t/core/bairro/{registro_.pk}"),
        ("Editar", None),
    ]
    assert cliente.get("/t/core/bairro/novo").context["v8"]["titulo"] == (
        f"Adicionar {Bairro._meta.verbose_name}"
    )


@pytest.mark.spec("CRUD-TEL-048")
def test_contexto_do_menu_e_por_padrao_o_da_administracao(montado, superusuario):
    registro_ = bairro()
    cliente = cliente_http(superusuario)

    assert V8CrudType.contexto == s_global.CONTEXTO_ADMINISTRACAO
    for caminho in (
        "/t/core/bairro",
        "/t/core/bairro/novo",
        f"/t/core/bairro/{registro_.pk}",
        f"/t/core/bairro/{registro_.pk}/editar",
        f"/t/core/bairro/{registro_.pk}/apagar",
    ):
        resposta = cliente.get(caminho)
        assert resposta.context["v8"]["contexto"] == s_global.CONTEXTO_ADMINISTRACAO


@pytest.mark.spec("CRUD-TEL-048")
def test_contexto_do_menu_e_o_que_o_conteiner_declara(registro, rotas, superusuario):
    registro.build_class([Bairro, Trecho])

    @customize_crud(Bairro)
    class _Bairro:
        contexto = s_global.CONTEXTO_DEMONSTRACAO

    rotas.montar("core")
    registro_ = bairro()
    cliente = cliente_http(superusuario)

    for caminho in ("/t/core/bairro", f"/t/core/bairro/{registro_.pk}/editar"):
        resposta = cliente.get(caminho)
        assert resposta.context["v8"]["contexto"] == s_global.CONTEXTO_DEMONSTRACAO
        # o item ativo não depende do contexto
        assert resposta.context["v8"]["menu_ativo"] == "core-bairro"

    # a sidebar é a do contexto declarado: a primeira linha dela traz o título dele
    titulo = trecho(
        html_de(cliente.get("/t/core/bairro")),
        '<button type="button" class="v8-sidebar-titulo"',
        "</button>",
    )
    assert s_menu.TITULOS[s_global.CONTEXTO_DEMONSTRACAO] in titulo

    # a declaração vale só para o contêiner dela
    outro = cliente.get("/t/core/trecho")
    assert outro.context["v8"]["contexto"] == s_global.CONTEXTO_ADMINISTRACAO


@pytest.mark.spec("CRUD-TEL-048")
def test_contexto_sem_arvore_de_menu_interrompe_a_montagem(registro, rotas):
    registro.build_class([Bairro])
    assert "nao-existe" not in s_menu.MENUS

    @customize_crud(Bairro)
    class _Bairro:
        contexto = "nao-existe"

    with pytest.raises(ImproperlyConfigured, match="core.Bairro.*'nao-existe'"):
        rotas.montar("core")


@pytest.mark.spec("CRUD-TEL-005")
def test_templates_do_crud_gerado_e_nao_os_do_legado(montado, superusuario):
    # o v2018 tem core/trecho_filter.html, nome padrão da listagem do FilterView
    lista = cliente_http(superusuario).get("/t/core/trecho")
    nomes = [t.name for t in lista.templates]
    assert "v8/autocrud/list.html" in nomes
    assert "core/trecho_filter.html" not in nomes
    assert lista.context["view"].get_template_names() == [
        "v8/autocrud/core/trecho/list.html",
        "v8/autocrud/list.html",
    ]


@pytest.mark.spec("CRUD-TEL-006")
def test_breadcrumb_do_legado_nao_atua_nas_paginas_do_v8(django_assert_num_queries):
    middleware = BreadCrumbMiddleware(lambda request: None)
    request = RequestFactory().get("/sistema/autocrud/cep/")
    contexto = {"v8": {"titulo": "Ceps"}, "title": "Ceps"}
    resposta = TemplateResponse(request, "v8/autocrud/list.html", contexto)

    with django_assert_num_queries(0):
        middleware.process_template_response(request, resposta)
    assert resposta.context_data == {"v8": {"titulo": "Ceps"}, "title": "Ceps"}

    # a página do legado continua com ele
    legado = TemplateResponse(request, "base.html", {"title": "Ceps"})
    middleware.process_template_response(request, legado)
    assert legado.context_data["head_title_sufix"] == "Ceps"


# Telas


@pytest.mark.spec("CRUD-TEL-010")
def test_listagem_com_busca_tabela_e_link_para_o_detalhe(montado, superusuario):
    centro = bairro("Centro", 1, outros_nomes="Velho centro")
    bairro("Vila", 2)
    cliente = cliente_http(superusuario)

    html = html_de(cliente.get("/t/core/bairro"))
    cabecalho = trecho(html, '<div class="v8-pagina-cabecalho">', "</div>")
    assert re.search(
        r'<h1 class="v8-pagina-titulo">[^<]*</h1>\s*'
        r'<a class="v8-btn v8-btn-primario" href="/t/core/bairro/novo">Adicionar</a>',
        cabecalho,
    )
    busca = trecho(html, '<form method="get" role="search"', "</form>")
    ultimo_fieldset = re.findall(r"<fieldset>(.*?)</fieldset>", busca, re.S)[-1]
    assert ACOES_DA_BUSCA.format(caminho="/t/core/bairro") in ultimo_fieldset
    assert re.findall(r'<th scope="col">([^<]*)</th>', html) == [
        rotulo(Bairro, "nome"),
        f"{rotulo(Bairro, 'codigo')} / {rotulo(Bairro, 'outros_nomes')}",
    ]
    assert f'<a href="/t/core/bairro/{centro.pk}">Centro</a>' in html
    assert "Velho centro" in html

    filtrada = cliente.get("/t/core/bairro", {"nome__icontains": "vil"})
    assert [linha.record for linha in filtrada.context["table_rows"]] == [
        Bairro.objects.get(nome="Vila")
    ]
    vazia = html_de(cliente.get("/t/core/bairro", {"nome__icontains": "nada"}))
    assert "Nenhum registro encontrado." in vazia


@pytest.mark.spec("CRUD-TEL-010")
def test_listagem_sem_permissao_de_criar_tem_so_o_titulo_no_cabecalho(montado, comum):
    leitor = Permissoes.dar(comum, Bairro, "list_")
    html = html_de(cliente_http(leitor).get("/t/core/bairro"))
    cabecalho = trecho(html, '<div class="v8-pagina-cabecalho">', "</div>")
    assert "Adicionar" not in cabecalho
    assert '<h1 class="v8-pagina-titulo">' in cabecalho


@pytest.mark.spec("CRUD-TEL-010")
def test_acoes_da_busca_no_ultimo_fieldset_ou_depois_do_diagrama(
    registro, rotas, settings, superusuario
):
    layout = LAYOUTS["yamls/core/bairro_layout.yaml"].replace(
        "          - nome__icontains\n",
        "          - nome__icontains\n        Mais:\n          12:\n          - codigo\n",
    )
    assert "Mais:" in layout
    TemplatesComLayouts(settings, {**LAYOUTS, "yamls/core/bairro_layout.yaml": layout})
    registro.build_class([Bairro])
    rotas.montar("core")
    acoes = ACOES_DA_BUSCA.format(caminho="/t/core/bairro")
    cliente = cliente_http(superusuario)

    busca = trecho(
        html_de(cliente.get("/t/core/bairro")),
        '<form method="get" role="search"',
        "</form>",
    )
    fieldsets = re.findall(r"<fieldset>(.*?)</fieldset>", busca, re.S)
    assert [acoes in conteudo for conteudo in fieldsets] == [False, True]
    assert busca.count(acoes) == 1

    # um filterset com o próprio diagrama, vazio: sem fieldset, as ações vêm depois dele
    class SemDiagramaFilterSet(django_filters.FilterSet):
        nome = django_filters.CharFilter(lookup_expr="icontains")
        layout = Diagram()

    @customize_crud(Bairro)
    class _Bairro:
        class ListView:
            filterset_class = SemDiagramaFilterSet

    rotas.montar("core")
    busca = trecho(
        html_de(cliente.get("/t/core/bairro")),
        '<form method="get" role="search"',
        "</form>",
    )
    assert "<fieldset>" not in busca
    assert busca.count(acoes) == 1


@pytest.mark.spec("CRUD-TEL-011", "CRUD-TEL-044")
def test_listagem_pagina_de_vinte_em_vinte(montado, superusuario):
    for numero in range(25):
        bairro(f"Bairro {numero:02d}", numero)
    cliente = cliente_http(superusuario)

    primeira = cliente.get("/t/core/bairro", {"page_size": 1000, "paginate_by": 1000})
    assert len(primeira.context["table_rows"]) == 20
    segunda = cliente.get("/t/core/bairro", {"page": 2})
    assert len(segunda.context["table_rows"]) == 5

    inexistente = cliente.get("/t/core/bairro", {"page": 99})
    assert inexistente.status_code == 404
    assert "v8/erros/404.html" in [t.name for t in inexistente.templates]

    # os links da paginação mantêm a busca
    busca = html_de(cliente.get("/t/core/bairro", {"nome__icontains": "bairro"}))
    assert 'href="?nome__icontains=bairro&amp;page=2"' in busca


@pytest.mark.spec("CRUD-TEL-012", "CRUD-TEL-016")
def test_detalhe_desenha_o_diagrama_e_as_acoes_permitidas(montado, superusuario, comum):
    centro = bairro("Centro", 7, outros_nomes="Velho centro")
    html = html_de(cliente_http(superusuario).get(f"/t/core/bairro/{centro.pk}"))

    assert "<h2>Dados do bairro</h2>" in html
    # um cartão por fieldset, com espaço abaixo, como o fieldset do form
    assert html.count('<section class="v8-cartao mb-4">') == 2
    assert re.findall(r"<dt>([^<]*)</dt>", html) == [
        rotulo(Bairro, campo) for campo in ("nome", "codigo", "outros_nomes")
    ]
    assert 'data-largura="8"' in html and 'data-largura="4"' in html
    # antes dos cartões, como no legado: "Voltar para a lista" à esquerda; "Editar" e
    # "Excluir" à direita
    assert html.index('<div class="v8-barra-acoes">') < html.index('class="v8-cartao')
    assert re.search(
        r'<div class="v8-barra-acoes">\s*'
        r'<a class="v8-btn v8-btn-fantasma" href="/t/core/bairro">Voltar para a lista</a>\s*'
        r'<div class="v8-barra-acoes-direita">\s*'
        rf'<a class="v8-btn v8-btn-primario" href="/t/core/bairro/{centro.pk}/editar">'
        r"Editar</a>\s*"
        rf'<a class="v8-btn v8-btn-perigo" href="/t/core/bairro/{centro.pk}/apagar">'
        r"Excluir</a>\s*</div>",
        html,
    )

    so_ve = Permissoes.dar(comum, Bairro, "list_", "detail_")
    html = html_de(cliente_http(so_ve).get(f"/t/core/bairro/{centro.pk}"))
    assert f"/{centro.pk}/editar" not in html and f"/{centro.pk}/apagar" not in html
    assert re.search(
        r'<div class="v8-barra-acoes">\s*'
        r'<a class="v8-btn v8-btn-fantasma" href="/t/core/bairro">Voltar para a lista</a>\s*'
        r"</div>",
        html,
    )
    assert "v8-barra-acoes-direita" not in html


@pytest.mark.spec("CRUD-TEL-013")
def test_form_com_rotulo_ajuda_erros_e_cancelar(montado, superusuario):
    cliente = cliente_http(superusuario)
    html = html_de(cliente.get("/t/core/bairro/novo"))
    assert f'<label class="v8-rotulo" for="id_nome">{rotulo(Bairro, "nome")}' in html
    # "Cancelar" à esquerda e "Salvar" na ponta direita
    assert re.search(
        r'<div class="v8-barra-acoes">\s*'
        r'<a class="v8-btn v8-btn-fantasma" href="/t/core/bairro">Cancelar</a>\s*'
        r'<div class="v8-barra-acoes-direita">\s*'
        r'<button type="submit" class="v8-btn v8-btn-primario">Salvar</button>\s*</div>',
        html,
    )

    invalido = cliente.post("/t/core/bairro/novo", {"nome": "", "codigo": "x"})
    assert invalido.status_code == 200
    html = html_de(invalido)
    assert html.count('class="v8-erro-campo"') == 2
    assert 'aria-invalid="true"' in html


@pytest.mark.spec("CRUD-TEL-014", "CRUD-TEL-041")
def test_exclusao_pede_confirmacao_e_so_o_post_exclui(montado, superusuario):
    centro = bairro()
    cliente = cliente_http(superusuario)

    confirmacao = cliente.get(f"/t/core/bairro/{centro.pk}/apagar")
    assert confirmacao.status_code == 200
    assert '<form method="post">' in html_de(confirmacao)
    # logo depois do aviso e antes do registro: "Cancelar" e "Excluir", centralizados
    pagina = html_de(confirmacao)
    assert re.search(
        r'<div class="v8-alerta v8-alerta-aviso" role="alert">[^<]*</div>\s*'
        r'<form method="post">\s*<input type="hidden" name="csrfmiddlewaretoken"[^>]*>\s*'
        r'<div class="v8-barra-acoes v8-barra-acoes-centro">\s*'
        rf'<a class="v8-btn v8-btn-fantasma" href="/t/core/bairro/{centro.pk}">Cancelar</a>\s*'
        r'<button type="submit" class="v8-btn v8-btn-perigo">Excluir</button>\s*</div>',
        pagina,
    )
    assert pagina.index("</form>") < pagina.index('class="v8-cartao')
    assert Bairro.objects.filter(pk=centro.pk).exists()

    sem_csrf = cliente_http(superusuario, enforce_csrf_checks=True)
    assert sem_csrf.post(f"/t/core/bairro/{centro.pk}/apagar").status_code == 403
    assert (
        sem_csrf.post("/t/core/bairro/novo", {"nome": "X", "codigo": 1}).status_code
        == 403
    )
    assert Bairro.objects.filter(pk=centro.pk).exists()
    assert not Bairro.objects.filter(nome="X").exists()

    excluida = cliente.post(f"/t/core/bairro/{centro.pk}/apagar")
    assert excluida.status_code == 302
    assert not Bairro.objects.filter(pk=centro.pk).exists()


@pytest.mark.spec("CRUD-TEL-015")
def test_gravacao_deixa_mensagem_de_sucesso(montado, superusuario):
    cliente = cliente_http(superusuario)
    criada = cliente.post(
        "/t/core/bairro/novo", {"nome": "Centro", "codigo": 1}, follow=True
    )
    mensagens = ler_json_script(html_de(criada), "v8-messages")
    assert mensagens == [{"nivel": "success", "texto": "Registro salvo."}]

    centro = Bairro.objects.get(nome="Centro")
    excluida = cliente.post(f"/t/core/bairro/{centro.pk}/apagar", follow=True)
    assert ler_json_script(html_de(excluida), "v8-messages") == [
        {"nivel": "success", "texto": "Registro excluído."}
    ]


@pytest.mark.spec("CRUD-TEL-017")
def test_data_com_o_tipo_nativo_no_form_e_na_busca(montado, superusuario):
    cliente = cliente_http(superusuario)

    form = html_de(cliente.get("/t/parlamentares/bloco/novo"))
    assert re.search(r'<input type="date" name="data_criacao"', form)

    lista = html_de(
        cliente.get("/t/parlamentares/bloco", {"data_criacao__gte": "2026-01-01"})
    )
    assert re.search(
        r'<input type="date" name="data_criacao__gte" value="2026-01-01"', lista
    )

    um = Partido.objects.create(sigla="UM", nome="Um")
    criado = cliente.post(
        "/t/parlamentares/bloco/novo",
        {"nome": "Bloco", "data_criacao": "2026-03-04", "partidos": [um.pk]},
    )
    assert criado.status_code == 302
    assert Bloco.objects.get(nome="Bloco").data_criacao == datetime.date(2026, 3, 4)


# Valores


@pytest.mark.spec("CRUD-TEL-020", "CRUD-TEL-021", "CRUD-TEL-046")
def test_valores_do_detalhe_pelo_tipo(montado, superusuario):
    regiao = RegiaoMunicipal.objects.create(nome="Norte", tipo="AU")
    centro = bairro("Centro", 1)
    municipio = Municipio.objects.create(nome="Jataí", uf="GO", regiao="CO")
    trecho = Trecho.objects.create(
        bairro=centro,
        regiao_municipal=regiao,
        municipio=municipio,
        lado="AL",
        numero_inicial=10,
    )
    um = Partido.objects.create(sigla="UM", nome="Um")
    bloco = Bloco.objects.create(nome="Bloco", data_criacao=datetime.date(2026, 3, 4))
    bloco.partidos.add(um)
    cliente = cliente_http(superusuario)

    valores = {
        celula.name: celula.bound
        for celula in cliente.get(f"/t/core/trecho/{trecho.pk}")
        .context["detail_values"]
        .cells()
    }
    assert valores["bairro"].kind == "text" and valores["bairro"].text == "Centro"
    assert valores["lado"].text == trecho.get_lado_display()
    assert valores["bairro__nome"].label == rotulo(Bairro, "nome")
    assert valores["numero_inicial"].kind == "number"
    assert valores["__str__"].text == str(trecho)
    # método do registro não é chamado
    assert valores["delete"].kind == "empty"
    assert Trecho.objects.filter(pk=trecho.pk).exists()

    html = html_de(cliente.get(f"/t/parlamentares/bloco/{bloco.pk}"))
    assert '<time datetime="2026-03-04">04/03/2026</time>' in html
    assert "<ul><li>" in html and str(um) in html


@pytest.mark.spec("CRUD-TEL-022", "CRUD-TEL-042")
def test_funcao_de_exibicao_do_conteiner(registro, rotas, settings, superusuario):
    layout = LAYOUTS["yamls/core/bairro_layout.yaml"].replace(
        "    - nome\n    - codigo outros_nomes\n",
        "    - nome|destaque\n    - codigo outros_nomes\n",
    )
    assert "nome|destaque" in layout
    TemplatesComLayouts(settings, {**LAYOUTS, "yamls/core/bairro_layout.yaml": layout})
    registro.build_class([Bairro])

    with pytest.raises(ImproperlyConfigured, match="exibir_destaque"):
        rotas.montar("core")

    @customize_crud(Bairro)
    class _Bairro:
        def exibir_destaque(self, obj, nome):
            return format_html("<strong>{}</strong>", getattr(obj, nome))

    rotas.montar("core")
    bairro(HOSTIL, 1)
    html = html_de(cliente_http(superusuario).get("/t/core/bairro"))
    assert "<strong>&lt;script&gt;alert(1)&lt;/script&gt;</strong>" in html
    assert HOSTIL not in html


# Ações


@pytest.mark.spec("CRUD-TEL-030")
def test_acoes_pelas_mesmas_regras_das_views(montado, superusuario, comum, monkeypatch):
    monkeypatch.setattr(Bairro, "service", ServicoQueRecusaAlterar(), raising=False)
    crud = montado.get_crud_for_model(Bairro)
    livre, travado = bairro("Livre", 1), bairro("Travado", 2)

    todas = CrudActions(crud, superusuario, UrlsDeTeste())
    assert todas.url("update", livre) == f"update:{livre.pk}"
    # o pode do serviço recusa: sem botão, como a view recusaria
    assert todas.url("update", travado) == ""
    assert todas.url("create") == "create:"

    sem_permissao = CrudActions(crud, comum, UrlsDeTeste())
    assert sem_permissao.urls(livre) == {
        acao: "" for acao in ("list", "create", "detail", "update", "delete")
    }

    resposta = cliente_http(superusuario).get(f"/t/core/bairro/{travado.pk}/editar")
    assert resposta.status_code == 403


# Requisitos de segurança


@pytest.mark.spec("CRUD-TEL-040")
def test_acesso_login_403_e_404_do_v8(montado, comum, superusuario, monkeypatch):
    monkeypatch.setattr(Bairro, "service", ServicoQueEscondeOculto(), raising=False)
    visivel, oculto = bairro("Centro", 1), bairro("Oculto", 2)

    for rota in (
        "",
        "/novo",
        f"/{visivel.pk}",
        f"/{visivel.pk}/editar",
        f"/{visivel.pk}/apagar",
    ):
        anonimo = cliente_http().get(f"/t/core/bairro{rota}")
        assert anonimo.status_code == 302, rota
        assert anonimo["Location"] == f"/login/?next=/t/core/bairro{rota}", rota

        sem_permissao = cliente_http(comum).get(f"/t/core/bairro{rota}")
        assert sem_permissao.status_code == 403, rota
        assert "v8/erros/403.html" in [t.name for t in sem_permissao.templates], rota

    escondido = cliente_http(superusuario).get(f"/t/core/bairro/{oculto.pk}")
    assert escondido.status_code == 404
    assert "v8/erros/404.html" in [t.name for t in escondido.templates]
    assert f"/t/core/bairro/{oculto.pk}" not in html_de(escondido)


@pytest.mark.spec("CRUD-TEL-042")
def test_valores_do_registro_saem_escapados(montado, superusuario):
    hostil = bairro(HOSTIL, 1, outros_nomes=HOSTIL)
    cliente = cliente_http(superusuario)
    respostas = {
        "lista": cliente.get("/t/core/bairro", {"nome__icontains": HOSTIL}),
        "detalhe": cliente.get(f"/t/core/bairro/{hostil.pk}"),
    }
    for nome, resposta in respostas.items():
        html = html_de(resposta)
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html, nome
        assert "<script>alert(1)</script>" not in html, nome


@pytest.mark.spec("CRUD-TEL-043")
def test_template_e_layout_nao_vem_da_requisicao(montado, superusuario):
    cliente = cliente_http(superusuario)
    padrao = [t.name for t in cliente.get("/t/core/bairro").templates]
    hostil = cliente.get(
        "/t/core/bairro?template_name=base.html&layout=minimal&template_dir=core",
        headers={"X-Layout": "minimal"},
    )
    assert [t.name for t in hostil.templates] == padrao
    assert 'data-v8-layout="app_sidebar"' in html_de(hostil)


def test_celula_compara_sem_o_valor_ligado():
    """A célula ligada continua igual à do layout: o valor não entra na comparação."""
    assert Cell(name="nome", bound="x") == Cell(name="nome")


@pytest.mark.spec("CRUD-TEL-018")
def test_classe_de_entrada_nos_campos_somada_a_do_form():
    class Campos(forms.Form):
        texto = forms.CharField()
        numero = forms.IntegerField()
        data = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
        area = forms.CharField(widget=forms.Textarea)
        escolha = forms.ChoiceField(choices=[("a", "A")])
        varias = forms.MultipleChoiceField(choices=[("a", "A")])
        momento = forms.SplitDateTimeField()
        propria = forms.CharField(widget=forms.TextInput(attrs={"class": "minha"}))
        marca = forms.BooleanField()
        radio = forms.ChoiceField(choices=[("a", "A")], widget=forms.RadioSelect)
        arquivo = forms.FileField()
        oculto = forms.CharField(widget=forms.HiddenInput)

    form = Campos()
    InputClasses("v8-entrada").apply(form.fields)

    def classe(nome):
        return form.fields[nome].widget.attrs.get("class")

    for nome in ("texto", "numero", "data", "area", "escolha", "varias"):
        assert classe(nome) == "v8-entrada", nome
    assert [w.attrs.get("class") for w in form.fields["momento"].widget.widgets] == [
        "v8-entrada",
        "v8-entrada",
    ]
    # a classe se soma à que o form declara, sem repetir
    assert classe("propria") == "minha v8-entrada"
    InputClasses("v8-entrada").apply(form.fields)
    assert classe("propria") == "minha v8-entrada"
    for nome in ("marca", "radio", "arquivo", "oculto"):
        assert classe(nome) is None, nome
    # a classe fica na instância: o form seguinte nasce sem ela
    assert Campos().fields["texto"].widget.attrs.get("class") is None


@pytest.mark.spec("CRUD-TEL-018")
def test_forms_e_busca_do_crud_gerado_saem_com_a_classe(montado, superusuario):
    cliente = cliente_http(superusuario)

    form = html_de(cliente.get("/t/core/bairro/novo"))
    assert re.search(r'<input type="text" name="nome"[^>]* class="v8-entrada"', form)
    assert re.search(r'<textarea name="outros_nomes"[^>]* class="v8-entrada"', form)

    trecho = html_de(cliente.get("/t/core/trecho/novo"))
    assert re.search(r'<select name="bairro" class="v8-entrada"', trecho)

    busca = html_de(cliente.get("/t/parlamentares/bloco"))
    assert re.search(
        r'<input type="date" name="data_criacao__gte" class="v8-entrada"', busca
    )

    class BairroForm(forms.ModelForm):
        class Meta:
            model = Bairro
            fields = ["nome"]
            widgets = {"nome": forms.TextInput(attrs={"class": "minha"})}

    crud = montado.get_crud_for_model(Bairro)
    proprio = crud.builder.build_forms(crud, BairroForm)["create"]()
    assert proprio.fields["nome"].widget.attrs["class"] == "minha v8-entrada"
