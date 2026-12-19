"""Alcance dos testes de uma tarefa (docs/specs/infra/testes.md).

Cada teste monta uma mini-árvore do repositório em tmp_path. O banco não é usado,
mas a fixture autouse do conftest.py exige django_db.
"""

import dataclasses
import io
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from django.core.management import call_command

from cmj.core.services import s_testes_alcance
from cmj.core.services.s_testes_alcance import (
    Ambiente,
    ConfiguracaoDoAlcance,
    DiffDoBranch,
    ErroDeAlcance,
    Gatilho,
    Git,
    RelatorioDoPlano,
    Sentinela,
    ServicoDeAlcance,
)
from cmj.settings.perfil import PERFIS, EscolhaDoPerfil

pytestmark = pytest.mark.django_db

PUBLICO = Ambiente("PERFIL_DE_IMPLANTACAO=publico")
ISOLADO = Ambiente("PERFIL_DE_IMPLANTACAO=isolado")

CONFIGURACAO = ConfiguracaoDoAlcance(
    gatilhos=(
        Gatilho("nó de base", ("app/base.py", "base/*")),
        Gatilho(
            "perfil de implantação",
            ("app/perfil.py",),
            (PUBLICO, ISOLADO),
        ),
    ),
    ignorados=("_frontend/*/dist/*",),
    documentos=("docs/*", "*.md"),
    ambiente_do_teste={"app/tests/test_so_publico.py": PUBLICO},
    paralelo_a_partir_de=3,
)

SPEC = """\
# Teste: capacidade

Status: implementado
Última verificação: 2026-12-14 (commit `abc`)
Código principal: `app/codigo.py`, `app/outro.py`, `app/pasta/`, `app/views_*.py`
Testes: `app/tests/test_cap.py`, `app/tests/test_so_publico.py`
Quando ler: Antes de mexer no código.

- TST-CAP-001 [implementado] Regra. Evidência: `app/codigo.py:1`.
- TST-CAP-002 [implementado] Outra. Evidência: `app/codigo.py:2`,
  `app/hub.py:1`.
- TST-CAP-003 [observado] Sem teste. Evidência: `app/outro.py:1`.
- TST-CAP-004 [retirada] Substituída por TST-CAP-001. Antes em `app/antigo.py:1`.
- TST-CAP-005 [implementado] Só no perfil. Evidência: `app/hub.py:2`.
"""

SPEC_DA_PASTA = """\
# Teste: pasta inteira

Status: implementado
Última verificação: 2026-12-14 (commit `abc`)
Código principal: `mod/codigo.py`
Testes: `mod/tests/test_a.py`, `mod/tests/test_b.py`
Quando ler: Antes de mexer no módulo.

- TST-MOD-001 [implementado] Regra. Evidência: `mod/codigo.py:1`.
"""


def escrever(raiz, rel, texto=""):
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(texto), encoding="utf-8")
    return p


@pytest.fixture
def repo(tmp_path):
    for rel in (
        "app/codigo.py",
        "app/outro.py",
        "app/hub.py",
        "app/antigo.py",
        "app/sem_spec.py",
        "app/solto.py",
        "app/base.py",
        "app/perfil.py",
        "app/models.py",
        "app/pasta/dentro.py",
        "app/views_x.py",
        "mod/codigo.py",
    ):
        escrever(tmp_path, rel, "a = 1\n" * 5)
    escrever(tmp_path, "docs/specs/README.md", "exemplo\n")
    escrever(tmp_path, "docs/specs/tst/cap.md", SPEC)
    escrever(tmp_path, "docs/specs/tst/mod.md", SPEC_DA_PASTA)
    escrever(
        tmp_path,
        "app/tests/test_cap.py",
        """\
        import pytest


        @pytest.mark.spec("TST-CAP-001")
        def test_um():
            pass


        @pytest.mark.spec("TST-CAP-002")
        def test_dois():
            pass


        def test_sem_marca():
            pass
        """,
    )
    escrever(
        tmp_path,
        "app/tests/test_so_publico.py",
        """\
        import pytest

        pytestmark = [pytest.mark.spec("TST-CAP-005")]


        def test_no_perfil():
            pass
        """,
    )
    escrever(tmp_path, "app/tests/test_legado.py", "from app import sem_spec\n")
    escrever(tmp_path, "app/tests/apoio.py", "DADO = 1\n")
    escrever(tmp_path, "app/tests/test_usa_apoio.py", "from .apoio import DADO\n")
    escrever(tmp_path, "mod/tests/test_a.py", "import pytest\n")
    escrever(tmp_path, "mod/tests/test_b.py", "import pytest\n")
    escrever(tmp_path, "mod/tests/conftest.py", "import pytest\n")
    escrever(tmp_path, "outro/tests/test_de_fora.py", "from app import sem_spec\n")
    return tmp_path


