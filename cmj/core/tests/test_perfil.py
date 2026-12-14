"""Perfis de implantação (docs/specs/infra/perfis.md)."""

import json
import re
from dataclasses import fields
from pathlib import Path

import pytest
from decouple import Config, RepositoryEmpty

from cmj.core.tests.processo_com_perfil import (
    CHAVES_EXTERNAS,
    RAIZ,
    VARIAVEL,
    ProcessoComPerfil,
)
from cmj.settings.perfil import (
    MODULOS,
    PERFIS,
    Catalogo,
    EscolhaDoPerfil,
    Menos,
    ModuloOpcional,
    PerfilDeImplantacao,
    PerfilInvalido,
    Somente,
)

pytestmark = pytest.mark.django_db

RETRATO = Path(__file__).with_name("retrato_perfil_completo.json")

# Imprime o que o perfil entrega na carga. Do endereço do Solr, fica só a coleção; das
# pastas de templates, o caminho a partir da raiz do projeto.
SCRIPT_DAS_SETTINGS = """
import json, os, sys
sys.path.insert(0, os.getcwd())
os.environ["DJANGO_SETTINGS_MODULE"] = "cmj.settings"
from cmj import settings
from cmj.celery import app
from cmj.core.tests.processo_com_perfil import CHAVES_EXTERNAS

conexoes = {
    nome: {**conexao, "URL": conexao["URL"].rsplit("/", 1)[-1]}
    for nome, conexao in settings.HAYSTACK_CONNECTIONS.items()
}
templates = [
    {**motor, "DIRS": [os.path.relpath(pasta) for pasta in motor["DIRS"]]}
    for motor in settings.TEMPLATES
]
carga = {
    "INSTALLED_APPS": settings.INSTALLED_APPS,
    "ROOT_URLCONF": settings.ROOT_URLCONF,
    "MIDDLEWARE": settings.MIDDLEWARE,
    "AUTHENTICATION_BACKENDS": settings.AUTHENTICATION_BACKENDS,
    "TEMPLATES": templates,
    "HAYSTACK_CONNECTIONS": conexoes,
    "DEFAULT_SERIALIZER_MODULE": settings.AUTOAPI["DEFAULT_SERIALIZER_MODULE"].split(","),
    "beat_schedule": app.conf.beat_schedule,
    "ALLOWED_HOSTS": settings.ALLOWED_HOSTS,
    "BASE_URL": settings.BASE_URL,
    "CSRF_TRUSTED_ORIGINS": settings.CSRF_TRUSTED_ORIGINS,
    "TAREFAS_DA_SUBIDA": settings.TAREFAS_DA_SUBIDA,
    "LOGOUT_REDIRECT_URL": settings.LOGOUT_REDIRECT_URL,
    "EMAIL_BACKEND": settings.EMAIL_BACKEND,
    "REDES_SOCIAIS": settings.REDES_SOCIAIS,
    "SAIDAS_EXTERNAS": settings.SAIDAS_EXTERNAS,
    "CONTAS_POR_COMANDO": settings.CONTAS_POR_COMANDO,
    "SESSION_COOKIE_SECURE": settings.SESSION_COOKIE_SECURE,
    "TRANSFEREGOV_COLETA_INTERVALO": settings.TRANSFEREGOV_COLETA_INTERVALO,
    **{nome: getattr(settings, nome) for nome in CHAVES_EXTERNAS},
    "BANCO_DE_TESTE": settings.DATABASES["default"]["TEST"]["NAME"],
}
modulos = [modulo.nome for modulo in settings.MODULOS_ATIVOS]
nome = settings.NOME_DO_PERFIL
"""

SCRIPT_DA_CARGA = SCRIPT_DAS_SETTINGS + """
print(json.dumps({"carga": carga, "modulos": modulos, "nome": nome}))
"""

# Lê só as variáveis do processo, sem o .env do desenvolvimento
SEM_DOTENV = """
from decouple import AutoConfig
AutoConfig._find_file = lambda self, pasta: ""
"""

