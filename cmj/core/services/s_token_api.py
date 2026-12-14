"""Quem vê e renova o token da API de uma conta (docs/specs/api/login.md)."""

import logging

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils.text import capfirst
from rest_framework.authtoken.models import Token

from cmj.core.services.s_alcance_conta import AlcanceDaConta

logger = logging.getLogger(__name__)


class TokenDaApi:
    """Serviço do token de uma conta. O token vale pela senha: com ele se usa a API no lugar
    da conta. A regra é uma só para a rota que o renova e para a tela que o mostra."""

    PERMISSAO = "core.change_user"

    def __init__(self, tokens=Token.objects, alcance=AlcanceDaConta()):
        self.tokens = tokens
        self.alcance = alcance

    def tem_acesso(self, operador):
        """Se quem pede administra contas."""
        return bool(operador) and operador.has_perm(self.PERMISSAO)

    def alcanca(self, operador, conta):
        """O token de superusuário é só para superusuário."""
        return self.tem_acesso(operador) and self.alcance.alcanca(operador, conta)

    def chave(self, operador, conta):
        """A chave atual, ou vazio para quem não a alcança e na conta sem token."""
        if not self.alcanca(operador, conta):
            return ""
        token = self.tokens.filter(user=conta).first()
        return token.key if token else ""

    @classmethod
    def sem_chaves(cls, linhas):
        """Troca a linha ``Token: <chave>`` das listas aninhadas do admin do Django, que
        mostra o que sai em cascata com a conta, só pelo tipo."""
        tipo = str(capfirst(Token._meta.verbose_name))
        return [
            (
                cls.sem_chaves(linha)
                if isinstance(linha, list)
                else tipo if str(linha).startswith(f"{tipo}: ") else linha
            )
            for linha in linhas
        ]

    def renovar(self, operador, conta):
        if not self.alcanca(operador, conta):
            raise PermissionDenied
        token = self.trocar(conta)
        logger.info(
            "Token da API do usuário %s renovado pelo usuário %s.",
            conta.pk,
            operador.pk,
        )
        return token.key

    def trocar(self, conta):
        """Troca o token sem conferir quem pede: isso é de quem chama."""
        with transaction.atomic():
            # duas trocas ao mesmo tempo passam uma por vez
            get_user_model().objects.select_for_update().get(pk=conta.pk)
            self.tokens.filter(user=conta).delete()
            return self.tokens.create(user=conta)