def plano(repo, *arquivos, largo=False, configuracao=CONFIGURACAO):
    servico = ServicoDeAlcance.from_settings(
        raiz=repo, arquivos=arquivos, configuracao=configuracao
    )
    return servico.plano(largo=largo)


def comandos(plano_, degrau=2):
    return [p.comando for p in plano_.do_degrau(degrau)]


# --- degrau 2: do arquivo ao teste ---------------------------------------------


@pytest.mark.spec("INFRA-TST-007", "INFRA-TST-014")
def test_codigo_citado_em_regra_roda_so_os_testes_dessas_regras(repo):
    p = plano(repo, "app/codigo.py")

    assert comandos(p) == [
        "python -m pytest app/tests/test_cap.py --spec-id TST-CAP-001,TST-CAP-002 -rfE"
    ]
    assert p.do_degrau(2)[0].porque == (
        "app/tests/test_cap.py <- TST-CAP-001, TST-CAP-002 <- app/codigo.py",
    )
    assert p.sem_teste == ()


@pytest.mark.spec("INFRA-TST-007")
def test_evidencia_por_simbolo_leva_aos_mesmos_testes_que_a_por_linha(repo):
    por_linha = plano(repo, "app/codigo.py")

    com_simbolo = SPEC.replace("`app/codigo.py:1`", "`app/codigo.py::Classe.metodo`")
    com_simbolo = com_simbolo.replace("`app/codigo.py:2`", "`app/codigo.py::funcao`")
    assert "app/codigo.py:1" not in com_simbolo and "app/codigo.py:2" not in com_simbolo
    escrever(repo, "docs/specs/tst/cap.md", com_simbolo)

    assert plano(repo, "app/codigo.py") == por_linha


@pytest.mark.spec("INFRA-TST-007")
def test_regra_retirada_nao_liga_arquivo_a_teste(repo):
    p = plano(repo, "app/antigo.py")

    assert comandos(p) == []
    assert [arquivo for arquivo, _motivo in p.sem_teste] == ["app/antigo.py"]


@pytest.mark.spec("INFRA-TST-008")
@pytest.mark.parametrize(
    "arquivo", ["app/outro.py", "app/pasta/dentro.py", "app/views_x.py"]
)
def test_sem_teste_nas_regras_roda_os_testes_do_cabecalho_da_spec(repo, arquivo):
    p = plano(repo, arquivo)

    assert comandos(p) == [
        "python -m pytest app/tests/test_cap.py -rfE",
        "PERFIL_DE_IMPLANTACAO=publico python -m pytest "
        "app/tests/test_so_publico.py -rfE",
    ]
    assert (
        f"app/tests/test_cap.py <- Testes de docs/specs/tst/cap.md <- {arquivo}"
        in p.do_degrau(2)[0].porque
    )


@pytest.mark.spec("INFRA-TST-008")
def test_fonte_de_frontend_nao_roda_os_testes_do_cabecalho_da_spec(repo):
    escrever(
        repo,
        "docs/specs/tst/tela.md",
        SPEC_DA_PASTA.replace("TST-MOD", "TST-TEL").replace(
            "`mod/codigo.py`", "`_frontend/v6/src/modules/tela/`"
        ),
    )

    p = plano(repo, "_frontend/v6/src/modules/tela/Tela.vue")

    assert comandos(p) == []
    assert p.sem_teste == ()


@pytest.mark.spec("INFRA-TST-009")
@pytest.mark.parametrize(
    "importacao",
    [
        "from app import sem_spec",
        "from app.sem_spec import a",
        "import app.sem_spec",
        "from .. import sem_spec",
        "from ..sem_spec import a",
        "def f():\n    from app.sem_spec import a",
    ],
)
def test_sem_spec_roda_os_testes_do_app_que_importam_o_modulo(repo, importacao):
    escrever(repo, "app/tests/test_legado.py", importacao + "\n")

    p = plano(repo, "app/sem_spec.py")

    # o teste de outro app que importa o módulo fica fora
    assert comandos(p) == ["python -m pytest app/tests/test_legado.py -rfE"]
    assert p.do_degrau(2)[0].porque == (
        "app/tests/test_legado.py <- importa o módulo <- app/sem_spec.py",
    )