SCRIPT_DO_ASGI = SCRIPT_DAS_SETTINGS + """
from cmj.asgi import application

no = application.application_mapping["websocket"]
while not hasattr(no, "routes"):
    no = no.inner
carga["websocket"] = [str(rota.pattern) for rota in no.routes]
importados = [nome for nome in sys.modules if nome.endswith((".routing", ".consumers"))]
print(json.dumps({"carga": carga, "importados": importados}))
"""


class Retrato:
    """O que o portal carregava antes de os perfis existirem. Confere o que sumiu ou mudou;
    app, middleware ou tarefa que entrou depois não é diferença. Numa lista de exclusão, é:
    item a mais tira conteúdo do portal."""

    DE_EXCLUSAO = ("EXCLUDED_INDEXES",)

    def __init__(self, conteudo):
        self.conteudo = conteudo

    @classmethod
    def do_arquivo(cls):
        return cls(json.loads(RETRATO.read_text(encoding="utf-8")))

    def diferencas(self, atual):
        return list(self._comparar("", self.conteudo, atual))

    def _comparar(self, caminho, antes, depois):
        if type(antes) is not type(depois):
            yield f"{caminho}: {antes!r} virou {depois!r}"
        elif isinstance(antes, dict):
            for chave, valor in antes.items():
                if chave not in depois:
                    yield f"{caminho}/{chave}: sumiu"
                else:
                    yield from self._comparar(
                        f"{caminho}/{chave}", valor, depois[chave]
                    )
        elif isinstance(antes, list) and any(isinstance(v, dict) for v in antes):
            if len(antes) != len(depois):
                yield f"{caminho}: {len(antes)} itens viraram {len(depois)}"
            for posicao, (a, d) in enumerate(zip(antes, depois)):
                yield from self._comparar(f"{caminho}/{posicao}", a, d)
        elif isinstance(antes, list) and not caminho.endswith(self.DE_EXCLUSAO):
            que_ficaram = [valor for valor in depois if valor in antes]
            if que_ficaram != antes:
                yield f"{caminho}: {antes} virou {que_ficaram}"
        elif antes != depois:
            yield f"{caminho}: {antes!r} virou {depois!r}"


@pytest.fixture(scope="module")
def cargas():
    """O que cada perfil entrega, cada um lido uma vez, no próprio processo. ``None`` é o
    ambiente sem a variável."""
    return {
        perfil: ProcessoComPerfil(perfil).ler(SCRIPT_DA_CARGA)
        for perfil in (None, "completo", "publico", "isolado")
    }


CHAVE = "chave-de-teste-" * 4


def modulo(nome, **campos):
    """Um módulo opcional de teste, com cada campo derivado do nome."""
    textos = {
        campo.name: f"{campo.name}_{nome}"
        for campo in fields(ModuloOpcional)
        if campo.type is str
    }
    return ModuloOpcional(
        **{**textos, "nome": nome, "models_no_solr": (f"{nome}.Model",), **campos}
    )


def menos(valores, *fora):
    assert set(fora) <= set(valores)
    return [valor for valor in valores if valor not in fora]


