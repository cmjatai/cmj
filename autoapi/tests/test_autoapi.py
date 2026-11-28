from importlib import import_module

import pytest
from django.conf import settings
from django.utils.module_loading import import_string


@pytest.mark.django_db
@pytest.mark.spec("API-GER-040")
def test_modulos_e_mixins_configurados_no_autoapi_importam():
    autoapi = settings.AUTOAPI
    modulos = [
        *autoapi["DEFAULT_SERIALIZER_MODULE"].split(","),
        *autoapi["DEFAULT_FILTER_MODULE"].split(","),
    ]

    for modulo in modulos:
        assert import_module(modulo)

    assert import_string(autoapi["GLOBAL_SERIALIZER_MIXIN"])
    assert import_string(autoapi["GLOBAL_FILTERSET_MIXIN"])


@pytest.mark.django_db
@pytest.mark.spec("API-ARQ-001")
def test_renderers_e_negociacao_das_settings_importam():
    rest_framework = settings.REST_FRAMEWORK
    caminhos = [
        *rest_framework["DEFAULT_RENDERER_CLASSES"],
        rest_framework["DEFAULT_CONTENT_NEGOTIATION_CLASS"],
    ]

    for caminho in caminhos:
        assert import_string(caminho)