@pytest.mark.spec("INFRA-TST-009")
def test_nome_parecido_nao_e_importacao(repo):
    escrever(repo, "app/tests/test_legado.py", "from app import sem_spec_outro\n")

    assert comandos(plano(repo, "app/sem_spec.py")) == []


@pytest.mark.spec("INFRA-TST-010")
def test_arquivo_sem_teste_ligado_deixa_o_degrau_vazio_e_aparece_no_relatorio(repo):
    p = plano(repo, "app/solto.py")

    assert comandos(p) == []
    assert p.sem_teste == (
        ("app/solto.py", "nenhuma regra, spec ou teste do app alcança o arquivo"),
    )
    texto = RelatorioDoPlano(p).texto()
    assert "Sem teste ligado:\n  app/solto.py:" in texto
    assert "regras tocadas (uma vez por parte, antes do commit):\n  nada a rodar" in (
        texto
    )


@pytest.mark.spec("INFRA-TST-005")
def test_arquivo_de_teste_alterado_roda_inteiro(repo):
    p = plano(repo, "app/tests/test_cap.py")

    assert comandos(p) == ["python -m pytest app/tests/test_cap.py -rfE"]
    assert p.do_degrau(2)[0].porque == ("app/tests/test_cap.py <- alterado",)


@pytest.mark.spec("INFRA-TST-005")
def test_arquivo_de_teste_removido_nao_vira_alvo(repo):
    p = plano(repo, "app/tests/test_que_saiu.py")

    assert comandos(p) == []
    assert p.sem_teste == ()


@pytest.mark.spec("INFRA-TST-014")
def test_arquivo_que_entra_inteiro_nao_e_cortado_por_regra(repo):
    p = plano(repo, "app/codigo.py", "app/tests/test_cap.py")

    assert comandos(p) == ["python -m pytest app/tests/test_cap.py -rfE"]


@pytest.mark.spec("INFRA-TST-014")
def test_inteiros_e_cortados_saem_em_chamadas_separadas(repo):
    p = plano(repo, "app/codigo.py", "app/sem_spec.py")

    assert comandos(p) == [
        "python -m pytest app/tests/test_legado.py -rfE",
        "python -m pytest app/tests/test_cap.py --spec-id TST-CAP-001,TST-CAP-002 -rfE",
    ]


@pytest.mark.spec("INFRA-TST-006")
def test_arquivo_de_apoio_roda_os_testes_da_pasta_que_o_citam(repo):
    p = plano(repo, "app/tests/apoio.py")

    assert comandos(p) == ["python -m pytest app/tests/test_usa_apoio.py -rfE"]
    assert p.do_degrau(2)[0].porque == (
        "app/tests/test_usa_apoio.py <- cita apoio.py <- app/tests/apoio.py",
    )


@pytest.mark.spec("INFRA-TST-006", "INFRA-TST-014")
def test_conftest_de_pasta_roda_a_pasta_e_nao_repete_arquivo_dela(repo):
    p = plano(repo, "mod/tests/conftest.py", "mod/tests/test_a.py")

    assert comandos(p) == ["python -m pytest mod/tests -n auto -rfE"]


@pytest.mark.spec("INFRA-TST-014", "INFRA-TST-015")
@pytest.mark.parametrize("arquivo", ["mod/tests/test_a.py", "mod/codigo.py"])
def test_arquivo_com_ambiente_sai_a_parte_ainda_que_a_pasta_rode(repo, arquivo):
    configuracao = dataclasses.replace(
        CONFIGURACAO, ambiente_do_teste={"mod/tests/test_a.py": ISOLADO}
    )

    p = plano(repo, "mod/tests/conftest.py", arquivo, configuracao=configuracao)

    pasta, a_parte = sorted(comandos(p), reverse=True)
    assert pasta == "python -m pytest mod/tests -n auto -rfE"
    assert a_parte.startswith(
        "PERFIL_DE_IMPLANTACAO=isolado python -m pytest mod/tests/test_a.py"
    )


@pytest.mark.spec("INFRA-TST-011")
@pytest.mark.parametrize(
    "arquivo",
    [
        "_frontend/v8/src/a.js",
        "_frontend/v8/tests/core/a.spec.js",
        "_templates/v8/v8/pagina.html",
    ],
)
def test_frontend_e_template_do_v8_pedem_o_vitest_inteiro(repo, arquivo):
    p = plano(repo, arquivo, "_frontend/v8/src/b.css")

    assert comandos(p) == ["(cd _frontend/v8 && npx vitest run)"]