class TestChave:
    @staticmethod
    def _escolher():
        # o leitor das settings, sem o .env do desenvolvimento
        return EscolhaDoPerfil(Config(RepositoryEmpty()), PERFIS).perfil()

    @pytest.mark.spec("INFRA-PRF-001")
    @pytest.mark.parametrize("nome", ["completo", "publico", "isolado"])
    def test_a_variavel_escolhe_o_perfil(self, monkeypatch, nome):
        monkeypatch.setenv(VARIAVEL, nome)
        monkeypatch.setenv("BASE_URL", "https://isolado.exemplo.invalid")
        monkeypatch.setenv("SECRET_KEY", CHAVE)
        monkeypatch.setenv("ALLOWED_HOSTS", "isolado.exemplo.invalid")

        assert self._escolher() is PERFIS[nome]

    @pytest.mark.spec("INFRA-PRF-001")
    def test_sem_a_variavel_vale_o_completo(self, monkeypatch):
        monkeypatch.delenv(VARIAVEL, raising=False)

        assert self._escolher() is PERFIS["completo"]

    @pytest.mark.spec("INFRA-PRF-002")
    @pytest.mark.parametrize(
        "valor", ["", "publco", "Publico", "PUBLICO", "público", " publico", "publico "]
    )
    def test_valor_desconhecido_e_recusado(self, monkeypatch, valor):
        monkeypatch.setenv(VARIAVEL, valor)

        with pytest.raises(PerfilInvalido) as erro:
            self._escolher()

        assert "completo, publico, isolado" in str(erro.value)
        assert repr(valor) in str(erro.value)

    @pytest.mark.spec("INFRA-PRF-038")
    @pytest.mark.parametrize(
        "valor", [None, "", "  "], ids=["ausente", "vazia", "branco"]
    )
    def test_o_isolado_exige_o_endereco_e_os_hosts(self, monkeypatch, valor):
        monkeypatch.setenv(VARIAVEL, "isolado")
        monkeypatch.setenv("BASE_URL", "https://isolado.exemplo.invalid")
        monkeypatch.setenv("SECRET_KEY", CHAVE)
        monkeypatch.delenv("ALLOWED_HOSTS", raising=False)
        if valor is not None:
            monkeypatch.setenv("ALLOWED_HOSTS", valor)

        with pytest.raises(PerfilInvalido, match="exige no ambiente: ALLOWED_HOSTS "):
            self._escolher()

        monkeypatch.setenv("ALLOWED_HOSTS", "isolado.exemplo.invalid")
        assert self._escolher() is PERFIS["isolado"]

    @pytest.mark.spec("INFRA-PRF-038", "INFRA-PRF-072")
    @pytest.mark.parametrize(
        "variavel, valor, aceito",
        [
            ("BASE_URL", "https://isolado.exemplo.invalid", True),
            ("BASE_URL", "https://isolado.exemplo.invalid:8443", True),
            ("BASE_URL", "https://10.0.0.1", True),
            # sem https, o navegador não devolve o cookie da sessão (INFRA-PRF-072)
            ("BASE_URL", "http://10.0.0.1", False),
            ("BASE_URL", "https://[::1]:8443", True),
            # a origem que o navegador manda não tem barra no fim: ninguém entraria
            ("BASE_URL", "https://isolado.exemplo.invalid/", False),
            ("BASE_URL", "https://isolado.exemplo.invalid/portal", False),
            ("BASE_URL", "isolado.exemplo.invalid", False),
            ("BASE_URL", "https://", False),
            ("BASE_URL", " https://isolado.exemplo.invalid", False),
            ("ALLOWED_HOSTS", "isolado.exemplo.invalid,127.0.0.1", True),
            (
                "ALLOWED_HOSTS",
                "isolado.exemplo.invalid, [::1] , .exemplo.invalid",
                True,
            ),
            ("ALLOWED_HOSTS", "*", False),
            ("ALLOWED_HOSTS", "isolado.exemplo.invalid,*", False),
            ("ALLOWED_HOSTS", ",", False),
            ("ALLOWED_HOSTS", "https://isolado.exemplo.invalid", False),
        ],
    )
    def test_o_isolado_recusa_endereco_mal_formado(
        self, monkeypatch, variavel, valor, aceito
    ):
        monkeypatch.setenv(VARIAVEL, "isolado")
        monkeypatch.setenv("BASE_URL", "https://isolado.exemplo.invalid")
        monkeypatch.setenv("SECRET_KEY", CHAVE)
        monkeypatch.setenv("ALLOWED_HOSTS", "isolado.exemplo.invalid")
        monkeypatch.setenv(variavel, valor)

        if aceito:
            assert self._escolher() is PERFIS["isolado"]
        else:
            with pytest.raises(PerfilInvalido, match=f"exige no ambiente: {variavel} "):
                self._escolher()

    @pytest.mark.spec("INFRA-PRF-071")
    @pytest.mark.parametrize(
        "valor, aceito",
        [
            (None, False),
            ("", False),
            # o padrão das settings e o prefixo das chaves que o startproject gera
            ("insecure-secret-key", False),
            (f"django-insecure-{CHAVE}", False),
            (CHAVE[:49], False),
            (CHAVE[:50], True),
            ("x" * 60, False),
            ("abcd" * 15, False),
            ("abcde" * 12, True),
            (f"{CHAVE} ", False),
            (f"{CHAVE[:30]} {CHAVE[:30]}", False),
            ("!@#$%^&*(-_=+)" * 4, True),
        ],
    )
    def test_o_isolado_exige_uma_chave_propria(self, monkeypatch, valor, aceito):
        monkeypatch.setenv(VARIAVEL, "isolado")
        monkeypatch.setenv("BASE_URL", "https://isolado.exemplo.invalid")
        monkeypatch.setenv("ALLOWED_HOSTS", "isolado.exemplo.invalid")
        monkeypatch.delenv("SECRET_KEY", raising=False)
        if valor is not None:
            monkeypatch.setenv("SECRET_KEY", valor)

        if aceito:
            assert self._escolher() is PERFIS["isolado"]
            return
        with pytest.raises(PerfilInvalido, match="exige no ambiente: SECRET_KEY ") as e:
            self._escolher()
        assert not valor or valor not in str(e.value)

    @pytest.mark.spec("INFRA-PRF-038", "INFRA-PRF-071")
    @pytest.mark.parametrize("nome", ["completo", "publico"])
    def test_os_outros_perfis_nao_exigem_variavel(self, monkeypatch, nome):
        monkeypatch.setenv(VARIAVEL, nome)
        monkeypatch.delenv("SECRET_KEY", raising=False)
        monkeypatch.delenv("BASE_URL", raising=False)
        monkeypatch.delenv("ALLOWED_HOSTS", raising=False)

        assert self._escolher() is PERFIS[nome]

    @pytest.mark.spec("INFRA-PRF-038")
    def test_o_isolado_sem_endereco_nao_sobe(self):
        saida = ProcessoComPerfil("isolado", BASE_URL="").executar("manage.py", "check")

        assert saida.returncode != 0
        assert "exige no ambiente: BASE_URL (" in saida.stderr

    @pytest.mark.spec("INFRA-PRF-002")
    @pytest.mark.parametrize(
        "comando",
        [
            ("manage.py", "check"),
            ("-c", "import cmj.wsgi"),
            ("-c", "import cmj.asgi"),
            ("-m", "celery", "-A", "cmj", "report"),
        ],
        ids=["manage", "gunicorn", "daphne", "celery"],
    )
    @pytest.mark.parametrize("valor", ["publco", ""], ids=["desconhecido", "vazio"])
    def test_valor_desconhecido_impede_a_subida(self, comando, valor):
        saida = ProcessoComPerfil(valor).executar(*comando)

        assert saida.returncode != 0
        assert "não é um perfil de implantação" in saida.stderr


