"""Rotas e middleware dos testes da página 500 e da contagem das respostas
(INFRA-ERR). Usadas com ``pytest.mark.urls("cmj.core.tests.urls_erro_500")``, com o
``handler500`` do portal."""

from django.http import HttpResponse
from django.urls import re_path

from cmj.urls import handler500  # noqa: F401

MENSAGEM_DA_FALHA = "falha interna de teste da pagina 500"


class VisaoQueFalha:
    def __call__(self, request):
        raise RuntimeError(MENSAGEM_DA_FALHA)


class VisaoQueResponde:
    def __call__(self, request):
        return HttpResponse("ok")


class MiddlewareQueFalha:
    """Levanta exceção antes da view, como um middleware do meio da lista que
    não consegue terminar o trabalho dele."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raise RuntimeError(MENSAGEM_DA_FALHA)


urlpatterns = [
    re_path(r"^falha$", VisaoQueFalha(), name="falha"),
    re_path(r"^ok$", VisaoQueResponde(), name="ok"),
]
