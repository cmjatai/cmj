#!/usr/bin/env bash

while true; do
    echo "Esperando Database Setup"
    # -w: sem senha na URL nem em PGPASSWORD, falha em vez de pedir (INFRA-CEL-014)
    COUNT_PG=`psql -w "$1" -c '\l \q' | grep cmj | wc -l`
    if ! [ "$COUNT_PG" -eq "0" ]; then
       break
    fi
    sleep 10
done
