"""As tarefas do zoneamento na fila (docs/specs/zoneamento/atualizacao.md, ZON-ATU-010, 068,
082 e 088)."""

import logging
from functools import partial

from django.db import transaction

logger = logging.getLogger(__name__)


class FilaDoZoneamento:
    """Gateway do Celery. Só enfileira depois de a transação fechar, e só manda a chave do
    registro. Se a fila falhar, o registro fica como está, e a ação "Ler de novo" o
    retoma. Se a tarefa for morta no limite de tempo, outra avisa o arquivo."""

    LER = "task_zoneamento_ler"
    PUBLICAR = "task_zoneamento_publicar"
    DESFAZER = "task_zoneamento_desfazer"
    PINTAR = "task_zoneamento_pintar"

    def ler(self, arquivo_id):
        self.depois(self.LER, arquivo_id, arquivo_id)

    def publicar(self, arquivo_id):
        self.depois(self.PUBLICAR, arquivo_id, arquivo_id)

    def desfazer(self, publicacao_id, arquivo_id):
        self.depois(self.DESFAZER, publicacao_id, arquivo_id)

    def pintar(self):
        """Refaz a ordem em que as zonas pintam (ZON-ATU-068). Não depende de arquivo, e a
        conferência, o cadastro, a publicação e a carga seguintes a pedem de novo."""
        transaction.on_commit(partial(self.enfileirar_pintura, self.PINTAR))

    @classmethod
    def enfileirar_pintura(cls, nome):
        from cmj.zoneamento import tasks

        try:
            getattr(tasks, nome).apply_async()
        except Exception as erro:
            logger.error("zoneamento: a fila falhou (%s)", type(erro).__name__)

    def depois(self, nome, chave, arquivo_id):
        transaction.on_commit(
            partial(self.enfileirar, nome, int(chave), int(arquivo_id))
        )

    @classmethod
    def enfileirar(cls, nome, chave, arquivo_id):
        from cmj.zoneamento import tasks

        try:
            getattr(tasks, nome).apply_async(
                args=(chave,),
                # imutável: recebe só a chave do arquivo, e não os dados do erro
                link_error=tasks.task_zoneamento_interrompida.si(arquivo_id),
            )
        except Exception as erro:
            logger.error("zoneamento: a fila falhou (%s)", type(erro).__name__)
