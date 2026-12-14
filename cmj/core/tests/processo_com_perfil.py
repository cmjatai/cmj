"""Processo à parte com o perfil de implantação pedido (docs/specs/infra/perfis.md)."""

import json
import os
import subprocess
import sys
from pathlib import Path

from cmj.settings.perfil import EscolhaDoPerfil

RAIZ = Path(__file__).resolve().parents[3]
VARIAVEL = EscolhaDoPerfil.VARIAVEL


# As credenciais e os endereços de serviços de fora do servidor que as settings leem
CHAVES_EXTERNAS = (
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "EMAIL_HOST",
    "EMAIL_HOST_PASSWORD",
    "EMAIL_HOST_USER",
    "GEMINI_API_KEY",
    "GOOGLE_RECAPTCHA_SECRET_KEY",
    "GOOGLE_RECAPTCHA_SITE_KEY",
    "GOOGLE_URL_API_KEY",
    "GOOGLE_URL_API_NEW_KEY",
    "GOOGLE_URL_SHORTENER_KEY",
    "HUGGINGFACEHUB_API_TOKEN",
    "S3_CMJ_ACCESS_KEY_ID",
    "S3_CMJ_ENDPOINT_URL",
    "S3_CMJ_SECRET_ACCESS_KEY",
    "SOCIAL_AUTH_FACEBOOK_KEY",
    "SOCIAL_AUTH_FACEBOOK_SECRET",
    "SOCIAL_AUTH_GOOGLE_OAUTH2_KEY",
    "SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET",
    "SOCIAL_AUTH_TWITTER_KEY",
    "SOCIAL_AUTH_TWITTER_SECRET",
    "TELEGRAM_API_HASH",
    "TELEGRAM_API_ID",
    "TELEGRAM_CHAT_DEV_ID",
    "TELEGRAM_CHAT_ID",
    "TELEGRAM_CMJATAI_BOT_KEY",
    "TELEGRAM_SESSION_STRING",
)


class ProcessoComPerfil:
    """Roda o projeto fora do processo dos testes, com o perfil pedido e com as variáveis que
    mudam a carga em valores fixos. Sem perfil, a variável fica fora do ambiente; supõe que o
    .env deste checkout também não a tem."""

    AMBIENTE = {
        "DEBUG": "True",
        "DEBUG_TOOLBAR_ACTIVE": "False",
        "TEMPLATE_MODE": "v2018",
        "CMS_MIGRADOR_INTERVALO": "60",
        "TRANSFEREGOV_COLETA_INTERVALO": "3600",
        "DATABASE_TEST_NAME": "test_do_perfil",
        "BASE_URL": "https://portal.exemplo.invalid",
        "ALLOWED_HOSTS": "portal.exemplo.invalid",
        "SECRET_KEY": "chave-de-teste-" * 4,
        "PYTEST_ADDOPTS": "",
        # preenchidas em todo perfil, com valor de teste que não alcança serviço algum
        **{nome: f"{nome.lower()}.exemplo.invalid" for nome in CHAVES_EXTERNAS},
        # em DEBUG, as do Facebook vêm de outras variáveis
        "SOCIAL_AUTH_FACEBOOK_KEY_TEST": "social_auth_facebook_key.exemplo.invalid",
        "SOCIAL_AUTH_FACEBOOK_SECRET_TEST": "social_auth_facebook_secret.exemplo.invalid",
    }

    def __init__(self, perfil=None, **ambiente):
        self.ambiente = {**os.environ, **self.AMBIENTE, **ambiente}
        self.ambiente.pop(VARIAVEL, None)
        if perfil is not None:
            self.ambiente[VARIAVEL] = perfil

    def executar(self, *argumentos):
        return subprocess.run(
            [sys.executable, *argumentos],
            cwd=RAIZ,
            env=self.ambiente,
            capture_output=True,
            text=True,
            timeout=300,
        )

    def ler(self, script):
        saida = self.executar("-c", script)
        assert saida.returncode == 0, saida.stderr[-2000:]
        return json.loads(saida.stdout.strip().splitlines()[-1])
