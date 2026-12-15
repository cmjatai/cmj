"""Memória dos workers do gunicorn (docs/specs/infra/gunicorn.md)."""

import gc
import importlib.util
import json
import os
import subprocess
import sys
import types
from pathlib import Path

import django.db
import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.utils import timezone
from model_bakery import baker

from cmj.core.forms import AuditLogFilterSet
from cmj.core.services.s_gunicorn import MestreDoGunicorn
from cmj.search.forms import MateriaSearchForm, NormaSearchForm
from sapl.materia.dashboards import MateriaFilterSet
from sapl.materia.models import MateriaLegislativa
from sapl.norma.models import NormaJuridica

pytestmark = pytest.mark.django_db

RAIZ = Path(__file__).resolve().parents[3]
COM_PRELOAD = types.SimpleNamespace(cfg=types.SimpleNamespace(preload_app=True))
SEM_PRELOAD = types.SimpleNamespace(cfg=types.SimpleNamespace(preload_app=False))

# Início comum dos scripts que rodam num processo à parte: carrega o Django sem as
# rotas, como o mestre do gunicorn depois do --preload, no banco de teste. Com
# POOL_DO_BANCO, liga o pool do psycopg, como a produção.
CARGA_DO_MESTRE = """
import json, os, sys
sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cmj.settings")
from django.conf import settings
banco = settings.DATABASES["default"]
banco["NAME"] = os.environ["BANCO_DO_TESTE"]
if os.environ.get("POOL_DO_BANCO"):
    banco["OPTIONS"] = {**banco.get("OPTIONS", {}), "pool": {"min_size": 1, "timeout": 5}}
import django
django.setup()
from django.db import connection, connections
from cmj.core.services.s_gunicorn import MestreDoGunicorn
"""

SCRIPT_DAS_CONSULTAS = CARGA_DO_MESTRE + """

class Registro:
    def __init__(self):
        self.consultas = []

    def __call__(self, execute, sql, params, many, context):
        self.consultas.append(sql)
        return execute(sql, params, many, context)


registro = Registro()
with connection.execute_wrapper(registro):
    MestreDoGunicorn.do_processo().montar_rotas()
print(json.dumps(registro.consultas))
"""

SCRIPT_DO_POOL = CARGA_DO_MESTRE + """
mestre = MestreDoGunicorn.do_processo()
mestre.montar_rotas()
abertos = sorted(connections["default"]._connection_pools)
mestre.fechar_conexoes_do_banco()
print(json.dumps({"abertos": abertos, "depois": sorted(connections["default"]._connection_pools)}))
"""


class ProcessoAParte:
    """Roda um script Python fora do processo dos testes, no banco de teste e em
    somente leitura, e devolve o JSON da última linha que ele imprime."""

    def __init__(self, **ambiente):
        self.ambiente = ambiente

    def rodar(self, script):
        saida = subprocess.run(
            [sys.executable, "-c", script],
            cwd=RAIZ,
            env={
                **os.environ,
                "BANCO_DO_TESTE": connection.settings_dict["NAME"],
                "DEBUG_TOOLBAR_ACTIVE": "False",
                "PGOPTIONS": "-c default_transaction_read_only=on",
                **self.ambiente,
            },
            capture_output=True,
            text=True,
            timeout=300,
        )
        assert saida.returncode == 0, saida.stderr[-2000:]
        return json.loads(saida.stdout.strip().splitlines()[-1])


@pytest.fixture
def gunicorn_conf():
    spec = importlib.util.spec_from_file_location(
        "gunicorn_conf", RAIZ / "docker" / "gunicorn.conf.py"
    )
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class ColetorFalso:
    def __init__(self):
        self.congelamentos = 0

    def freeze(self):
        self.congelamentos += 1


class ResolverFalso:
    """Registra, na ordem, os atributos lidos."""

    def __init__(self):
        self.lidos = []

    def __getattr__(self, nome):
        self.lidos.append(nome)


class ConexaoFalsa:
    def __init__(self, nome, registro):
        self.nome = nome
        self.registro = registro

    def close_pool(self):
        self.registro.append(f"pool {self.nome}")


class ConexoesFalsas:
    """Imita o ``django.db.connections``: uma conexão com pool e uma de um backend
    sem ``close_pool``."""

    def __init__(self):
        self.registro = []
        self.conexoes = [
            ConexaoFalsa("default", self.registro),
            types.SimpleNamespace(),
        ]

    def close_all(self):
        self.registro.append("close_all")

    def all(self, initialized_only=False):
        assert initialized_only
        return self.conexoes


