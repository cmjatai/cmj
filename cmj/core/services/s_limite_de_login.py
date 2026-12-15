"""Limite de tentativas de senha (docs/specs/api/login.md)."""

from django.conf import settings
from django_ratelimit.decorators import ratelimit

from sapl.utils import ratelimit_ip


class LimiteDeLogin:
    """Decorator: conta as tentativas de uma view que recebe senha e, passado o limite, responde 429
    pelo ``handler403``, sem avaliar a credencial.

    As views decoradas com o mesmo grupo e os mesmos métodos dividem uma contagem só. A taxa
    é lida a cada requisição, para acompanhar a configuração.
    """

    def __init__(self, grupo, metodos=ratelimit.UNSAFE, chave=ratelimit_ip):
        self.grupo = grupo
        self.metodos = metodos
        self.chave = chave

    def taxa(self, group, request):
        return settings.RATE_LIMITER_RATE

    def __call__(self, view):
        return ratelimit(
            group=self.grupo,
            key=self.chave,
            rate=self.taxa,
            method=self.metodos,
            block=True,
        )(view)


# A tela /login/, a da ouvidoria e o login do admin do Django
LIMITE_DAS_TELAS = LimiteDeLogin("cmj.core.login")
# /api/auth/session e /api/auth/token
LIMITE_DA_API = LimiteDeLogin("cmj.api.login", metodos="POST")
# As telas em que quem já entrou troca a própria senha e informa a atual. Conta por usuário, e
# à parte do login, para não gastar as tentativas de quem entra pelo mesmo IP.
LIMITE_DA_SENHA_ATUAL = LimiteDeLogin("cmj.core.senha_atual", chave="user")
