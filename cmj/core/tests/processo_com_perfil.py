"""Processo à parte com o perfil de implantação pedido (docs/specs/infra/perfis.md)."""

import json
import os
import subprocess
import sys
from pathlib import Path

from cmj.settings.perfil import EscolhaDoPerfil

RAIZ = Path(__file__).resolve().parents[3]
VARIAVEL = EscolhaDoPerfil.VARIAVEL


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
        "PYTEST_ADDOPTS": "",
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
