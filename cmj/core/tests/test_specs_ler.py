"""Leitura das specs por arquivo, ID, spec ou texto (docs/specs/infra/specs-ler.md).

Cada teste monta uma mini-árvore do repositório em tmp_path. O banco não é usado,
mas a fixture autouse do conftest.py exige django_db.
"""

import io
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from django.core.management import call_command

from cmj.core.services import s_specs_ler
from cmj.core.services.s_specs_ler import LinhaDeComando

pytestmark = pytest.mark.django_db

SPEC_CAP = """\
# Teste: capacidade

Status: implementado
Última verificação: 2026-12-18 (commit `abc`)
Código principal: `app/codigo.py`, `app/principal.py`
Testes: `app/tests/test_cap.py`
Quando ler: Antes de mexer no código,
em qualquer parte dele.

Introdução que não é regra.

## Regras

- TST-CAP-001 [implementado] A primeira regra vale sempre (D2). Evidência: `app/codigo.py:1`,
  `app/outro.py::Classe.metodo`.
- TST-CAP-002 [observado] Votação com `app/codigo.py:9` no meio da frase fica. Evidência:
  `app/codigo.py:2` (executado); o resto da frase fica.
  Outra frase.

```text
- TST-CAP-099 [observado] exemplo dentro de bloco
```

- TST-CAP-003 [retirada] Substituída por TST-CAP-001. Antes em `app/antigo.py:1`.

### Parte sem regra em vigor

- TST-CAP-004 [retirada] Removida: não vale.

## Tabela

| TST-CAP-005 [acordado] | coluna \\| com barra | `app/tabela.py:1` |

- TST-CAP-006 [implementado] Subitem de evidência:
  - um detalhe.
  - Evidência: `app/sub.py:1`,
    `app/sub.py:2`.

- TST-CAP-007 [acordado] Ainda sem código. Evidência: a criar.

## Riscos de segurança

- TST-CAP-SEG-001 [Média] [observado] Risco. Evidência: `app/codigo.py:3`.

## Dúvidas

- D1. Primeira dúvida. Evidência:
  `app/codigo.py:4`.
- D2. Segunda dúvida,
  em duas linhas.

  Decisão: sim.
- D3 a D5. Várias numa entrada só.

## Fora do escopo

Nada.
"""

SPEC_DOIS = """\
# Teste: outra

Status: observado
Última verificação: 2026-12-18 (commit `abc`)
Código principal: `app/principal.py`
Testes: nenhum
Quando ler: Ao mexer na outra.

- TST-OUT-001 [observado] Regra que cita a dúvida D4 e D9. Evidência: `app/dois.py:1`.

## Dúvidas

- D4. Dúvida de outra spec.
"""


def escrever(raiz, rel, texto=""):
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(texto), encoding="utf-8")
    return p


@pytest.fixture
def repo(tmp_path):
    escrever(tmp_path, "docs/specs/aaa/dois.md", SPEC_DOIS)
    escrever(tmp_path, "docs/specs/tst/cap.md", SPEC_CAP)
    escrever(tmp_path, "docs/specs/tst/README.md", "- TST-RDM-001 [observado] índice\n")
    return tmp_path


@pytest.fixture
def ler(repo, capsys):
    def rodar(*argumentos):
        codigo = LinhaDeComando.principal(["--raiz", str(repo), *argumentos])
        saida = capsys.readouterr()
        return codigo, saida.out, saida.err

    return rodar


def ids(texto):
    return [
        linha.split()[0] for linha in texto.splitlines() if linha.startswith("TST-")
    ]


@pytest.mark.spec("INFRA-LER-001")
@pytest.mark.parametrize(
    "argumentos",
    [(), ("app/codigo.py", "--diff"), ("--diff", "--busca", "x"), ("a", "--spec", "b")],
)
def test_um_modo_por_chamada(ler, argumentos):
    codigo, saida, erro = ler(*argumentos)
    assert codigo == 2
    assert saida == ""
    assert "um modo só" in erro


@pytest.mark.spec("INFRA-LER-001", "INFRA-LER-004", "INFRA-LER-018")
def test_nada_achado_sai_com_zero(ler):
    assert ler("app/sem.py")[:2] == (0, "nenhuma spec cita `app/sem.py`\n")
    assert ler("--busca", "inexistente")[:2] == (
        0,
        "nenhuma regra em vigor tem essas palavras\n",
    )


