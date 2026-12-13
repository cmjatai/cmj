"""Trava do mapa (docs/specs/zoneamento/atualizacao.md, ZON-ATU-046)."""

from django.db import connection


class TravaDoMapa:
    """A trava consultiva do PostgreSQL, presa à transação: leitura, publicação, volta e
    carga saem uma depois da outra, e o banco a solta se o processo morrer. A chave é uma
    constante do app; nada vindo de fora entra na consulta."""

    CHAVE = 7310868102

    def __init__(self, conexao=None):
        self.conexao = conexao or connection

    def tentar(self):
        """Pega a trava se ela estiver livre, e diz se pegou."""
        with self.conexao.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", [self.CHAVE])
            return bool(cursor.fetchone()[0])

    def esperar(self):
        with self.conexao.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [self.CHAVE])
