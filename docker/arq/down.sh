#!/usr/bin/env bash
# Para o servidor do arq. Os volumes (banco, mídia, Solr) ficam. Uso: sudo docker/arq/down.sh
source "$(dirname "$0")/_comum.sh"

arq_compose down
