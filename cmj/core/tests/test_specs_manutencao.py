"""Relatório de manutenção das specs (docs/specs/infra/specs-ler.md).

Cada teste monta um repositório git de exemplo em tmp_path. O banco não é usado,
mas a fixture autouse do conftest.py exige django_db.
"""

import io
import os
import subprocess
import sys

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from cmj.core.services import s_specs_manutencao
from cmj.core.services.s_specs_manutencao import LinhaDeComando

pytestmark = pytest.mark.django_db


def git(raiz, *argumentos, data="2026-01-01"):
    ambiente = {
        **os.environ,
        "GIT_AUTHOR_DATE": f"{data}T12:00:00",
        "GIT_COMMITTER_DATE": f"{data}T12:00:00",
    }
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *argumentos],
        cwd=raiz,
        env=ambiente,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def escrever(raiz, rel, texto):
    arquivo = raiz / rel
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(texto, encoding="utf-8")


def commit(raiz, data, **arquivos):
    for rel, texto in arquivos.items():
        escrever(
            raiz, rel.replace("__", "/") + (".md" if "docs" in rel else ".py"), texto
        )
    git(raiz, "add", "-A")
    git(raiz, "commit", "-m", "c", "--allow-empty", data=data)
    return git(raiz, "rev-parse", "--short=9", "HEAD")


def spec(verificacao, codigo="`app/a.py`", regras="- TST-A-001 [observado] Curta.\n"):
    return (
        "# Teste: spec\n\nStatus: observado\n"
        f"Última verificação: {verificacao}\n"
        f"Código principal: {codigo}\nTestes: nenhum\n"
        f"Quando ler: Antes de mexer.\n\n{regras}"
    )


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-b", "master")
    return tmp_path


@pytest.fixture
def relatorio(repo, capsys):
    def rodar():
        assert LinhaDeComando.principal(["--raiz", str(repo)]) == 0
        frescor, tamanho = capsys.readouterr().out.split("\n\nTamanho\n")
        return frescor.splitlines()[1:], tamanho.splitlines()

    return rodar


@pytest.mark.spec("INFRA-LER-041", "INFRA-LER-042")
def test_conta_os_commits_no_codigo_que_nao_tocaram_a_spec(repo, relatorio):
    base = commit(repo, "2026-01-01", app__a="1\n", app__b="1\n")
    um = spec(f"2026-01-01 (commit `{base}`)")
    dois = spec("2026-01-01", codigo="`app/b.py`")
    commit(repo, "2026-01-01", docs__specs__tst__um=um, docs__specs__tst__dois=dois)
    commit(repo, "2026-01-02", app__b="2\n")
    for n in (2, 3):
        commit(repo, "2026-01-02", app__a=f"{n}\n")
    # spec e código juntos: quem alterou a spec a conferiu
    commit(repo, "2026-01-03", app__a="4\n", docs__specs__tst__um=um + "\nNota.\n")
    assert relatorio()[0] == [
        "docs/specs/tst/um.md: 2 commits desde 2026-01-01",
        "docs/specs/tst/dois.md: 1 commit desde 2026-01-01",
    ]


@pytest.mark.spec("INFRA-LER-041")
def test_spec_sem_commit_depois_nao_aparece(repo, relatorio):
    commit(repo, "2026-01-01", app__a="1\n")
    commit(repo, "2026-01-01", docs__specs__tst__um=spec("2026-01-01"))
    assert relatorio()[0] == ["nenhuma spec"]


@pytest.mark.spec("INFRA-LER-042")
def test_hash_vale_antes_da_data(repo, relatorio):
    base = commit(repo, "2026-01-05", app__a="1\n")
    commit(repo, "2026-01-05", app__a="2\n")
    # no mesmo dia: pela data, o commit não contaria
    um = spec(f"2026-01-05 (commit `{base}`)")
    commit(repo, "2026-01-05", docs__specs__tst__um=um)
    assert relatorio()[0] == ["docs/specs/tst/um.md: 1 commit desde 2026-01-05"]


@pytest.mark.spec("INFRA-LER-042")
@pytest.mark.parametrize("hash_", ["0123456789", "fora"])
def test_hash_desconhecido_ou_fora_do_head_cai_na_data(repo, relatorio, hash_):
    commit(repo, "2026-01-01", app__a="1\n")
    if hash_ == "fora":
        git(repo, "checkout", "-b", "outro")
        hash_ = commit(repo, "2026-01-01", app__c="1\n")
        git(repo, "checkout", "master")
    um = spec(f"2026-01-01 (commit `{hash_}`)")
    commit(repo, "2026-01-01", docs__specs__tst__um=um)
    commit(repo, "2026-01-02", app__a="2\n")
    assert relatorio()[0] == ["docs/specs/tst/um.md: 1 commit desde 2026-01-01"]


