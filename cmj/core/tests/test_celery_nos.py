"""Nós do Celery e o processo principal de cada worker (docs/specs/infra/celery.md)."""

import json
import os
import re
import shutil
import subprocess
import sys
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


class SubidaSimulada:
    """Roda o ``docker/start.sh`` de verdade, numa pasta temporária, com ``psql``,
    ``python3``, ``celery``, ``gunicorn`` e ``nginx`` falsos, que só registram como foram
    chamados. O daphne é trocado por um script vazio. Nada sai da pasta temporária."""

    FALSO = '#!/usr/bin/env bash\necho "{nome} $*" >> "$SIM_LOG"\n'
    # O nginx encerra a subida; espera o gunicorn, que sobe em segundo plano, registrar
    NGINX = (
        "#!/usr/bin/env bash\n"
        'for _ in $(seq 100); do grep -q "^gunicorn " "$SIM_LOG" && break; '
        "sleep 0.05; done\n"
    )

    def __init__(self, pasta):
        self.pasta = pasta
        self.cor = pasta / "cor"
        self.log = pasta / "chamadas.txt"
        (self.cor / "logs" / "celery").mkdir(parents=True)
        for script in ("start_celery.sh", "start_gunicorn.sh", "wait-for-pg.sh"):
            shutil.copy(RAIZ / "docker" / script, self.cor / script)
        start = (RAIZ / "docker/start.sh").read_text(encoding="utf-8")
        assert start.count("/usr/sbin/nginx ") == 1
        (self.cor / "start.sh").write_text(start.replace("/usr/sbin/nginx ", "nginx "))
        (self.cor / "start_daphne.sh").write_text("exit 0\n")
        for nome in ("python3", "celery", "gunicorn"):
            self._comando(nome, self.FALSO.format(nome=nome))
        self._comando("psql", self.FALSO.format(nome="psql") + 'echo " cmj | x"\n')
        self._comando("nginx", self.FALSO.format(nome="nginx") + self.NGINX)

    def _comando(self, nome, texto):
        arquivo = self.pasta / "bin" / nome
        arquivo.parent.mkdir(exist_ok=True)
        arquivo.write_text(texto)
        arquivo.chmod(0o755)

    def rodar(self, **variaveis):
        self.log.write_text("")
        ambiente = {
            chave: valor
            for chave, valor in os.environ.items()
            if chave
            not in (
                "ESPERA_DO_BANCO_URL",
                "CELERY_NOS",
                "CELERY_BEAT",
                "GUNICORN_WORKERS",
                "USE_SOLR",
            )
        }
        resultado = subprocess.run(
            ["bash", "start.sh"],
            cwd=self.cor,
            capture_output=True,
            text=True,
            timeout=60,
            env={
                **ambiente,
                "PATH": f"{self.pasta / 'bin'}:{os.environ['PATH']}",
                "PORTALCMJ_DIR": str(self.cor),
                "SIM_LOG": str(self.log),
                **variaveis,
            },
        )
        self.saida = resultado.stdout + resultado.stderr
        return resultado.returncode

    def chamadas(self, comando):
        """Os argumentos de cada chamada do comando, na ordem."""
        return [
            li.split()[1:]
            for li in self.log.read_text().splitlines()
            if li.split()[:1] == [comando]
        ]

    def multi(self):
        return next(a for a in self.chamadas("celery") if a[:2] == ["multi", "start"])

    def beat(self):
        return [a for a in self.chamadas("celery") if "beat" in a]

    def workers(self):
        (argv,) = self.chamadas("gunicorn")
        return int(argv[argv.index("--workers") + 1])


@pytest.fixture
def subida(tmp_path):
    return SubidaSimulada(tmp_path)


def _nos_que_sobem(argv):
    """Os nós do ``celery multi start``, pelos nomes ``<nó>@<nó>.cmjredis``."""
    return [a.split("@")[0] for a in argv if "@" in a and not a.startswith("-")]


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