@pytest.mark.spec("INFRA-LER-003", "INFRA-LER-012")
def test_por_arquivo_agrupa_por_spec_sem_repetir(ler):
    codigo, saida, _ = ler("app/dois.py", "./app/outro.py", "app/codigo.py")
    assert codigo == 0
    assert ids(saida) == ["TST-OUT-001", "TST-CAP-001", "TST-CAP-002"]
    assert "docs/specs/aaa/dois.md: 1 de 1 regra\n" in saida
    assert "docs/specs/tst/cap.md: 2 de 5 regras\n" in saida
    assert "Outras 3 regras: --spec docs/specs/tst/cap.md" in saida
    assert saida.strip().splitlines()[-1].startswith("2 specs, 3 regras, ")


@pytest.mark.spec("INFRA-LER-003")
def test_risco_e_retirada_nao_entram_por_arquivo(ler):
    _, saida, _ = ler("app/antigo.py")
    assert saida == "nenhuma spec cita `app/antigo.py`\n"
    _, saida, _ = ler("app/codigo.py")
    assert "TST-CAP-SEG-001" not in saida


@pytest.mark.spec("INFRA-LER-004", "INFRA-LER-018")
def test_codigo_principal_sem_regra_sai_numa_linha_depois_das_regras(ler):
    _, saida, _ = ler("app/principal.py", "app/outro.py")
    blocos = saida.split("\n\n")
    assert blocos[-2] == (
        "docs/specs/aaa/dois.md: nenhuma regra cita o arquivo; "
        "ele está no Código principal"
    )
    assert blocos[0].startswith("docs/specs/tst/cap.md: 1 de ")
    assert blocos[-1].startswith("2 specs, 1 regra, ")


@pytest.mark.spec("INFRA-LER-002", "INFRA-LER-018")
def test_alvos_misturados_saem_arquivos_e_depois_ids(ler):
    _, saida, _ = ler("TST-OUT-001", "app/outro.py")
    assert ids(saida) == ["TST-CAP-001", "TST-OUT-001"]
    assert saida.index("1 spec, 1 regra") < saida.index("TST-OUT-001")


@pytest.mark.spec("INFRA-LER-005", "INFRA-LER-012", "INFRA-LER-014")
def test_por_id_traz_a_duvida_inteira_sem_contagem(ler):
    _, saida, _ = ler("TST-CAP-001")
    assert saida == (
        "docs/specs/tst/cap.md\n"
        "TST-CAP-001 [implementado] A primeira regra vale sempre (D2).\n"
        "D2. Segunda dúvida,\n  em duas linhas.\n\n  Decisão: sim.\n"
    )


@pytest.mark.spec("INFRA-LER-005")
def test_por_id_aceita_retirada_e_avisa_o_que_nao_existe(ler):
    codigo, saida, erro = ler("TST-CAP-003", "TST-CAP-777")
    assert codigo == 1
    assert "[retirada] Substituída por TST-CAP-001." in saida
    assert "TST-CAP-777" in erro


@pytest.mark.spec("INFRA-LER-005", "INFRA-LER-014")
def test_duvida_so_da_mesma_spec_e_intervalo(ler, repo):
    _, saida, _ = ler("TST-OUT-001")
    assert "D4. Dúvida de outra spec." in saida
    assert saida.count("D9") == 1  # só na regra: não há dúvida D9
    escrever(
        repo,
        "docs/specs/aaa/tres.md",
        "- TST-TRE-001 [observado] Ver D4. Evidência: `a.py:1`.\n\n"
        "- D3 a D5. Várias.\n- D6. Outra.\n",
    )
    _, saida, _ = ler("TST-TRE-001", "--evidencias")
    assert saida.endswith("D3 a D5. Várias.\n")


@pytest.mark.spec("INFRA-LER-006")
@pytest.mark.parametrize("caminho", ["tst/cap.md", "docs/specs/tst/cap.md"])
def test_por_spec_traz_titulo_cabecalho_e_secoes_com_regra(ler, caminho):
    codigo, saida, _ = ler("--spec", caminho)
    assert codigo == 0
    assert saida.startswith(
        "docs/specs/tst/cap.md: 5 de 5 regras\n# Teste: capacidade\n\nStatus:"
    )
    assert "## Regras\nTST-CAP-001" in saida
    assert "## Tabela\nTST-CAP-005" in saida
    assert "Parte sem regra" not in saida
    assert "Riscos de segurança" not in saida
    assert "Introdução" not in saida
    assert ids(saida) == [f"TST-CAP-00{n}" for n in (1, 2, 5, 6, 7)]


