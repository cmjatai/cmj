"""Deploy blue/green: nós pesados do Celery da cor antiga parados antes de a cor nova
subir, e religados se ela não sobe (docs/specs/infra/celery.md, INFRA-CEL-006).

O ``docker/deploy.sh`` roda de verdade, numa cópia mínima do projeto, com ``docker``,
``curl``, ``nginx`` e ``sleep`` falsos no ``PATH``: nada sai do diretório temporário.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.django_db, pytest.mark.spec("INFRA-CEL-006")]

RAIZ = Path(__file__).resolve().parents[3]

DOCKER_FALSO = """#!/usr/bin/env bash
echo "docker $*" >> "$SIM_LOG"
case "$1" in
    top)
        # os nós pesados aparecem até o pedido de parada (ou sempre, se não param)
        if ! grep -q "control shutdown" "$SIM_LOG" || [ "${SIM_NOS_NAO_PARAM:-0}" = 1 ]; then
            printf 'PID COMMAND\\n1 celery worker -n geral@geral.cmjredis\\n'
            printf '2 celery worker -n base@base.cmjredis\\n'
        fi
        printf '3 celery worker -n tempo_real@tempo_real.cmjredis\\n' ;;
    exec)
        # "test -f start_celery.sh": falha na imagem anterior ao script
        if [[ "$*" == *"test -f"* ]] && [ "${SIM_IMAGEM_ANTIGA:-0}" = 1 ]; then exit 1; fi ;;
