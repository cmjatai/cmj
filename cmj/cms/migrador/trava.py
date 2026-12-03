"""Trava de execução do migrador (docs/specs/cms/operacao-migrador.md, CMS-OPE-020 a
022 e 093)."""

from django.db import connection


class TravaDeExecucao:
    """Guarda de recurso sobre a trava consultiva do PostgreSQL, presa à transação: o
    banco a solta quando a transação termina, mesmo que o processo morra. A chave é uma
    constante do cms; nada vindo de fora entra na consulta."""

    CHAVE = 7310868001

    def pegar(self):
        """Pede a trava sem esperar. Só vale dentro de uma transação."""
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", [self.CHAVE])
            return bool(cursor.fetchone()[0])
