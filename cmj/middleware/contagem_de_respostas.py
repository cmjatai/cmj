"""Contagem das respostas que saem do Django, por status (INFRA-ERR-005).

Os contadores por status do ``django_prometheus`` ficam no
``PrometheusAfterMiddleware``, o último da lista: a resposta 500 gerada por exceção
num middleware acima dele chega ao cliente sem ser contada ali (INFRA-ERR-004). Este
middleware é o primeiro da lista e conta a resposta como ela sai do Django.
"""

from prometheus_client import Counter


class MedidorDeRespostas:
    """Gateway sobre o contador das respostas finais.

    O único rótulo é o status HTTP: o contador tem número limitado de séries e nunca
    leva o caminho, o usuário nem outro valor da requisição (INFRA-ERR-021).
    """

    CONTADOR = Counter(
        "cmj_http_respostas",
        "Respostas que saem do Django, por status, contadas no primeiro middleware.",
        ["status"],
    )
    STATUS_SEM_RESPOSTA = 500

    def __init__(self, contador=None):
        self.contador = contador or self.CONTADOR

    def contar(self, status):
        self.contador.labels(status=str(int(status))).inc()

    def contar_sem_resposta(self):
        self.contar(self.STATUS_SEM_RESPOSTA)


class ContagemDeRespostasMiddleware:
    """Primeiro middleware da lista: conta a resposta final de cada requisição.

    A exceção que atravessa a cadeia inteira, quando nem a página 500 sai, conta como
    500 e segue para o servidor, que responde com o erro dele.
    """

    def __init__(self, get_response, medidor=None):
        self.get_response = get_response
        self.medidor = medidor or MedidorDeRespostas()

    def __call__(self, request):
        try:
            resposta = self.get_response(request)
        except Exception:
            self.medidor.contar_sem_resposta()
            raise
        self.medidor.contar(resposta.status_code)
        return resposta
