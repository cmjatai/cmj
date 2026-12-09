"""O que o mestre do gunicorn prepara antes de criar os workers (docs/specs/infra/gunicorn.md)."""

import gc

from django.db import connections
from django.urls import get_resolver


class MestreDoGunicorn:
    """Facade do preparo do mestre do gunicorn com ``--preload``.

    Os workers nascem por fork do mestre e compartilham com ele as páginas de memória
    até escreverem nelas. Para que continuem compartilhando, o mestre monta antes dos
    forks o que cada worker montaria sozinho na primeira requisição (INFRA-GUN-002) e
    congela os objetos, para que o coletor de lixo dos workers não os percorra nem os
    copie (INFRA-GUN-001). O que a montagem abre no banco é fechado antes dos forks,
    pool incluído (INFRA-GUN-005).

    Colaboradores injetados: ``resolver`` devolve o resolver raiz das rotas (o
    ``get_resolver`` do Django), ``coletor`` é o coletor de lixo (o módulo ``gc``) e
    ``conexoes`` é o gerenciador de conexões do Django (``django.db.connections``).
    """

    def __init__(self, resolver, coletor, conexoes):
        self._resolver = resolver
        self._coletor = coletor
        self._conexoes = conexoes

    @classmethod
    def do_processo(cls):
        return cls(get_resolver, gc, connections)

    def montar_rotas(self):
        resolver = self._resolver()
        # url_patterns importa o urlconf e, com ele, a API gerada e os filtros;
        # reverse_dict monta os índices que o primeiro reverse() montaria no worker
        resolver.url_patterns
        resolver.reverse_dict

    def fechar_conexoes_do_banco(self):
        # Com o pool do psycopg (produção), fechar a conexão só a devolve ao pool, que
        # continuaria aberto no mestre: o worker o herdaria sem as threads dele e com o
        # socket do mestre, o mesmo dos outros workers
        self._conexoes.close_all()
        for conexao in self._conexoes.all(initialized_only=True):
            if hasattr(conexao, "close_pool"):
                conexao.close_pool()

    def congelar_objetos(self):
        self._coletor.freeze()