class TestQuemConsulta:
    PACOTES = ("autoapi", "autobase", "autocrud", "cmj", "sapl")
    NA_CARGA = {"cmj/asgi.py", "cmj/celery.py"}
    CONSULTA = re.compile(r"\b(PERFIL|PERFIS|PERFIL_DE_IMPLANTACAO|EscolhaDoPerfil)\b")

    @pytest.mark.spec("INFRA-PRF-003")
    def test_so_a_carga_consulta_o_perfil(self):
        consultam = set()
        for pacote in self.PACOTES:
            for arquivo in (RAIZ / pacote).rglob("*.py"):
                caminho = arquivo.relative_to(RAIZ).as_posix()
                if "/tests/" in caminho or caminho.startswith("cmj/settings/"):
                    continue
                if self.CONSULTA.search(arquivo.read_text(encoding="utf-8")):
                    consultam.add(caminho)

        assert consultam == self.NA_CARGA


class TestRecorte:
    @pytest.mark.spec("INFRA-PRF-004")
    def test_guarda_o_tipo_e_a_ordem(self):
        assert Menos("b").aplicar(("c", "b", "a")) == ("c", "a")
        assert Menos("b").aplicar(["c", "b", "a"]) == ["c", "a"]
        assert Somente("a", "c").aplicar(("c", "b", "a")) == ("c", "a")

    @pytest.mark.spec("INFRA-PRF-004")
    def test_de_um_dicionario_recorta_as_chaves(self):
        valores = {"a": 1, "b": 2}

        assert Menos("a").aplicar(valores) == {"b": 2}
        assert Somente("a").aplicar(valores) == {"a": 1}
        assert valores == {"a": 1, "b": 2}

    @pytest.mark.spec("INFRA-PRF-004")
    def test_sem_itens(self):
        assert Menos().aplicar(("a", "b")) == ("a", "b")
        assert Somente().aplicar(("a", "b")) == ()
        assert Somente().aplicar({"a": 1}) == {}

    @pytest.mark.spec("INFRA-PRF-004")
    @pytest.mark.parametrize("recorte", [Menos("a", "x"), Somente("a", "x")])
    @pytest.mark.parametrize("valores", [("a", "b"), {"a": 1, "b": 2}])
    def test_item_que_a_lista_nao_tem_impede_a_subida(self, recorte, valores):
        with pytest.raises(PerfilInvalido, match="'x'"):
            recorte.aplicar(valores)


