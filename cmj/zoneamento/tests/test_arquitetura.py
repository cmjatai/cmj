"""Testes de arquitetura do app (ZON-DAD-001 e 002, ZON-ROT-020 a 023)."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest
from django.apps import apps
from django.conf import settings

import cmj.zoneamento

pytestmark = pytest.mark.django_db

APP = Path(cmj.zoneamento.__file__).resolve().parent
PASTAS_FORA = ("tests", "migrations")


def modulos():
    for caminho in sorted(APP.rglob("*.py")):
        relativo = caminho.relative_to(APP)
        if relativo.parts[0] not in PASTAS_FORA:
            yield relativo, ast.parse(caminho.read_text("utf-8"))


@pytest.mark.spec("ZON-DAD-001")
def test_app_registrado_com_o_rotulo():
    assert apps.get_app_config("zoneamento").name == "cmj.zoneamento"
    assert "cmj.zoneamento" in settings.INSTALLED_APPS


def e_tarefa(relativo, no):
    """Função de ``tasks/`` registrada no Celery, que exige função."""
    return relativo.parts[0] == "tasks" and any(
        ast.unparse(decorador).startswith("app.task(")
        for decorador in no.decorator_list
    )


@pytest.mark.spec("ZON-ROT-020")
def test_nenhuma_funcao_solta_nem_montada_dentro_de_outra():
    soltas = []
    for relativo, arvore in modulos():
        soltas += [
            f"{relativo}:{no.lineno}"
            for no in arvore.body
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef))
            and not e_tarefa(relativo, no)
        ]
        for funcao in ast.walk(arvore):
            if not isinstance(funcao, ast.FunctionDef):
                continue
            soltas += [
                f"{relativo}:{no.lineno}"
                for no in ast.walk(funcao)
                if isinstance(no, (ast.Lambda, ast.ClassDef))
                or (isinstance(no, ast.FunctionDef) and no is not funcao)
            ]
    assert soltas == []


@pytest.mark.spec("ZON-ROT-025")
def test_testes_nao_usam_rede_nem_arquivo_de_origem():
    proibidos = {"requests", "urllib", "httpx", "socket"}
    for caminho in sorted((APP / "tests").glob("*.py")):
        arvore = ast.parse(caminho.read_text("utf-8"))
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                assert not proibidos & {nome.name.split(".")[0] for nome in no.names}
            if isinstance(no, ast.ImportFrom):
                assert (no.module or "").split(".")[0] not in proibidos
    extensoes = {caminho.suffix for caminho in APP.rglob("*") if caminho.is_file()}
    assert not extensoes & {".dwg", ".dxf", ".pdf"}


@pytest.mark.spec("ZON-DAD-002")
def test_rotas_nao_carregam_a_importacao():
    codigo = (
        "import os, sys, django;"
        "os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cmj.settings');"
        "django.setup();"
        "import cmj.urls, cmj.v8.urls_raiz;"
        "print([m for m in sys.modules"
        " if m == 'shapely' or m.startswith('cmj.zoneamento.importacao')])"
    )
    saida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        cwd=APP.parent.parent,
        timeout=180,
    )
    assert saida.returncode == 0, saida.stderr[-500:]
    assert saida.stdout.strip().splitlines()[-1] == "[]"


@pytest.mark.spec("ZON-ROT-022")
def test_nenhum_modulo_grava_na_compilacao():
    """Quem usa ``Dispositivo`` só consulta."""
    escrita = {"save", "create", "update", "delete", "bulk_create", "bulk_update"}
    for relativo, arvore in modulos():
        importa = any(
            isinstance(no, ast.ImportFrom)
            and (no.module or "").startswith("sapl.compilacao")
            for no in ast.walk(arvore)
        )
        if not importa:
            continue
        for no in ast.walk(arvore):
            if isinstance(no, ast.Attribute) and no.attr in escrita:
                base = ast.unparse(no.value)
                assert "Dispositivo" not in base, f"{relativo}:{no.lineno}"
                assert "TextoArticulado" not in base, f"{relativo}:{no.lineno}"


@pytest.mark.spec("ZON-ROT-023", "ZON-DAD-081")
def test_models_sem_rota_na_api_e_sem_acesso_publico():
    from cmj.globalrules.map_rules import rules_patterns
    from sapl.api.urls import urlpatterns

    assert "zoneamento" not in str([getattr(u, "url_patterns", u) for u in urlpatterns])
    models = set(apps.get_app_config("zoneamento").get_models())
    regras = [
        regra
        for padrao in rules_patterns
        for regra in padrao["rules"]
        if regra[0] in models
    ]
    assert {regra[0] for regra in regras} == models
    assert all(regra[2] == set() for regra in regras)
