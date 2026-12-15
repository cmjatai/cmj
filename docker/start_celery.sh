#!/usr/bin/env bash
# Sobe os nós do Celery da cor (docs/specs/infra/celery.md).
#   start_celery.sh                 os nós de CELERY_NOS ou, sem ela, todos (é como o
#                                   start.sh chama)
#   start_celery.sh geral base      só os citados, no lugar de CELERY_NOS (o deploy.sh religa
#                                   assim os nós que parou na cor antiga, quando a cor nova
#                                   não sobe)
#   start_celery.sh --conferir      só confere os nós pedidos e sai: 0 se valem, 2 se não
#                                   (o start.sh confere antes do migrate)
#
# Cada nó carrega o Django no processo principal e nos filhos:
#   tempo_real  cq_painelset           tarefa do painel a cada segundo, isolada
#   geral       celery, cq_core        tarefas curtas, com picos de fila (signed_files_extraction)
#   longas      cq_videos, cq_cms      tarefas de dezenas de segundos a minutos
#   base        cq_base                emendas da LOA e coletas, sem esperar vídeos nem o cms
#   ia          cq_ia                  similaridade entre matérias, com chamadas de IA (GENIA-SIM-010)
#   ocr         cq_arq                 cada OCR já usa de 4 a 8 núcleos (-j do ocrmypdf)
# O longas atende o cq_cms (migrador e miniaturas do cms), sem nó próprio: a trava do
# migrador é do PostgreSQL e não depende de processo único (CMS-OPE-075).
NOS_DO_CELERY=(tempo_real geral longas base ia ocr)

CONFERIR=0
if [ "${1:-}" = "--conferir" ]; then
    CONFERIR=1
    shift
fi

# Argumentos, CELERY_NOS (separados por espaço) ou todos, nessa ordem (INFRA-CEL-011)
NOS=("$@")
if [ ${#NOS[@]} -eq 0 ]; then
    read -r -a NOS <<< "${CELERY_NOS:-}"
fi
if [ ${#NOS[@]} -eq 0 ]; then
    NOS=("${NOS_DO_CELERY[@]}")
fi

# Nó desconhecido subiria sem -Q, na fila padrão; repetido, brigaria pelo pidfile (INFRA-CEL-010)
VISTOS=" "
for NO in "${NOS[@]}"; do
    if [[ " ${NOS_DO_CELERY[*]} " != *" $NO "* ]]; then
        echo "❌ Nó do Celery desconhecido: '$NO'. Os nós são: ${NOS_DO_CELERY[*]} (CELERY_NOS)." >&2
        exit 2
    fi
    if [[ "$VISTOS" == *" $NO "* ]]; then
        echo "❌ Nó do Celery repetido: '$NO' (CELERY_NOS)." >&2
        exit 2
    fi
    VISTOS+="$NO "
done
[ "$CONFERIR" = 1 ] && exit 0

cd "${PORTALCMJ_DIR:-/var/cmjatai/cmj}" || exit 1

# O nome de cada nó repete o nome depois do @: o celery-exporter guarda só essa parte no
# rótulo hostname, e sem ela os nós apareceriam como um só no alerta de worker fora.
# O pidfile é apagado antes: o volume de logs é das duas cores, e o arquivo que sobra é da
# outra cor ou de uma subida anterior.
NOMES=()
for NO in "${NOS[@]}"; do
    NOMES+=("$NO@$NO.cmjredis")
    rm -f "./logs/celery/$NO.pid"
done

# O -c de cada nó vai com :nome. Um -c sem :nome vale para todos, e o último ganha.
# As opções dos nós que não foram pedidos são ignoradas pelo celery multi.
# --max-memory-per-child (KiB): o filho que passar de 512 MiB ao fim de uma tarefa é
# substituído, para que a memória não cresça até a próxima subida do container. O
# substituto nasce do processo principal, sem carregar o Django de novo (INFRA-CEL-007).
celery multi start "${NOMES[@]}" \
    -A cmj -l INFO \
    -Q:tempo_real cq_painelset -c:tempo_real 2 \
    -Q:geral celery,cq_core -c:geral 4 \
    -Q:longas cq_videos,cq_cms -c:longas 3 \
    -Q:base cq_base -c:base 3 \
    -Q:ia cq_ia -c:ia 1 \
    -Q:ocr cq_arq -c:ocr 2 \
    --max-memory-per-child=524288 \
    --pidfile=./logs/celery/%n.pid \
    --logfile=./logs/celery/%n%I.log
