"""Subida do Solr no container: endereço, senha do ZooKeeper embutido e o que o ``start.sh``
faz quando ela não é gravada (docs/specs/infra/solr.md).

O ``solr_cli.py`` roda com o ZooKeeper e o HTTP trocados. Os scripts rodam de verdade, com
``curl``, ``python3``, ``celery`` e ``nginx`` falsos no ``PATH``.
"""

import base64
import importlib.util
import json
import os
import runpy
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import pytest

pytestmark = pytest.mark.django_db

RAIZ = Path(__file__).resolve().parents[3]
SOLR_CLI = RAIZ / "docker/solr_cli.py"
SENHA = "Ab_12-x!$&'\" \\fim"
SENHA_NA_URL = "Ab_12-x!$&'%22%20%5Cfim"


@pytest.fixture(scope="module")
def solr_cli():
    spec = importlib.util.spec_from_file_location("solr_cli", SOLR_CLI)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class ZkFalso:
    def __init__(self, grava=True):
        self.grava = grava
        self.nos = {}

    def __call__(self, hosts):
        self.hosts = hosts
        return self

    def start(self):
        pass

    def stop(self):
        pass

    def exists(self, caminho):
        return caminho in self.nos

    def create(self, caminho, dados):
        if self.grava:
            self.nos[caminho] = dados

    set = create


@pytest.mark.spec("INFRA-SOL-001")
@pytest.mark.parametrize(
    "url,esperado",
    [
        ("http://solr:solr@cmjsolr:8983", ("solr", "solr", "cmjsolr")),
        ("HTTPS://solr:Ab_12-x@cmj_solr:8983/", ("solr", "Ab_12-x", "cmj_solr")),
        (f"http://solr:{SENHA_NA_URL}@localhost", ("solr", SENHA, "localhost")),
        ("http://so.lr:a%40b%3Ac%2Fd%3Fe%23f%25@h:80", ("so.lr", "a@b:c/d?e#f%", "h")),
        ("http://localhost:8983", ("", "", "localhost")),
    ],
)
def test_endereco_aceita_simbolos(solr_cli, url, esperado):
    endereco = solr_cli.EnderecoDoSolr.do_texto(url)

    assert (endereco.usuario, endereco.senha, endereco.host) == esperado


@pytest.mark.spec("INFRA-SOL-002")
@pytest.mark.parametrize(
    "url",
    [
        "",
        "solr:segredo@cmjsolr:8983",
        "ftp://solr:segredo@cmjsolr",
        "http://solr:segredo@",
        "http://solr:segredo/x@cmjsolr:8983",
        "http://solr:segredo#x@cmjsolr:8983",
        "http://solr:12?segredo@cmjsolr:8983",
        "http://solr:[segredo@cmjsolr:8983",
        "http://cmjsolr:segredo",
        "http://solr:segredo\\x@cmjsolr:8983",
        "http://solr:segredo x@cmjsolr:8983",
        "http://solr:segredo\tx@cmjsolr:8983",
        "http://solr:segredo@x@cmjsolr:8983",
        "http://solr:segredoá@cmjsolr:8983",
        "http://solr:segredo%C3%A1@cmjsolr:8983",
        "http://solr:segredo%0A@cmjsolr:8983",
        "http://solr:segredo%zz%41@cmjsolr:8983",
        "http://solr:segredo%@cmjsolr:8983",
    ],
)
def test_endereco_invalido_nao_aparece_na_mensagem(solr_cli, url):
    with pytest.raises(solr_cli.EnderecoInvalido) as erro:
        solr_cli.EnderecoDoSolr.do_texto(url)

    assert "segredo" not in str(erro.value)


