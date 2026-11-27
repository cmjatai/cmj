import ast
import sys
import types
from pathlib import Path

import django_filters
import pytest
from django import forms
from django.core.exceptions import ImproperlyConfigured
from django.urls import (
    Resolver404,
    clear_url_caches,
    include,
    re_path,
    resolve,
    reverse,
)

from autocrud.autocrud import RP_DETAIL, RP_LIST, AutoCrudConstructor, customize_crud
from cmj.core.models import Distrito, RegiaoMunicipal
from sapl.base.models import TipoAutor

pytestmark = pytest.mark.django_db

# Templates mínimos: as telas do AutoCrud ainda não têm template, e o form não é
# renderizado (o FORM_RENDERER do projeto procura os templates dos widgets nas pastas
# do portal)
TEMPLATES_DE_TESTE = {
    "autocrud/list.html": "{% for o in object_list %}{{ o.nome }};{% endfor %}",
    "autocrud/detail.html": "{{ object.nome }}",
    "autocrud/create.html": "{% for campo in form %}{{ campo.name }};{% endfor %}",
    "autocrud/update.html": "{% for campo in form %}{{ campo.name }};{% endfor %}",
    "autocrud/delete.html": "apagar {{ object.nome }}",
}

LISTA = "/sistema/regiaomunicipal/"
NOVO = "/sistema/regiaomunicipal/novo"
DETALHE = "/sistema/regiaomunicipal/{pk}"
EDITAR = "/sistema/regiaomunicipal/{pk}/editar"
APAGAR = "/sistema/regiaomunicipal/{pk}/apagar"


class UrlconfDeTeste:
    """Urlconf só com as rotas do AutoCrud de um app, montado depois do registro e das
    customizações feitas no teste, no namespace ``teste``."""

    nome = "autocrud_urlconf_de_teste"

    def __init__(self, settings):
        self.settings = settings

    def montar(self, app_label="core"):
        modulo = types.ModuleType(self.nome)
        modulo.urlpatterns = [
            re_path(
                r"^sistema/",
                include((AutoCrudConstructor.get_urls(app_label), "teste")),
            ),
        ]
        sys.modules[self.nome] = modulo
        self.settings.ROOT_URLCONF = self.nome
        clear_url_caches()

    def desmontar(self):
        sys.modules.pop(self.nome, None)
        clear_url_caches()


class ModuloConfigurado:
    """Módulo criado no teste com forms e filtersets, achado pelo nome como os módulos
    de ``settings.AUTOCRUD``."""

    nome = "autocrud_modulo_de_teste"

    def __init__(self, monkeypatch, settings):
        self.monkeypatch = monkeypatch
        self.settings = settings

    def configurar(self, *classes):
        modulo = types.ModuleType(self.nome)
        for classe in classes:
            setattr(modulo, classe.__name__, classe)
        self.monkeypatch.setitem(sys.modules, self.nome, modulo)
        self.settings.AUTOCRUD = {
            "DEFAULT_FORM_MODULE": self.nome,
            "DEFAULT_FILTER_MODULE": self.nome,
        }


@pytest.fixture
def registro(monkeypatch):
    """Registro vazio durante o teste: o do AutoCrud é estado global de classe."""
    monkeypatch.setattr(AutoCrudConstructor, "_built_sets", {})
    return AutoCrudConstructor


@pytest.fixture
def urlconf(settings, registro):
    settings.TEMPLATES = [
        {
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "APP_DIRS": False,
            "OPTIONS": {
                "loaders": [
                    ("django.template.loaders.locmem.Loader", TEMPLATES_DE_TESTE)
                ],
                "context_processors": ["django.template.context_processors.request"],
            },
        }
    ]
    montador = UrlconfDeTeste(settings)
    yield montador
    montador.desmontar()


@pytest.fixture
def modulo_configurado(monkeypatch, settings):
    return ModuloConfigurado(monkeypatch, settings)


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser(
        email="super@autocrud.teste", password="senha-de-teste"
    )


@pytest.fixture
def usuario_comum(django_user_model):
    return django_user_model.objects.create_user(
        email="comum@autocrud.teste", password="senha-de-teste"
    )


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
    assert montado.ListView.paginate_by is None
    assert montado.ListView.crud is montado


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
        == "/sistema/distrito/3/editar"
    )
    # nada do AutoCrud fica na raiz
    for rota in ("/", "/novo", "/1", "/1/editar"):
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

    assert issubclass(crud.form_class, forms.ModelForm)
    assert crud.form_class._meta.model is RegiaoMunicipal
    assert list(crud.form_class.base_fields) == ["nome", "tipo"]

    assert issubclass(crud.filterset_class, django_filters.FilterSet)
    assert crud.filterset_class._meta.model is RegiaoMunicipal
    assert dict(crud.filterset_class.base_filters) == {}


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
    assert invalida.context["filterset"].errors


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

    assert _Regiao.form_class._meta.model is RegiaoMunicipal
    assert client.get(NOVO).content.decode() == "nome;"


def test_classes_achadas_pelo_nome_nos_modulos_configurados(
    registro, modulo_configurado
):
    class RegiaoMunicipalForm(forms.ModelForm):
        class Meta:
            model = RegiaoMunicipal
            fields = ["tipo"]

    class RegiaoMunicipalFilterSet(django_filters.FilterSet):
        tipo = django_filters.CharFilter()

    modulo_configurado.configurar(RegiaoMunicipalForm, RegiaoMunicipalFilterSet)
    registro.build_class([RegiaoMunicipal, Distrito])

    regiao = registro.get_crud_for_model(RegiaoMunicipal)
    assert issubclass(regiao.form_class, RegiaoMunicipalForm)
    assert list(regiao.form_class.base_fields) == ["tipo"]
    assert issubclass(regiao.filterset_class, RegiaoMunicipalFilterSet)

    # model sem classe própria fica com a base global
    distrito = registro.get_crud_for_model(Distrito)
    assert not issubclass(distrito.form_class, RegiaoMunicipalForm)
    assert list(distrito.form_class.base_fields) == ["nome"]


def test_modulo_configurado_que_nao_importa_interrompe(registro, settings):
    settings.AUTOCRUD = {"DEFAULT_FORM_MODULE": "autocrud.modulo_que_nao_existe"}

    with pytest.raises(ImproperlyConfigured, match="não pôde ser importado"):
        registro.build_class([RegiaoMunicipal])


def test_classe_achada_com_model_de_outro_model_interrompe(
    registro, modulo_configurado
):
    class RegiaoMunicipalForm(forms.ModelForm):
        class Meta:
            model = Distrito
            fields = ["nome"]

    modulo_configurado.configurar(RegiaoMunicipalForm)

    with pytest.raises(ImproperlyConfigured, match="declara o model core.Distrito"):
        registro.build_class([RegiaoMunicipal])


def test_autocrud_nao_tem_funcao_solta():
    """Código novo em classes, com padrões de projeto (CLAUDE.md, Convenções do
    backend)."""
    for arquivo in Path(__file__).parent.glob("*.py"):
        if arquivo.name.startswith("test_"):
            continue
        arvore = ast.parse(arquivo.read_text())
        soltas = [
            no.name
            for no in arvore.body
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        assert soltas == [], f"{arquivo.name}: {soltas}"
