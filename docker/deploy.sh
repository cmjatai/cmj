#!/usr/bin/env bash
# Deploy blue/green do PortalCMJ. Rode da raiz do projeto, depois do git pull:
#   sudo docker/deploy.sh                  # troca de cor (rotina)
#   sudo docker/deploy.sh --monitoramento  # também recria Prometheus, Grafana e exporters
#
# Sobe a cor parada, espera o /ready/, troca o upstream do nginx do host e para a
# outra. Documentação: docs/backend/monitoramento.md.
#
# Lê do docker/.env do servidor (não versionado):
#   DEPLOY_UPSTREAM_CONF        arquivo do upstream no nginx do host (obrigatório)
#   DEPLOY_MEMORIA_MINIMA_GIB   memória disponível exigida antes de subir a cor nova (padrão 6)
set -euo pipefail

ENV_FILE="docker/.env"
COMPOSE="docker compose -f docker/docker-compose.yaml --env-file $ENV_FILE"
ESPERA=300          # segundos para a cor nova responder (migrate + Solr + Celery)
DRENAGEM=30         # segundos para as conexões da cor antiga terminarem
MONITORAMENTO=(prometheus grafana node-exporter cadvisor postgres-exporter redis-exporter
               celery-exporter nginx-exporter-blue nginx-exporter-green solr-exporter)

ATUALIZA_MONITORAMENTO=0
case "${1:-}" in
    "") ;;
    --monitoramento) ATUALIZA_MONITORAMENTO=1 ;;
    *) echo "Opção desconhecida: $1" >&2; exit 2 ;;
esac

# Valor de uma variável do docker/.env, sem executar o arquivo
le_env() {
    { grep -E "^$1=" "$ENV_FILE" || true; } | tail -n 1 | cut -d= -f2- | sed -E 's/^["'\'']//; s/["'\'']$//'
}

# 0. Pré-requisitos
[ -f docker/docker-compose.yaml ] || { echo "❌ Rode da raiz do projeto."; exit 1; }
[ -f "$ENV_FILE" ] || { echo "❌ Falta $ENV_FILE (modelo em docker/.env.example)."; exit 1; }
$COMPOSE config -q || { echo "❌ docker/docker-compose.yaml inválido ou $ENV_FILE incompleto."; exit 1; }

UPSTREAM_CONF="$(le_env DEPLOY_UPSTREAM_CONF)"
[ -n "$UPSTREAM_CONF" ] || { echo "❌ Defina DEPLOY_UPSTREAM_CONF no $ENV_FILE."; exit 1; }
[ -f "$UPSTREAM_CONF" ] || { echo "❌ $UPSTREAM_CONF não existe."; exit 1; }
MEMORIA_MINIMA_GIB="$(le_env DEPLOY_MEMORIA_MINIMA_GIB)"
MEMORIA_MINIMA_GIB="${MEMORIA_MINIMA_GIB:-6}"

# Identifica quem está ativo
if grep -q "127.0.0.1:8001" "$UPSTREAM_CONF"; then
    ACTIVE_COLOR="blue";  TARGET_COLOR="green"; TARGET_PORT="8002"
else
    ACTIVE_COLOR="green"; TARGET_COLOR="blue";  TARGET_PORT="8001"
fi

echo "🟢 Ativo no momento: cmj-$ACTIVE_COLOR"
echo "🚀 Fazendo build e subindo: cmj-$TARGET_COLOR na porta $TARGET_PORT"

PORTALCMJ_VERSION=$(python3 cmj/core/services/s_versao.py) || exit 1
export PORTALCMJ_VERSION

# 1. Build da cor nova (não afeta a que está no ar)
$COMPOSE build "cmj-$TARGET_COLOR"

