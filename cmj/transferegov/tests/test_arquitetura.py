"""Testes de arquitetura do app (docs/specs/transferegov/coleta.md, TGV-COL-001, 003 e
103)."""

import ast
from pathlib import Path

import pytest
from django.apps import apps
from django.conf import settings

import cmj.transferegov

pytestmark = pytest.mark.django_db

APP = Path(cmj.transferegov.__file__).resolve().parent
PASTAS_FORA = ("tests", "migrations")


class ModulosDoApp:
    """Os módulos Python do app, fora dos testes e das migrations."""

    @classmethod
    def todos(cls):
        for caminho in sorted(APP.rglob("*.py")):
            relativo = caminho.relative_to(APP)
            if relativo.parts[0] in PASTAS_FORA:
                continue
            yield relativo, ast.parse(caminho.read_text("utf-8"))

    @classmethod
    def decorada_como_task(cls, funcao):
        for decorador in funcao.decorator_list:
            alvo = decorador.func if isinstance(decorador, ast.Call) else decorador
            if isinstance(alvo, ast.Attribute) and alvo.attr == "task":
                return True
        return False


@pytest.mark.spec("TGV-COL-001")
def test_app_registrado_com_o_rotulo():
    config = apps.get_app_config("transferegov")
    assert config.name == "cmj.transferegov"
    assert "cmj.transferegov" in settings.INSTALLED_APPS


@pytest.mark.spec("TGV-COL-001", "TGV-COL-003", "TGV-ROT-026")
def test_nenhuma_funcao_no_nivel_do_modulo_fora_das_tasks():
    soltas = []
    for relativo, arvore in ModulosDoApp.todos():
        for no in arvore.body:
            if not isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if relativo.parts[0] == "tasks" and ModulosDoApp.decorada_como_task(no):
                continue
            soltas.append(f"{relativo}:{no.lineno} {no.name}")
    assert soltas == []


@pytest.mark.spec("TGV-COL-003", "TGV-ROT-026")
def test_nenhuma_classe_montada_dentro_de_funcao():
    dentro = []
    for relativo, arvore in ModulosDoApp.todos():
        for funcao in ast.walk(arvore):
            if not isinstance(funcao, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for no in ast.walk(funcao):
                if isinstance(no, (ast.ClassDef, ast.Lambda)) or (
                    no is not funcao
                    and isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef))
                ):
                    dentro.append(f"{relativo}:{no.lineno}")
    assert dentro == []


@pytest.mark.spec(
    "TGV-COL-003", "TGV-COL-103", "TGV-UNI-062", "TGV-INS-063", "TGV-ROT-022"
)
def test_nenhum_texto_marcado_como_html_seguro():
    proibidos = {
        "mark_safe",
        "SafeString",
        "SafeText",
        "format_html",
        "mark_for_escaping",
    }
    usos = []
    for relativo, arvore in ModulosDoApp.todos():
        for no in ast.walk(arvore):
            nome = (
                no.id
                if isinstance(no, ast.Name)
                else no.attr if isinstance(no, ast.Attribute) else None
            )
            if nome in proibidos:
                usos.append(f"{relativo}:{no.lineno} {nome}")
    assert usos == []


@pytest.mark.spec("TGV-COL-103")
def test_sql_so_com_texto_fixo_e_sem_sql_cru_do_orm():
    problemas = []
    for relativo, arvore in ModulosDoApp.todos():
        for no in ast.walk(arvore):
            if not isinstance(no, ast.Call) or not isinstance(no.func, ast.Attribute):
                continue
            if no.func.attr in ("raw", "extra", "RawSQL"):
                problemas.append(f"{relativo}:{no.lineno} {no.func.attr}")
            if no.func.attr == "execute" and not (
                no.args
                and isinstance(no.args[0], ast.Constant)
                and isinstance(no.args[0].value, str)
            ):
                problemas.append(f"{relativo}:{no.lineno} execute")
    assert problemas == []
