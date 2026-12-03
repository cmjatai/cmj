"""Task que gera a miniatura de uma versão de mídia (docs/specs/cms/midia.md,
CMS-MID-033 e 061)."""

from cmj.celery import app
from cmj.cms.services.s_midia import GeradorDeMiniatura


@app.task(
    name="cmj.cms.tasks.task_cms_miniatura",
    queue="cq_cms",
    # o estado fica na versão de mídia, e não no banco de resultados do Celery
    ignore_result=True,
    soft_time_limit=120,
    time_limit=180,
)
def task_cms_miniatura(versao_id, largura):
    return GeradorDeMiniatura.from_settings().gerar(versao_id, largura)