@pytest.mark.spec("INFRA-TST-011")
def test_arquivo_do_v8_citado_em_regra_soma_os_testes_python(repo):
    escrever(
        repo,
        "docs/specs/tst/tela.md",
        SPEC_DA_PASTA.replace("TST-MOD", "TST-TEL").replace(
            "`mod/codigo.py:1`", "`_templates/v8/v8/pagina.html:1`"
        ),
    )
    escrever(repo, "_templates/v8/v8/pagina.html", "<p></p>\n")
    escrever(
        repo,
        "mod/tests/test_a.py",
        'import pytest\n\npytestmark = [pytest.mark.spec("TST-TEL-001")]\n',
    )

    p = plano(repo, "_templates/v8/v8/pagina.html")

    assert comandos(p) == [
        "python -m pytest mod/tests/test_a.py --spec-id TST-TEL-001 -rfE",
        "(cd _frontend/v8 && npx vitest run)",
    ]


@pytest.mark.spec("INFRA-TST-012")
def test_frontend_v2018_pede_os_testes_dele_e_o_v6_nenhum(repo):
    assert comandos(plano(repo, "_frontend/v2018/src/a.vue")) == [
        "(cd _frontend/v2018 && npm test)"
    ]
    do_v6 = plano(repo, "_frontend/v6/src/a.vue")
    assert comandos(do_v6) == []
    assert do_v6.sem_teste == ()


@pytest.mark.spec("INFRA-TST-013")
def test_documento_e_saida_de_build_nao_pedem_teste(repo):
    p = plano(
        repo,
        "docs/backend/convencoes.md",
        "CLAUDE.md",
        "_frontend/v8/dist/assets/a.js",
    )

    assert p.passos == ()
    assert p.sem_teste == ()


# --- sentinelas -----------------------------------------------------------------


def com_sentinela(quando, *testes):
    return dataclasses.replace(
        CONFIGURACAO, sentinelas=(Sentinela("varredura", tuple(quando), testes),)
    )


@pytest.mark.spec("INFRA-TST-022")
def test_sentinela_roda_quando_o_diff_tem_arquivo_vigiado(repo):
    configuracao = com_sentinela(
        ["app/*.py"], "mod/tests/test_a.py", "mod/tests/test_b.py::test_x"
    )

    p = plano(repo, "app/antigo.py", "app/solto.py", configuracao=configuracao)

    assert comandos(p) == [
        "python -m pytest mod/tests/test_a.py mod/tests/test_b.py::test_x -rfE"
    ]
    assert p.do_degrau(2)[0].porque == (
        "mod/tests/test_a.py <- sentinela (varredura) <- app/antigo.py e mais 1",
        "mod/tests/test_b.py::test_x <- sentinela (varredura) "
        "<- app/antigo.py e mais 1",
    )
    # a sentinela não conta como teste ligado ao arquivo
    assert [arquivo for arquivo, _motivo in p.sem_teste] == [
        "app/antigo.py",
        "app/solto.py",
    ]


@pytest.mark.spec("INFRA-TST-022")
def test_sentinela_nao_roda_sem_arquivo_vigiado_nem_por_documento_ou_build(repo):
    so_do_app = com_sentinela(["app/*.py"], "mod/tests/test_a.py")
    de_tudo = com_sentinela(["*"], "mod/tests/test_a.py")

    assert comandos(plano(repo, "mod/dados.txt", configuracao=so_do_app)) == []
    assert (
        comandos(
            plano(
                repo,
                "docs/backend/convencoes.md",
                "_frontend/v8/dist/assets/a.js",
                configuracao=de_tudo,
            )
        )
        == []
    )


@pytest.mark.spec("INFRA-TST-022", "INFRA-TST-014")
def test_sentinela_nao_repete_o_que_ja_roda_pelo_arquivo_ou_pela_pasta(repo):
    configuracao = com_sentinela(["mod/*"], "mod/tests/test_b.py::test_x")

    do_arquivo = plano(repo, "mod/tests/test_b.py", configuracao=configuracao)
    da_pasta = plano(repo, "mod/tests/conftest.py", configuracao=configuracao)

    assert comandos(do_arquivo) == ["python -m pytest mod/tests/test_b.py -rfE"]
    assert comandos(da_pasta) == ["python -m pytest mod/tests -n auto -rfE"]


@pytest.mark.spec("INFRA-TST-022")
def test_sentinela_de_arquivo_que_o_checkout_nao_tem_fica_fora(repo):
    configuracao = com_sentinela(["app/*.py"], "nao/existe/test_z.py::test_x")

    assert comandos(plano(repo, "app/solto.py", configuracao=configuracao)) == []


