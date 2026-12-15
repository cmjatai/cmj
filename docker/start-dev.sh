#!/usr/bin/env bash

echo -e "\033[38;2;255;255;0;2m\033[1m====> StartDEV...\033[0m"
echo "${UID}:${GID}"
#/bin/bash docker/wait-for-pg.sh "postgresql://cmj:cmj@cmjdb18:5432/cmj"
#yes yes | python3 manage.py migrate

## SOLR
USE_SOLR="${USE_SOLR:=False}"
SOLR_URL="${SOLR_URL:=http://solr:solr@cmjsolr:8983}"
SOLR_COLLECTIONS="${SOLR_COLLECTIONS:=portalcmj_cmj}"
NUM_SHARDS=${NUM_SHARDS:=1}
RF=${RF:=1}
MAX_SHARDS_PER_NODE=${MAX_SHARDS_PER_NODE:=1}
IS_ZK_EMBEDDED="${IS_ZK_EMBEDDED:=False}"
# URL do Solr para o log, sem a senha (http://usuario:***@host:porta)
SOLR_URL_LOG=$(printf '%s' "$SOLR_URL" | sed -E 's#^([A-Za-z]+://[^:/@]*):.*@([^@]*)$#\1:***@\2#; t; /^[A-Za-z]+:\/\/[^:@]+(:[0-9]+)?\/?$/b; s#.*#(endereço fora do formato)#')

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
    # Pelo ambiente: como argumento, a senha apareceria na lista de processos.
    SOLR_URL="$SOLR_URL" /bin/bash docker/wait-for-solr.sh
    CHECK_SOLR_RETURN=$?

    if [ $CHECK_SOLR_RETURN == 1 ]; then
        echo "Connecting to Solr..."

        if [ "${IS_ZK_EMBEDDED-False}" == "True" ] || [ "${IS_ZK_EMBEDDED-False}" == "true" ]; then
            ZK_EMBEDDED="--embedded_zk"
            echo "Assuming embedded ZooKeeper instalation..."
        fi

        SOLR_URL="$SOLR_URL" python3 docker/solr_cli.py -c $SOLR_COLLECTIONS -s $NUM_SHARDS -rf $RF -ms $MAX_SHARDS_PER_NODE $ZK_EMBEDDED

    else
        echo "Solr is offline, not possible to connect."
    fi

else
    echo "Solr support is not initialized."
fi


rm /var/cmjatai/cmj/logs/celery/*.pid
celery multi start 8 -A cmj -l INFO \
    -Q:1 cq_arq \
    -Q:2 cq_core \
    -Q:3 cq_videos \
    -Q:4 cq_base \
    -Q:5 cq_painelset \
    -Q:6 celery -c 2 \
    -Q:7 cq_cms -c 1 \
    -Q:8 cq_ia \
    --hostname=cmjredis \
    --loglevel=DEBUG \
    --pidfile=./logs/celery/%n.pid \
    --logfile=./logs/celery/%n%I.log

celery -A cmj beat -l INFO --scheduler django_celery_beat.schedulers:DatabaseScheduler &
sleep 5
yes yes | python3 manage.py runserver 0.0.0.0:9000
