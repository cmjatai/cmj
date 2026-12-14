"""Saídas do servidor para serviços de fora, conforme o perfil de implantação
(docs/specs/infra/perfis.md).

Nenhum teste alcança serviço algum: nos processos à parte, a resolução de nome e a conexão por
socket são trocadas, antes de tudo, por funções que só anotam o destino e falham.
"""

import ast
import re
from unittest import mock

import pytest
from django.core.management import call_command, load_command_class
from django.core.management.base import CommandError

from cmj.core.services.s_saidas_externas import ComandoDeSaidaExterna
from cmj.core.tests.processo_com_perfil import CHAVES_EXTERNAS, RAIZ, ProcessoComPerfil
from cmj.settings.perfil import PERFIS, SaidasExternas
from cmj.videos import functions as videos
from cmj.videos.models import PullExec, PullYoutube, Video

pytestmark = pytest.mark.django_db

SCRIPT_DAS_SAIDAS = """
import json, os, socket, sys
sys.path.insert(0, os.getcwd())
os.environ["DJANGO_SETTINGS_MODULE"] = "cmj.settings"

destinos = []

def barrar(destino):
    destinos.append(str(destino))
    raise OSError("saída barrada pelo teste")

socket.getaddrinfo = lambda host, *args, **kwargs: barrar(host)
socket.socket.connect = lambda conexao, endereco: barrar(endereco)
socket.socket.connect_ex = lambda conexao, endereco: barrar(endereco)

import django
django.setup()
from django.conf import settings
from django.core.mail import send_mail
from django.core.management import call_command
from cmj.core import tasks
from cmj.transferegov.tasks.t_coleta import task_transferegov_coletar
from cmj.mixins import recaptcha_confirmado
from cmj.utils.genia.base import IAGenaiBase
from cmj.videos import functions as videos
from cmj.videos.models import Video
from sapl.utils import mail_service_configured

# o teste do servidor de e-mail, feito a cada tela, só existe fora de DEBUG
settings.DEBUG = False
tasks.send_telegram_materia_materialegislativa = lambda pk: barrar("api.telegram.org")
video = Video(vid="abc", json={"snippet": {"channelId": videos.CHANNEL_ID}})

def gerar_com_ia():
    # o cliente se fecha quando o serviço deixa de ser citado
    servico = IAGenaiBase()
    servico.client.models.generate_content(model=servico.ia_model_name, contents="a")

acoes = {
    "conferir_email": mail_service_configured,
    "enviar_email": lambda: send_mail("a", "b", "c@exemplo.invalid", ["d@exemplo.invalid"]),
    "recaptcha": lambda: recaptcha_confirmado("token"),
    "youtube": lambda: videos.pull_youtube_metadata_video(video, force=True),
    "rede_social": lambda: tasks.task_send_rede_social(
        "telegram", "materia", "materialegislativa", 1
    ),
    "ia": gerar_com_ia,
}
if not settings.SAIDAS_EXTERNAS:
    # com elas, a coleta gravaria no banco antes de procurar a fonte
    acoes["transferegov"] = task_transferegov_coletar

vistos, retornos = {}, {}
for nome, acao in acoes.items():
    destinos.clear()
    try:
        retornos[nome] = str(acao())
    except Exception as erro:
        retornos[nome] = type(erro).__name__
    vistos[nome] = sorted(set(destinos))
print(json.dumps({"destinos": vistos, "retornos": retornos}))
"""


class TestSaidasDoServidor:
    @staticmethod
    def _saidas(perfil):
        return ProcessoComPerfil(
            perfil, PGOPTIONS="-c default_transaction_read_only=on"
        ).ler(SCRIPT_DAS_SAIDAS)

    @pytest.mark.spec(
        "INFRA-PRF-037", "INFRA-PRF-047", "INFRA-PRF-049", "INFRA-PRF-051"
    )
    def test_o_isolado_nao_procura_servico_algum(self):
        saidas = self._saidas("isolado")

        assert saidas["destinos"] == dict.fromkeys(saidas["retornos"], [])
        assert saidas["retornos"] == {
            # o servidor de e-mail responde, e a mensagem conta como enviada
            "conferir_email": "True",
            "enviar_email": "1",
            "recaptcha": "False",
            "youtube": "(<Video: >, False)",
            "rede_social": "None",
            "ia": "ValueError",
            "transferegov": "desligada",
        }

    @pytest.mark.spec("INFRA-PRF-037")
    def test_o_portal_procura_cada_um(self):
        # sem isto, o teste do isolado passaria também com as chamadas quebradas
        assert self._saidas("completo")["destinos"] == {
            "conferir_email": ["email_host.exemplo.invalid"],
            "enviar_email": ["email_host.exemplo.invalid"],
            "recaptcha": ["www.google.com"],
            "youtube": ["www.googleapis.com"],
            "rede_social": ["api.telegram.org"],
            "ia": ["generativelanguage.googleapis.com"],
        }


