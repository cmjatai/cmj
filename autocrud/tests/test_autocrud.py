import ast
import sys
import types
from pathlib import Path

import django_filters
import pytest
from django import forms
from django.core.exceptions import ImproperlyConfigured
from django.urls import Resolver404, resolve, reverse

from autocrud.autocrud import RP_DETAIL, RP_LIST, AutoCrudConstructor, customize_crud
from cmj.core.models import Distrito, RegiaoMunicipal
from sapl.base.models import TipoAutor

pytestmark = pytest.mark.django_db

LISTA = "/sistema/regiaomunicipal/"
NOVO = "/sistema/regiaomunicipal/novo/"
DETALHE = "/sistema/regiaomunicipal/{pk}/"
EDITAR = "/sistema/regiaomunicipal/{pk}/editar/"
APAGAR = "/sistema/regiaomunicipal/{pk}/apagar/"


@pytest.mark.spec("CRUD-GER-001")
def test_registro_guarda_o_crud_montado_e_as_rotas_saem_dele(registro):
    registro.build_class([RegiaoMunicipal])
    crud = registro.get_crud_for_model(RegiaoMunicipal)

    assert crud.model is RegiaoMunicipal
    for _action, attr in crud.VIEWS:
        view = getattr(crud, attr)
        assert view.model is RegiaoMunicipal
        assert view.crud is crud

    rotas = crud.get_urls()
    assert [rota.name for rota in rotas] == [
        "regiaomunicipal_list",
        "regiaomunicipal_create",
        "regiaomunicipal_detail",
        "regiaomunicipal_update",
        "regiaomunicipal_delete",
    ]
    assert [rota.callback.view_class for rota in rotas] == [
        crud.ListView,
        crud.CreateView,
        crud.DetailView,
        crud.UpdateView,
        crud.DeleteView,
    ]


@pytest.mark.spec("CRUD-GER-002")
@pytest.mark.spec("CRUD-GER-007")
def test_customize_crud_estende_a_view_montada_e_chega_a_url(registro, urlconf):
    registro.build_class([RegiaoMunicipal])
    montado = registro.get_crud_for_model(RegiaoMunicipal)

    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        class ListView:
            paginate_by = 7

    urlconf.montar()
    view = resolve(LISTA).func.view_class

    assert view.paginate_by == 7
    assert view.model is RegiaoMunicipal
    assert view.crud is _Regiao
    assert registro.get_crud_for_model(RegiaoMunicipal) is _Regiao
    assert issubclass(view, montado.ListView)
    # a view que a customização não declara também aponta para o contêiner novo
    assert resolve(NOVO).func.view_class.crud is _Regiao
    # e o CRUD que estava no registro não é alterado
    assert montado.ListView.paginate_by == 20
    assert montado.ListView.crud is montado


@pytest.mark.spec("CRUD-GER-003")
def test_customize_crud_aceita_view_derivada_da_montada(registro):
    registro.build_class([RegiaoMunicipal])
    montado = registro.get_crud_for_model(RegiaoMunicipal)

    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        class ListView(montado.ListView):
            paginate_by = 3

    assert _Regiao.ListView.paginate_by == 3
    assert issubclass(_Regiao.ListView, montado.ListView)
    assert _Regiao.ListView.crud is _Regiao


@pytest.mark.spec("CRUD-GER-004")
def test_atributos_do_conteiner_chegam_as_views(registro, urlconf, client):
    registro.build_class([RegiaoMunicipal])

    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        public = (RP_LIST, RP_DETAIL)
        help_topic = "ajuda_regiao"

    regiao = RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")
    urlconf.montar()

    lista = client.get(LISTA)
    assert lista.status_code == 200
    assert lista.context["help_topic"] == "ajuda_regiao"
    assert client.get(DETALHE.format(pk=regiao.pk)).status_code == 200
    # o que não está em public continua fechado
    assert client.get(NOVO).status_code == 302


@pytest.mark.spec("CRUD-GER-005")
def test_dois_customize_crud_se_acumulam(registro):
    registro.build_class([RegiaoMunicipal])

    @customize_crud(RegiaoMunicipal)
    class _Primeiro:
        help_topic = "primeiro"

        class ListView:
            paginate_by = 5

    @customize_crud(RegiaoMunicipal)
    class _Segundo:
        class ListView:
            ordering = ["-nome"]

    crud = registro.get_crud_for_model(RegiaoMunicipal)
    assert crud is _Segundo
    assert crud.help_topic == "primeiro"
    assert crud.ListView.paginate_by == 5
    assert crud.ListView.ordering == ["-nome"]
    assert crud.ListView.crud is crud