@pytest.mark.spec("INFRA-TST-022")
def test_sentinelas_do_projeto_existem_e_vigiam_o_codigo():
    configuracao = ConfiguracaoDoAlcance.from_arquivo()
    raiz = s_testes_alcance.RAIZ_DO_PROJETO

    assert configuracao.sentinelas
    for sentinela in configuracao.sentinelas:
        for teste in sentinela.testes:
            arquivo, _, nome = teste.partition("::")
            # o arq é módulo opcional: o checkout de outro perfil pode não ter a pasta
            if not (raiz / arquivo).exists():
                continue
            assert not nome or nome in (raiz / arquivo).read_text(encoding="utf-8")
    vigiam = [s for s in configuracao.sentinelas if s.vigia("cmj/loa/services/s_x.py")]
    assert {teste for s in vigiam for teste in s.testes} >= {
        "cmj/core/tests/test_arquitetura_modulos.py",
        "cmj/core/tests/test_perfil.py::TestQuemConsulta",
    }


# --- degrau 0 -----------------------------------------------------------------


@pytest.mark.spec("INFRA-TST-003")
def test_degrau_estatico_segue_o_que_o_diff_toca(repo):
    assert comandos(plano(repo, "app/solto.py"), degrau=0) == [
        "python manage.py check",
        "python -m black app/solto.py",
        "python -m isort --profile black app/solto.py",
    ]
    # model ou migration pede a checagem de migrations; arquivo citado em spec,
    # teste e spec pedem o specs_check; arquivo removido não vai ao black
    assert comandos(
        plano(repo, "app/models.py", "app/codigo.py", "app/removido.py"), degrau=0
    ) == [
        "python manage.py check",
        "python manage.py makemigrations --check --dry-run",
        "python manage.py specs_check",
        "python -m black app/codigo.py app/models.py",
        "python -m isort --profile black app/codigo.py app/models.py",
    ]
    assert comandos(plano(repo, "app/migrations/0002_x.py"), degrau=0)[:2] == [
        "python manage.py check",
        "python manage.py makemigrations --check --dry-run",
    ]
    assert comandos(plano(repo, "docs/specs/tst/cap.md"), degrau=0) == [
        "python manage.py specs_check"
    ]
    assert "python manage.py specs_check" in comandos(
        plano(repo, "app/tests/test_cap.py"), degrau=0
    )
    assert comandos(plano(repo, "docs/backend/convencoes.md"), degrau=0) == []


# --- forma da chamada -----------------------------------------------------------


@pytest.mark.spec("INFRA-TST-015")
def test_teste_de_um_perfil_sai_em_chamada_propria_com_a_variavel(repo):
    p = plano(repo, "app/hub.py")

    assert comandos(p) == [
        "python -m pytest app/tests/test_cap.py --spec-id TST-CAP-002 -rfE",
        "PERFIL_DE_IMPLANTACAO=publico python -m pytest "
        "app/tests/test_so_publico.py --spec-id TST-CAP-005 -rfE",
    ]


@pytest.mark.spec("INFRA-TST-016")
def test_chamada_mostra_falhas_sem_quiet_e_so_paraleliza_a_partir_do_limite(repo):
    poucos = comandos(plano(repo, "app/tests/test_cap.py", "app/tests/test_legado.py"))
    muitos = comandos(
        plano(
            repo,
            "app/tests/test_cap.py",
            "app/tests/test_legado.py",
            "app/tests/test_usa_apoio.py",
        )
    )

    assert len(poucos) == len(muitos) == 1
    assert poucos[0].endswith(" -rfE") and " -n " not in poucos[0]
    assert muitos[0].endswith(" -n auto -rfE")
    assert " -q" not in poucos[0] + muitos[0]


@pytest.mark.spec("INFRA-TST-042")
def test_caminho_com_caractere_especial_sai_entre_aspas(repo):
    escrever(repo, "app/tests/test_a b;c.py", "import pytest\n")

    p = plano(repo, "app/tests/test_a b;c.py")

    assert comandos(p) == ["python -m pytest 'app/tests/test_a b;c.py' -rfE"]
    assert comandos(p, degrau=0)[-1] == (
        "python -m isort --profile black 'app/tests/test_a b;c.py'"
    )


# --- degrau 3 -------------------------------------------------------------------


@pytest.mark.spec("INFRA-TST-017")
def test_sem_gatilho_o_largo_nao_roda(repo):
    p = plano(repo, "app/codigo.py", "app/hub.py", "app/models.py")

    assert comandos(p, degrau=3) == []
    assert p.gatilhos == ()
    assert "sem gatilho: não roda." in RelatorioDoPlano(p).texto()


