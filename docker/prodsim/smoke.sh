#!/usr/bin/env bash
# Verificações da produção simulada, sempre em localhost.
# Uso: sudo docker/prodsim/smoke.sh
source "$(dirname "$0")/_comum.sh"
set +e

BASE="https://localhost:${PRODSIM_HTTPS_PORT}"
PROM="http://127.0.0.1:${PROMETHEUS_PORT}"
GRAF="http://127.0.0.1:${GRAFANA_PORT}"
for u in "$BASE" "$PROM" "$GRAF"; do exige_localhost "$u"; done

# Cliente da internet simulado (ver X-Simula-IP-Cliente em nginx-front.conf).
IP_PUBLICO="200.150.10.20"

OK=0; FALHA=0
passa() { echo "  ok    $1"; OK=$((OK + 1)); }
falha() { echo "  FALHA $1"; FALHA=$((FALHA + 1)); }
status() { curl -sk -o /dev/null -w '%{http_code}' --max-time 30 "$@"; }
confere() { # descrição, esperado (regex), comando curl...
    local desc="$1" esperado="$2"; shift 2
    local s; s="$(status "$@")"
    if [[ "$s" =~ ^($esperado)$ ]]; then passa "$desc ($s)"; else falha "$desc: veio $s, esperado $esperado"; fi
}

# O start.sh só sobe o nginx do container depois do migrate, do Solr e do
# Celery: até lá o front responde 502. Espera até ESPERA segundos.
ESPERA="${ESPERA:-300}"
inicio=$SECONDS
until [[ "$(status "$BASE/robots.txt")" == "200" ]]; do
    if (( SECONDS - inicio >= ESPERA )); then
        echo "A aplicação não respondeu em ${ESPERA}s. Veja: sudo docker logs --tail 50 prodsim-cmj-blue"
        exit 1
    fi
    echo "  aguardando a aplicação subir ($(( SECONDS - inicio ))s)..."
    sleep 5
done

echo "Portal pelo nginx da frente ($BASE)"
confere "home" "200|30[12]" "$BASE/"
confere "http redireciona para https" "301" "http://localhost:${PRODSIM_HTTP_PORT}/"
confere "estático (robots.txt)" "200" "$BASE/robots.txt"
confere "API pública" "200" "$BASE/api/sessao/sessaoplenaria/?page_size=1"
confere "WebSocket /ws/sync/" "101" --http1.1 --max-time 3 \
    -H "Connection: Upgrade" -H "Upgrade: websocket" -H "Sec-WebSocket-Version: 13" \
    -H "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==" -H "Origin: $BASE" "$BASE/ws/sync/"
confere "parâmetro u cai no 444" "000" "$BASE/?u=teste"
confere "extensão .php cai no 444" "000" "$BASE/index.php"

echo "Endpoints restritos"
for p in metrics health/ ready/ version/ health ready version; do
    confere "/$p de IP público é negado" "403" -H "X-Simula-IP-Cliente: $IP_PUBLICO" "$BASE/$p"
    confere "/$p de IP público com X-Forwarded-For de loopback é negado" "403" \
        -H "X-Simula-IP-Cliente: $IP_PUBLICO" -H "X-Forwarded-For: 127.0.0.1" "$BASE/$p"
done
confere "/metrics da rede privada é liberado" "200" "$BASE/metrics"
confere "/health/ da rede privada responde" "200" "$BASE/health/"
confere "/version/ da rede privada responde" "200" "$BASE/version/"
confere "/nginx_status de IP público é negado" "403" -H "X-Simula-IP-Cliente: $IP_PUBLICO" "$BASE/nginx_status"

echo "Arq e auditoria só na rede interna (docs/specs/infra/arq-rede-interna.md)"
# Faixa fictícia de compose.env (bloco de documentação, RFC 5737) e um IP dentro dela
IP_INTERNO="198.51.100.7"
# Quem respondeu: "nginx 403" é a página de erro de um nginx; "app 302", a aplicação
quem_respondeu() {
    local corpo codigo
    corpo="$(curl -sk --path-as-is --max-time 30 -w '\n%{http_code}' "$@" | tr -d '\0')"
    codigo="${corpo##*$'\n'}"
    if grep -q '<center>nginx' <<< "$corpo"; then echo "nginx $codigo"; else echo "app $codigo"; fi
}
confere_origem() { # descrição, esperado (regex), argumentos do curl...
    local desc="$1" esperado="$2" r; shift 2
    r="$(quem_respondeu "$@")"
    if [[ "$r" =~ ^($esperado)$ ]]; then passa "$desc ($r)"; else falha "$desc: veio $r, esperado $esperado"; fi
}
DE_FORA=(-H "X-Simula-IP-Cliente: $IP_PUBLICO")
DE_DENTRO=(-H "X-Simula-IP-Cliente: $IP_INTERNO")

TELAS=(/arqadmin/classe /arqadmin/classe/1/delete "/arqadmin/pesquisa/?q=teste"
       /sistema/auditlog/ /django-admin/core/auditlog/)