@pytest.mark.spec("CRUD-GER-006")
def test_customize_crud_tira_uma_acao(registro):
    registro.build_class([RegiaoMunicipal])

    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        DeleteView = None

    nomes = [rota.name for rota in _Regiao.get_urls()]
    assert "regiaomunicipal_delete" not in nomes
    assert "regiaomunicipal_list" in nomes


def test_rotas_por_app_no_namespace_de_quem_inclui(registro, urlconf):
    registro.build_class([RegiaoMunicipal, Distrito, TipoAutor])
    urlconf.montar("core")

    assert reverse("teste:regiaomunicipal_list") == LISTA
    assert (
        reverse("teste:distrito_update", kwargs={"pk": 3})
        == "/sistema/distrito/3/editar/"
    )
    # nada do AutoCrud fica na raiz
    for rota in ("/", "/novo/", "/1/", "/1/editar/"):
        with pytest.raises(Resolver404):
            resolve(rota)

    prefixos_core = [rota.pattern.regex.pattern for rota in registro.get_urls("core")]
    assert prefixos_core == ["^regiaomunicipal/", "^distrito/"]
    prefixos_base = [rota.pattern.regex.pattern for rota in registro.get_urls("base")]
    assert prefixos_base == ["^tipoautor/"]


def test_get_urls_exige_o_app(registro):
    with pytest.raises(TypeError):
        registro.get_urls()


def test_url_prefix_do_conteiner(registro, urlconf):
    registro.build_class([RegiaoMunicipal])

    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        url_prefix = "regioes"

    urlconf.montar()
    assert reverse("teste:regiaomunicipal_list") == "/sistema/regioes/"


def test_permissao_fechada_por_padrao(registro, urlconf, client, usuario_comum):
    registro.build_class([RegiaoMunicipal])
    regiao = RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")
    urlconf.montar()
    rotas = [
        rota.format(pk=regiao.pk) for rota in (LISTA, NOVO, DETALHE, EDITAR, APAGAR)
    ]

    for rota in rotas:
        resposta = client.get(rota)
        assert resposta.status_code == 302, rota
        assert resposta.url.startswith("/login/"), rota

    client.force_login(usuario_comum)
    for rota in rotas:
        assert client.get(rota).status_code == 403, rota

    assert client.post(APAGAR.format(pk=regiao.pk)).status_code == 403
    assert RegiaoMunicipal.objects.filter(pk=regiao.pk).exists()


def test_superusuario_cria_altera_e_apaga(registro, urlconf, client, superusuario):
    registro.build_class([RegiaoMunicipal])
    urlconf.montar()
    client.force_login(superusuario)

    formulario = client.get(NOVO)
    assert formulario.status_code == 200
    assert formulario.content.decode() == "nome;tipo;"

    criada = client.post(NOVO, {"nome": "Centro", "tipo": "AU"})
    regiao = RegiaoMunicipal.objects.get(nome="Centro")
    assert criada.status_code == 302
    assert criada.url == DETALHE.format(pk=regiao.pk)

    alterada = client.post(
        EDITAR.format(pk=regiao.pk), {"nome": "Centro Novo", "tipo": "AU"}
    )
    assert alterada.url == DETALHE.format(pk=regiao.pk)
    assert client.get(DETALHE.format(pk=regiao.pk)).content.decode() == "Centro Novo"

    apagada = client.post(APAGAR.format(pk=regiao.pk))
    assert apagada.url == LISTA
    assert not RegiaoMunicipal.objects.filter(pk=regiao.pk).exists()


def test_form_e_filterset_padrao(registro):
    registro.build_class([RegiaoMunicipal])
    crud = registro.get_crud_for_model(RegiaoMunicipal)

    for acao in ("create", "update"):
        form_class = crud.get_form_class(acao)
        assert issubclass(form_class, forms.ModelForm)
        assert form_class._meta.model is RegiaoMunicipal
        assert list(form_class.base_fields) == ["nome", "tipo"]

    assert issubclass(crud.filterset_class, django_filters.FilterSet)
    assert crud.filterset_class._meta.model is RegiaoMunicipal
    assert dict(crud.filterset_class.base_filters) == {}


