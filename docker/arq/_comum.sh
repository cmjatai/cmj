# Funções comuns dos scripts do servidor do arq. Use com: source _comum.sh
set -euo pipefail

ARQ_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DOCKER_DIR="$(dirname "$ARQ_DIR")"

# Arquivos criados com sudo ficam com o dono de quem chamou o sudo.
devolve_ao_usuario() {
    if [ -n "${SUDO_USER:-}" ]; then
        chown -R "$SUDO_USER": "$@"
    fi
}

if [ ! -f "$ARQ_DIR/compose.env" ]; then
    cp "$ARQ_DIR/compose.env.example" "$ARQ_DIR/compose.env"
    devolve_ao_usuario "$ARQ_DIR/compose.env"
    echo "Criado $ARQ_DIR/compose.env a partir do exemplo." >&2
    echo "Preencha o nome, o IP e a faixa da rede interna e rode de novo." >&2
    exit 2
fi

# shellcheck disable=SC1091
set -a; source "$ARQ_DIR/compose.env"; set +a

: "${ARQ_NOME:?falta ARQ_NOME em docker/arq/compose.env}"
: "${ARQ_IP:?falta ARQ_IP em docker/arq/compose.env}"
ARQ_HTTPS_PORT="${ARQ_HTTPS_PORT:-443}"

# ":8443" quando a porta não é a do https; vazio na 443
ARQ_PORTA_NA_URL=""
[ "$ARQ_HTTPS_PORT" = 443 ] || ARQ_PORTA_NA_URL=":$ARQ_HTTPS_PORT"
export ARQ_PORTA_NA_URL

arq_compose() {
    docker compose \
        -f "$DOCKER_DIR/docker-compose-arq.yaml" \
        --env-file "$ARQ_DIR/compose.env" \
        "$@"
}