@pytest.mark.spec("INFRA-LER-006", "INFRA-LER-022")
@pytest.mark.parametrize(
    "caminho",
    ["../../segredo.md", "/etc/passwd", "tst/README.md", "tst/nada.md"],
)
def test_por_spec_so_le_spec_de_docs_specs(ler, repo, caminho):
    escrever(repo, "segredo.md", "- TST-SEG-001 [observado] conteúdo\n")
    codigo, saida, erro = ler("--spec", caminho)
    assert (codigo, saida) == (2, "")
    assert "docs/specs" in erro


@pytest.mark.spec("INFRA-LER-007")
def test_busca_ignora_caixa_acento_e_evidencia(ler):
    _, saida, _ = ler("--busca", "VOTACAO frase")
    assert ids(saida) == ["TST-CAP-002"]
    _, saida, _ = ler("--busca", "executado")
    assert ids(saida) == []


@pytest.mark.spec("INFRA-LER-007")
def test_busca_por_area(ler):
    _, saida, _ = ler("--busca", "regra", "--area", "aaa")
    assert ids(saida) == ["TST-OUT-001"]


@pytest.mark.spec("INFRA-LER-008", "INFRA-LER-018")
def test_busca_longa_sai_uma_linha_por_regra(ler, repo):
    regras = "".join(
        f"- TST-MUI-{n:03} [observado] Repetida `a.b` {'x' * 200}. Segunda frase.\n"
        f"  Terceira. Evidência: `a.py:1`.\n"
        for n in range(1, 22)
    )
    escrever(repo, "docs/specs/aaa/muitas.md", regras)
    _, saida, _ = ler("--busca", "repetida")
    linhas = [li for li in saida.splitlines() if li.startswith("TST-")]
    assert len(linhas) == 21
    assert linhas[0].startswith("TST-MUI-001 [observado] Repetida `a.b` xxx")
    assert len(linhas[0]) == len("TST-MUI-001 [observado] ") + 160
    _, saida, _ = ler("--busca", "repetida", "--json")
    assert json.loads(saida)["specs"][0]["regras"][0]["texto"] == linhas[0]
    _, saida, _ = ler("--busca", "terceira primeira")
    assert ids(saida) == []


@pytest.mark.spec("INFRA-LER-010", "INFRA-LER-011", "INFRA-LER-016")
def test_texto_sem_evidencia(ler):
    _, saida, _ = ler(*(f"TST-CAP-00{n}" for n in (1, 2, 5, 6, 7)))
    # a lista mistura evidência por linha e por símbolo, e sai inteira
    assert "TST-CAP-001 [implementado] A primeira regra vale sempre (D2).\n" in saida
    assert (
        "TST-CAP-002 [observado] Votação com `app/codigo.py:9` no meio da frase fica.\n"
        "  o resto da frase fica.\n"
        "  Outra frase.\n" in saida
    )
    assert "TST-CAP-005 [acordado] coluna | com barra `app/tabela.py:1`\n" in saida
    assert "  - um detalhe.\n\n" in saida
    assert "  -\n" not in saida
    assert "Ainda sem código. Evidência: a criar." in saida


@pytest.mark.spec("INFRA-LER-010", "INFRA-LER-011")
def test_evidencias_a_pedido_saem_como_na_spec(ler):
    _, saida, _ = ler("TST-CAP-002", "--evidencias")
    assert saida == (
        "docs/specs/tst/cap.md\n"
        "TST-CAP-002 [observado] Votação com `app/codigo.py:9` no meio da frase fica. "
        "Evidência:\n  `app/codigo.py:2` (executado); o resto da frase fica.\n"
        "  Outra frase.\n"
    )


@pytest.mark.spec("INFRA-LER-012")
def test_rodape_conta_as_palavras_das_regras_e_das_specs(ler, repo):
    escrever(
        repo,
        "docs/specs/aaa/grande.md",
        "- TST-GRA-001 [observado] Evidência: `g.py:1`.\n\n" + "palavra " * 1200,
    )
    _, saida, _ = ler("g.py")
    assert saida.strip().endswith("1 spec, 1 regra, 2 palavras (specs inteiras: 1.205)")


