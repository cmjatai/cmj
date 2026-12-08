#!/usr/bin/env bash

echo -e "\033[38;2;255;255;0;2m\033[1m====> StartPRD...\033[0m"

/bin/bash wait-for-pg.sh "postgresql://cmj_dt1:cmj_dt1@cmjdb18:5432/cmj"

yes yes | python3 manage.py migrate

## SOLR
USE_SOLR="${USE_SOLR:=False}"
SOLR_URL="${SOLR_URL:=http://localhost:8983}"
SOLR_COLLECTIONS="${SOLR_COLLECTIONS:=portalcmj_cmj}"
NUM_SHARDS=${NUM_SHARDS:=1}
RF=${RF:=1}
MAX_SHARDS_PER_NODE=${MAX_SHARDS_PER_NODE:=1}
IS_ZK_EMBEDDED="${IS_ZK_EMBEDDED:=False}"
# URL do Solr para o log, sem a senha (http://usuario:***@host:porta)
SOLR_URL_LOG=$(printf '%s' "$SOLR_URL" | sed -E 's#(://[^:/@]+):[^@]*@#\1:***@#')

if [ "${USE_SOLR-False}" == "True" ] || [ "${USE_SOLR-False}" == "true" ]; then

    echo "Solr configurations"
    echo "==================="
    echo "URL: $SOLR_URL_LOG"
    echo "COLLECTION: $SOLR_COLLECTIONS"
    echo "NUM_SHARDS: $NUM_SHARDS"
    echo "REPLICATION FACTOR: $RF"
    echo "MAX SHARDS PER NODE: $MAX_SHARDS_PER_NODE"
    echo "ASSUME ZK EMBEDDED: $IS_ZK_EMBEDDED"
    echo "========================================="

    echo "running Solr script"
    /bin/bash wait-for-solr.sh $SOLR_URL
    CHECK_SOLR_RETURN=$?

    if [ $CHECK_SOLR_RETURN == 1 ]; then
        echo "Connecting to Solr..."

        if [ "${IS_ZK_EMBEDDED-False}" == "True" ] || [ "${IS_ZK_EMBEDDED-False}" == "true" ]; then
            ZK_EMBEDDED="--embedded_zk"
            echo "Assuming embedded ZooKeeper instalation..."
        fi

        python3 solr_cli.py -u $SOLR_URL -c $SOLR_COLLECTIONS -s $NUM_SHARDS -rf $RF -ms $MAX_SHARDS_PER_NODE $ZK_EMBEDDED
    else
        echo "Solr is offline, not possible to connect."
    fi

else
    echo "Solr support is not initialized."
fi

rm /var/cmjatai/cmj/logs/celery/*.pid
# Seis nós, cada um com o Django carregado no pai e nos filhos:
#   tempo_real  cq_painelset           tarefa do painel a cada segundo, isolada
#   geral       celery, cq_core        tarefas curtas, com picos de fila (signed_files_extraction)
#   longas      cq_videos, cq_cms      tarefas de dezenas de segundos a minutos
#   base        cq_base                emendas da LOA e coletas, sem esperar vídeos nem o cms
#   ia          cq_ia                  similaridade entre matérias, com chamadas de IA (GENIA-SIM-010)
#   ocr         cq_arq                 cada OCR já usa de 4 a 8 núcleos (-j do ocrmypdf)
# O longas atende o cq_cms (migrador e miniaturas do cms), sem nó próprio: a trava do
# migrador é do PostgreSQL e não depende de processo único (CMS-OPE-075).
# O nome de cada nó repete o nome depois do @: o celery-exporter guarda só essa parte no
# rótulo hostname, e sem ela os nós apareceriam como um só no alerta de worker fora.
# O -c de cada nó vai com :nome. Um -c sem :nome vale para todos, e o último ganha.
# --max-memory-per-child (KiB): o filho que passar de 768 MiB ao fim de uma tarefa é
# substituído, para que a memória não cresça até a próxima subida do container.
celery multi start tempo_real@tempo_real.cmjredis geral@geral.cmjredis \
    longas@longas.cmjredis base@base.cmjredis ia@ia.cmjredis ocr@ocr.cmjredis \
    -A cmj -l INFO \
    -Q:tempo_real cq_painelset -c:tempo_real 2 \
    -Q:geral celery,cq_core -c:geral 6 \
    -Q:longas cq_videos,cq_cms -c:longas 4 \
    -Q:base cq_base -c:base 4 \
    -Q:ia cq_ia -c:ia 2 \
    -Q:ocr cq_arq -c:ocr 2 \
    --max-memory-per-child=786432 \
    --pidfile=./logs/celery/%n.pid \
    --logfile=./logs/celery/%n%I.log

celery -A cmj beat -l INFO --scheduler django_celery_beat.schedulers:DatabaseScheduler &

#celery multi start 1 -A cmj -l INFO -Q:1 celery -c:1 1 --hostname=cmjredis --pidfile=./logs/celery/%n.pid --logfile=./logs/celery/%n%I.log

/bin/sh start_daphne.sh &
/bin/sh start_gunicorn.sh &
/usr/sbin/nginx -g "daemon off;"