class TestChaves:
    @pytest.mark.spec("INFRA-PRF-046")
    def test_com_as_saidas_ligadas_a_chave_vem_do_ambiente(self):
        leitor = mock.Mock(return_value="valor")

        assert SaidasExternas(leitor=leitor).chave("CHAVE", default="x") == "valor"
        leitor.assert_called_once_with("CHAVE", cast=str, default="x")

    @pytest.mark.spec("INFRA-PRF-046")
    def test_com_as_saidas_desligadas_o_ambiente_nem_e_lido(self):
        leitor = mock.Mock(return_value="valor")

        assert (
            SaidasExternas(ligadas=False, leitor=leitor).chave("C", default="x") == ""
        )
        assert not leitor.called

    @pytest.mark.spec("INFRA-PRF-037")
    def test_so_o_isolado_desliga_as_saidas(self):
        ligadas = {perfil.nome: perfil.saidas_externas.ligadas for perfil in PERFIS}

        assert ligadas == {"completo": True, "publico": True, "isolado": False}


class LeiturasDoAmbiente:
    """As variáveis que as settings leem, por função que as lê."""

    def __init__(self):
        self.diretas, self.externas = set(), set()
        for arquivo in (RAIZ / "cmj/settings").glob("*.py"):
            for no in ast.walk(ast.parse(arquivo.read_text("utf-8"))):
                if not isinstance(no, ast.Call) or not no.args:
                    continue
                funcao = getattr(no.func, "id", getattr(no.func, "attr", ""))
                # o nome pode ser uma expressão, como a do banco, que muda com o DEBUG
                nomes = {
                    parte.value
                    for parte in ast.walk(no.args[0])
                    if isinstance(parte, ast.Constant) and isinstance(parte.value, str)
                }
                if funcao == "config":
                    self.diretas |= nomes
                elif funcao in ("chave", "_chave_externa"):
                    self.externas |= nomes


class TestLeituras:
    """Uma chave nova de serviço externo, lida direto, escaparia do perfil."""

    CREDENCIAL = re.compile(
        r"KEY|TOKEN|SECRET|PASSWORD|HASH|_API_|SESSION|ENDPOINT|URL|HOST|_USER$|_ID$"
    )
    # a do Django, os endereços do próprio servidor e o certificado com que ele assina
    DO_SERVIDOR = {
        "SECRET_KEY",
        "CERT_PRIVATE_KEY_NAME",
        "CERT_PRIVATE_KEY_ID",
        "CERT_PRIVATE_KEY_ACCESS",
        "ALLOWED_HOSTS",
        "BASE_URL",
        "DATABASE_URL_BLOCK",
        "DATABASE_URL_DEV",
        "DATABASE_URL_PRD",
        "DEV_HOST_NAME",
        "REDIS_HOST",
        # o nome que vai no remetente
        "EMAIL_SEND_USER",
        # API pública, sem chave: quem desliga a coleta é o intervalo (INFRA-PRF-051)
        "TRANSFEREGOV_URL_BASE",
    }

    @pytest.mark.spec("INFRA-PRF-046")
    def test_credencial_so_e_lida_pelo_perfil(self):
        diretas = LeiturasDoAmbiente().diretas

        assert {n for n in diretas if self.CREDENCIAL.search(n)} == self.DO_SERVIDOR

    @pytest.mark.spec("INFRA-PRF-046")
    def test_os_testes_do_perfil_conferem_todas_as_chaves(self):
        do_facebook_em_debug = {
            "SOCIAL_AUTH_FACEBOOK_KEY_TEST",
            "SOCIAL_AUTH_FACEBOOK_SECRET_TEST",
        }

        assert LeiturasDoAmbiente().externas == {
            *CHAVES_EXTERNAS,
            *do_facebook_em_debug,
        }