@pytest.mark.spec("INFRA-SOL-003")
def test_security_json_vai_ao_zookeeper(solr_cli, tmp_path):
    zk = ZkFalso()
    arquivo = tmp_path / "security.json"
    endereco = solr_cli.EnderecoDoSolr("solr", SENHA, "cmjsolr")

    solr_cli.BasicAuthDoZkEmbutido(zk, arquivo).aplicar(endereco)

    assert zk.hosts == "cmjsolr:9983"
    gravado = json.loads(zk.nos["/security.json"])
    cypher, salt = gravado["authentication"]["credentials"]["solr"].split(" ")
    assert solr_cli.solr_hash_password(SENHA, salt)[0] == cypher
    assert gravado["authentication"]["blockUnknown"] is True
    assert gravado["authorization"]["user-role"] == {"solr": "admin"}


@pytest.mark.spec("INFRA-SOL-003")
@pytest.mark.parametrize(
    "usuario,senha,grava",
    [("", "", True), ("solr", "", True), ("solr", "x", False)],
)
def test_security_json_nao_gravado_e_erro(solr_cli, tmp_path, usuario, senha, grava):
    endereco = solr_cli.EnderecoDoSolr(usuario, senha, "cmjsolr")
    basic_auth = solr_cli.BasicAuthDoZkEmbutido(ZkFalso(grava), tmp_path / "s.json")

    with pytest.raises((ValueError, RuntimeError)):
        basic_auth.aplicar(endereco)


@pytest.mark.spec("INFRA-SOL-002", "INFRA-SOL-004")
def test_linha_de_comando_le_o_ambiente_e_sai_com_erro(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SOLR_URL", "http://solr:segredo/x@cmjsolr:8983")
    monkeypatch.setattr(sys, "argv", ["solr_cli.py", "-c", "portalcmj_cmj"])

    with mock.patch("requests.get") as get, pytest.raises(SystemExit) as saida:
        runpy.run_path(str(SOLR_CLI), run_name="__main__")

    assert saida.value.code == 1
    assert not get.called
    impresso = capsys.readouterr()
    assert "SOLR_URL fora do formato" in impresso.out
    assert "segredo" not in impresso.out + impresso.err


@pytest.mark.spec("INFRA-SOL-002", "INFRA-SOL-004")
@pytest.mark.parametrize(
    "url,opcoes,codigo",
    [
        ("http://solr:segredo@cmjsolr:8983", ["--embedded_zk"], 0),
        ("http://cmjsolr:8983", [], 0),
        ("http://cmjsolr:8983", ["--embedded_zk"], 1),
        ("http://solr:segredo x@cmjsolr:8983", [], 1),
    ],
)
def test_conferencia_do_endereco_nao_fala_com_o_solr(monkeypatch, url, opcoes, codigo):
    monkeypatch.setenv("SOLR_URL", url)
    monkeypatch.setattr(sys, "argv", ["solr_cli.py", "--conferir", *opcoes])

    with mock.patch("requests.get") as get, pytest.raises(SystemExit) as saida:
        runpy.run_path(str(SOLR_CLI), run_name="__main__")

    assert saida.value.code == codigo
    assert not get.called


@pytest.mark.spec("INFRA-SOL-004")
def test_falha_nas_colecoes_tem_codigo_proprio(monkeypatch, capsys):
    monkeypatch.setenv("SOLR_URL", "http://solr:segredo@cmjsolr:8983")
    monkeypatch.setattr(sys, "argv", ["solr_cli.py", "-c", "portalcmj_cmj"])
    erro = OSError("http://solr:segredo@cmjsolr:8983")

    with mock.patch("requests.get", side_effect=erro), pytest.raises(
        SystemExit
    ) as saida:
        runpy.run_path(str(SOLR_CLI), run_name="__main__")

    assert saida.value.code == 3
    assert "segredo" not in capsys.readouterr().out


class Comandos:
    """Comandos falsos no PATH, que registram o que receberam."""

    def __init__(self, pasta):
        self.pasta = pasta
        self.bin = pasta / "bin"
        self.bin.mkdir()
        self.log = pasta / "chamadas.txt"
        self.log.write_text("")

    def criar(self, nome, corpo="", onde=None):
        arquivo = (onde or self.bin) / nome
        arquivo.write_text(
            f'#!/usr/bin/env bash\necho "{nome} $*" >> "$SIM_LOG"\n{corpo}'
        )
        arquivo.chmod(0o755)

    def rodar(self, comando, **variaveis):
        ambiente = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "SIM_LOG": str(self.log),
            **variaveis,
        }
        return subprocess.run(
            comando,
            cwd=self.pasta,
            env=ambiente,
            capture_output=True,
            text=True,
            timeout=60,
        )

    @property
    def chamadas(self):
        return self.log.read_text()


