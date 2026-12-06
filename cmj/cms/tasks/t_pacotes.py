"""Task que gera o pacote das fotos de uma página ou de um álbum do acervo
(docs/specs/cms/pacote-galeria.md, CMS-PAC-002 e 032)."""

from cmj.celery import app
from cmj.cms.services.s_pacote import GeradorDePacote


@app.task(
    name="cmj.cms.tasks.task_cms_pacote",
    queue="cq_cms",
    # o estado fica no registro do pacote, e não no banco de resultados do Celery
    ignore_result=True,
    soft_time_limit=900,
    time_limit=1200,
)
def task_cms_pacote(tipo, alvo_id):
    return GeradorDePacote.from_settings().gerar(tipo, alvo_id)
