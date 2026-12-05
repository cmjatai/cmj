#!/usr/bin/env bash
# Conferência da entrega de mídia e do pacote de fotos do cms pelo nginx do container
# (docs/specs/cms/midia.md e docs/specs/cms/pacote-galeria.md), sempre em localhost.
# Uso: sudo docker/prodsim/midia.sh
#
# Pede a imagem construída com a mídia e o pacote ligados no despachante, o banco copiado do
# dev (db-from-dev.sh) e a mídia do dev montada (PRODSIM_MEDIA_SRC em compose.env). Gera, como
# a aplicação faria, uma miniatura e um pacote de fotos de uma galeria pequena.
source "$(dirname "$0")/_comum.sh"
set +e

BASE="https://localhost:${PRODSIM_HTTPS_PORT}"
exige_localhost "$BASE"
APP=prodsim-cmj-blue
ESPERA_MINIATURA="${ESPERA_MINIATURA:-180}"
ESPERA_PACOTE="${ESPERA_PACOTE:-600}"

OK=0; FALHA=0
passa() { echo "  ok    $1"; OK=$((OK + 1)); }
falha() { echo "  FALHA $1"; FALHA=$((FALHA + 1)); }

if ! container_rodando "$APP"; then
    echo "O $APP não está no ar. Suba com: sudo docker/prodsim/up.sh" >&2
    exit 1
fi

# O start.sh só sobe o nginx do container depois do migrate, do Solr e do Celery: até lá o
# front responde 502. Espera até ESPERA segundos, como o smoke.sh.
ESPERA="${ESPERA:-300}"
inicio=$SECONDS
until [[ "$(curl -sk -o /dev/null -w '%{http_code}' --max-time 30 "$BASE/robots.txt")" == "200" ]]; do
    if (( SECONDS - inicio >= ESPERA )); then
        echo "A aplicação não respondeu em ${ESPERA}s. Veja: sudo docker logs --tail 50 $APP" >&2
        exit 1
    fi
    echo "  aguardando a aplicação subir ($(( SECONDS - inicio ))s)..."
    sleep 5
done

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
CAB="$TMP/cabecalhos"
CORPO="$TMP/corpo"

# Amostra lida do banco da simulação, dentro do container. Não grava nada: o cookie da troca
# de portal é só assinado, como na conferência do dev.
AMOSTRA="$(docker exec -i -w /var/cmjatai/cmj "$APP" python manage.py shell 2>/dev/null <<'PY'
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db.models import Count

from cmj.cms.models import Bloco, Caminho, ItemDeGaleria, Midia, Pagina, VersaoDeMidia
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.v8.services import s_portal

IMAGENS = ("image/jpeg", "image/png")
anonimo = AnonymousUser()
ligados = all(
    tipo in DespachoDoCms.APROVADOS
    for tipo in (DespachoDoCms.TIPO_MIDIA, DespachoDoCms.TIPO_PACOTE)
)
print("LIGADOS=%d" % ligados)
emissor = (
    get_user_model()
    .objects.filter(is_superuser=True, is_active=True)
    .order_by("pk")
    .first()
)
print("COOKIE=%s" % (s_portal.cookie_ativar(emissor)["value"] if emissor else ""))

lidas = Midia.service.visiveis(anonimo, Midia.objects.all())
# sem a miniatura de 256 registrada, para a task rodar no worker da simulação
midia = (
    Caminho.objects.filter(
        canonico=True, midia__in=lidas, midia__versoes__tipo_conteudo__in=IMAGENS
    )
    .exclude(midia__versoes__miniaturas__contains="256=")
    .order_by("-midia_id")
    .values_list("endereco", "midia_id")
    .first()
)
if midia:
    print("MIDIA=%s" % midia[0])
    print(
        "ARQUIVO=%s"
        % VersaoDeMidia.objects.filter(midia_id=midia[1])
        .order_by("-id")
        .values_list("arquivo", flat=True)
        .first()
    )

citadas = set(
    Bloco.objects.filter(midia__isnull=False).values_list("midia_id", flat=True)
) | set(ItemDeGaleria.objects.values_list("midia_id", flat=True))
fechada = (
    Caminho.objects.filter(
        canonico=True,
        midia__album__isnull=False,
        midia__versoes__tipo_conteudo__in=IMAGENS,
    )
    .exclude(midia_id__in=citadas)
    .order_by("midia_id")
    .values_list("endereco", flat=True)
    .first()
)
print("FECHADA=%s" % (fechada or ""))

