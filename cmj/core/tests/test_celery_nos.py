"""Nós do Celery e o processo principal de cada worker (docs/specs/infra/celery.md)."""

import os
import re
import subprocess
from pathlib import Path
from unittest import mock

import pytest
import yaml
from django.apps import apps

from cmj.core.services.s_processo import ProcessoAtual

pytestmark = pytest.mark.django_db

RAIZ = Path(__file__).resolve().parents[3]
PYTHON_M_CELERY = "/usr/local/lib/python3.12/site-packages/celery/__main__.py"


def _comando_do_multi(script):
    """O ``celery multi start`` do script, com as continuações de linha juntadas."""
    texto = (RAIZ / script).read_text(encoding="utf-8").replace("\\\n", " ")
    linha = next(li for li in texto.splitlines() if li.startswith("celery multi start"))
    return linha.split()


@pytest.fixture
def start_celery(tmp_path):
    """Roda o ``docker/start_celery.sh`` com um ``celery`` falso, que só grava os
    argumentos recebidos, e devolve esses argumentos."""
    pasta = tmp_path / "cor"
    (pasta / "logs" / "celery").mkdir(parents=True)
    falso = tmp_path / "bin" / "celery"
    falso.parent.mkdir()
    falso.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$ARGS_DO_CELERY"\n')
    falso.chmod(0o755)

    def rodar(*nos):
        saida = tmp_path / "args.txt"
        subprocess.run(
            ["bash", str(RAIZ / "docker/start_celery.sh"), *nos],
            check=True,
            env={
                **os.environ,
                "PATH": f"{falso.parent}:{os.environ['PATH']}",
                "PORTALCMJ_DIR": str(pasta),
                "ARGS_DO_CELERY": str(saida),
            },
        )
        return saida.read_text(encoding="utf-8").splitlines()

    rodar.pasta = pasta
    return rodar


def _nos_e_filas(argv):
    """{nó: (filas, processos)} pelas opções ``-Q:<nó>`` e ``-c:<nó>``."""
    filas = {}
    processos = {}
    for opcao, valor in zip(argv, argv[1:]):
        if opcao.startswith("-Q:"):
            filas[opcao[3:]] = tuple(valor.split(","))
        elif opcao.startswith("-c:"):
            processos[opcao[3:]] = int(valor)
    return {no: (filas[no], processos.get(no)) for no in filas}


# --- Processo principal do worker -------------------------------------------------


@pytest.mark.spec("INFRA-CEL-001")
@pytest.mark.parametrize(
    "argv, worker",
    [
        (
            [PYTHON_M_CELERY, "-A", "cmj", "worker", "--detach", "-n", "geral@geral"],
            True,
        ),
        (["/usr/local/bin/celery", "-A", "cmj", "worker", "-l", "INFO"], True),
        (["/usr/local/bin/celery", "-A", "cmj", "beat", "-l", "INFO"], False),
        ([PYTHON_M_CELERY, "-A", "cmj", "inspect", "stats"], False),
        (["/usr/local/bin/gunicorn", "cmj.wsgi", "--preload"], False),
        (["/usr/local/bin/daphne", "cmj.asgi:application"], False),
        (["manage.py", "worker"], False),
        ([], False),
    ],
)
def test_processo_atual_reconhece_o_worker_do_celery(argv, worker):
    assert ProcessoAtual(argv).e_worker_do_celery() is worker


@pytest.mark.spec("INFRA-CEL-001")
@pytest.mark.parametrize(
    "argv, faz_broadcast",
    [
        ([PYTHON_M_CELERY, "-A", "cmj", "worker", "-n", "geral@geral"], False),
        (["/usr/local/bin/gunicorn", "cmj.wsgi", "--preload"], True),
    ],
)
def test_ready_de_videos_so_faz_broadcast_fora_do_worker(settings, argv, faz_broadcast):
    settings.DEBUG = False
    # a do portal, também quando o pytest roda no perfil que não a agenda
    settings.TAREFAS_DA_SUBIDA = ("cmj.videos.tasks.task_pull_youtube",)
    with mock.patch("sys.argv", argv), mock.patch(
        "cmj.celery.app.control.inspect"
    ) as inspect:
        inspect.return_value.registered.return_value = None
        apps.get_app_config("videos").ready()
    assert inspect.called is faz_broadcast