@pytest.fixture
def comandos(tmp_path):
    return Comandos(tmp_path)


@pytest.mark.spec("INFRA-SOL-005")
def test_espera_do_solr_nao_poe_a_senha_na_linha_de_comando(comandos):
    comandos.criar("curl", 'cat >> "$SIM_LOG.stdin"\necho 200\n')

    resultado = comandos.rodar(
        ["bash", str(RAIZ / "docker/wait-for-solr.sh")],
        SOLR_URL=f"http://solr:{SENHA_NA_URL}@cmjsolr:8983",
    )

    assert resultado.returncode == 1, resultado.stdout
    assert "Ab_12-x" not in comandos.chamadas + resultado.stdout
    assert "Ab_12-x" in Path(f"{comandos.log}.stdin").read_text()


@pytest.mark.spec("INFRA-SOL-005")
def test_espera_do_solr_faz_sessenta_tentativas(comandos):
    comandos.criar("curl", "echo 000\n")
    comandos.criar("sleep")

    resultado = comandos.rodar(
        ["bash", str(RAIZ / "docker/wait-for-solr.sh")],
        SOLR_URL="http://cmjsolr:8983",
    )

    assert resultado.returncode == 2
    assert comandos.chamadas.count("curl ") == 60


class SolrFalso(BaseHTTPRequestHandler):
    """Responde 200 só a quem se identifica com a senha do servidor."""

    def do_HEAD(self):
        credencial = f"solr:{self.server.senha}".encode()
        esperado = "Basic " + base64.b64encode(credencial).decode()
        self.send_response(200 if self.headers["Authorization"] == esperado else 401)
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.mark.spec("INFRA-SOL-001", "INFRA-SOL-005")
@pytest.mark.parametrize(
    "na_url,senha",
    [(SENHA_NA_URL, SENHA), ('a{1,2}b"c{d}', 'a{1,2}b"c{d}'), ("a$*b|c", "a$*b|c")],
)
def test_espera_do_solr_autentica_com_senha_com_simbolos(comandos, na_url, senha):
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), SolrFalso)
    servidor.senha = senha
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        porta = servidor.server_address[1]
        comandos.criar("sleep")
        resultado = comandos.rodar(
            ["bash", str(RAIZ / "docker/wait-for-solr.sh")],
            SOLR_URL=f"http://solr:{na_url}@127.0.0.1:{porta}",
            no_proxy="127.0.0.1",
        )
    finally:
        servidor.shutdown()

    assert resultado.returncode == 1, resultado.stdout
    assert "Solr server is up!" in resultado.stdout


@pytest.mark.spec("INFRA-SOL-002")
@pytest.mark.parametrize(
    "url,no_log",
    [
        ("http://solr:segredo@cmjsolr:8983", "http://solr:***@cmjsolr:8983"),
        ("http://:segredo@cmjsolr:8983", "http://:***@cmjsolr:8983"),
        ("http://solr:x@segredo@cmjsolr:8983", "http://solr:***@cmjsolr:8983"),
        ("http://solr:x/segredo@cmjsolr:8983", "http://solr:***@cmjsolr:8983"),
        ("http://cmjsolr:8983", "http://cmjsolr:8983"),
        ("solr:segredo@cmjsolr:8983", "(endereço fora do formato)"),
        ("http//solr:segredo@cmjsolr:8983", "(endereço fora do formato)"),
        ("//solr:segredo@cmjsolr:8983", "(endereço fora do formato)"),
        ("http://solr:segredo", "(endereço fora do formato)"),
        ("http://segredo@cmjsolr:8983", "(endereço fora do formato)"),
    ],
)
def test_log_da_espera_nao_mostra_a_senha(comandos, url, no_log):
    comandos.criar("curl", "cat > /dev/null\necho 200\n")

    resultado = comandos.rodar(
        ["bash", str(RAIZ / "docker/wait-for-solr.sh")], SOLR_URL=url
    )

    assert f"connection at {no_log} ..." in resultado.stdout
    assert "segredo" not in resultado.stdout


