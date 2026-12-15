"""Servidor do arq: compose do perfil isolado e scripts de subida
(docs/specs/infra/servidor-arq.md).

Os scripts de ``docker/arq`` rodam de verdade, numa cópia da pasta, com ``docker`` falso no
``PATH``: nada sai do diretório temporário e nenhum container sobe.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from cmj.settings.perfil import PERFIS

pytestmark = [pytest.mark.django_db]

RAIZ = Path(__file__).resolve().parents[3]
COMPOSE = RAIZ / "docker" / "docker-compose-arq.yaml"

DOCKER_FALSO = """#!/usr/bin/env bash
echo "docker $*" >> "$SIM_LOG"
exit 0
"""

AMBIENTE = """ARQ_NOME={nome}
ARQ_IP={ip}
ARQ_REDE_INTERNA=192.0.2.0/24
ARQ_HTTPS_PORT={porta}
ARQ_SUBREDE_DOCKER=172.31.250.0/24
ARQ_GATEWAY_DOCKER=172.31.250.1
{extra}
"""


class ServidorSimulado:
    """Cópia de ``docker/arq`` num diretório temporário, com o ``docker`` trocado por um
    script que só anota a chamada."""

    def __init__(self, pasta):
        self.pasta = Path(pasta)
        self.arq = self.pasta / "docker" / "arq"
        self.log = self.pasta / "chamadas.log"
        shutil.copytree(
            RAIZ / "docker" / "arq",
            self.arq,
            ignore=shutil.ignore_patterns("compose.env", "cmj.env", "certs"),
        )
        shutil.copy(COMPOSE, self.pasta / "docker")
        binarios = self.pasta / "bin"
        binarios.mkdir()
        (binarios / "docker").write_text(DOCKER_FALSO)
        (binarios / "docker").chmod(0o755)
        self.ambiente = {
            "PATH": f"{binarios}:{os.environ['PATH']}",
            "SIM_LOG": str(self.log),
            "PORTALCMJ_VERSION": "v2026.12.1",
        }

    def configurar(self, nome="arq.exemplo", ip="192.0.2.10", porta=443, extra=""):
        (self.arq / "compose.env").write_text(
            AMBIENTE.format(nome=nome, ip=ip, porta=porta, extra=extra)
        )

    def rodar(self, script, *args):
        return subprocess.run(
            ["bash", str(self.arq / script), *args],
            env=self.ambiente,
            capture_output=True,
            text=True,
        )

    @property
    def chamadas(self):
        return self.log.read_text() if self.log.exists() else ""

    def env_da_aplicacao(self):
        linhas = (self.arq / "cmj.env").read_text().splitlines()
        pares = (linha.split("=", 1) for linha in linhas if "=" in linha[1:])
        return {nome: valor for nome, valor in pares if not nome.startswith("#")}

    def nomes_do_certificado(self):
        saida = subprocess.run(
            ["openssl", "x509", "-noout", "-ext", "subjectAltName"],
            stdin=(self.arq / "certs" / "arq.crt").open(),
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return {nome.strip() for nome in saida.splitlines()[-1].split(",")}


@pytest.fixture
def servidor(tmp_path):
    return ServidorSimulado(tmp_path)


@pytest.fixture(scope="module")
def compose():
    return yaml.safe_load(COMPOSE.read_text())


@pytest.mark.spec("INFRA-SRV-001")
def test_compose_sobe_o_perfil_isolado_com_os_servicos_de_que_ele_precisa(compose):
    servicos = compose["services"]

    assert set(servicos) == {"cmjdb18", "cmjredis", "cmjsolr", "cmj", "front"}
    assert servicos["cmj"]["environment"]["PERFIL_DE_IMPLANTACAO"] == "isolado"
    assert "portalcmj_arq" in servicos["cmj"]["environment"]["SOLR_COLLECTIONS"]
    assert {servico["restart"] for servico in servicos.values()} == {"always"}


@pytest.mark.spec("INFRA-SRV-002")
def test_so_o_front_publica_porta(compose):
    publicam = [
        nome for nome, servico in compose["services"].items() if "ports" in servico
    ]

    assert publicam == ["front"]


@pytest.mark.spec("INFRA-SRV-003")
def test_porte_reduzido_por_padrao_e_ajustavel(compose):
    ambiente = compose["services"]["cmj"]["environment"]

    assert ambiente["GUNICORN_WORKERS"] == "${GUNICORN_WORKERS:-2}"
    assert ambiente["CELERY_NOS"] == "${CELERY_NOS:-geral ocr}"
    assert ambiente["CELERY_BEAT"] == "False"
    assert "${ARQ_SOLR_HEAP:-1g}" in compose["services"]["cmjsolr"]["environment"][0]


@pytest.mark.spec("INFRA-SRV-003")
def test_modelo_dos_valores_do_servidor_e_lido_pelo_bash_e_pelo_compose(servidor):
    """Valor com espaço vai entre aspas: o bash leria a segunda palavra como comando."""
    shutil.copy(servidor.arq / "compose.env.example", servidor.arq / "compose.env")

    resultado = servidor.rodar("up.sh")

    assert resultado.returncode == 0, resultado.stderr
    assert resultado.stderr == ""
    assert 'CELERY_NOS="geral ocr"' in (servidor.arq / "compose.env").read_text()


@pytest.mark.spec("INFRA-SRV-004")
def test_sem_os_valores_do_servidor_o_up_cria_o_modelo_e_nao_sobe_nada(servidor):
    resultado = servidor.rodar("up.sh")

    assert resultado.returncode == 2
    assert (servidor.arq / "compose.env").exists()
    assert "Preencha" in resultado.stderr
    assert servidor.chamadas == ""
    assert not (servidor.arq / "cmj.env").exists()


@pytest.mark.spec("INFRA-SRV-005")
@pytest.mark.parametrize(
    "porta, base_url",
    [(443, "https://arq.exemplo"), (8443, "https://arq.exemplo:8443")],
)
def test_up_cria_o_env_da_aplicacao_que_o_perfil_aceita(servidor, porta, base_url):
    servidor.configurar(porta=porta)

    resultado = servidor.rodar("up.sh")

    assert resultado.returncode == 0, resultado.stderr
    env = servidor.env_da_aplicacao()
    assert env["BASE_URL"] == base_url
    assert env["ALLOWED_HOSTS"] == "arq.exemplo,192.0.2.10"
    for variavel in PERFIS["isolado"].variaveis_exigidas:
        assert variavel.aceita(env[variavel.nome]), variavel
    assert "docker compose" in servidor.chamadas
    assert "docker-compose-arq.yaml" in servidor.chamadas
    assert "up -d --build" in servidor.chamadas


@pytest.mark.spec("INFRA-SRV-005")
def test_up_nao_troca_o_env_nem_a_chave_que_ja_existem(servidor):
    servidor.configurar()
    servidor.rodar("up.sh")
    chave = servidor.env_da_aplicacao()["SECRET_KEY"]
    certificado = (servidor.arq / "certs" / "arq.crt").read_text()

    resultado = servidor.rodar("up.sh", "--no-build")

    assert resultado.returncode == 0, resultado.stderr
    assert servidor.env_da_aplicacao()["SECRET_KEY"] == chave
    assert (servidor.arq / "certs" / "arq.crt").read_text() == certificado
    assert servidor.chamadas.splitlines()[-1].endswith("up -d")


@pytest.mark.spec("INFRA-SRV-006")
@pytest.mark.parametrize(
    "nome, nomes",
    [
        ("arq.exemplo", {"DNS:arq.exemplo", "IP Address:192.0.2.10"}),
        ("192.0.2.10", {"IP Address:192.0.2.10"}),
    ],
)
def test_certificado_vale_para_o_nome_e_o_ip_do_servidor(servidor, nome, nomes):
    servidor.configurar(nome=nome)

    resultado = servidor.rodar("gen-cert.sh")

    assert resultado.returncode == 0, resultado.stderr
    assert servidor.nomes_do_certificado() == nomes


@pytest.mark.spec("INFRA-SRV-007")
def test_front_informa_o_ip_do_cliente_e_o_do_servidor_para_o_acesso_local():
    front = (RAIZ / "docker" / "arq" / "nginx-front.conf.template").read_text()

    assert "${ARQ_GATEWAY_DOCKER} ${ARQ_IP};" in front
    assert front.count("proxy_pass http://cmj:80;") == 2
    assert front.count("proxy_set_header X-Real-IP $ip_do_cliente;") == 2
    assert "$remote_addr;" in front.split("map $remote_addr $ip_do_cliente")[1]


@pytest.mark.spec("INFRA-SRV-008")
def test_up_recusa_a_pasta_da_midia_que_nao_existe(servidor):
    servidor.configurar(extra=f"ARQ_MIDIA_DIR={servidor.pasta}/nao-montou")

    resultado = servidor.rodar("up.sh")

    assert resultado.returncode == 2
    assert "pasta da mídia" in resultado.stderr
    assert "docker compose" not in servidor.chamadas


@pytest.mark.spec("INFRA-SRV-009")
@pytest.mark.parametrize("arquivo", ["compose.env", "cmj.env", "certs/arq.key"])
def test_arquivos_do_servidor_ficam_fora_do_git(arquivo):
    resultado = subprocess.run(
        ["git", "-C", str(RAIZ), "check-ignore", "-q", f"docker/arq/{arquivo}"]
    )

    assert resultado.returncode == 0