publicas = Pagina.service.visiveis(anonimo, Pagina.objects.all())
# sem pacote ainda, para a task rodar no worker da simulação
galeria = (
    ItemDeGaleria.objects.filter(
        bloco__pagina__in=publicas,
        bloco__pagina__tipo=Pagina.Tipo.NOTICIA,
        bloco__pagina__pacote__isnull=True,
    )
    .values("bloco__pagina_id")
    .annotate(imagens=Count("midia_id", distinct=True))
    .filter(imagens__gte=2)
    .order_by("imagens", "-bloco__pagina_id")
    .first()
)
if galeria:
    print(
        "PAGINA=%s"
        % Caminho.objects.filter(canonico=True, pagina_id=galeria["bloco__pagina_id"])
        .values_list("endereco", flat=True)
        .first()
    )
    print("IMAGENS=%d" % galeria["imagens"])
restrita = (
    Caminho.objects.filter(canonico=True, pagina__isnull=False)
    .exclude(pagina__in=publicas)
    .order_by("id")
    .values_list("endereco", flat=True)
    .first()
)
print("RESTRITA=%s" % (restrita or ""))
PY
)"
valor() { sed -n "s/^$1=//p" <<< "$AMOSTRA" | tail -1; }
LIGADOS="$(valor LIGADOS)"; COOKIE="$(valor COOKIE)"
MIDIA="$(valor MIDIA)"; ARQUIVO="$(valor ARQUIVO)"; FECHADA="$(valor FECHADA)"
PAGINA="$(valor PAGINA)"; IMAGENS="$(valor IMAGENS)"; RESTRITA="$(valor RESTRITA)"

if [ "$LIGADOS" != 1 ]; then
    echo "A imagem no ar não tem a mídia e o pacote ligados no despachante. Suba com" >&2
    echo "sudo docker/prodsim/up.sh a partir do branch que os liga." >&2
    exit 1
fi
if [ -z "$COOKIE" ] || [ -z "$MIDIA" ] || [ -z "$PAGINA" ]; then
    echo "O banco da simulação não tem o cms copiado. Copie o do dev:" >&2
    echo "sudo docker/prodsim/db-from-dev.sh" >&2
    exit 1
fi

# pedir [opções do curl] endereço: cabeçalhos em $CAB, corpo em $CORPO, sempre com o cookie
pedir() { curl -sk --max-time 120 -D "$CAB" -o "$CORPO" -b "v8_portal=$COOKIE" "$@"; }
codigo() { awk 'toupper($1) ~ /^HTTP\// {c = $2} END {print c}' "$CAB"; }
cabecalho() { grep -i "^$1:" "$CAB" | tail -1 | cut -d: -f2- | tr -d '\r' | sed 's/^ *//'; }
confere() { # descrição, condição já avaliada (0 passa), detalhe da falha
    if [ "$2" = 0 ]; then passa "$1"; else falha "$1: $3"; fi
}

