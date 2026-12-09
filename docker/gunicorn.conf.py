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
# conexões no mestre, depois da carga e antes do primeiro fork, pool do banco
# incluído; cada worker abre as suas. O Celery não faz isso sozinho: ele só refaz o pool depois do fork do
# multiprocessing, e o gunicorn usa os.fork. O cache no Redis (redis-py) refaz a
# conexão quando o pid muda.
#
# Para que os workers continuem compartilhando com o mestre a memória da carga, o
# mestre monta as rotas antes do primeiro fork e congela os objetos antes de cada
# fork (MestreDoGunicorn, docs/specs/infra/gunicorn.md).
#
# Os hooks são funções porque o gunicorn os procura por nome neste módulo.
import os


def when_ready(server):
    if not server.cfg.preload_app:
        return

    from kombu import pools

    from cmj.celery import app as celery_app
    from cmj.core.services.s_gunicorn import MestreDoGunicorn

    mestre = MestreDoGunicorn.do_processo()
    # Antes de fechar as conexões: a montagem das rotas abre a do banco e, com o
    # pool do psycopg, o próprio pool
    mestre.montar_rotas()
    mestre.fechar_conexoes_do_banco()

    # Os pools de conexão e de producers do Celery ficam num registro global do
    # kombu, indexado pela conexão. Fechar só o pool deixaria o objeto fechado no
    # registro, e o worker o receberia de volta ("Acquire on closed pool").
    # reset() fecha os pools e esvazia o registro; o _after_fork() solta as
    # referências que o app guarda. Tudo se recria no primeiro uso, já no worker.
    pools.reset()
    celery_app._after_fork()


def pre_fork(server, worker):
    if not server.cfg.preload_app:
        return

    from cmj.core.services.s_gunicorn import MestreDoGunicorn

    MestreDoGunicorn.do_processo().congelar_objetos()


def child_exit(server, worker):
    if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        return
    from prometheus_client import multiprocess

    multiprocess.mark_process_dead(worker.pid)
