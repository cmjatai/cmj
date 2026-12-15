#!/usr/bin/env bash
# Gera o certificado autoassinado do nginx da frente, para o nome e o IP do compose.env
# (certs/ é ignorado pelo git). Uso: docker/arq/gen-cert.sh [--force]
source "$(dirname "$0")/_comum.sh"

mkdir -p "$ARQ_DIR/certs"
if [ -f "$ARQ_DIR/certs/arq.crt" ] && [ "${1:-}" != "--force" ]; then
    echo "Certificado já existe em $ARQ_DIR/certs (use --force para gerar outro)."
    exit 0
fi

# O nome só entra como DNS se não for um IP
NOMES="IP:$ARQ_IP"
if [[ ! "$ARQ_NOME" =~ ^[0-9.]+$ ]] && [[ "$ARQ_NOME" != *:* ]]; then
    NOMES="DNS:$ARQ_NOME,$NOMES"
fi

openssl req -x509 -nodes -newkey rsa:2048 -days 825 \
    -keyout "$ARQ_DIR/certs/arq.key" \
    -out "$ARQ_DIR/certs/arq.crt" \
    -subj "/CN=$ARQ_NOME" \
    -addext "subjectAltName=$NOMES" 2>/dev/null
chmod 644 "$ARQ_DIR/certs/arq.crt" "$ARQ_DIR/certs/arq.key"
devolve_ao_usuario "$ARQ_DIR/certs"
echo "Certificado gerado em $ARQ_DIR/certs ($NOMES)."
