from celery.utils.log import get_task_logger

from cmj.celery import app

logger = get_task_logger(__name__)


def task_register_emendaloa_proposicao_function(*args, **kwargs):
    """Registro em lote no próprio processo (fora do container), LOA-LST-097."""
    from cmj.loa.services.s_registro_proposicoes import RegistroDoLote

    loa_id, user_id = args[0], args[1]
    RegistroDoLote.no_processo().iniciar(loa_id, user_id)


@app.task(queue="cq_base", bind=True)
def task_register_emendaloa_proposicao(self, *args, **kwargs):
    # LOA-LST-097: marca as emendas e despacha as duas etapas do registro
    from cmj.loa.services.s_registro_proposicoes import RegistroDoLote

    loa_id, user_id = args[0], args[1]
    RegistroDoLote.from_settings().iniciar(loa_id, user_id)


@app.task(queue="cq_base", bind=True)
def task_ajustar_documento_emendaloa(self, emenda_id):
    # LOA-LST-097: primeira etapa, uma emenda por task, em paralelo
    from cmj.loa.services.s_registro_proposicoes import AjusteDoDocumento

    AjusteDoDocumento().ajustar(emenda_id)


@app.task(queue="cq_base", bind=True)
def task_registrar_proposicoes_emendaloa(self, loa_id, user_id, ids):
    # LOA-LST-097: segunda etapa, as proposições do lote em ordem
    from cmj.loa.services.s_registro_proposicoes import (
        RegistroEmOrdem,
        SelecaoDoLote,
    )

    RegistroEmOrdem(SelecaoDoLote()).registrar(loa_id, user_id, ids)