@pytest.mark.spec("INFRA-LER-013")
def test_json(ler):
    _, saida, _ = ler("TST-CAP-001", "--json")
    dados = json.loads(saida)
    spec = dados["specs"][0]
    assert spec["arquivo"] == "docs/specs/tst/cap.md"
    assert spec["regras_em_vigor"] == 5
    assert spec["so_codigo_principal"] is False
    assert spec["regras"][0]["id"] == "TST-CAP-001"
    assert spec["regras"][0]["marcadores"] == ["implementado"]
    assert dados["duvidas"][0]["numero"] == 2
    assert dados["palavras"] == len(spec["regras"][0]["texto"].split())
    assert dados["palavras_das_specs"] > dados["palavras"]


def git(raiz, *argumentos):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *argumentos],
        cwd=raiz,
        check=True,
        capture_output=True,
    )


@pytest.mark.spec("INFRA-LER-009", "INFRA-LER-018", "INFRA-LER-021")
def test_diff_do_branch(ler, repo):
    git(repo, "init", "-b", "master")
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "base")
    assert ler("--diff")[:2] == (0, "nenhum arquivo alterado no branch\n")
    escrever(repo, "app/dois.py", "a = 1\n")
    _, saida, _ = ler("--diff")
    assert ids(saida) == ["TST-OUT-001"]
    for base in ("nao-existe", "--output=x"):
        codigo, _, erro = ler("--diff", f"--base={base}")
        assert codigo == 2
        assert "base" in erro
    assert not (repo / "x").exists()


@pytest.mark.spec("INFRA-LER-017")
@pytest.mark.parametrize(
    "argumentos",
    [("app/a.py", "--base", "x"), ("app/a.py", "--area", "tst"), ("--busca", " ")],
)
def test_opcao_fora_do_modo_e_erro_de_uso(ler, argumentos):
    assert ler(*argumentos)[:2] == (2, "")


def arvore(raiz):
    return {p: p.stat().st_mtime_ns for p in raiz.rglob("*")}


@pytest.mark.spec("INFRA-LER-020")
def test_nao_altera_arquivo(ler, repo):
    antes = arvore(repo)
    ler("app/codigo.py", "TST-CAP-001")
    ler("--spec", "tst/cap.md")
    ler("--busca", "regra")
    assert arvore(repo) == antes


@pytest.mark.spec("INFRA-LER-015", "INFRA-LER-023")
def test_execucao_direta_sem_django_e_sem_ler_testes(repo):
    escrever(repo, "app/tests/test_cap.py", "isto não é python (\n")
    executado = subprocess.run(
        [
            sys.executable,
            "-X",
            "importtime",
            s_specs_ler.__file__,
            "--raiz",
            str(repo),
            "app/codigo.py",
        ],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    assert executado.returncode == 0
    assert "TST-CAP-001" in executado.stdout
    assert "django" not in executado.stderr


@pytest.mark.spec("INFRA-LER-015")
def test_manage_responde_o_mesmo_que_a_execucao_direta(capsys):
    argumentos = ["INFRA-LER-001", "app/sem-spec.py"]
    saida = io.StringIO()
    call_command("specs_ler", *argumentos, stdout=saida)
    assert LinhaDeComando.principal(argumentos) == 0
    assert saida.getvalue() == capsys.readouterr().out
    assert Path(s_specs_ler.RAIZ_DO_PROJETO, "docs/specs").is_dir()


@pytest.mark.spec("INFRA-LER-030")
def test_indice_tem_uma_linha_por_spec_e_o_readme_abre_a_area(ler):
    codigo, saida, _ = ler("--indice")
    assert codigo == 0
    assert saida == (
        "aaa/dois.md: Teste: outra. Quando ler: Ao mexer na outra.\n"
        "tst/README.md: índice e roteiro da área\n"
        "tst/cap.md: Teste: capacidade. Quando ler: Antes de mexer no código, "
        "em qualquer parte dele.\n"
    )


@pytest.mark.spec("INFRA-LER-030", "INFRA-LER-001")
def test_indice_de_uma_area(ler):
    _, saida, _ = ler("--indice", "aaa")
    assert saida.splitlines() == [
        "aaa/dois.md: Teste: outra. Quando ler: Ao mexer na outra."
    ]
    assert ler("--indice", "zzz")[:2] == (0, "nenhuma spec na área `zzz`\n")
    assert ler("--indice", "--busca", "x")[0] == 2


@pytest.mark.spec("INFRA-LER-031")
def test_indice_em_json(ler):
    _, saida, _ = ler("--indice", "tst", "--json")
    assert json.loads(saida) == {
        "indice": [
            {
                "arquivo": "tst/README.md",
                "titulo": "índice e roteiro da área",
                "quando_ler": "",
            },
            {
                "arquivo": "tst/cap.md",
                "titulo": "Teste: capacidade",
                "quando_ler": "Antes de mexer no código, em qualquer parte dele.",
            },
        ]
    }


@pytest.fixture
def branch(repo):
    """O ``repo`` num branch próprio, saído de um ``master`` já commitado."""
    git(repo, "init", "-b", "master")
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "base")
    git(repo, "checkout", "-b", "tarefa")
    return repo


