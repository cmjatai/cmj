# Funções comuns dos scripts da produção simulada. Use com: source _comum.sh
set -euo pipefail

PRODSIM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DOCKER_DIR="$(dirname "$PRODSIM_DIR")"

# shellcheck disable=SC1091
set -a; source "$PRODSIM_DIR/compose.env"; set +a

prodsim_compose() {
    docker compose \
        -f "$DOCKER_DIR/docker-compose-dev-mode-prod.yaml" \
        --env-file "$PRODSIM_DIR/compose.env" \
        "$@"
}

# Os scripts só falam com a simulação: qualquer alvo fora de localhost é recusado.
exige_localhost() {
    local url="$1"
    local host
    host="$(printf '%s' "$url" | sed -E 's#^[a-z]+://##; s#[/:].*$##')"
    case "$host" in
        localhost|127.0.0.1) ;;
        *) echo "Recusado: $url não é localhost. Estes scripts nunca acessam a produção." >&2; exit 2 ;;
    esac
}

container_rodando() {
    [ "$(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null || true)" = "true" ]
}

# Arquivos criados com sudo ficam com o dono de quem chamou o sudo.
devolve_ao_usuario() {
    if [ -n "${SUDO_USER:-}" ]; then
        chown -R "$SUDO_USER": "$@"
    fi
}

# Espera até ESPERA segundos o /ready/ responder 200, como o deploy.sh. O start.sh só sobe o
# nginx do container depois do migrate, do Solr e do Celery, e o gunicorn demora mais que ele:
# um arquivo estático responde antes de a aplicação atender.
# Uso: espera_aplicacao <endereço do front> <container cujo log consultar>
espera_aplicacao() {
    local base="$1" app="$2" espera="${ESPERA:-300}" inicio=$SECONDS
    until [[ "$(curl -sk -o /dev/null -w '%{http_code}' --max-time 30 "$base/ready/")" == "200" ]]; do
        if (( SECONDS - inicio >= espera )); then
            echo "A aplicação não respondeu em ${espera}s. Veja: sudo docker logs --tail 50 $app" >&2
            exit 1
        fi
        echo "  aguardando a aplicação subir ($(( SECONDS - inicio ))s)..."
        sleep 5
    done
}