echo "Mídia pelo cms ($BASE/$MIDIA)"
pedir "$BASE/$MIDIA"
c="$(codigo)"; tipo="$(cabecalho Content-Type)"; tamanho="$(stat -c %s "$CORPO")"
[[ "$c" == 200 && "$tipo" == image/* && "$tamanho" -gt 0 ]]
confere "original da imagem pública" $? "veio $c, $tipo, $tamanho bytes"
[ -z "$(cabecalho X-Accel-Redirect)" ]
confere "o local interno não aparece na resposta" $? "X-Accel-Redirect: $(cabecalho X-Accel-Redirect)"
ETAG="$(cabecalho ETag)"; MODIFICADO="$(cabecalho Last-Modified)"

pedir -r 0-99 "$BASE/$MIDIA"
c="$(codigo)"; faixa="$(cabecalho Content-Range)"; tamanho="$(stat -c %s "$CORPO")"
[[ "$c" == 206 && "$faixa" == "bytes 0-99/"* && "$tamanho" == 100 ]]
confere "pedido de parte do arquivo (Range)" $? "veio $c, '$faixa', $tamanho bytes"

if [ -n "$ETAG" ]; then
    pedir -H "If-None-Match: $ETAG" "$BASE/$MIDIA"
    confere "pedido condicional pelo validador" "$([ "$(codigo)" == 304 ]; echo $?)" "veio $(codigo)"
elif [ -n "$MODIFICADO" ]; then
    pedir -H "If-Modified-Since: $MODIFICADO" "$BASE/$MIDIA"
    confere "pedido condicional pela data" "$([ "$(codigo)" == 304 ]; echo $?)" "veio $(codigo)"
else
    falha "pedido condicional: a resposta não trouxe ETag nem Last-Modified"
fi

if [ -n "$ARQUIVO" ]; then
    pedir "$BASE/midiaprotegida/$ARQUIVO"
    confere "/midiaprotegida/ pedido de fora" "$([ "$(codigo)" == 404 ]; echo $?)" "veio $(codigo)"
else
    falha "sem o arquivo da imagem para pedir /midiaprotegida/ de fora"
fi

if [ -n "$FECHADA" ]; then
    pedir "$BASE/$FECHADA"
    c="$(codigo)"; tipo="$(cabecalho Content-Type)"; cache="$(cabecalho Cache-Control)"
    [[ "$c" == 200 && "$tipo" == image/png && "$cache" == *no-store* ]]
    confere "imagem do acervo fechada ao anônimo sai como a substituta" $? "veio $c, $tipo, $cache"
fi

echo "Miniatura gerada pela task (espera até ${ESPERA_MINIATURA}s)"
inicio=$SECONDS; tentativas=0
while :; do
    tentativas=$((tentativas + 1))
    pedir "$BASE/$MIDIA.256"
    c="$(codigo)"; tipo="$(cabecalho Content-Type)"; cache="$(cabecalho Cache-Control)"
    if [[ "$c" != 200 || "$tipo" != image/* ]]; then
        falha "miniatura de 256: veio $c, $tipo"; break
    fi
    if [[ "$cache" == *max-age* ]]; then
        if [ "$tentativas" = 1 ]; then
            falha "miniatura de 256 já estava registrada: a task não rodou nesta conferência"
        else
            passa "miniatura de 256 gerada pela task e registrada em $(( SECONDS - inicio ))s ($cache)"
        fi
        break
    fi
    if (( SECONDS - inicio >= ESPERA_MINIATURA )); then
        falha "miniatura de 256 não foi registrada em ${ESPERA_MINIATURA}s (veja o log do worker)"; break
    fi
    sleep 5
done

echo "Pacote de fotos ($BASE/$PAGINA.zip, $IMAGENS imagens; espera até ${ESPERA_PACOTE}s)"
inicio=$SECONDS; espera_vista=0
while :; do
    pedir "$BASE/$PAGINA.zip"
    c="$(codigo)"
    if [ "$c" == 202 ]; then
        if [ "$espera_vista" = 0 ]; then
            espera_vista=1
            [[ -n "$(cabecalho Retry-After)" && "$(cabecalho Cache-Control)" == *no-store* ]]
            confere "página de espera com Retry-After e sem cache" $? \
                "Retry-After '$(cabecalho Retry-After)', Cache-Control '$(cabecalho Cache-Control)'"
        fi
        if (( SECONDS - inicio >= ESPERA_PACOTE )); then
            falha "o pacote não ficou pronto em ${ESPERA_PACOTE}s (veja o log do worker)"; break
        fi
        sleep 10
        continue
    fi
    tipo="$(cabecalho Content-Type)"; disposicao="$(cabecalho Content-Disposition)"
    [[ "$c" == 200 && "$tipo" == application/zip* && "$disposicao" == attachment* ]]
    confere "pacote gerado pela task e pronto em $(( SECONDS - inicio ))s" $? "veio $c, $tipo, '$disposicao'"
    [ "$espera_vista" = 1 ]
    confere "o pacote passou pela espera" $? "já estava pronto: a task não rodou nesta conferência"
    if [ "$c" == 200 ]; then
        arquivos="$(python3 -I -m zipfile -l "$CORPO" 2>/dev/null | tail -n +2 | wc -l)"
        python3 -I -m zipfile -t "$CORPO" >/dev/null 2>&1
        confere "arquivo compactado íntegro ($arquivos arquivos)" $? "o zip não abriu"
        ETAG="$(cabecalho ETag)"
        pedir -r 0-1 "$BASE/$PAGINA.zip"
        [[ "$(codigo)" == 206 && "$(head -c 2 "$CORPO")" == PK ]]
        confere "pedido de parte do pacote (Range)" $? "veio $(codigo)"
        if [ -n "$ETAG" ]; then
            pedir -H "If-None-Match: $ETAG" "$BASE/$PAGINA.zip"
            confere "pedido condicional do pacote" "$([ "$(codigo)" == 304 ]; echo $?)" "veio $(codigo)"
        else
            falha "pacote sem ETag"
        fi
    fi
    break
done

if [ -n "$RESTRITA" ]; then
    pedir "$BASE/$RESTRITA.zip"
    confere "pacote de página restrita responde como inexistente" \
        "$([ "$(codigo)" == 404 ]; echo $?)" "veio $(codigo)"
fi

echo
echo "Resultado: $OK ok, $FALHA falha(s)"
[ "$FALHA" = 0 ]
