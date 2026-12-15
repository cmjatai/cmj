#!/usr/bin/env bash

# A URL do Solr vem da variável SOLR_URL ou, sem senha, do primeiro argumento, i.e.,
# bash wait-for-solr.sh http://localhost:8983

SOLR_URL=${1:-$SOLR_URL}
# URL do Solr para o log, sem a senha (http://usuario:***@host:porta)
SOLR_URL_LOG=$(printf '%s' "$SOLR_URL" | sed -E 's#^([A-Za-z]+://[^:/@]*):.*@([^@]*)$#\1:***@\2#; t; /^[A-Za-z]+:\/\/[^:@]+(:[0-9]+)?\/?$/b; s#.*#(endereço fora do formato)#')

RETRY_COUNT=0
RETRY_LIMIT=60 # wait until 1 min

echo "Waiting for Solr connection at $SOLR_URL_LOG ..."
while (( RETRY_COUNT < RETRY_LIMIT )); do
   echo "Attempt to connect to solr: $RETRY_COUNT of $RETRY_LIMIT"
   let RETRY_COUNT=RETRY_COUNT+1;
   echo "$SOLR_URL_LOG/solr/admin/collections?action=LIST"
   # A URL, que tem a senha, vai ao curl pela entrada padrão (-K -), e não como argumento,
   # visível na lista de processos. O printf é interno do bash.
   URL_ENTRE_ASPAS=${SOLR_URL//\\/\\\\}
   URL_ENTRE_ASPAS=${URL_ENTRE_ASPAS//\"/\\\"}
   RESULT=$(printf 'url = "%s/solr/admin/collections?action=LIST"\n' "$URL_ENTRE_ASPAS" \
      | curl -g -s -o /dev/null -I -w '%{http_code}' -K -)
   echo $RESULT
   if [ $RESULT == 200 ]; then
      echo "Solr server is up!"
      exit 1
   else
      sleep 1
   fi
done
echo "Solr connection failed."
exit 2