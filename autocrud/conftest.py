"""Auxiliares e fixtures dos testes do AutoCrud."""

import sys
import types

import pytest
from django.urls import clear_url_caches, include, re_path

from autocrud.autocrud import AutoCrudConstructor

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


class TemplatesDeTeste:
    """Templates do teste num carregador em memória: os mínimos das telas e os arquivos de
    layout que o teste informar, achados pelos nomes do projeto (CRUD-LAY-001)."""

    LAYOUT_TEMPLATES = (
        "{app_label}/{model_name}_layouts.yaml",
        "{app_label}/v8_layouts.yaml",
    )
    SERVER_FIELDS = ("ip", "search")

    def __init__(self, settings):
        self.settings = settings
        self.settings.AUTOCRUD = {
            "LAYOUT_TEMPLATES": self.LAYOUT_TEMPLATES,
            "SERVER_FIELDS": self.SERVER_FIELDS,
        }
        self.usar({})

    def usar(self, layouts):
        """``layouts``: ``{"core/v8_layouts.yaml": conteúdo, ...}``."""
        self.settings.TEMPLATES = [
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "APP_DIRS": False,
                "OPTIONS": {
                    "loaders": [
                        (
                            "django.template.loaders.locmem.Loader",
                            {**TEMPLATES_DE_TESTE, **layouts},
                        )
                    ],
                    "context_processors": [
                        "django.template.context_processors.request"
                    ],
                },
            }
        ]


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
def templates(settings):
    return TemplatesDeTeste(settings)


@pytest.fixture
def urlconf(settings, registro, templates):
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