class TestCongelamento:
    @pytest.mark.spec("INFRA-GUN-001")
    def test_congelar_objetos_usa_o_coletor(self):
        coletor = ColetorFalso()

        MestreDoGunicorn(ResolverFalso, coletor, ConexoesFalsas()).congelar_objetos()

        assert coletor.congelamentos == 1

    @pytest.mark.spec("INFRA-GUN-001")
    def test_no_processo_congela_pelo_gc(self):
        try:
            MestreDoGunicorn.do_processo().congelar_objetos()
            assert gc.get_freeze_count() > 0
        finally:
            gc.unfreeze()

    @pytest.mark.spec("INFRA-GUN-001")
    def test_pre_fork_congela_antes_de_cada_worker(self, gunicorn_conf, monkeypatch):
        coletor = ColetorFalso()
        monkeypatch.setattr(
            MestreDoGunicorn,
            "do_processo",
            classmethod(lambda cls: cls(ResolverFalso, coletor, ConexoesFalsas())),
        )

        gunicorn_conf.pre_fork(COM_PRELOAD, None)
        gunicorn_conf.pre_fork(COM_PRELOAD, None)
        assert coletor.congelamentos == 2

        gunicorn_conf.pre_fork(SEM_PRELOAD, None)
        assert coletor.congelamentos == 2


class TestRotasNoMestre:
    @pytest.mark.spec("INFRA-GUN-002")
    def test_montar_rotas_importa_o_urlconf_e_monta_os_indices(self):
        resolver = ResolverFalso()

        MestreDoGunicorn(
            lambda: resolver, ColetorFalso(), ConexoesFalsas()
        ).montar_rotas()

        assert resolver.lidos == ["url_patterns", "reverse_dict"]

    @pytest.mark.spec("INFRA-GUN-002")
    def test_when_ready_monta_as_rotas_antes_de_fechar_as_conexoes(
        self, gunicorn_conf, monkeypatch
    ):
        ordem = []
        monkeypatch.setattr(
            MestreDoGunicorn, "montar_rotas", lambda self: ordem.append("rotas")
        )
        monkeypatch.setattr(
            django.db.connections, "close_all", lambda: ordem.append("conexões")
        )
        monkeypatch.setattr("kombu.pools.reset", lambda: ordem.append("pools"))
        monkeypatch.setattr(
            "cmj.celery.app",
            types.SimpleNamespace(_after_fork=lambda: ordem.append("celery")),
        )

        gunicorn_conf.when_ready(SEM_PRELOAD)
        assert ordem == []

        gunicorn_conf.when_ready(COM_PRELOAD)
        assert ordem == ["rotas", "conexões", "pools", "celery"]

    @pytest.mark.spec("INFRA-GUN-003")
    def test_montar_as_rotas_so_consulta_os_tipos_de_conteudo(self):
        consultas = ProcessoAParte().rodar(SCRIPT_DAS_CONSULTAS)

        # pg_type: tipos do PostgreSQL lidos ao abrir a conexão
        fora_do_esperado = [
            sql
            for sql in consultas
            if "pg_type" not in sql and '"django_content_type"' not in sql
        ]
        assert fora_do_esperado == []


class TestPoolDoBanco:
    @pytest.mark.spec("INFRA-GUN-005")
    def test_fecha_as_conexoes_e_depois_os_pools(self):
        conexoes = ConexoesFalsas()

        MestreDoGunicorn(
            ResolverFalso, ColetorFalso(), conexoes
        ).fechar_conexoes_do_banco()

        assert conexoes.registro == ["close_all", "pool default"]

    @pytest.mark.portal
    @pytest.mark.spec("INFRA-GUN-005")
    def test_com_o_pool_ligado_o_mestre_nao_fica_com_pool_aberto(self):
        resultado = ProcessoAParte(POOL_DO_BANCO="1").rodar(SCRIPT_DO_POOL)

        # A montagem das rotas consulta o banco e abre o pool; o mestre o fecha
        assert resultado == {"abertos": ["default"], "depois": []}


class TestEscolhasAoMontarOFormulario:
    @staticmethod
    def _valores(campo):
        return [valor for valor, _ in campo.choices]

    @pytest.mark.spec("INFRA-GUN-004")
    def test_anos_com_materia_na_busca(self):
        # O campo da classe, que o formulário copia ao ser montado: montar o formulário
        # consulta a view SQL de matérias em tramitação, que não existe nos testes
        campo = MateriaSearchForm.base_fields["ano_i"]
        assert 2091 not in self._valores(campo)

        baker.make(MateriaLegislativa, ano=2091, data_apresentacao=timezone.localdate())

        assert 2091 in self._valores(campo)

    @pytest.mark.spec("INFRA-GUN-004")
    def test_anos_com_materia_no_dashboard(self):
        assert 2092 not in self._valores(MateriaFilterSet().form.fields["ano_i"])

        baker.make(MateriaLegislativa, ano=2092, data_apresentacao=timezone.localdate())

        assert 2092 in self._valores(MateriaFilterSet().form.fields["ano_i"])

    @pytest.mark.spec("INFRA-GUN-004")
    def test_anos_com_norma_na_busca(self):
        assert 2093 not in self._valores(NormaSearchForm().fields["ano_i"])

        baker.make(NormaJuridica, ano=2093)

        valores = self._valores(NormaSearchForm().fields["ano_i"])
        assert valores[0] is None
        assert 2093 in valores

    @pytest.mark.spec("INFRA-GUN-004")
    def test_usuarios_no_filtro_da_auditoria(self):
        usuario = baker.make(get_user_model())

        assert usuario.pk in self._valores(AuditLogFilterSet().form.fields["user"])
