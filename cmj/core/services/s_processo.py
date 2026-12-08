"""Qual programa carregou o Django neste processo (docs/specs/infra/celery.md)."""

import sys
from pathlib import Path


class ProcessoAtual:
    """Value Object da linha de comando do processo atual.

    Serve a quem roda código ao carregar o Django (``AppConfig.ready``) e precisa
    saber se está no processo principal de um worker do Celery: ali, uma chamada de
    controle por broadcast antes de o pool criar os filhos deixa só um filho
    recebendo tarefas (INFRA-CEL-001).
    """

    def __init__(self, argv):
        self._argv = tuple(argv)

    @classmethod
    def do_sistema(cls):
        return cls(sys.argv)

    def e_worker_do_celery(self):
        return self._programa_e_o_celery() and "worker" in self._argv[1:]

    def _programa_e_o_celery(self):
        # ``celery multi`` sobe cada nó com ``python -m celery ... worker`` (argv[0] é
        # o ``celery/__main__.py``); o comando ``celery worker`` tem argv[0] ``celery``
        if not self._argv:
            return False
        programa = Path(self._argv[0])
        if programa.name == "celery":
            return True
        return programa.name == "__main__.py" and programa.parent.name == "celery"
