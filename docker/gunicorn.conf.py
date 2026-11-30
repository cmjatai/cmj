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
    from kombu import pools

    from cmj.celery import app as celery_app

    connections.close_all()

    # Os pools de conexão e de producers do Celery ficam num registro global do
    # kombu, indexado pela conexão. Fechar só o pool deixaria o objeto fechado no
    # registro, e o worker o receberia de volta ("Acquire on closed pool").
    # reset() fecha os pools e esvazia o registro; o _after_fork() solta as
    # referências que o app guarda. Tudo se recria no primeiro uso, já no worker.
    pools.reset()
    celery_app._after_fork()


def child_exit(server, worker):
    if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        return
    from prometheus_client import multiprocess

    multiprocess.mark_process_dead(worker.pid)