def alterar(raiz, rel, antigo, novo):
    arquivo = raiz / rel
    arquivo.write_text(arquivo.read_text().replace(antigo, novo), encoding="utf-8")


@pytest.mark.spec("INFRA-LER-046", "INFRA-LER-048")
def test_folha_de_acordo_so_traz_regra_nova_ou_alterada(ler, branch):
    cap = "docs/specs/tst/cap.md"
    alterar(branch, cap, "A primeira regra vale sempre", "A primeira regra mudou")
    alterar(branch, cap, "[observado] Votação", "[acordado] Votação")
    # só a evidência e só a quebra de linha: não contam
    alterar(branch, cap, "`app/sub.py:2`", "`app/sub.py:9`")
    alterar(branch, cap, "[acordado] Ainda sem", "[acordado]\n  Ainda sem")
    escrever(branch, "docs/specs/aaa/nova.md", "- TST-NOV-001 [desejado] Nova.\n")
    git(branch, "commit", "-am", "um commit")  # a spec nova fica sem rastrear

    codigo, saida, _ = ler("--diff", "--novas")
    assert codigo == 0
    assert saida == (
        "docs/specs/aaa/nova.md: 1 nova\n"
        "nova      TST-NOV-001 [desejado] Nova.\n"
        "\n"
        "docs/specs/tst/cap.md: 2 alteradas\n"
        "alterada  TST-CAP-001 [implementado] A primeira regra mudou (D2).\n"
        "alterada  TST-CAP-002 [acordado] Votação com `app/codigo.py:9` no meio da "
        "frase fica.\n  o resto da frase fica.\n  Outra frase.\n"
        "\n"
        "2 specs, 3 regras, 27 palavras\n"
    )
    _, saida, _ = ler("--diff", "--novas", "--json")
    regras = [r for s in json.loads(saida)["specs"] for r in s["regras"]]
    assert [r["situacao"] for r in regras] == ["nova", "alterada", "alterada"]


@pytest.mark.spec("INFRA-LER-048")
def test_folha_compara_com_o_commit_de_onde_o_branch_saiu(ler, branch):
    git(branch, "checkout", "master")
    alterar(branch, "docs/specs/aaa/dois.md", "cita a dúvida", "citava a dúvida")
    git(branch, "commit", "-am", "master andou")
    git(branch, "checkout", "tarefa")
    assert ler("--diff", "--novas")[1] == "nenhuma regra nova nem alterada no branch\n"


@pytest.mark.spec("INFRA-LER-047")
def test_folha_sem_mudanca_e_fora_do_diff(ler, branch):
    escrever(branch, "app/dois.py", "a = 1\n")
    assert ler("--diff", "--novas")[:2] == (
        0,
        "nenhuma regra nova nem alterada no branch\n",
    )
    codigo, saida, erro = ler("app/dois.py", "--novas")
    assert (codigo, saida) == (2, "")
    assert "--novas só vale com --diff" in erro


@pytest.mark.spec("INFRA-LER-048")
def test_folha_traz_risco_e_retirada_e_nao_a_regra_apagada(ler, branch):
    cap = "docs/specs/tst/cap.md"
    alterar(branch, cap, "[implementado] A primeira", "[retirada] A primeira")
    alterar(branch, cap, "Risco. Evidência", "Outro risco. Evidência")
    alterar(
        branch,
        "docs/specs/aaa/dois.md",
        "- TST-OUT-001 [observado] Regra que cita a dúvida D4 e D9. "
        "Evidência: `app/dois.py:1`.\n",
        "",
    )
    _, saida, _ = ler("--diff", "--novas")
    assert ids(saida) == []
    assert [
        li.split()[1] for li in saida.splitlines() if li.startswith("alterada")
    ] == [
        "TST-CAP-001",
        "TST-CAP-SEG-001",
    ]
    assert "aaa/dois.md" not in saida
    assert saida.strip().endswith("palavras")