@pytest.mark.spec("INFRA-PRF-043")
@pytest.mark.parametrize("agenda", [True, False], ids=["portal", "isolado"])
def test_ready_de_videos_so_agenda_a_tarefa_da_subida(settings, agenda):
    from cmj.videos.tasks import task_pull_youtube

    settings.DEBUG = False
    assert settings.TAREFAS_DA_SUBIDA == (
        () if settings.NOME_DO_PERFIL == "isolado" else (task_pull_youtube.name,)
    )
    settings.TAREFAS_DA_SUBIDA = (task_pull_youtube.name,) if agenda else ()
    with mock.patch("sys.argv", ["/usr/local/bin/gunicorn", "cmj.wsgi"]), mock.patch(
        "cmj.celery.app.control.inspect"
    ) as inspect, mock.patch.object(task_pull_youtube, "apply_async") as envio:
        inspect.return_value.scheduled.return_value = {}
        apps.get_app_config("videos").ready()

    assert inspect.called is agenda
    assert envio.called is agenda


# --- Nós da produção e do desenvolvimento ------------------------------------------


@pytest.mark.spec("INFRA-CEL-002")
def test_nos_da_producao_com_filas_e_processos(start_celery):
    argv = start_celery()
    assert argv[:2] == ["multi", "start"]
    assert _nos_e_filas(argv) == {
        "tempo_real": (("cq_painelset",), 2),
        "geral": (("celery", "cq_core"), 4),
        "longas": (("cq_videos", "cq_cms"), 3),
        "base": (("cq_base",), 3),
        "ia": (("cq_ia",), 1),
        "ocr": (("cq_arq",), 2),
    }


@pytest.mark.spec("INFRA-CEL-002")
def test_start_sh_sobe_os_nos_pelo_start_celery():
    linhas = (RAIZ / "docker/start.sh").read_text(encoding="utf-8").splitlines()
    assert "/bin/bash start_celery.sh" in linhas
    assert not any(li.startswith("celery multi") for li in linhas)
    assert "COPY docker/start_celery.sh $HOME" in (
        RAIZ / "docker/Dockerfile"
    ).read_text(encoding="utf-8")


@pytest.mark.spec("INFRA-CEL-002")
@pytest.mark.parametrize("script", ["docker/start_celery.sh", "docker/start-dev.sh"])
def test_toda_fila_declarada_nas_tasks_tem_no(script):
    declaradas = set()
    for pasta in ("cmj", "sapl"):
        for arquivo in (RAIZ / pasta).rglob("*.py"):
            if "tests" in arquivo.parts:
                continue
            texto = arquivo.read_text(encoding="utf-8")
            declaradas |= set(re.findall(r'queue="(cq_[a-z_]+)"', texto))
    atendidas = {
        fila
        for filas, _ in _nos_e_filas(_comando_do_multi(script)).values()
        for fila in filas
    }
    assert declaradas
    assert declaradas <= atendidas


@pytest.mark.spec("INFRA-CEL-003")
def test_nome_de_cada_no_repete_o_no_depois_da_arroba(start_celery):
    argv = start_celery()
    nomes = [a for a in argv if "@" in a and not a.startswith("-")]
    assert [n.split("@") for n in nomes] == [
        [no, f"{no}.cmjredis"] for no in _nos_e_filas(argv)
    ]
    assert not any(a.startswith("--hostname") for a in argv)


@pytest.mark.spec("INFRA-CEL-007")
def test_filho_acima_de_512_mib_e_substituido_em_todos_os_nos(start_celery):
    argv = start_celery()

    # Sem :<nó>, a opção vale para todos os nós do celery multi
    assert [a for a in argv if a.startswith("--max-memory-per-child")] == [
        "--max-memory-per-child=524288"
    ]


@pytest.mark.spec("INFRA-CEL-006")
def test_start_celery_com_nos_citados_sobe_so_eles_e_limpa_so_os_pidfiles_deles(
    start_celery,
):
    pidfiles = start_celery.pasta / "logs" / "celery"
    for no in ("geral", "base", "tempo_real"):
        (pidfiles / f"{no}.pid").write_text("123")

    argv = start_celery("geral", "base")

    nomes = [a for a in argv if "@" in a and not a.startswith("-")]
    assert nomes == ["geral@geral.cmjredis", "base@base.cmjredis"]
    assert sorted(p.name for p in pidfiles.iterdir()) == ["tempo_real.pid"]


# --- Alerta -------------------------------------------------------------------------


@pytest.mark.spec("INFRA-CEL-004")
def test_alerta_de_fila_parada():
    regras = yaml.safe_load(
        (RAIZ / "docker/grafana/provisioning/alerting/regras.yml").read_text(
            encoding="utf-8"
        )
    )
    regra = next(
        r
        for grupo in regras["groups"]
        for r in grupo["rules"]
        if r["uid"] == "portalcmj-celery-fila-parada"
    )
    expr = regra["data"][0]["model"]["expr"]
    assert "max by (queue_name) (celery_queue_length) > 0" in expr
    assert "unless on (queue_name)" in expr
    assert "increase(celery_task_started_total[10m])" in expr
    assert regra["for"] == "5m"
    assert regra["noDataState"] == "OK"