# 2. As duas cores ficam no ar juntas até a troca: a nova precisa caber na memória.
#    Sem folga, a RAM e a swap se esgotam e o servidor para de responder (SSH incluído).
DISPONIVEL_KB=$(awk '$1 == "MemAvailable:" {print $2}' /proc/meminfo)
DISPONIVEL_GIB=$((DISPONIVEL_KB / 1024 / 1024))
if [ "$DISPONIVEL_GIB" -lt "$MEMORIA_MINIMA_GIB" ]; then
    echo "❌ Memória disponível: ${DISPONIVEL_GIB} GiB; o deploy exige ${MEMORIA_MINIMA_GIB} GiB."
    echo "   Nada foi alterado. Veja quem ocupa a memória com: docker stats --no-stream"
    echo "   Reiniciar a cor ativa (docker restart cmj-$ACTIVE_COLOR) libera memória, mas deixa"
    echo "   o portal fora do ar enquanto ela sobe: faça fora do horário de uso."
    exit 1
fi
echo "🧮 Memória disponível: ${DISPONIVEL_GIB} GiB (mínimo ${MEMORIA_MINIMA_GIB} GiB)"

# 3. Sobe o container novo, sem recriar Postgres, Redis e Solr (--no-deps)
$COMPOSE up -d --no-deps --force-recreate "cmj-$TARGET_COLOR"

# 4. Espera a cor nova: /ready/ confere banco, cache e broker do Celery (o host acessa pela rede privada do docker)
echo "⏳ Verificando se cmj-$TARGET_COLOR responde na porta $TARGET_PORT (até ${ESPERA}s)..."
READY=0
for ((i = 0; i < ESPERA; i += 5)); do
    if curl -s -f "http://127.0.0.1:$TARGET_PORT/ready/?fmt=txt" > /dev/null; then
        READY=1
        break
    fi
    echo -n "."
    sleep 5
done

if [ "$READY" != "1" ]; then
    echo -e "\n❌ Erro: cmj-$TARGET_COLOR não respondeu. Abortando deploy sem afetar produção."
    echo "   Log: docker logs --tail 80 cmj-$TARGET_COLOR"
    $COMPOSE stop "cmj-$TARGET_COLOR"
    exit 1
fi
echo -e "\n✅ cmj-$TARGET_COLOR está saudável!"

# 5. Limpa só o cache do Django (chaves ":1:*"). O mesmo Redis guarda a fila do
#    Celery e o canal do WebSocket, que um flushall apagaria.
echo "🧹 Limpando o cache do Django no Redis..."
docker exec cmjredis sh -c "redis-cli --scan --pattern ':1:*' | xargs -r -n 500 redis-cli del > /dev/null"

# 6. Troca a porta no upstream do nginx do host e recarrega sem derrubar conexões
sed -i "s/127.0.0.1:[0-9]*/127.0.0.1:$TARGET_PORT/" "$UPSTREAM_CONF"
nginx -t && nginx -s reload
echo "🔀 Tráfego redirecionado para cmj-$TARGET_COLOR!"

# 7. Dá tempo para as requisições em andamento na cor antiga terminarem e a para.
#    unless-stopped: parada aqui, ela não volta quando o servidor for religado,
#    mesmo que o container tenha sido criado com outra política.
echo "⏳ Drenando cmj-$ACTIVE_COLOR por ${DRENAGEM}s..."
sleep "$DRENAGEM"
echo "🛑 Parando versão anterior: cmj-$ACTIVE_COLOR"
$COMPOSE stop -t 30 "cmj-$ACTIVE_COLOR"
docker update --restart unless-stopped "cmj-$ACTIVE_COLOR" > /dev/null

# 8. Monitoramento (só quando pedido: mudou prometheus.yml, dashboards ou versões)
if [ "$ATUALIZA_MONITORAMENTO" = 1 ]; then
    echo "📈 Atualizando o monitoramento..."
    $COMPOSE pull "${MONITORAMENTO[@]}"
    $COMPOSE up -d --no-deps --force-recreate "${MONITORAMENTO[@]}"
fi

echo "🎉 Deploy Blue/Green concluído sem downtime!"
