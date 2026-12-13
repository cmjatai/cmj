"""Página 500 do portal com o código do erro (docs/specs/infra/erros-500.md).

O ``handler500`` de ``cmj.urls`` e de ``cmj.v8.urls_raiz``. Faz o mesmo que o
``server_error`` do Django, com uma diferença: passa ao ``500.html`` o código do erro,
tirado do id da requisição, que também está em toda linha de log dela.
"""

from django.http import HttpResponseServerError
from django.template import TemplateDoesNotExist, loader


class CodigoDoErro:
    """Value Object: o código mostrado ao usuário, os primeiros caracteres do id da
    requisição (INFRA-ERR-007). O id completo fica no cabeçalho ``X-Request-ID`` e nas
    linhas de log; a busca pelo código nos logs acha o id inteiro."""

    TAMANHO = 8

    def __init__(self, id_da_requisicao):
        self.id_da_requisicao = str(id_da_requisicao or "")

    @classmethod
    def da_requisicao(cls, request):
        return cls(getattr(request, "request_id", ""))

    def __str__(self):
        return self.id_da_requisicao[: self.TAMANHO]


class PaginaDeErroInterno:
    """``handler500``: renderiza o ``500.html`` só com o código no contexto, sem
    ``request``, sem context processors e sem banco (INFRA-ERR-002 e 007). Sem o
    template, responde como o Django, com um HTML mínimo."""

    TEMPLATE = "500.html"
    SEM_TEMPLATE = "<h1>Server Error (500)</h1>"

    def __init__(self, carregador=None):
        self.carregador = carregador or loader

    def __call__(self, request):
        codigo = CodigoDoErro.da_requisicao(request)
        try:
            template = self.carregador.get_template(self.TEMPLATE)
        except TemplateDoesNotExist:
            return HttpResponseServerError(self.SEM_TEMPLATE)
        return HttpResponseServerError(template.render({"codigo": str(codigo)}))