@pytest.mark.spec("INFRA-CEL-011")
def test_celery_nos_sobe_so_os_nos_citados_com_as_filas_deles(
    start_celery, monkeypatch
):
    monkeypatch.setenv("CELERY_NOS", "geral ocr")
    argv = start_celery()

    nomes = [a for a in argv if "@" in a and not a.startswith("-")]
    assert nomes == ["geral@geral.cmjredis", "ocr@ocr.cmjredis"]
    assert _nos_e_filas(argv)["ocr"] == (("cq_arq",), 2)


@pytest.mark.spec("INFRA-CEL-011")
def test_nos_passados_como_argumento_valem_no_lugar_de_celery_nos(
    start_celery, monkeypatch
):
    monkeypatch.setenv("CELERY_NOS", "geral ocr")
    argv = start_celery("base")

    assert [a for a in argv if "@" in a and not a.startswith("-")] == [
        "base@base.cmjredis"
    ]


@pytest.mark.spec("INFRA-CEL-009")
@pytest.mark.parametrize("valor", [None, "", "   "])
def test_celery_nos_ausente_ou_vazia_sobe_os_seis_nos(start_celery, monkeypatch, valor):
    if valor is None:
        monkeypatch.delenv("CELERY_NOS", raising=False)
    else:
        monkeypatch.setenv("CELERY_NOS", valor)
    assert _nos_que_sobem(start_celery()) == [
        "tempo_real",
        "geral",
        "longas",
        "base",
        "ia",
        "ocr",
    ]


@pytest.mark.spec("INFRA-CEL-010")
@pytest.mark.parametrize(
    "nos, mensagem",
    [
        ("geral web", "Nó do Celery desconhecido: 'web'"),
        ("geral,ocr", "Nó do Celery desconhecido: 'geral,ocr'"),
        ("ocr geral ocr", "Nó do Celery repetido: 'ocr'"),
    ],
)
def test_start_celery_recusa_no_desconhecido_ou_repetido_sem_subir_nada(
    tmp_path, nos, mensagem
):
    resultado = subprocess.run(
        ["bash", str(RAIZ / "docker/start_celery.sh")],
        capture_output=True,
        text=True,
        env={**os.environ, "CELERY_NOS": nos, "PORTALCMJ_DIR": str(tmp_path / "nada")},
    )
    assert resultado.returncode == 2
    assert mensagem in resultado.stderr


# --- Subida do container -----------------------------------------------------------


@pytest.mark.spec("INFRA-CEL-009", "INFRA-CEL-002", "INFRA-CEL-013", "INFRA-CEL-014")
def test_subida_sem_variaveis_e_a_da_producao(subida):
    assert subida.rodar() == 0, subida.saida

    assert subida.chamadas("psql")[0][:2] == [
        "-w",
        "postgresql://cmj_dt1:cmj_dt1@cmjdb18:5432/cmj",
    ]
    assert ["manage.py", "migrate"] in subida.chamadas("python3")
    assert _nos_que_sobem(subida.multi()) == list(_nos_e_filas(subida.multi()))
    assert subida.beat() == [
        [
            "-A",
            "cmj",
            "beat",
            "-l",
            "INFO",
            "--scheduler",
            "django_celery_beat.schedulers:DatabaseScheduler",
        ]
    ]
    assert subida.workers() == 12
    assert subida.chamadas("nginx") == [["-g", "daemon", "off;"]]


@pytest.mark.spec("INFRA-CEL-009")
def test_subida_com_variaveis_vazias_e_a_da_producao(subida):
    vazias = dict.fromkeys(
        ("ESPERA_DO_BANCO_URL", "CELERY_NOS", "CELERY_BEAT", "GUNICORN_WORKERS"), ""
    )
    assert subida.rodar(**vazias) == 0, subida.saida

    assert subida.chamadas("psql")[0][1].endswith("@cmjdb18:5432/cmj")
    assert _nos_que_sobem(subida.multi()) == list(_nos_e_filas(subida.multi()))
    assert len(subida.beat()) == 1
    assert subida.workers() == 12