@pytest.fixture
def subida(comandos):
    """O start.sh com o que vem antes e depois da parte do Solr trocado."""
    pasta = comandos.pasta
    comandos.criar(
        "python3",
        'case "$*" in\n'
        '    "solr_cli.py --conferir"*) exit "$SIM_CONFERIR" ;;\n'
        '    solr_cli.py*) exit "$SIM_SOLR_CLI" ;;\n'
        "esac\n",
    )
    comandos.criar("celery")
    comandos.criar("wait-for-pg.sh", onde=pasta)
    comandos.criar("wait-for-solr.sh", "exit 1\n", onde=pasta)
    # primeiro passo depois do Solr: encerra o start.sh, sem chegar ao nginx do host
    comandos.criar("start_celery.sh", 'kill "$PPID"\n', onde=pasta)

    def rodar(codigo, embutido, conferir=0):
        return comandos.rodar(
            ["bash", str(RAIZ / "docker/start.sh")],
            USE_SOLR="True",
            IS_ZK_EMBEDDED=embutido,
            SOLR_URL="http://solr:segredo@cmjsolr:8983",
            SIM_SOLR_CLI=str(codigo),
            SIM_CONFERIR=str(conferir),
        )

    return rodar


@pytest.mark.spec("INFRA-SOL-004")
@pytest.mark.parametrize("codigo", [1, 2])
def test_subida_encerra_sem_a_senha_do_zookeeper_embutido(comandos, subida, codigo):
    resultado = subida(codigo, "True")

    assert resultado.returncode == 1
    assert "subida encerrada" in resultado.stderr
    assert "start_celery.sh" not in comandos.chamadas


@pytest.mark.spec("INFRA-SOL-004")
def test_endereco_recusado_encerra_antes_da_espera(comandos, subida):
    resultado = subida(0, "True", conferir=1)

    assert resultado.returncode == 1
    assert "wait-for-solr.sh" not in comandos.chamadas
    assert "start_celery.sh" not in comandos.chamadas


@pytest.mark.spec("INFRA-SOL-004")
@pytest.mark.parametrize(
    "codigo,embutido,conferir",
    [(0, "True", 0), (3, "True", 0), (1, "False", 0), (0, "False", 1)],
)
def test_subida_segue(comandos, subida, codigo, embutido, conferir):
    subida(codigo, embutido, conferir)

    assert "start_celery.sh" in comandos.chamadas


@pytest.mark.spec("INFRA-SOL-005")
def test_subida_nao_poe_a_senha_na_linha_de_comando(comandos, subida):
    resultado = subida(0, "True")

    assert "python3 solr_cli.py -c portalcmj_cmj" in comandos.chamadas
    assert "segredo" not in comandos.chamadas + resultado.stdout


@pytest.mark.spec("INFRA-SOL-005")
def test_subida_do_dev_passa_o_endereco_pelo_ambiente():
    linhas = (RAIZ / "docker/start-dev.sh").read_text().splitlines()
    chamadas = [
        linha.strip()
        for linha in linhas
        if "docker/wait-for-solr.sh" in linha or "docker/solr_cli.py" in linha
    ]

    assert len(chamadas) == 2
    for chamada in chamadas:
        assert chamada.startswith('SOLR_URL="$SOLR_URL" ')
        assert chamada.count("$SOLR_URL") == 1
