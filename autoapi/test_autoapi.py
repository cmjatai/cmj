import pytest
from django.conf import settings
from django.utils.module_loading import import_string


@pytest.mark.django_db
def test_autoapi():
    """As classes que as settings apontam no autoapi e a partir dele importam."""
    rest_framework = settings.REST_FRAMEWORK
    caminhos = [
        *rest_framework["DEFAULT_RENDERER_CLASSES"],
        rest_framework["DEFAULT_CONTENT_NEGOTIATION_CLASS"],
        settings.AUTOAPI["GLOBAL_SERIALIZER_MIXIN"],
        settings.AUTOAPI["GLOBAL_FILTERSET_MIXIN"],
    ]

    for caminho in caminhos:
        assert import_string(caminho)