@pytest.mark.spec("INFRA-CEL-011", "INFRA-CEL-012", "INFRA-CEL-013", "INFRA-CEL-014")
def test_subida_de_outro_servidor_pelas_variaveis(subida):
    url = "postgresql://cmjarq@cmjdb18:5432/cmj"
    assert (
        subida.rodar(
            ESPERA_DO_BANCO_URL=url,
            CELERY_NOS="geral ocr",
            CELERY_BEAT="False",
            GUNICORN_WORKERS="4",
        )
        == 0
    ), subida.saida

    assert {argv[1] for argv in subida.chamadas("psql")} == {url}
    assert _nos_que_sobem(subida.multi()) == ["geral", "ocr"]
    assert subida.beat() == []
    assert "Beat do Celery desligado (CELERY_BEAT=False)." in subida.saida
    assert subida.workers() == 4


@pytest.mark.spec("INFRA-CEL-012")
@pytest.mark.parametrize("valor, sobe", [("true", 1), ("false", 0), ("True", 1)])
def test_celery_beat_aceita_true_e_false(subida, valor, sobe):
    assert subida.rodar(CELERY_BEAT=valor) == 0, subida.saida
    assert len(subida.beat()) == sobe


@pytest.mark.spec("INFRA-CEL-010")
@pytest.mark.parametrize(
    "variaveis, mensagem",
    [
        ({"CELERY_NOS": "geral web"}, "Nó do Celery desconhecido: 'web'"),
        ({"CELERY_NOS": "ocr ocr"}, "Nó do Celery repetido: 'ocr'"),
        ({"CELERY_BEAT": "sim"}, "CELERY_BEAT='sim': use True ou False."),
        ({"GUNICORN_WORKERS": "0"}, "GUNICORN_WORKERS='0': use um inteiro positivo."),
        ({"GUNICORN_WORKERS": "4 "}, "GUNICORN_WORKERS='4 ': use um inteiro positivo."),
        ({"GUNICORN_WORKERS": "-2"}, "GUNICORN_WORKERS='-2': use um inteiro positivo."),
    ],
)
def test_valor_invalido_impede_a_subida_antes_do_banco(subida, variaveis, mensagem):
    assert subida.rodar(**variaveis) == 1

    assert mensagem in subida.saida
    # nem a espera do banco, nem o migrate, nem processo algum
    assert subida.log.read_text() == ""


@pytest.mark.spec("INFRA-CEL-014")
@pytest.mark.parametrize(
    "url, mensagem",
    [
        ("postgresql://cmjarq:segredo@cmjdb18:5432/cmj", "traz senha"),
        ("postgresql://cmjarq:seg/redo@cmjdb18:5432/cmj", "traz senha"),
        ("postgres://cmjarq:@cmjdb18/cmj", "traz senha"),
        ("postgresql://cmjarq@cmjdb18:5432/cmj?password=segredo", "traz senha"),
        ("postgresql://cmjdb18/cmj?PASSWORD=segredo", "traz senha"),
        ("postgresql://cmjdb18/cmj?%70assword=segredo", "traz senha"),
        ("host=cmjdb18 password = segredo", "use uma URL postgresql://"),
    ],
)
def test_url_da_espera_com_senha_impede_a_subida_sem_repetir_o_valor(
    subida, url, mensagem
):
    assert subida.rodar(ESPERA_DO_BANCO_URL=url) == 1

    assert mensagem in subida.saida
    assert "segredo" not in subida.saida and "redo" not in subida.saida
    assert subida.log.read_text() == ""