class TestColetaPeriodica:
    @pytest.mark.spec("INFRA-PRF-051")
    def test_o_intervalo_so_vem_do_ambiente_com_as_saidas_ligadas(self):
        leitor = mock.Mock(return_value="60")

        assert SaidasExternas(leitor=leitor).intervalo("I", default="3600") == "60"
        leitor.assert_called_once_with("I", cast=str, default="3600")
        assert (
            SaidasExternas(ligadas=False, leitor=leitor).intervalo("I", "3600") == "0"
        )
        assert leitor.call_count == 1


class TestYoutube:
    @pytest.mark.spec("INFRA-PRF-049")
    def test_sem_a_chave_nao_consulta_nem_registra_a_consulta(self, settings):
        settings.GOOGLE_URL_API_NEW_KEY = ""
        video = Video(vid="abc", json={"snippet": {"channelId": videos.CHANNEL_ID}})

        with mock.patch.object(videos.rq, "get") as get:
            assert videos.pull_youtube_metadata_video(video, force=True) == (
                video,
                False,
            )
            videos.pull_youtube(force=True)

        assert not get.called
        assert not PullExec.objects.exists()
        assert not PullYoutube.objects.exists()

    @pytest.mark.spec("INFRA-PRF-049")
    def test_com_a_chave_consulta(self, settings):
        settings.GOOGLE_URL_API_NEW_KEY = "chave-de-teste"
        video = Video(vid="abc", json={"snippet": {"channelId": videos.CHANNEL_ID}})

        with mock.patch.object(videos.rq, "get") as get:
            get.return_value = mock.Mock(status_code=403, _content=b"{}")
            videos.pull_youtube_metadata_video(video, force=True)

        assert "key=chave-de-teste" in get.call_args.args[0]


class TestComandos:
    QUE_SAEM = {
        "s3_backup": "cmj.core",
        "s3_restore": "cmj.core",
        "scrap": "cmj.loa",
        "scrap_centi": "cmj.loa",
        "scrap_sigep": "cmj.loa",
        "sync_embeddings": "cmj.search",
        "transferegov_coletar": "cmj.transferegov",
    }
    CLIENTES_DE_REDE = (
        "boto3",
        "google",
        "http.client",
        "httpx",
        "requests",
        "selenium",
        "smtplib",
        "urllib.request",
        "urllib3",
    )
    # não roda em servidor algum: o selenium não está nos requirements
    SO_DO_DESENVOLVIMENTO = {"selenium_test"}

    @pytest.mark.spec("INFRA-PRF-050")
    @pytest.mark.parametrize("nome", QUE_SAEM)
    def test_sem_saida_externa_o_comando_recusa_rodar(self, settings, nome):
        settings.SAIDAS_EXTERNAS = False
        comando = load_command_class(self.QUE_SAEM[nome], nome)

        with mock.patch.object(comando, "handle") as handle:
            with pytest.raises(CommandError, match="não tem saída externa"):
                call_command(comando)

        assert not handle.called

    @pytest.mark.spec("INFRA-PRF-050")
    def test_com_saida_externa_o_comando_roda(self, settings):
        class Comando(ComandoDeSaidaExterna):
            def handle(self, *args, **options):
                return "rodou"

        settings.SAIDAS_EXTERNAS = True
        assert call_command(Comando()) == "rodou"

    @pytest.mark.spec("INFRA-PRF-050")
    def test_todo_comando_com_cliente_de_rede_recusa(self):
        com_rede = set()
        for arquivo in RAIZ.glob("*/*/management/commands/*.py"):
            if "legacy_cep" in arquivo.parts:
                continue
            for no in ast.walk(ast.parse(arquivo.read_text("utf-8"))):
                if isinstance(no, ast.Import):
                    origens = [alias.name for alias in no.names]
                elif isinstance(no, ast.ImportFrom):
                    origens = [no.module or ""]
                else:
                    continue
                if any(
                    f"{origem}.".startswith(f"{cliente}.")
                    for origem in origens
                    for cliente in self.CLIENTES_DE_REDE
                ):
                    com_rede.add(arquivo.stem)

        assert com_rede - self.SO_DO_DESENVOLVIMENTO <= set(self.QUE_SAEM)