class TestModulosOpcionais:
    CATALOGO = Catalogo(
        modulo("um", app="app.um", conexao_do_solr="solr_um"),
        modulo("dois", app="app.dois", conexao_do_solr="solr_dois"),
    )

    @pytest.mark.spec("INFRA-PRF-005")
    def test_o_catalogo_tem_o_arq(self):
        arq = MODULOS["arq"]

        assert MODULOS.nomes == ("arq",)
        assert (arq.app, arq.conexao_do_solr) == ("cmj.arq", "cmjarq")

    @pytest.mark.spec("INFRA-PRF-005")
    def test_o_modulo_ausente_leva_o_app_e_a_conexao(self):
        perfil = PerfilDeImplantacao(
            nome="teste", modulos=Menos("um"), catalogo=self.CATALOGO
        )

        assert perfil.modulos_ativos == (self.CATALOGO["dois"],)
        assert perfil.apps.aplicar(("app.um", "app.dois", "app.tres")) == (
            "app.dois",
            "app.tres",
        )
        assert perfil.conexoes_do_solr.aplicar(
            {"default": 1, "solr_um": 2, "solr_dois": 3}
        ) == {"default": 1, "solr_dois": 3}

    @pytest.mark.spec("INFRA-PRF-005")
    def test_com_todos_os_modulos_nada_sai(self):
        perfil = PerfilDeImplantacao(nome="teste", catalogo=self.CATALOGO)

        assert perfil.modulos_ativos == tuple(self.CATALOGO)
        assert perfil.apps.aplicar(("app.um", "app.dois")) == ("app.um", "app.dois")


