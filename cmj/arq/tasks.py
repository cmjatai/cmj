import logging

from celery.utils.log import get_task_logger
from django.conf import settings

from cmj.arq.services.s_conversao_pdfa import ConversaoParaPdfA, ConversoesParadas
from cmj.celery import app

logger = (
    get_task_logger(__name__) if not settings.DEBUG else logging.getLogger(__name__)
)


def task_ocrmypdf_function(app_label, model_name, field_name, id_list, jobs, task_name):
    logger.info(f"task_ocrmypdf {id_list} {jobs} {task_name}")
    ConversoesParadas().liberar()
    ConversaoParaPdfA(jobs).converter_lista(id_list, task_name)


@app.task(queue="cq_arq", bind=True)
def task_ocrmypdf(self, app_label, model_name, field_name, id_list, jobs, task_name):
    # os três primeiros argumentos ficam para as mensagens que já estão na fila no deploy
    task_ocrmypdf_function(app_label, model_name, field_name, id_list, jobs, task_name)
