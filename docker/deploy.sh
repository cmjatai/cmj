#!/usr/bin/env bash
# Deploy blue/green do PortalCMJ. Rode da raiz do projeto, depois do git pull:
#   sudo docker/deploy.sh                  # troca de cor (rotina)
#   sudo docker/deploy.sh --monitoramento  # também recria Prometheus, Grafana e exporters
#
# Para os nós pesados do Celery da cor ativa, sobe a cor parada, espera o /ready/, troca
# o upstream do nginx do host e para a outra. Se a cor nova não sobe, religa os nós.
# Documentação: docs/backend/monitoramento.md e docs/specs/infra/celery.md (INFRA-CEL-006).
#
# Lê do docker/.env do servidor (não versionado):
#   DEPLOY_UPSTREAM_CONF        arquivo do upstream no nginx do host (obrigatório)
#   DEPLOY_MEMORIA_MINIMA_GIB   memória disponível exigida antes de subir a cor nova (padrão 10)
set -euo pipefail

ENV_FILE="${DEPLOY_ENV_FILE:-docker/.env}"
COMPOSE="docker compose -f docker/docker-compose.yaml --env-file $ENV_FILE"
ESPERA=300          # segundos para a cor nova responder (migrate + Solr + Celery)
DRENAGEM=30         # segundos para as conexões da cor antiga terminarem
PARADA_DOS_NOS=120  # segundos para os nós pesados da cor antiga terminarem as tarefas em curso
CARGA_DOS_NOS=30    # segundos para os nós religados carregarem o Django antes da conferência
MEMINFO="${DEPLOY_MEMINFO:-/proc/meminfo}"
DIR_NA_COR=/var/cmjatai/cmj
# Nós do Celery que o deploy para na cor antiga antes de subir a nova (INFRA-CEL-006): todos
# os de docker/start_celery.sh menos o tempo_real, que segue com o beat até a cor parar,
# para o painel da sessão não ficar sem atualização.
NOS_PESADOS=(geral longas base ia ocr)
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

# Quantos processos dos nós pesados a cor ainda tem (pela linha de comando: -n <nó>@)
nos_pesados_no_ar() {
    local padrao
    padrao="-n ($(IFS='|'; echo "${NOS_PESADOS[*]}"))@"
    docker top "$1" -eo pid,args 2> /dev/null | grep -cE -- "$padrao" || true
}

# PIDs dos processos dos nós pesados na cor, separados por espaço
pids_dos_nos_pesados() {
    local padrao
    padrao="-n ($(IFS='|'; echo "${NOS_PESADOS[*]}"))@"
    { docker top "$1" -eo pid,args 2> /dev/null || true; } \
        | awk -v padrao="$padrao" 'NR > 1 && $0 ~ padrao {print $1}' | tr '\n' ' '
}

# Nós pesados sem processo na cor, separados por espaço (vazio se estão todos). Os PIDs
# do segundo argumento, de antes da religada, não contam. Sai com 2 se o docker top falha.
nos_pesados_fora() {
    local processos no fora=()
    processos=$(docker top "$1" -eo pid,args 2> /dev/null) || return 2
    processos=$(awk -v antigos=" $2 " 'NR > 1 && index(antigos, " " $1 " ") == 0' <<< "$processos")
    for no in "${NOS_PESADOS[@]}"; do
        grep -qE -- "-n $no@" <<< "$processos" || fora+=("$no")
    done
    echo "${fora[*]}"
}

# Parada limpa: cada nó termina as tarefas em curso e sai; o que está na fila espera no
# Redis pela cor nova. Só a cor ativa tem esses nomes de nó neste momento.
para_nos_pesados() {
    local cor="cmj-$ACTIVE_COLOR" destinos="" no restam=0
    for no in "${NOS_PESADOS[@]}"; do
        destinos+="$no@$no.cmjredis,"
    done
    echo "⏸️  Parando os nós pesados do Celery de $cor: ${NOS_PESADOS[*]}"
    NOS_PARADOS=1
    docker exec -w "$DIR_NA_COR" "$cor" celery -A cmj control shutdown \
        -d "${destinos%,}" --timeout 10 > /dev/null 2>&1 || true
    for ((i = 0; i < PARADA_DOS_NOS; i += 5)); do
        restam=$(nos_pesados_no_ar "$cor")
        [ "$restam" = 0 ] && break
        sleep 5
    done
    if [ "$restam" != 0 ]; then
        echo "⚠️  $restam processo(s) ainda terminam tarefas longas em $cor; saem ao concluir."
    fi
}

# Religa na cor antiga os nós que o deploy parou. A imagem anterior a este script não tem
# o start_celery.sh: nesse caso ele é copiado do repositório.
# O celery multi devolve 0 mesmo quando um nó morre ao carregar o Django: a religada só
# vale com cada nó com processo novo depois da carga. O processo que ainda termina tarefa
# longa desde a parada não conta (INFRA-CEL-008).
religa_nos_pesados() {
    local cor="cmj-$ACTIVE_COLOR" antigos fora
    docker exec "$cor" test -f "$DIR_NA_COR/start_celery.sh" \
        || docker cp docker/start_celery.sh "$cor:$DIR_NA_COR/start_celery.sh"
    antigos=$(pids_dos_nos_pesados "$cor")
    docker exec -w "$DIR_NA_COR" "$cor" /bin/bash start_celery.sh "${NOS_PESADOS[@]}" || return 1
    sleep "$CARGA_DOS_NOS"
    if ! fora=$(nos_pesados_fora "$cor" "$antigos"); then
        echo "⚠️  Não consegui conferir os nós religados em $cor. Confira com: docker top $cor"
        return 0
    fi
    if [ -n "$fora" ]; then
        echo "❌ Nós do Celery que não voltaram em $cor: $fora"
        return 1
    fi
    echo "✅ Nós do Celery religados em $cor: ${NOS_PESADOS[*]}"
}

