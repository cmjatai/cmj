"""Que contas cada um administra (docs/specs/core/contas.md)."""

from django.core.exceptions import PermissionDenied


class AlcanceDaConta:
    """Policy: a conta de superusuário só é administrada por superusuário. É a mesma regra
    para as telas de usuário, o admin do Django e o token da API. A permissão sobre o model
    de usuário continua sendo conferida por quem chama."""

    # o que dá à conta acesso à administração
    CAMPOS_RESERVADOS = ("is_staff", "is_superuser")

    def alcanca(self, operador, conta):
        return operador.is_superuser or not conta.is_superuser

    def exigir(self, operador, conta):
        if not self.alcanca(operador, conta):
            raise PermissionDenied

    def campos_somente_leitura(self, operador):
        return () if operador.is_superuser else self.CAMPOS_RESERVADOS
