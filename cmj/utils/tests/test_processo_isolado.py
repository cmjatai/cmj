"""Execução isolada de programa externo (cmj/utils/processo_isolado.py)."""

import subprocess
import sys
import time
from unittest import mock

import pytest

from cmj.utils.processo_isolado import (
    IsolamentoIndisponivel,
    Landlock,
    ProcessoComPrazo,
    ProcessoIsolado,
)

LEITURA = ("/usr", "/lib", "/lib64", "/bin", "/etc/ld.so.cache", sys.prefix)
AMBIENTE = {"PATH": "/usr/bin:/bin"}


def _isolamento_disponivel():
    # em outro processo: as regras não chegam a ser aplicadas neste
    fim = subprocess.run(
        [
            sys.executable,
            "-c",
            "from cmj.utils import processo_isolado as p; p.Landlock()",
        ],
        capture_output=True,
    )
    return fim.returncode == 0


precisa_de_isolamento = pytest.mark.skipif(
    not _isolamento_disponivel(), reason="o kernel não oferece o Landlock"
)


@pytest.fixture
def pastas(tmp_path):
    dentro, fora = tmp_path / "dentro", tmp_path / "fora"
    dentro.mkdir()
    fora.mkdir()
    (dentro / "a.txt").write_text("de dentro")
    (fora / "b.txt").write_text("de fora")
    return dentro, fora


def _rodar(dentro, *comando, tempo_limite=20):
    processo = ProcessoIsolado(leitura=LEITURA, escrita=[dentro, "/dev/null"])
    return processo.rodar(comando, AMBIENTE, tempo_limite)


@precisa_de_isolamento
@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-043")
def test_comando_so_alcanca_os_caminhos_informados(pastas):
    dentro, fora = pastas

    assert _rodar(dentro, "cat", dentro / "a.txt").stdout == "de dentro"
    assert _rodar(dentro, "cp", dentro / "a.txt", dentro / "c.txt").returncode == 0

    leitura = _rodar(dentro, "cat", fora / "b.txt")
    assert leitura.returncode != 0
    assert "de fora" not in leitura.stdout
    assert _rodar(dentro, "cp", dentro / "a.txt", fora / "c.txt").returncode != 0
    assert not (fora / "c.txt").exists()


@precisa_de_isolamento
@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-043")
def test_processos_criados_pelo_comando_seguem_as_mesmas_regras(pastas):
    dentro, fora = pastas

    fim = _rodar(dentro, "sh", "-c", f"sh -c 'cat {fora}/b.txt'; echo fim")

    assert "de fora" not in fim.stdout
    assert fim.stdout.endswith("fim\n")


@precisa_de_isolamento
@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-043")
def test_ambiente_da_aplicacao_nao_chega_ao_comando(pastas, monkeypatch):
    monkeypatch.setenv("VARIAVEL_DA_APLICACAO", "valor")

    fim = _rodar(pastas[0], "env")

    assert "VARIAVEL_DA_APLICACAO" not in fim.stdout
    assert "PATH=/usr/bin:/bin" in fim.stdout


@precisa_de_isolamento
@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-037")
def test_estouro_do_tempo_encerra_tambem_os_processos_filhos(pastas):
    dentro, _ = pastas
    marca = dentro / "marca.txt"

    with pytest.raises(subprocess.TimeoutExpired):
        _rodar(
            dentro,
            "sh",
            "-c",
            f"(sleep 2; echo x > {marca}) & wait",
            tempo_limite=1,
        )

    time.sleep(1.5)
    assert not marca.exists()


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-043")
def test_sem_isolamento_o_comando_nao_e_executado(pastas, monkeypatch):
    class SemIsolamento(ProcessoComPrazo):
        def rodar(self, argumentos, tempo_limite, ambiente=None, pasta=None):
            codigo = ProcessoIsolado.SEM_ISOLAMENTO
            return subprocess.CompletedProcess(argumentos, codigo, "indisponível")

    processo = ProcessoIsolado(LEITURA, [pastas[0]], processo=SemIsolamento())
    with pytest.raises(IsolamentoIndisponivel):
        processo.rodar(["true"], AMBIENTE, 5)

    def recusa(*argumentos):
        raise OSError(38, "não implementada")

    monkeypatch.setattr(Landlock, "_chamar", recusa)
    with pytest.raises(IsolamentoIndisponivel):
        Landlock()


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-037")
def test_interrupcao_da_espera_encerra_o_comando(tmp_path, monkeypatch):
    marca = tmp_path / "marca.txt"
    espera = subprocess.Popen.communicate

    def interrompida(self, *args, **kwargs):
        # como o gunicorn faz com o worker que passa do tempo
        raise SystemExit(1)

    monkeypatch.setattr(subprocess.Popen, "communicate", interrompida)
    with pytest.raises(SystemExit):
        ProcessoComPrazo().rodar(["sh", "-c", f"sleep 1; echo x > {marca}"], 20)
    monkeypatch.setattr(subprocess.Popen, "communicate", espera)

    time.sleep(1.3)
    assert not marca.exists()


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-037")
def test_prazo_vale_mesmo_se_um_filho_muda_de_sessao():
    inicio = time.monotonic()

    with pytest.raises(subprocess.TimeoutExpired):
        ProcessoComPrazo().rodar(["sh", "-c", "setsid sleep 6 & wait"], 1)

    assert time.monotonic() - inicio < 4


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-043")
def test_como_root_o_comando_roda_sem_privilegio(tmp_path):
    (tmp_path / "a").write_text("a")
    processo = ProcessoIsolado([], [tmp_path, "/dev/null"])
    with mock.patch("os.geteuid", return_value=0), mock.patch("os.chown") as chown:
        argumentos = processo.argumentos(["id"])
        processo._entregar_pastas()

    assert argumentos[-2:] == ["65534", "id"]
    assert processo.argumentos(["id"])[-2:] == ["", "id"]
    entregues = {chamada.args[0].rstrip("/") for chamada in chown.call_args_list}
    assert entregues == {str(tmp_path), str(tmp_path / "a")}


@precisa_de_isolamento
@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-043")
def test_comando_roda_na_pasta_de_escrita(pastas, monkeypatch):
    dentro, fora = pastas
    monkeypatch.chdir(fora)

    assert _rodar(dentro, "pwd").stdout.strip() == str(dentro)