# Deploy abortado depois de a cor nova subir. O migrate dela mexe nas permissões dos grupos
# da que segue no ar.
para_a_cor_nova() {
    echo "   Se a cor nova chegou a migrar, refaça as permissões dos grupos da que está no ar:"
    echo "   docker exec -w $DIR_NA_COR cmj-$ACTIVE_COLOR python3 manage.py migrate"
    $COMPOSE stop "cmj-$TARGET_COLOR"
}

# Qualquer saída antes da troca do tráfego devolve os nós à cor que segue em produção
NOS_PARADOS=0
TROCOU=0
ao_sair() {
    if [ "$NOS_PARADOS" = 1 ] && [ "$TROCOU" = 0 ]; then
        echo "↩️  Religando os nós do Celery de cmj-$ACTIVE_COLOR..."
        religa_nos_pesados || {
            echo "❌ Não consegui religar os nós. Rode: docker restart cmj-$ACTIVE_COLOR"
            echo "   (o portal fica fora do ar enquanto a cor sobe)."
        }
    fi
}
trap ao_sair EXIT

# 0. Pré-requisitos
[ -f docker/docker-compose.yaml ] || { echo "❌ Rode da raiz do projeto."; exit 1; }
[ -f "$ENV_FILE" ] || { echo "❌ Falta $ENV_FILE (modelo em docker/.env.example)."; exit 1; }
$COMPOSE config -q || { echo "❌ docker/docker-compose.yaml inválido ou $ENV_FILE incompleto."; exit 1; }

UPSTREAM_CONF="$(le_env DEPLOY_UPSTREAM_CONF)"
[ -n "$UPSTREAM_CONF" ] || { echo "❌ Defina DEPLOY_UPSTREAM_CONF no $ENV_FILE."; exit 1; }
[ -f "$UPSTREAM_CONF" ] || { echo "❌ $UPSTREAM_CONF não existe."; exit 1; }
MEMORIA_MINIMA_GIB="$(le_env DEPLOY_MEMORIA_MINIMA_GIB)"
MEMORIA_MINIMA_GIB="${MEMORIA_MINIMA_GIB:-10}"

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
#    Os nós pesados do Celery da cor antiga param antes: são mais da metade da memória
#    dela, e a cor nova consome as filas assim que sobe.
para_nos_pesados
DISPONIVEL_KB=$(awk '$1 == "MemAvailable:" {print $2}' "$MEMINFO")
DISPONIVEL_GIB=$((DISPONIVEL_KB / 1024 / 1024))
if [ "$DISPONIVEL_GIB" -lt "$MEMORIA_MINIMA_GIB" ]; then
    echo "❌ Memória disponível: ${DISPONIVEL_GIB} GiB; o deploy exige ${MEMORIA_MINIMA_GIB} GiB."
    echo "   A cor nova não subiu. Veja quem ocupa a memória com: docker stats --no-stream"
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
    echo -e "\n❌ Erro: cmj-$TARGET_COLOR não respondeu. Deploy abortado: cmj-$ACTIVE_COLOR segue no ar."
    echo "   Log: docker logs --tail 80 cmj-$TARGET_COLOR"
    para_a_cor_nova
    exit 1
fi
echo -e "\n✅ cmj-$TARGET_COLOR está saudável!"

# 5. Limpa só o cache do Django (chaves ":1:*"). O mesmo Redis guarda a fila do
#    Celery e o canal do WebSocket, que um flushall apagaria.
echo "🧹 Limpando o cache do Django no Redis..."
docker exec cmjredis sh -c "redis-cli --scan --pattern ':1:*' | xargs -r -n 500 redis-cli del > /dev/null"

# 6. Troca a porta no upstream do nginx do host e recarrega sem derrubar conexões
# Sem o reload, o nginx no ar segue na cor antiga: o arquivo volta ao que era, a cor nova
# para e o trap religa os nós. O teste fica num if porque o set -e não encerra o script
# quando falha um comando que não é o último de uma lista "&&" (INFRA-CEL-017).
UPSTREAM_ANTIGO=$(mktemp)
cp "$UPSTREAM_CONF" "$UPSTREAM_ANTIGO"
sed -i "s/127.0.0.1:[0-9]*/127.0.0.1:$TARGET_PORT/" "$UPSTREAM_CONF"
if ! { nginx -t && nginx -s reload; }; then
    cat "$UPSTREAM_ANTIGO" > "$UPSTREAM_CONF"
    rm -f "$UPSTREAM_ANTIGO"
    echo "❌ Erro: o nginx do host não recarregou. Deploy abortado: cmj-$ACTIVE_COLOR segue no ar."
    echo "   $UPSTREAM_CONF voltou ao que era. Veja o motivo com: nginx -t"
    para_a_cor_nova
    exit 1
fi
rm -f "$UPSTREAM_ANTIGO"
TROCOU=1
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