API=(/api/arq/arqdoc/ /api/arq/arqdoc.json /api/arq/arqclasse/ /api/arq/arqdoc/1/arquivo/)
for p in "${TELAS[@]}" "${API[@]}" /%61rqadmin/classe //arqadmin/classe /api/arq/%61rqdoc/; do
    confere_origem "$p de fora é negado" "nginx 403" "${DE_FORA[@]}" "$BASE$p"
done
confere_origem "/arqadmin/classe de fora, com cabeçalhos de IP forjados, é negado" "nginx 403" \
    "${DE_FORA[@]}" -H "X-Real-IP: $IP_INTERNO" -H "X-Forwarded-For: $IP_INTERNO" "$BASE/arqadmin/classe"
confere_origem "/arqadmin/classe pelo gateway do docker é negado" "nginx 403" "$BASE/arqadmin/classe"
confere_origem "/api/arq/arqdoc/ pelo gateway do docker é negado" "nginx 403" "$BASE/api/arq/arqdoc/"

for p in "${TELAS[@]}"; do
    confere_origem "$p da faixa interna chega ao login" "app 302" "${DE_DENTRO[@]}" "$BASE$p"
done
for p in "${API[@]}"; do
    confere_origem "$p da faixa interna pede autenticação" "app 401" "${DE_DENTRO[@]}" "$BASE$p"
done

for p in /arqadmin/classe/1/delete/../../../../x /arqadmin/classe/1/delete%2f..%2f..%2f..%2f..%2fx \
         /api/arq/draft/../arqdoc/ /x/%2e%2e/arqadmin/classe; do
    confere_origem "$p é recusado" "nginx 400" "${DE_FORA[@]}" "$BASE$p"
done

# Os endereços de quando o Draft era do arq (docs/specs/draft/draft.md, ARQ-DFT-148)
for p in /api/arq/draft/ /api/arq/draftmidia/; do
    confere_origem "$p de fora é negado" "nginx 403" "${DE_FORA[@]}" "$BASE$p"
    confere_origem "$p da faixa interna não existe" "app 404" "${DE_DENTRO[@]}" "$BASE$p"
done
confere_origem "/api/draft/draft/ de fora pede autenticação" "app 401" "${DE_FORA[@]}" "$BASE/api/draft/draft/"
confere_origem "/api/draft/draftmidia/ de fora pede autenticação" "app 401" "${DE_FORA[@]}" "$BASE/api/draft/draftmidia/"
for p in /v6/draft /v6/arq/draft; do
    confere_origem "$p de fora abre" "app 200" "${DE_FORA[@]}" "$BASE$p"
done
for p in /sistema/ /sistema/usuario /django-admin/; do
    confere_origem "$p de fora chega ao login" "app 302" "${DE_FORA[@]}" "$BASE$p"
done
confere_origem ".. num parâmetro é aceito" "app 200" "${DE_FORA[@]}" "$BASE/login/?next=/a/../b"

for cor in blue green; do
    container_rodando "prodsim-cmj-$cor" || continue
    log_da_cor="$(docker logs "prodsim-cmj-$cor" 2>&1)"
    if grep -q '^ARQ_REDE_INTERNA: 1 faixa' <<< "$log_da_cor"; then
        passa "a subida da $cor registra a faixa no log"
    else
        falha "a subida da $cor não registrou a faixa: $(grep 'ARQ_REDE_INTERNA' <<< "$log_da_cor" | tail -n 1)"
    fi
done
recusa="$(docker exec -w /var/cmjatai/cmj/cmj/core/services prodsim-cmj-blue python3 -c '
from s_arq_rede_interna import FaixaRecusada, RedesDoContainer, RegraDeFaixa
redes = RedesDoContainer().ler()
try:
    print("aceita:", RegraDeFaixa(redes).conferir(str(redes[0])))
except FaixaRecusada as motivo:
    print("recusada:", motivo)
' 2>&1 | tail -n 1)"
if [[ "$recusa" == "recusada: cruza a rede"* ]]; then
    passa "faixa da rede do container é recusada"
else
    falha "faixa da rede do container: $recusa"
fi
echo "  -     $(docker exec prodsim-cmj-blue nginx -v 2>&1)"

echo "Métricas somadas entre os workers do gunicorn (modo multiprocess)"
soma() {
    curl -sk --max-time 30 "$BASE/metrics" \
        | awk '/^django_http_requests_total_by_transport_total\{/ {s += $2} END {printf "%d", s}'
}
anterior="$(soma)"; cresce=1
for _ in 1 2 3 4 5 6 7 8; do
    atual="$(soma)"
    [ "$atual" -ge "$anterior" ] || cresce=0
    anterior="$atual"
done
if [ "$cresce" = 1 ] && [ "$anterior" -gt 0 ]; then
    passa "contador não diminui entre coletas (total $anterior)"
else
    falha "contador oscilou entre coletas ou veio zerado (último $anterior)"
fi
# INFRA-ERR-005: o alerta de 5xx lê a contagem do primeiro middleware
respostas_200="$(curl -sk --max-time 30 "$BASE/metrics" \
    | awk '/^cmj_http_respostas_total\{status="200"\}/ {s += $2} END {printf "%d", s}')"
