"""O arq depende do Draft, nunca o contrário, e a task conserva o nome que tinha no arq
(docs/specs/draft/draft.md, ARQ-DFT-146 e 147)."""

import ast
from pathlib import Path

import pytest

import cmj.api.views_draft
import cmj.draft
from cmj.celery import app
from cmj.draft import tasks

pytestmark = [pytest.mark.django_db]


class ImportsDoDraft:
    """O que cada módulo do Draft importa, inclusive dentro de função."""

    APP = Path(cmj.draft.__file__).resolve().parent
    VIEWSET = Path(cmj.api.views_draft.__file__).resolve()

    @classmethod
    def todos(cls):
        for caminho in (*sorted(cls.APP.rglob("*.py")), cls.VIEWSET):
            for no in ast.walk(ast.parse(caminho.read_text("utf-8"))):
                for nome in cls.nomes(no):
                    yield caminho.name, nome

    @staticmethod
    def nomes(no):
        if isinstance(no, ast.Import):
            return [alias.name for alias in no.names]
        if isinstance(no, ast.ImportFrom):
            # relativo conta como o texto que aparece: nenhum módulo do Draft usa
            origem = "." * no.level + (no.module or "")
            return [f"{origem}.{alias.name}" for alias in no.names]
        return []


@pytest.mark.spec("ARQ-DFT-146")
def test_nada_do_draft_importa_o_arq():
    importados = list(ImportsDoDraft.todos())

    # a varredura enxerga os serviços, a task, o command e o viewset
    assert {"s_envio_draft.py", "tasks.py", "draft_clear.py", "views_draft.py"} <= {
        arquivo for arquivo, _nome in importados
    }
    assert [i for i in importados if i[1].startswith(".")] == []
    assert [i for i in importados if f"{i[1]}.".startswith("cmj.arq.")] == []


@pytest.mark.spec("ARQ-DFT-147")
def test_task_conserva_o_nome_e_a_fila():
    """As mensagens de uma versão são consumidas pela outra durante o deploy."""
    assert tasks.task_ocrmypdf.name == "cmj.arq.tasks.task_ocrmypdf"
    assert tasks.task_ocrmypdf.queue == "cq_arq"

    app.loader.import_default_modules()
    do_ocr = [nome for nome in app.tasks if nome.endswith("task_ocrmypdf")]
    assert do_ocr == ["cmj.arq.tasks.task_ocrmypdf"]
