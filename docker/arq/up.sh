#!/usr/bin/env bash
# Sobe o servidor do arq (perfil isolado). Uso: sudo docker/arq/up.sh [--no-build]
source "$(dirname "$0")/_comum.sh"

BUILD=(--build)
for arg in "$@"; do
    case "$arg" in
        --no-build) BUILD=() ;;
        *) echo "Opção desconhecida: $arg" >&2; exit 2 ;;
    esac
done

bash "$ARQ_DIR/gen-cert.sh"

if [ ! -f "$ARQ_DIR/cmj.env" ]; then
    SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')"
    sed -e "s#__GERADO_PELO_UP_SH__#${SECRET}#" \
        -e "s#__BASE_URL__#https://${ARQ_NOME}${ARQ_PORTA_NA_URL}#" \
        -e "s#__ALLOWED_HOSTS__#${ARQ_NOME},${ARQ_IP}#" \
        "$ARQ_DIR/cmj.env.example" > "$ARQ_DIR/cmj.env"
    chmod 644 "$ARQ_DIR/cmj.env"
    devolve_ao_usuario "$ARQ_DIR/cmj.env"
    echo "Criado $ARQ_DIR/cmj.env a partir do exemplo."
fi

# Com a mídia numa pasta do servidor, ela tem de existir: sem ela o docker criaria uma vazia
# (disco que não montou, por exemplo). Só confere a pasta de cima.
if [ -n "${ARQ_MIDIA_DIR:-}" ] && [ ! -d "$ARQ_MIDIA_DIR" ]; then
    echo "A pasta da mídia não existe: $ARQ_MIDIA_DIR (ARQ_MIDIA_DIR em docker/arq/compose.env)." >&2
    exit 2
fi

# Versão da imagem (docs/specs/infra/versionamento.md). O git roda como quem chamou o sudo: como
# root ele recusa o repositório de outro dono.
RAIZ="$(dirname "$DOCKER_DIR")"
if [ -z "${PORTALCMJ_VERSION:-}" ]; then
    if [ -n "${SUDO_USER:-}" ]; then
        PORTALCMJ_VERSION="$(sudo -u "$SUDO_USER" python3 "$RAIZ/cmj/core/services/s_versao.py")"
    else
        PORTALCMJ_VERSION="$(python3 "$RAIZ/cmj/core/services/s_versao.py")"
    fi
fi
export PORTALCMJ_VERSION
echo "Versão: $PORTALCMJ_VERSION"

arq_compose up -d "${BUILD[@]}"

echo
echo "Servidor do arq no ar (o container da aplicação roda migrate e cria as coleções do Solr ao subir):"
echo "  endereço  https://${ARQ_NOME}${ARQ_PORTA_NA_URL}  (certificado autoassinado)"
echo "  logs      sudo docker logs -f arq-cmj"
echo
echo "Banco vazio? Crie a primeira conta com:"
echo "  sudo docker exec -it arq-cmj python3 manage.py conta_habilitar <e-mail> --criar --nome <nome> --acesso arq --superusuario"