@pytest.mark.spec("INFRA-LER-044")
def test_sem_caminho_nao_entra_e_sem_data_e_avisada(repo, relatorio):
    commit(repo, "2026-01-01", app__a="1\n")
    commit(
        repo,
        "2026-01-01",
        docs__specs__tst__um=spec("sem data"),
        docs__specs__tst__dois=spec("2026-01-01", codigo="a criar"),
    )
    commit(repo, "2026-01-02", app__a="2\n")
    assert relatorio()[0] == ["docs/specs/tst/um.md: sem data na Última verificação"]


@pytest.mark.spec("INFRA-LER-044")
def test_sem_git_o_tamanho_sai_assim_mesmo(tmp_path, capsys):
    escrever(tmp_path, "docs/specs/tst/um.md", spec("2026-01-01"))
    assert LinhaDeComando.principal(["--raiz", str(tmp_path)]) == 0
    saida = capsys.readouterr().out
    assert "não calculado: git rev-list falhou" in saida
    assert "nenhuma spec nem regra acima do limite" in saida


@pytest.mark.spec("INFRA-LER-043", "INFRA-LER-045")
def test_tamanho_conta_sem_a_evidencia_e_ordena(tmp_path, relatorio, repo):
    def regra(n, palavras, marcador="observado"):
        # o ID e o marcador são duas das palavras
        texto = " ".join(["p"] * (palavras - 2))
        return f"- TST-A-{n:03} [{marcador}] {texto} Evidência: `a.py:1`.\n\n"

    grandes = "".join(regra(n, 100) for n in range(10, 36))
    regras = regra(1, 80) + regra(2, 81) + regra(3, 200, "retirada") + grandes
    escrever(repo, "docs/specs/tst/um.md", spec("2026-01-01", regras=regras))
    commit(repo, "2026-01-01")
    linhas = relatorio()[1]
    assert linhas[0] == (
        "docs/specs/tst/um.md: 2.761 palavras na visão de contrato (limite 2.500)"
    )
    assert linhas[1] == "TST-A-010: 100 palavras (limite 80)"
    assert linhas[-1] == "TST-A-002: 81 palavras (limite 80)"
    assert len(linhas) == 28


@pytest.mark.spec("INFRA-LER-040", "INFRA-LER-049")
def test_execucao_direta_sem_django_e_sem_alterar_arquivo(repo):
    commit(repo, "2026-01-01", docs__specs__tst__um=spec("2026-01-01"))
    antes = {p: p.stat().st_mtime_ns for p in (repo / "docs").rglob("*")}
    executado = subprocess.run(
        [
            sys.executable,
            "-X",
            "importtime",
            s_specs_manutencao.__file__,
            "--raiz",
            str(repo),
        ],
        capture_output=True,
        text=True,
    )
    assert executado.returncode == 0
    assert executado.stdout.startswith("Código alterado")
    assert "django" not in executado.stderr
    assert {p: p.stat().st_mtime_ns for p in (repo / "docs").rglob("*")} == antes


@pytest.mark.spec("INFRA-LER-040")
def test_specs_check_com_frescor_nao_falha():
    saida = io.StringIO()
    call_command("specs_check", "--frescor", stdout=saida)
    assert saida.getvalue().startswith("Código alterado")


@pytest.mark.spec("INFRA-LER-045")
@pytest.mark.parametrize("opcao", [["--json"], ["--spec", "x.md"]])
def test_frescor_nao_combina_com_as_opcoes_da_checagem(opcao):
    with pytest.raises(CommandError):
        call_command("specs_check", "--frescor", *opcao)


@pytest.mark.spec("INFRA-LER-044")
def test_valem_o_primeiro_hash_e_a_primeira_data(repo, relatorio):
    primeiro = commit(repo, "2026-01-01", app__a="1\n")
    segundo = commit(repo, "2026-01-02", app__a="2\n")
    um = spec(
        f"2026-01-01 (commit `{primeiro}`); TST-A-001 em 2026-01-02 (`{segundo}`)"
    )
    commit(repo, "2026-01-02", docs__specs__tst__um=um)
    assert relatorio()[0] == ["docs/specs/tst/um.md: 1 commit desde 2026-01-01"]