esac
exit 0
"""


NGINX_FALSO = """#!/usr/bin/env bash
echo "nginx $*" >> "$SIM_LOG"
if [ "$*" = "-t" ] && [ "${SIM_NGINX_T_FALHA:-0}" = 1 ]; then exit 1; fi
if [ "$*" = "-s reload" ] && [ "${SIM_NGINX_RELOAD_FALHA:-0}" = 1 ]; then exit 1; fi
exit 0
"""


class DeploySimulado:
    """Monta a cópia do projeto e os comandos falsos, e roda o deploy.sh."""

    def __init__(self, pasta):
        self.pasta = pasta
        self.raiz = pasta / "raiz"
        self.log = pasta / "chamadas.txt"
        self.upstream = pasta / "upstream.conf"
        (self.raiz / "docker").mkdir(parents=True)
        (self.raiz / "cmj/core/services").mkdir(parents=True)
        for script in ("deploy.sh", "start_celery.sh"):
            shutil.copy(RAIZ / "docker" / script, self.raiz / "docker" / script)
        (self.raiz / "docker/docker-compose.yaml").write_text("services: {}\n")
        (self.raiz / "docker/env_do_teste").write_text(
            f"DEPLOY_UPSTREAM_CONF={self.upstream}\n"
        )
        (self.raiz / "cmj/core/services/s_versao.py").write_text('print("v0")\n')
        self._comando("docker", DOCKER_FALSO)
        self._comando(
            "curl",
            '#!/usr/bin/env bash\necho "curl $*" >> "$SIM_LOG"\n[ "$SIM_READY" = 1 ]\n',
        )
        self._comando("nginx", NGINX_FALSO)
        self._comando("sleep", "#!/usr/bin/env bash\nexit 0\n")

    def _comando(self, nome, texto):
        arquivo = self.pasta / "bin" / nome
        arquivo.parent.mkdir(exist_ok=True)
        arquivo.write_text(texto)
        arquivo.chmod(0o755)

    def rodar(self, memoria_gib=16, ready=True, **cenario):
        self.upstream.write_text(
            "upstream cmj { server 127.0.0.1:8002; }\n"
        )  # green ativa
        meminfo = self.pasta / "meminfo"
        meminfo.write_text(f"MemAvailable: {memoria_gib * 1024 * 1024} kB\n")
        resultado = subprocess.run(
            ["bash", "docker/deploy.sh"],
            cwd=self.raiz,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "PATH": f"{self.pasta / 'bin'}:{os.environ['PATH']}",
                "DEPLOY_ENV_FILE": "docker/env_do_teste",
                "DEPLOY_MEMINFO": str(meminfo),
                "SIM_LOG": str(self.log),
                "SIM_READY": "1" if ready else "0",
                **{chave.upper(): "1" for chave, ligado in cenario.items() if ligado},
            },
        )
        self.saida = resultado.stdout + resultado.stderr
        return resultado.returncode

    def chamadas(self):
        """As chamadas que mudam algo, sem o caminho do compose e sem as consultas."""
        linhas = self.log.read_text().splitlines()
        linhas = [
            re.sub(r"compose -f \S+ --env-file \S+", "compose", li) for li in linhas
        ]
        return [
            li
            for li in linhas
            if not re.match(r"docker (compose (config|build)|top)|curl", li)
        ]

    def porta_ativa(self):
        return re.search(r"127\.0\.0\.1:(\d+)", self.upstream.read_text()).group(1)


PARA_NOS = (
    "docker exec -w /var/cmjatai/cmj cmj-green celery -A cmj control shutdown -d "
    "geral@geral.cmjredis,longas@longas.cmjredis,base@base.cmjredis,ia@ia.cmjredis,"
    "ocr@ocr.cmjredis --timeout 10"
)
SOBE_NOVA = "docker compose up -d --no-deps --force-recreate cmj-blue"
RELIGA_NOS = (
    "docker exec -w /var/cmjatai/cmj cmj-green /bin/bash start_celery.sh "
    "geral longas base ia ocr"
)
TEM_SCRIPT = "docker exec cmj-green test -f /var/cmjatai/cmj/start_celery.sh"


@pytest.fixture
def deploy(tmp_path):
    return DeploySimulado(tmp_path)


def test_deploy_para_os_nos_pesados_antes_de_subir_a_cor_nova(deploy):
    assert deploy.rodar() == 0

    chamadas = deploy.chamadas()
    assert chamadas[:2] == [PARA_NOS, SOBE_NOVA]
    assert chamadas[-2:] == [
        "docker compose stop -t 30 cmj-green",
        "docker update --restart unless-stopped cmj-green",
    ]
    # o tráfego foi trocado e nada é religado na cor que vai parar
    assert deploy.porta_ativa() == "8001"
    assert RELIGA_NOS not in chamadas


def test_deploy_nao_para_o_tempo_real_e_cobre_os_demais_nos():
    deploy_sh = (RAIZ / "docker/deploy.sh").read_text(encoding="utf-8")
    start_celery = (RAIZ / "docker/start_celery.sh").read_text(encoding="utf-8")
    pesados = re.search(r"^NOS_PESADOS=\((.*)\)$", deploy_sh, re.M).group(1).split()
    todos = re.search(r"^NOS_DO_CELERY=\((.*)\)$", start_celery, re.M).group(1).split()

    assert "tempo_real" in todos
    assert pesados == [no for no in todos if no != "tempo_real"]


def test_cor_nova_que_nao_responde_e_parada_e_os_nos_sao_religados(deploy):
    assert deploy.rodar(ready=False) == 1

    assert deploy.chamadas() == [
        PARA_NOS,
        SOBE_NOVA,
        "docker compose stop cmj-blue",
        TEM_SCRIPT,
        RELIGA_NOS,
    ]
    assert deploy.porta_ativa() == "8002"
    # o migrate da cor nova mexe nas permissões dos grupos da que segue no ar
    migra_a_antiga = (
        "docker exec -w /var/cmjatai/cmj cmj-green python3 manage.py migrate"
    )
    assert migra_a_antiga in deploy.saida


@pytest.mark.spec("INFRA-CEL-017")
@pytest.mark.parametrize(
    "falha, chamadas_do_nginx",
    [
        ("sim_nginx_t_falha", ["nginx -t"]),
        ("sim_nginx_reload_falha", ["nginx -t", "nginx -s reload"]),
    ],
)
def test_nginx_que_nao_recarrega_aborta_o_deploy(deploy, falha, chamadas_do_nginx):
    assert deploy.rodar(**{falha: True}) == 1

    chamadas = deploy.chamadas()
    inicio = chamadas.index(chamadas_do_nginx[0])
    # a cor nova para, os nós voltam, e a antiga não é drenada nem parada
    assert chamadas[inicio:] == [
        *chamadas_do_nginx,
        "docker compose stop cmj-blue",
        TEM_SCRIPT,
        RELIGA_NOS,
    ]
    assert deploy.porta_ativa() == "8002"
    assert "o nginx do host não recarregou" in deploy.saida
    assert "manage.py migrate" in deploy.saida
    assert "Tráfego redirecionado" not in deploy.saida


def test_imagem_anterior_ao_script_recebe_o_start_celery_para_religar(deploy):
    assert deploy.rodar(ready=False, sim_imagem_antiga=True) == 1

    assert deploy.chamadas()[-3:] == [
        TEM_SCRIPT,
        "docker cp docker/start_celery.sh cmj-green:/var/cmjatai/cmj/start_celery.sh",
        RELIGA_NOS,
    ]


def test_sem_memoria_a_cor_nova_nao_sobe_e_os_nos_sao_religados(deploy):
    assert deploy.rodar(memoria_gib=9) == 1

    assert deploy.chamadas() == [PARA_NOS, TEM_SCRIPT, RELIGA_NOS]
    assert "o deploy exige 10 GiB" in deploy.saida
    assert deploy.porta_ativa() == "8002"


def test_no_que_ainda_termina_tarefa_longa_nao_segura_o_deploy(deploy):
    assert deploy.rodar(sim_nos_nao_param=True) == 0

    assert "2 processo(s) ainda terminam tarefas longas em cmj-green" in deploy.saida
    assert SOBE_NOVA in deploy.chamadas()