@pytest.mark.spec("CRUD-GER-009")
def test_listagem_aplica_o_filterset_declarado_no_customize(
    registro, urlconf, client, superusuario
):
    class RegiaoFilterSet(django_filters.FilterSet):
        nome = django_filters.CharFilter(lookup_expr="icontains")
        id_minimo = django_filters.NumberFilter(field_name="id", lookup_expr="gte")

    registro.build_class([RegiaoMunicipal])

    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        filterset_class = RegiaoFilterSet

    centro = RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")
    RegiaoMunicipal.objects.create(nome="Vila", tipo="AU")
    urlconf.montar()
    client.force_login(superusuario)

    assert _Regiao.filterset_class._meta.model is RegiaoMunicipal
    filtrada = client.get(LISTA, {"nome": "cent"})
    assert list(filtrada.context["object_list"]) == [centro]
    # filtro inválido não lista nada, como no FilterView do django-filter
    invalida = client.get(LISTA, {"id_minimo": "abc"})
    assert list(invalida.context["object_list"]) == []
    assert invalida.context["filter"].errors


@pytest.mark.spec("CRUD-GER-008")
def test_form_declarado_no_customize_chega_a_view(
    registro, urlconf, client, superusuario
):
    class RegiaoForm(forms.ModelForm):
        class Meta:
            fields = ["nome"]

    registro.build_class([RegiaoMunicipal])

    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        form_class = RegiaoForm

    urlconf.montar()
    client.force_login(superusuario)

    assert _Regiao.get_form_class("create")._meta.model is RegiaoMunicipal
    assert client.get(NOVO).content.decode() == "nome;"


@pytest.mark.spec("CRUD-GER-013")
def test_classe_com_o_nome_do_model_num_modulo_nao_e_achada(
    registro, settings, monkeypatch
):
    class RegiaoMunicipalForm(forms.ModelForm):
        class Meta:
            model = RegiaoMunicipal
            fields = ["tipo"]

    class RegiaoMunicipalFilterSet(django_filters.FilterSet):
        tipo = django_filters.CharFilter()

    modulo = types.ModuleType("autocrud_modulo_de_teste")
    modulo.RegiaoMunicipalForm = RegiaoMunicipalForm
    modulo.RegiaoMunicipalFilterSet = RegiaoMunicipalFilterSet
    monkeypatch.setitem(sys.modules, modulo.__name__, modulo)
    # as entradas que ligavam a busca pelo nome não valem mais
    settings.AUTOCRUD = {
        "DEFAULT_FORM_MODULE": modulo.__name__,
        "DEFAULT_FILTER_MODULE": modulo.__name__,
    }
    registro.build_class([RegiaoMunicipal])

    regiao = registro.get_crud_for_model(RegiaoMunicipal)
    assert not issubclass(regiao.get_form_class("create"), RegiaoMunicipalForm)
    assert list(regiao.get_form_class("create").base_fields) == ["nome", "tipo"]
    assert not issubclass(regiao.filterset_class, RegiaoMunicipalFilterSet)


def test_base_global_que_nao_importa_interrompe(registro, settings):
    settings.AUTOCRUD = {"GLOBAL_FORM_MIXIN": "autocrud.modulo_que_nao_existe.Form"}

    with pytest.raises(ImproperlyConfigured, match="não pôde ser importado"):
        registro.build_class([RegiaoMunicipal])


def test_form_declarado_com_model_de_outro_model_interrompe(registro):
    class FormDoDistrito(forms.ModelForm):
        class Meta:
            model = Distrito
            fields = ["nome"]

    registro.build_class([RegiaoMunicipal])

    with pytest.raises(ImproperlyConfigured, match="declara o model core.Distrito"):

        @customize_crud(RegiaoMunicipal)
        class _Regiao:
            class CreateView:
                form_class = FormDoDistrito


def test_autocrud_nao_tem_funcao_solta():
    """Código novo em classes, com padrões de projeto (CLAUDE.md, Convenções do
    backend)."""
    for arquivo in Path(__file__).parents[1].glob("*.py"):
        # testes e fixtures são funções que o pytest exige
        if arquivo.name.startswith("test_") or arquivo.name == "conftest.py":
            continue
        arvore = ast.parse(arquivo.read_text())
        soltas = [
            no.name
            for no in arvore.body
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        assert soltas == [], f"{arquivo.name}: {soltas}"