class TestCompleto:
    @pytest.mark.spec("INFRA-PRF-010")
    @pytest.mark.parametrize("perfil", [None, "completo"], ids=["ausente", "completo"])
    def test_nada_do_retrato_sumiu_nem_mudou(self, cargas, perfil):
        assert Retrato.do_arquivo().diferencas(cargas[perfil]["carga"]) == []
        assert cargas[perfil]["modulos"] == ["arq"]

    @pytest.mark.spec("INFRA-PRF-010")
    def test_sem_a_variavel_a_carga_e_a_do_completo(self, cargas):
        assert cargas[None] == cargas["completo"]
        assert cargas[None]["nome"] == "completo"

    @pytest.mark.spec("INFRA-PRF-010")
    def test_os_recortes_devolvem_a_lista_inteira(self):
        perfil = PERFIS["completo"]
        recortes = (
            perfil.apps,
            perfil.middlewares,
            perfil.backends_de_login,
            perfil.conexoes_do_solr,
            perfil.agenda_do_beat,
            perfil.tarefas_da_subida,
            perfil.rotas_de_websocket,
            perfil.hosts_aceitos,
            perfil.origens_confiaveis,
            perfil.processadores_de_contexto,
        )

        for recorte in recortes:
            assert recorte.aplicar(("a", "b")) == ("a", "b")
        assert perfil.pastas_de_templates == ()
        assert perfil.variaveis_exigidas == ()

    @pytest.mark.spec("INFRA-PRF-038")
    def test_os_hosts_do_ambiente_so_acrescentam(self, cargas):
        hosts = ["localhost:5173", "localhost:5174", "*", "portal.exemplo.invalid"]

        assert cargas["completo"]["carga"]["ALLOWED_HOSTS"] == hosts
        assert cargas["publico"]["carga"]["ALLOWED_HOSTS"] == hosts

    @pytest.mark.spec("INFRA-PRF-010", "INFRA-PRF-038")
    def test_sem_o_ambiente_o_endereco_e_o_do_portal(self, settings):
        processo = ProcessoComPerfil(DATABASE_URL_DEV=settings.DATABASE_URL_DEV)
        for variavel in ("BASE_URL", "ALLOWED_HOSTS"):
            processo.ambiente.pop(variavel)

        carga = processo.ler(SEM_DOTENV + SCRIPT_DA_CARGA)["carga"]

        assert carga["BASE_URL"] == "https://www.jatai.go.leg.br"
        assert carga["ALLOWED_HOSTS"] == ["localhost:5173", "localhost:5174", "*"]
        assert carga["CSRF_TRUSTED_ORIGINS"] == [
            "https://www.jatai.go.leg.br",
            "https://cmjatai.1doc.com.br",
        ]

    @pytest.mark.spec("INFRA-PRF-010", "INFRA-PRF-048")
    def test_sem_o_ambiente_as_chaves_sao_vazias_e_o_email_e_o_do_portal(
        self, settings
    ):
        processo = ProcessoComPerfil(DATABASE_URL_DEV=settings.DATABASE_URL_DEV)
        for variavel in CHAVES_EXTERNAS:
            processo.ambiente.pop(variavel)
            processo.ambiente.pop(f"{variavel}_TEST", None)

        carga = processo.ler(SEM_DOTENV + SCRIPT_DA_CARGA)["carga"]

        assert {nome: carga[nome] for nome in CHAVES_EXTERNAS if carga[nome]} == {
            "EMAIL_HOST": "smtp.jatai.go.leg.br",
            "EMAIL_HOST_USER": "noreply@jatai.go.leg.br",
        }
        assert carga["EMAIL_BACKEND"] == "cmj.utils.CmjEmailBackend"
        assert carga["SAIDAS_EXTERNAS"] is True
        assert carga["REDES_SOCIAIS"] == []

    @pytest.mark.spec("INFRA-PRF-010")
    def test_o_retrato_acusa_o_que_sumiu_ou_mudou(self):
        retrato = Retrato({"l": ["a", "b"], "d": {"x": 1, "y": 2}, "t": [{"z": ["c"]}]})

        assert (
            retrato.diferencas(
                {
                    "l": ["novo", "a", "b"],
                    "d": {"x": 1, "y": 2, "w": 3},
                    "t": [{"z": ["c"]}],
                }
            )
            == []
        )
        assert retrato.diferencas(
            {"l": ["b", "a"], "d": {"x": 9}, "t": [{"z": []}]}
        ) == [
            "/l: ['a', 'b'] virou ['b', 'a']",
            "/d/x: 1 virou 9",
            "/d/y: sumiu",
            "/t/0/z: ['c'] virou []",
        ]

    @pytest.mark.spec("INFRA-PRF-010")
    def test_indice_excluido_a_mais_e_diferenca(self):
        retrato = Retrato({"default": {"EXCLUDED_INDEXES": ["a"]}})

        assert retrato.diferencas({"default": {"EXCLUDED_INDEXES": ["a"]}}) == []
        assert retrato.diferencas({"default": {"EXCLUDED_INDEXES": ["a", "b"]}}) == [
            "/default/EXCLUDED_INDEXES: ['a'] virou ['a', 'b']"
        ]


