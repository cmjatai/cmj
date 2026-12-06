"""Trava da coleta (docs/specs/transferegov/coleta.md, TGV-COL-063)."""

from django.db import connection


class TravaDaColeta:
    """Guarda de recurso sobre a trava consultiva do PostgreSQL, de sessão: cada
    unidade grava na própria transação enquanto a trava fica presa à conexão, e o banco
    a solta se o processo morrer. A chave é uma constante do app; nada vindo de fora
    entra na consulta."""

    CHAVE = 7310868101

    def __init__(self, conexao=None):
        self.conexao = conexao or connection
        self.obtida = False

    def __enter__(self):
        with self.conexao.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_lock(%s)", [self.CHAVE])
            self.obtida = bool(cursor.fetchone()[0])
        return self.obtida

    def __exit__(self, *erro):
        if self.obtida:
            with self.conexao.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [self.CHAVE])
            self.obtida = False
        return False
