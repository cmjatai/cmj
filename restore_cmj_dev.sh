#!/bin/bash
set -e

DB_BACKUP_FILE="${1:-backup_BD_PORTAL_CMJ_DEV.backup}"

docker cp "/tmp/${DB_BACKUP_FILE##*/}" cmjpostgres18:/tmp/.
docker exec cmjpostgres18 psql -U cmj -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS cmj WITH (FORCE);"
docker exec cmjpostgres18 psql -U cmj -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE cmj WITH OWNER = cmj ENCODING = 'UTF8' CONNECTION LIMIT = -1;"
docker exec cmjpostgres18 pg_restore --verbose -U cmj -d cmj "/tmp/${DB_BACKUP_FILE##*/}"