class TestPytest:
    @pytest.mark.spec("INFRA-PRF-009")
    def test_cada_perfil_tem_o_seu_banco_de_teste(self):
        nomes = {perfil.nome: perfil.banco_de_teste("test_cmj_x") for perfil in PERFIS}

        assert nomes == {
            "completo": "test_cmj_x",
            "publico": "test_cmj_x__publico",
            "isolado": "test_cmj_x__isolado",
        }

    @pytest.mark.spec("INFRA-PRF-009")
    def test_o_publico_coleta_os_testes_sem_os_do_arq(self):
        saida = ProcessoComPerfil("publico").executar(
            "-m", "pytest", "--collect-only", "cmj/arq", "cmj/core/tests", "cmj/draft"
        )

        assert saida.returncode == 0, saida.stdout[-2000:]
        arquivos = {linha.partition("::")[0] for linha in saida.stdout.splitlines()}
        assert "cmj/core/tests/test_perfil_publico.py" in arquivos
        assert "cmj/draft/tests/test_app_proprio.py" in arquivos
        assert [nome for nome in arquivos if nome.startswith("cmj/arq/")] == []


class TestPublico:
    @pytest.mark.spec("INFRA-PRF-020")
    def test_e_o_completo_sem_o_arq(self, cargas):
        completo = cargas["completo"]["carga"]
        esperado = {
            **completo,
            "INSTALLED_APPS": menos(completo["INSTALLED_APPS"], "cmj.arq"),
            "HAYSTACK_CONNECTIONS": {
                "default": completo["HAYSTACK_CONNECTIONS"]["default"]
            },
            "DEFAULT_SERIALIZER_MODULE": menos(
                completo["DEFAULT_SERIALIZER_MODULE"], "cmj.api.serializers_arq"
            ),
            "BANCO_DE_TESTE": "test_do_perfil__publico",
        }

        assert cargas["publico"] == {
            "carga": esperado,
            "modulos": [],
            "nome": "publico",
        }
        assert "cmj.draft" in esperado["INSTALLED_APPS"]