@pytest.mark.spec("INFRA-CEL-014")
@pytest.mark.parametrize(
    "url",
    [
        "postgresql://cmjdb18:5432/cmj",
        "postgres://cmjarq@[::1]:5432/cmj",
        "postgresql://cmjarq@cmjdb18:5432/cmj?application_name=a@b",
    ],
)
def test_url_da_espera_sem_senha_e_aceita_e_o_psql_nao_pede_senha(subida, url):
    assert subida.rodar(ESPERA_DO_BANCO_URL=url) == 0, subida.saida
    assert subida.chamadas("psql")[0][:2] == ["-w", url]


@pytest.mark.spec("INFRA-CEL-016")
@pytest.mark.parametrize(
    "url, base, auth",
    [
        (
            "http://solr:solr@cmjsolr:8983",
            "http://cmjsolr:8983",
            ("solr", "solr"),
        ),
        (
            "http://arq:S%40nh%3Ax@solrdoarq:8983",
            "http://solrdoarq:8983",
            ("arq", "S@nh:x"),
        ),
        ("http://localhost:8983", "http://localhost:8983", None),
        # só o usuário: a URL com ele não mandava autenticação
        ("http://arq@solrdoarq:8983", "http://solrdoarq:8983", None),
    ],
)
def test_endereco_do_solr_separa_a_credencial_da_url(url, base, auth):
    from cmj.core.services.s_endereco_solr import EnderecoDoSolr

    endereco = EnderecoDoSolr.da_url(url)

    assert endereco.base == base
    assert endereco.auth == auth
    assert endereco.colecao("portalcmj_arq") == f"{base}/solr/portalcmj_arq"
    assert endereco.kwargs == ({"auth": auth} if auth else {})


@pytest.mark.spec("INFRA-CEL-016")
def test_pesquisa_de_documentos_usa_a_credencial_da_conexao(settings):
    from sapl.protocoloadm.services.s_pesquisa import IndiceDeTexto

    settings.HAYSTACK_CONNECTIONS = {
        "default": {"URL": "http://cmjsolr:8983/solr/x", "KWARGS": {"auth": ("u", "s")}}
    }
    cliente = IndiceDeTexto.from_settings().cliente

    assert cliente.url == "http://cmjsolr:8983/solr/x"
    assert cliente.auth == ("u", "s")


@pytest.mark.spec("INFRA-CEL-015", "INFRA-CEL-016")
@pytest.mark.parametrize(
    "ambiente, esperado, auth",
    [
        (
            {"SOLR_URL": "http://solr:outra@solrdoarq:8983"},
            "http://solrdoarq:8983",
            ["solr", "outra"],
        ),
        ({}, "http://cmjsolr:8983", ["solr", "solr"]),
    ],
)
def test_settings_leem_o_solr_url_do_ambiente(ambiente, esperado, auth):
    """Num processo à parte, como no container: as settings já carregadas aqui não mudam."""
    codigo = (
        "import json; from django.conf import settings; "
        "c = settings.HAYSTACK_CONNECTIONS; "
        "print(json.dumps([settings.SOLR_URL, c['default']['URL'], "
        "c['cmjarq']['URL'], c['cmjarq']['KWARGS']['auth']]))"
    )
    base = {k: v for k, v in os.environ.items() if k != "SOLR_URL"}
    resultado = subprocess.run(
        [sys.executable, "-c", codigo],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        check=True,
        env={
            **base,
            "DJANGO_SETTINGS_MODULE": "cmj.settings",
            # dentro do container: no host, com DEBUG, a URL é a do localhost
            "FOLDER_DEBUG_CONTAINER": str(RAIZ),
            **ambiente,
        },
    )
    solr_url, url_padrao, url_do_arq, credencial = json.loads(resultado.stdout)
    assert solr_url == ambiente.get("SOLR_URL", "http://solr:solr@cmjsolr:8983")
    assert url_padrao == f"{esperado}/solr/portalcmj_cmj"
    assert url_do_arq == f"{esperado}/solr/portalcmj_arq"
    assert credencial == auth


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
