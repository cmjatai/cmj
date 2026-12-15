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

    ZK_EMBEDDED=""
    if [ "${IS_ZK_EMBEDDED-False}" == "True" ] || [ "${IS_ZK_EMBEDDED-False}" == "true" ]; then
        ZK_EMBEDDED="--embedded_zk"
        echo "Assuming embedded ZooKeeper instalation..."
    fi

    # O SOLR_URL vai aos dois scripts pelo ambiente: como argumento, a senha apareceria na
    # lista de processos. Endereço que não serve para gravar a senha no ZooKeeper embutido
    # encerra a subida antes da espera.
    if ! SOLR_URL="$SOLR_URL" python3 solr_cli.py --conferir $ZK_EMBEDDED && [ -n "$ZK_EMBEDDED" ]; then
        echo "❌ SOLR_URL recusado: subida encerrada." >&2
        exit 1
    fi

    SOLR_URL="$SOLR_URL" /bin/bash wait-for-solr.sh
    CHECK_SOLR_RETURN=$?

    if [ $CHECK_SOLR_RETURN == 1 ]; then
        echo "Connecting to Solr..."

        SOLR_URL="$SOLR_URL" python3 solr_cli.py -c $SOLR_COLLECTIONS -s $NUM_SHARDS -rf $RF -ms $MAX_SHARDS_PER_NODE $ZK_EMBEDDED
        SOLR_CLI_RETURN=$?

        # Sem o security.json, o Solr com ZooKeeper embutido fica sem senha: a subida para.
        # Código 3 é falha nas coleções, depois da senha gravada: a subida segue.
        if [ $SOLR_CLI_RETURN != 0 ] && [ $SOLR_CLI_RETURN != 3 ] && [ -n "$ZK_EMBEDDED" ]; then
            echo "❌ solr_cli.py falhou (código $SOLR_CLI_RETURN): subida encerrada." >&2
            exit 1
        fi
    else
        echo "Solr is offline, not possible to connect."
    fi

else
    echo "Solr support is not initialized."
fi

# Nós do Celery: quais são, com que filas e quantos processos, em start_celery.sh
# (docs/specs/infra/celery.md). O deploy.sh usa o mesmo script para religar nós.
/bin/bash start_celery.sh

celery -A cmj beat -l INFO --scheduler django_celery_beat.schedulers:DatabaseScheduler &

#celery multi start 1 -A cmj -l INFO -Q:1 celery -c:1 1 --hostname=cmjredis --pidfile=./logs/celery/%n.pid --logfile=./logs/celery/%n%I.log

# Faixas de rede que alcançam o arq e a auditoria (docs/specs/infra/arq-rede-interna.md).
# Se falhar, as rotas ficam fechadas e o portal sobe assim mesmo.
python3 cmj/core/services/s_arq_rede_interna.py

/bin/sh start_daphne.sh &
/bin/sh start_gunicorn.sh &
/usr/sbin/nginx -g "daemon off;"