class TestIsolado:
    MUDAM = {
        "ROOT_URLCONF",
        "MIDDLEWARE",
        "AUTHENTICATION_BACKENDS",
        "TEMPLATES",
        "beat_schedule",
        "ALLOWED_HOSTS",
        "CSRF_TRUSTED_ORIGINS",
        "TAREFAS_DA_SUBIDA",
        "LOGOUT_REDIRECT_URL",
        "BANCO_DE_TESTE",
        "EMAIL_BACKEND",
        "REDES_SOCIAIS",
        "SAIDAS_EXTERNAS",
        "CONTAS_POR_COMANDO",
        "TRANSFEREGOV_COLETA_INTERVALO",
        *CHAVES_EXTERNAS,
    }

    @pytest.mark.spec("INFRA-PRF-030")
    def test_tem_todos_os_apps_e_as_rotas_proprias(self, cargas):
        completo, isolado = cargas["completo"], cargas["isolado"]

        assert isolado["modulos"] == ["arq"]
        assert isolado["carga"]["ROOT_URLCONF"] == "cmj.urls_isolado"
        assert {
            nome
            for nome, valor in isolado["carga"].items()
            if valor != completo["carga"][nome]
        } == self.MUDAM

    @pytest.mark.spec("INFRA-PRF-031")
    def test_nao_troca_de_portal_nem_trata_login_social(self, cargas):
        assert cargas["isolado"]["carga"]["MIDDLEWARE"] == menos(
            cargas["completo"]["carga"]["MIDDLEWARE"],
            "cmj.v8.middleware.PortalV8Middleware",
            "social_django.middleware.SocialAuthExceptionMiddleware",
        )

    @pytest.mark.spec("INFRA-PRF-032")
    def test_so_entra_com_senha(self, cargas):
        assert cargas["isolado"]["carga"]["AUTHENTICATION_BACKENDS"] == [
            "django.contrib.auth.backends.ModelBackend"
        ]

    @pytest.mark.spec("INFRA-PRF-033")
    def test_nao_agenda_tarefa(self, cargas):
        assert cargas["isolado"]["carga"]["beat_schedule"] == {}

    @pytest.mark.spec("INFRA-PRF-043")
    def test_nao_agenda_tarefa_ao_subir(self, cargas):
        assert cargas["isolado"]["carga"]["TAREFAS_DA_SUBIDA"] == []

    @pytest.mark.spec("INFRA-PRF-046", "INFRA-PRF-047", "INFRA-PRF-048")
    def test_ignora_as_chaves_de_servicos_de_fora(self, cargas):
        carga = cargas["isolado"]["carga"]

        assert all(cargas["completo"]["carga"][nome] for nome in CHAVES_EXTERNAS)
        assert {nome: carga[nome] for nome in CHAVES_EXTERNAS} == dict.fromkeys(
            CHAVES_EXTERNAS, ""
        )
        assert carga["EMAIL_BACKEND"] == "django.core.mail.backends.dummy.EmailBackend"
        assert carga["REDES_SOCIAIS"] == []
        assert carga["SAIDAS_EXTERNAS"] is False
        assert carga["TRANSFEREGOV_COLETA_INTERVALO"] == "0"

    @pytest.mark.spec("INFRA-PRF-046", "INFRA-PRF-072")
    def test_fora_de_debug_ignora_as_chaves_e_a_sessao_pede_https(self, settings):
        carga = ProcessoComPerfil(
            "isolado", DEBUG="False", DATABASE_URL_PRD=settings.DATABASE_URL_DEV
        ).ler(SCRIPT_DA_CARGA)["carga"]

        assert [nome for nome in CHAVES_EXTERNAS if carga[nome]] == []
        assert carga["SESSION_COOKIE_SECURE"] is True

    @pytest.mark.spec("INFRA-PRF-070")
    def test_so_ele_administra_contas_por_comando(self, cargas):
        assert {
            perfil
            for perfil, lido in cargas.items()
            if lido["carga"]["CONTAS_POR_COMANDO"]
        } == {"isolado"}

    @pytest.mark.spec("INFRA-PRF-038")
    def test_o_endereco_e_so_o_do_ambiente(self):
        carga = ProcessoComPerfil(
            "isolado",
            BASE_URL="https://isolado.exemplo.invalid",
            ALLOWED_HOSTS="isolado.exemplo.invalid, 127.0.0.1",
        ).ler(SCRIPT_DA_CARGA)["carga"]

        assert carga["BASE_URL"] == "https://isolado.exemplo.invalid"
        assert carga["ALLOWED_HOSTS"] == ["isolado.exemplo.invalid", "127.0.0.1"]
        assert carga["CSRF_TRUSTED_ORIGINS"] == ["https://isolado.exemplo.invalid"]

    @pytest.mark.spec("INFRA-PRF-058")
    def test_os_templates_nao_recebem_o_que_e_do_login_social_nem_do_email(
        self, cargas
    ):
        do_completo, do_isolado = (
            cargas[perfil]["carga"]["TEMPLATES"][0]["OPTIONS"]["context_processors"]
            for perfil in ("completo", "isolado")
        )

        assert do_isolado == menos(
            do_completo,
            "social_django.context_processors.backends",
            "social_django.context_processors.login_redirect",
            "sapl.context_processors.mail_service_configured",
        )

    @pytest.mark.spec("INFRA-PRF-035")
    def test_os_templates_proprios_vem_antes_dos_do_v2018(self):
        carga = ProcessoComPerfil("isolado", TEMPLATE_MODE="vs").ler(SCRIPT_DA_CARGA)

        assert carga["carga"]["TEMPLATES"][0]["DIRS"] == [
            "_templates/v6",
            "_templates/v8",
            "_templates/isolado",
            "_templates/vs",
            "_templates/v2018",
        ]


class TestWebSocket:
    @pytest.mark.spec("INFRA-PRF-010")
    def test_o_completo_tem_as_rotas_de_sempre(self):
        carga = ProcessoComPerfil().ler(SCRIPT_DO_ASGI)["carga"]

        assert carga["websocket"] == [
            "^ws/time-refresh/$",
            "^ws/sync/$",
            "^ws/chat/(?P<session_id>[a-zA-Z0-9_-]+)/$",
        ]

    @pytest.mark.spec("INFRA-PRF-034")
    def test_o_isolado_so_tem_a_do_core(self):
        resultado = ProcessoComPerfil("isolado").ler(SCRIPT_DO_ASGI)

        assert resultado["carga"]["websocket"] == ["^ws/time-refresh/$"]
        assert "cmj.core.consumers" in resultado["importados"]
        assert not any(
            nome.startswith(("cmj.painelset", "cmj.search"))
            for nome in resultado["importados"]
        )