@pytest.mark.spec("INFRA-TST-017", "INFRA-TST-018")
def test_gatilho_dispara_a_suite_de_referencia_e_e_nomeado(repo):
    p = plano(repo, "app/base.py", "base/dentro/x.py")

    # a pasta mod/tests entra inteira; de app/tests, só os testes dos cabeçalhos
    assert comandos(p, degrau=3) == [
        "python -m pytest app/tests/test_cap.py app/tests/test_so_publico.py "
        "mod/tests -n auto -rfE"
    ]
    assert p.gatilhos == (
        ("app/base.py", "nó de base"),
        ("base/dentro/x.py", "nó de base"),
    )
    texto = RelatorioDoPlano(p).texto()
    assert "Gatilho:\n    app/base.py (nó de base)" in texto


@pytest.mark.spec("INFRA-TST-017")
def test_largo_a_pedido_roda_sem_gatilho(repo):
    p = plano(repo, "app/codigo.py", largo=True)

    assert len(comandos(p, degrau=3)) == 1
    assert p.do_degrau(3)[0].porque == ("pedido na linha de comando (--largo)",)


@pytest.mark.spec("INFRA-TST-019")
def test_gatilho_com_perfis_repete_a_suite_em_cada_perfil(repo):
    p = plano(repo, "app/perfil.py")

    sem_perfil, isolado, publico = comandos(p, degrau=3)
    assert sem_perfil.startswith("python -m pytest ")
    assert isolado == "PERFIL_DE_IMPLANTACAO=isolado " + sem_perfil
    assert publico == "PERFIL_DE_IMPLANTACAO=publico " + sem_perfil


@pytest.mark.spec("INFRA-TST-019")
def test_ambiente_com_suite_propria_roda_so_a_parte_dele(repo):
    so_a_pasta = dataclasses.replace(ISOLADO, suite=("mod/tests/*",))
    nenhum = dataclasses.replace(PUBLICO, suite=("outra/tests/*",))
    gatilho = Gatilho("perfil", ("app/perfil.py",), (so_a_pasta, nenhum))
    configuracao = dataclasses.replace(CONFIGURACAO, gatilhos=(gatilho,))

    p = plano(repo, "app/perfil.py", configuracao=configuracao)

    inteira, isolado = comandos(p, degrau=3)
    assert "app/tests/test_cap.py" in inteira
    assert isolado == (
        "PERFIL_DE_IMPLANTACAO=isolado python -m pytest mod/tests -n auto -rfE"
    )


@pytest.mark.spec("INFRA-TST-020")
def test_arquivo_de_teste_ou_de_pasta_de_testes_nao_e_gatilho(repo):
    p = plano(repo, "base/tests/test_x.py", "base/tests/apoio.py")

    assert p.gatilhos == ()
    assert comandos(p, degrau=3) == []


# --- seleção por regra no pytest ---------------------------------------------------


class _Marca:
    def __init__(self, *args):
        self.args = args


class _Item:
    def __init__(self, nome, *marcas):
        self.nome = nome
        self._marcas = marcas

    def iter_markers(self, name):
        assert name == "spec"
        return iter(self._marcas)


class _Config:
    def __init__(self, valor):
        self.valor = valor
        self.fora = []
        self.hook = self

    def getoption(self, nome, default=None):
        assert nome == "--spec-id"
        return self.valor

    def pytest_deselected(self, items):
        self.fora += items


@pytest.fixture
def selecao_por_regra(request):
    """A classe do conftest da raiz. Não se importa ``conftest`` pelo nome: outra
    pasta de testes pode ter carregado o dela com esse nome."""
    raiz = request.config.pluginmanager.get_plugin(
        str(request.config.rootpath / "conftest.py")
    )
    return raiz.SelecaoPorRegra


@pytest.mark.spec("INFRA-TST-021")
def test_spec_id_deixa_na_coleta_so_os_testes_das_regras_dadas(selecao_por_regra):
    um = _Item("um", _Marca("TST-CAP-001"))
    dois = _Item("dois", _Marca("TST-CAP-002", "TST-CAP-009"))
    do_arquivo = _Item("do_arquivo", _Marca("TST-CAP-003"), _Marca("TST-CAP-001"))
    sem_marca = _Item("sem_marca")
    items = [um, dois, do_arquivo, sem_marca]
    config = _Config("TST-CAP-001, TST-CAP-009")

    selecao_por_regra.from_config(config).aplicar(config, items)

    assert items == [um, dois, do_arquivo]
    assert config.fora == [sem_marca]


