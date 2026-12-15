"""As telas do perfil ``isolado`` no processo dos testes (docs/specs/infra/perfis.md)."""

import copy
import re

import pytest
from webpack_loader.templatetags.webpack_loader import webpack_static

from cmj.core.tests.processo_com_perfil import RAIZ
from cmj.settings.perfil import PERFIS


@pytest.fixture
def isolado(settings):
    """As settings de que as telas dependem, com o que o perfil ``isolado`` entrega: rotas,
    templates, context processors, middlewares e login. O resto do perfil é conferido em
    processo à parte (``test_perfil.py``, ``test_perfil_isolado.py``)."""
    perfil = PERFIS["isolado"]
    if settings.NOME_DO_PERFIL == perfil.nome:
        return perfil

    templates = copy.deepcopy(settings.TEMPLATES)
    pastas = templates[0]["DIRS"]
    do_portal = pastas.index(str(RAIZ / "_templates" / "v2018"))
    pastas[do_portal:do_portal] = [
        str(RAIZ / "_templates" / pasta) for pasta in perfil.pastas_de_templates
    ]
    opcoes = templates[0]["OPTIONS"]
    opcoes["context_processors"] = perfil.processadores_de_contexto.aplicar(
        opcoes["context_processors"]
    )
    settings.TEMPLATES = templates
    settings.NOME_DO_PERFIL = perfil.nome
    settings.MIDDLEWARE = perfil.middlewares.aplicar(settings.MIDDLEWARE)
    settings.AUTHENTICATION_BACKENDS = perfil.backends_de_login.aplicar(
        settings.AUTHENTICATION_BACKENDS
    )
    settings.LOGOUT_REDIRECT_URL = perfil.depois_de_sair
    settings.ROOT_URLCONF = perfil.urlconf
    return perfil


class Tela:
    """O HTML de uma resposta: os endereços de fora que ele cita e os itens dos menus."""

    FORA = re.compile(r"""https?://[^\s"'<>]+|(?<=["'(=])//[^\s"'<>]+""")
    SVG = "http://www.w3.org/2000/svg"
    LINK = re.compile(r'<a\b[^>]*\bhref="([^"]*)"')

    def __init__(self, resposta):
        self.status = resposta.status_code
        self.html = resposta.content.decode()

    @property
    def de_fora(self):
        # no desenvolvimento, os arquivos do bundle vêm do dev server do webpack
        bundle = webpack_static("")
        html = self.html.replace(bundle, "/") if "//" in bundle else self.html
        # o nome do vocabulário do SVG não é um endereço que o navegador busque
        return [fora for fora in self.FORA.findall(html) if fora != self.SVG]

    @property
    def menu(self):
        """Os endereços do menu principal, na ordem, ou ``None`` sem o menu."""
        _, tem, resto = self.html.partition('aria-label="Menu principal"')
        return self.LINK.findall(resto.partition("</nav>")[0]) if tem else None
