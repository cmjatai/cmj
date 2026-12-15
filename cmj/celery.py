import os

from celery import Celery

from cmj import settings
from cmj.cms.migrador.configuracao import AgendaDoMigrador
from cmj.transferegov.coleta.configuracao import AgendaDaColeta

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cmj.settings")

app = Celery("cmj")
app.conf.enable_utc = False
app.config_from_object("cmj:settings", namespace="CELERY")


app.autodiscover_tasks(lambda: settings.INSTALLED_APPS)


@app.task(bind=True)
def debug_task(self):
    print(f"Request: {self.request!r}")


# Configuração de tarefas periódicas
# from celery.schedules import crontab

app.conf.beat_schedule = {
    "task-painelset-refresh-states": {
        "task": "cmj.painelset.tasks.task_painelset_refresh_states",
        "schedule": 1.0,  # A cada segundo
    },
    #'cleanup-old-events': {
    #    'task': 'cmj.painelset.tasks.cleanup_old_events',
    #    'schedule': crontab(hour=2, minute=0),  # Diariamente às 2h
    # },
}

# Migrador do cms: intervalo em CMS_MIGRADOR_INTERVALO; zero desliga
# (docs/specs/cms/operacao-migrador.md).
app.conf.beat_schedule.update(AgendaDoMigrador.from_settings().entradas())

# Coleta do transferegov: intervalo em TRANSFEREGOV_COLETA_INTERVALO; zero desliga
# (docs/specs/transferegov/coleta.md, TGV-COL-081).
app.conf.beat_schedule.update(AgendaDaColeta.from_settings().entradas())

# O que este servidor agenda (docs/specs/infra/perfis.md, INFRA-PRF-033)
app.conf.beat_schedule = settings.PERFIL.agenda_do_beat.aplicar(app.conf.beat_schedule)