@pytest.mark.spec("INFRA-TST-021")
def test_sem_spec_id_a_coleta_nao_muda(selecao_por_regra):
    items = [_Item("um", _Marca("TST-CAP-001")), _Item("sem_marca")]
    config = _Config("")

    selecao_por_regra.from_config(config).aplicar(config, items)

    assert len(items) == 2
    assert config.fora == []


# --- diff, saída e execução ----------------------------------------------------------


class _GitDeMentira:
    def __init__(self, bases=("master",)):
        self.bases = bases
        self.chamadas = []

    def __call__(self, *argumentos):
        self.chamadas.append(argumentos)
        if argumentos[0] == "merge-base":
            if argumentos[2] not in self.bases:
                raise ErroDeAlcance("referência desconhecida")
            return "abc123\n"
        if argumentos[0] == "diff":
            return "b.py\0a.py\0"
        return "novo.py\0a.py\0"


@pytest.mark.spec("INFRA-TST-001")
def test_diff_soma_commits_desde_a_base_alteracoes_sem_commit_e_arquivos_novos():
    git = _GitDeMentira()

    arquivos = DiffDoBranch(base="master", git=git).arquivos()

    assert arquivos == ["a.py", "b.py", "novo.py"]
    assert git.chamadas == [
        ("merge-base", "HEAD", "master"),
        ("diff", "--name-only", "--no-renames", "-z", "abc123"),
        ("ls-files", "--others", "--exclude-standard", "-z"),
    ]


@pytest.mark.spec("INFRA-TST-001")
def test_base_que_so_existe_no_remoto_e_base_inexistente():
    git = _GitDeMentira(bases=("origin/master",))
    assert DiffDoBranch(base="master", git=git).arquivos() == [
        "a.py",
        "b.py",
        "novo.py",
    ]

    with pytest.raises(ErroDeAlcance, match="não encontrada"):
        DiffDoBranch(base="outra", git=git).arquivos()


@pytest.mark.spec("INFRA-TST-040")
def test_git_recebe_lista_de_argumentos_e_base_com_hifen_e_recusada(
    monkeypatch, tmp_path
):
    chamadas = []

    def run(comando, **opcoes):
        chamadas.append((comando, opcoes))
        return subprocess.CompletedProcess(comando, 0, stdout="abc\n")

    monkeypatch.setattr(s_testes_alcance.subprocess, "run", run)
    git = Git(tmp_path)

    assert git("merge-base", "HEAD", "master; rm -rf x") == "abc\n"
    comando, opcoes = chamadas[0]
    assert comando == ["git", "merge-base", "HEAD", "master; rm -rf x"]
    assert not opcoes.get("shell")

    with pytest.raises(ErroDeAlcance, match="base inválida"):
        DiffDoBranch(base="--output=x", git=git).arquivos()
    assert len(chamadas) == 1


@pytest.mark.spec("INFRA-TST-002", "INFRA-TST-004")
def test_relatorio_traz_os_degraus_os_comandos_e_as_arestas(repo):
    p = plano(repo, "app/codigo.py")
    relatorio = RelatorioDoPlano(p)

    texto = relatorio.texto()
    posicoes = [texto.index(f"Degrau {n}, ") for n in (0, 1, 2, 3)]
    assert posicoes == sorted(posicoes)
    assert "python -m pytest <arquivo>::<teste> -rfE" in texto
    assert "  Por quê:\n    app/tests/test_cap.py <- TST-CAP-001" in texto
    assert texto.endswith(
        "O que não está nesta lista não roda (docs/specs/infra/testes.md)."
    )

    dados = json.loads(relatorio.json())
    assert dados["arquivos"] == ["app/codigo.py"]
    assert dados["degraus"]["2"] == [
        {
            "comando": "python -m pytest app/tests/test_cap.py "
            "--spec-id TST-CAP-001,TST-CAP-002 -rfE",
            "porque": [
                "app/tests/test_cap.py <- TST-CAP-001, TST-CAP-002 <- app/codigo.py"
            ],
        }
    ]
    assert dados["degraus"]["3"] == [] and dados["sem_teste"] == []


@pytest.mark.spec("INFRA-TST-041")
def test_calcular_o_alcance_nao_grava_nem_executa_nada(repo, monkeypatch):
    def proibido(*args, **kwargs):
        raise AssertionError("o cálculo do alcance não chama processo externo")

    monkeypatch.setattr(s_testes_alcance.subprocess, "run", proibido)
    antes = {p: p.stat().st_mtime_ns for p in repo.rglob("*")}

    p = plano(repo, "app/codigo.py", "app/base.py", "app/tests/apoio.py")
    RelatorioDoPlano(p).texto()

    assert p.do_degrau(2) and p.do_degrau(3)
    assert {p: p.stat().st_mtime_ns for p in repo.rglob("*")} == antes