if [ "${respostas_200:-0}" -gt 0 ]; then
    passa "cmj_http_respostas_total no /metrics ($respostas_200 respostas 200)"
else
    falha "cmj_http_respostas_total ausente ou zerada no /metrics"
fi

echo "Log que o fail2ban leria (só respostas que não são 1xx, 2xx nem 3xx)"
indevidas="$(docker exec prodsim-front sh -c 'cat /var/log/nginx/front_error_requests.log 2>/dev/null' \
    | grep -cE '" [123][0-9]{2} ' || true)"
if [ "${indevidas:-0}" = 0 ]; then passa "nenhuma 1xx, 2xx ou 3xx no log de erros"; else falha "$indevidas linhas 1xx, 2xx ou 3xx no log de erros"; fi

echo "Monitoramento"
confere "Grafana /api/health" "200" "$GRAF/api/health"
confere "Prometheus pronto" "200" "$PROM/-/ready"
GREEN=0; container_rodando prodsim-cmj-green && GREEN=1
ALVOS="$(curl -s --max-time 10 "$PROM/api/v1/targets?state=active" | GREEN="$GREEN" python3 -c '
import json, os, sys
green = os.environ["GREEN"] == "1"
for a in json.load(sys.stdin)["data"]["activeTargets"]:
    nome = "%s %s" % (a["labels"]["job"], a["labels"]["instance"])
    if a["health"] == "up":
        print("  ok    alvo " + nome)
    elif not green and "green" in a["labels"]["instance"]:
        print("  -     alvo %s fora do ar (green desligado)" % nome)
    else:
        print("  FALHA alvo %s: %s" % (nome, a.get("lastError", "")))
')"
echo "$ALVOS"
if [ -z "$ALVOS" ]; then
    falha "não consegui ler os alvos do Prometheus"
elif grep -q "FALHA" <<< "$ALVOS"; then
    falha "há alvos do Prometheus fora do ar"
else
    passa "alvos do Prometheus"
fi

echo "Alertas do Grafana"
# Se a senha do admin foi trocada na interface: GRAFANA_SENHA=<senha> sudo -E docker/prodsim/smoke.sh
GAUTH=(-u "admin:${GRAFANA_SENHA:-$GRAFANA_ADMIN_PASSWORD}")
login="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "${GAUTH[@]}" "$GRAF/api/user")"
if [ "$login" != 200 ]; then
    falha "login no Grafana recusado (HTTP $login): a senha do admin foi trocada? Use GRAFANA_SENHA=<senha> sudo -E docker/prodsim/smoke.sh"
fi
regras="$(curl -s --max-time 10 "${GAUTH[@]}" "$GRAF/api/v1/provisioning/alert-rules" \
    | python3 -c 'import json,sys; print(len([r for r in json.load(sys.stdin) if r.get("uid","").startswith("portalcmj-")]))' 2>/dev/null)"
esperadas="$(grep -c '^      - uid: portalcmj-' "$(dirname "$0")/../grafana/provisioning/alerting/regras.yml")"
if [ "${regras:-0}" = "$esperadas" ]; then passa "$esperadas regras de alerta carregadas"; else falha "regras de alerta carregadas: ${regras:-0} (esperado $esperadas)"; fi

url_contato="$(curl -s --max-time 10 "${GAUTH[@]}" "$GRAF/api/v1/provisioning/contact-points?name=portalcmj" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["settings"].get("url",""))' 2>/dev/null)"
if [ "$url_contato" = "http://alerta-receptor:8080/alertas" ]; then
    passa "contato portalcmj com a variável de ambiente expandida"
else
    falha "contato portalcmj com url '$url_contato' (esperado http://alerta-receptor:8080/alertas)"
fi

# Chamada direta do container do Grafana ao receptor (o endpoint de teste de
# contato da API foi retirado no Grafana 13). O envio real das regras se vê
# parando um exporter: docs/backend/monitoramento.md.
# Só o log desde o envio conta (o receptor guarda o das rodadas anteriores), e ele
# vai para uma variável: com o pipefail do _comum.sh, `docker logs | grep -q` falha
# quando o grep sai antes de o log longo terminar de ser escrito (SIGPIPE).
desde="$(date +%s)"
docker exec portalcmj-prodsim-grafana-1 wget -q -O /dev/null --header 'Content-Type: application/json' \
    --post-data '{"teste":"smoke"}' http://alerta-receptor:8080/alertas-smoke 2>/dev/null
sleep 1
log_receptor="$(docker logs --since "$desde" prodsim-alerta-receptor 2>&1)"
if grep -q '/alertas-smoke' <<< "$log_receptor"; then
    passa "Grafana alcança o alerta-receptor"
else
    falha "Grafana não alcança o alerta-receptor; veja sudo docker logs prodsim-alerta-receptor"
fi

echo
echo "Resultado: $OK ok, $FALHA falha(s)"
[ "$FALHA" = 0 ]
