#!/usr/bin/env bash

SSHFS_EXEC="$(ps -e -o comm)"

if [[ ! $SSHFS_EXEC =~ "sshfs" ]]; then
   # Origem da mídia (usuario@servidor:/pasta): fica no ambiente de quem roda, fora do repositório
   : "${CMJ_MIDIA_REMOTA:?defina CMJ_MIDIA_REMOTA=usuario@servidor:/pasta}"
   echo "Chamando SSHFS"
   sshfs -o allow_other "$CMJ_MIDIA_REMOTA" /mnt/volumes/cmj_media
fi
echo "Executando Compose DEV"
sudo UID="$(id -u)" GID="$(id -g)" docker compose -f docker/docker-compose-dev-mode-prod.yaml up --build -d
