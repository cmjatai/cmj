# Configuração do gunicorn da produção (carregada por start_gunicorn.sh com -c).
#
# As métricas do django_prometheus usam o modo multiprocess do
# prometheus_client: cada worker grava seus valores em arquivos no diretório
# de PROMETHEUS_MULTIPROC_DIR, e o /metrics soma todos. Ao sair, o worker é
# marcado como morto para que seus gauges "live*" deixem de contar.
#
# Com --preload (start_gunicorn.sh), o mestre carrega o Django antes de criar os
# workers por fork, e os workers herdariam os sockets que a carga abriu: dois
# processos no mesmo socket misturam as respostas. O when_ready fecha essas
# conexões no mestre, depois da carga e antes do primeiro fork; cada worker abre as
# suas. O Celery não faz isso sozinho: ele só refaz o pool depois do fork do
# multiprocessing, e o gunicorn usa os.fork. O cache no Redis (redis-py) refaz a
# conexão quando o pid muda.
#
# Os hooks são funções porque o gunicorn os procura por nome neste módulo.
import os


def when_ready(server):
    if not server.cfg.preload_app:
        return

    from django.db import connections

    from cmj.celery import app as celery_app

    connections.close_all()

    pool = getattr(celery_app, "_pool", None)
    if pool is not None:
        pool.force_close_all()
    # Zera o pool de conexões e o de producers, que se recriam no primeiro uso
    celery_app._after_fork()


def child_exit(server, worker):
    if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        return
    from prometheus_client import multiprocess

    multiprocess.mark_process_dead(worker.pid)
