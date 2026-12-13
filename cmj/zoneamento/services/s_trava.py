"""Trava do mapa (docs/specs/zoneamento/atualizacao.md, ZON-ATU-046)."""

import time

from django.db import connection


class TravaDoMapa:
    """A trava consultiva do PostgreSQL, presa à transação: leitura, publicação, volta e
    carga saem uma depois da outra, e o banco a solta se o processo morrer. A chave é uma
    constante do app; nada vindo de fora entra na consulta."""

    CHAVE = 7310868102
    # quem está na tela espera até um segundo: a repintura e o duplo clique passam nesse tempo
    NA_TELA = 10
    PAUSA = 0.1

    def __init__(self, conexao=None):
        self.conexao = conexao or connection

    def tentar(self, vezes=1):
        """Pega a trava se ela estiver livre, e diz se pegou. ``vezes``: quantas tentativas,
        com uma pausa entre elas."""
        for vez in range(vezes):
            if vez:
                time.sleep(self.PAUSA)
            with self.conexao.cursor() as cursor:
                cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", [self.CHAVE])
                if cursor.fetchone()[0]:
                    return True
        return False

    def esperar(self):
        with self.conexao.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [self.CHAVE])