@pytest.mark.spec("INFRA-TST-001")
def test_execucao_direta_so_usa_a_biblioteca_padrao(repo):
    script = Path(s_testes_alcance.__file__)

    # -S: sem site-packages, logo sem Django nem dependência do projeto
    saida = subprocess.run(
        [sys.executable, "-S", str(script), "--raiz", str(repo)]
        + ["--arquivos", "app/codigo.py"],
        capture_output=True,
        text=True,
    )

    assert saida.returncode == 0, saida.stderr
    assert "--spec-id TST-CAP-001,TST-CAP-002 -rfE" in saida.stdout


@pytest.mark.spec("INFRA-TST-001", "INFRA-TST-002")
def test_comando_do_manage_calcula_para_os_arquivos_dados():
    saida = io.StringIO()

    call_command(
        "testes_alcance",
        "--arquivos",
        "cmj/core/services/s_testes_alcance.py",
        "--json",
        stdout=saida,
    )

    dados = json.loads(saida.getvalue())
    assert dados["origem"] == "arquivos informados"
    assert any(
        "cmj/core/tests/test_testes_alcance.py" in passo["comando"]
        for passo in dados["degraus"]["2"]
    )


@pytest.mark.spec("INFRA-TST-013", "INFRA-TST-015", "INFRA-TST-017")
def test_configuracao_do_projeto_e_lida_do_arquivo():
    configuracao = ConfiguracaoDoAlcance.from_arquivo()

    assert configuracao.documento("docs/specs/infra/testes.md")
    assert configuracao.ignorado("_frontend/v8/dist/assets/a.js")
    assert any(g.dispara("conftest.py") for g in configuracao.gatilhos)
    assert not any(g.dispara("cmj/v8/views.py") for g in configuracao.gatilhos)
    assert {
        teste: ambiente.variaveis.split()[0]
        for teste, ambiente in configuracao.ambiente_do_teste.items()
    } == {
        "cmj/arq/tests/test_fumaca_isolado.py": "PERFIL_DE_IMPLANTACAO=isolado",
        "cmj/core/tests/test_perfil_publico.py": "PERFIL_DE_IMPLANTACAO=publico",
    }


@pytest.mark.spec("INFRA-TST-015", "INFRA-TST-019")
def test_os_ambientes_do_projeto_carregam_o_perfil_que_citam():
    """O perfil que passa a exigir outra variável deixaria o comando impresso sem subir."""
    gatilhos = ConfiguracaoDoAlcance.from_arquivo().gatilhos
    ambientes = {ambiente for g in gatilhos for ambiente in g.ambientes}
    carregados = set()

    for ambiente in ambientes:
        variaveis = dict(parte.split("=", 1) for parte in ambiente.variaveis.split())

        def leitor(nome, default, cast):
            return variaveis.get(nome, default)

        carregados.add(EscolhaDoPerfil(leitor, PERFIS).perfil().nome)

    assert carregados == {"publico", "isolado"}


@pytest.mark.spec("INFRA-TST-015")
def test_ambiente_que_a_configuracao_nao_define_e_recusado(tmp_path):
    arquivo = tmp_path / "alcance.toml"
    arquivo.write_text('[ambiente_do_teste]\n"a/tests/test_x.py" = "outro"\n')

    with pytest.raises(ErroDeAlcance, match="não define: 'outro'"):
        ConfiguracaoDoAlcance.from_arquivo(arquivo)


@pytest.mark.spec("INFRA-TST-015", "INFRA-TST-042")
@pytest.mark.parametrize(
    "ambiente",
    [
        "A=b; rm -rf x",
        "A=b rm",
        "A=b  C=d",
        "A=b\nrm",
        "A=b\n",
        "a b",
        "$(x)=1",
        "A=$(x)",
        "SEM_VALOR=",
    ],
)
def test_configuracao_recusa_ambiente_que_nao_e_nome_e_valor_simples(
    tmp_path, ambiente
):
    arquivo = tmp_path / "alcance.toml"
    arquivo.write_text(
        f"[ambientes.x]\nvariaveis = {json.dumps(ambiente)}\n",
        encoding="utf-8",
    )

    with pytest.raises(ErroDeAlcance, match="ambiente inválido"):
        ConfiguracaoDoAlcance.from_arquivo(arquivo)
