"""Nenhum código comum alcança um módulo opcional a não ser pelo catálogo
(docs/specs/infra/perfis.md, INFRA-PRF-007 e 009).

O ``publico`` não instala o arq: importar um model dele derruba a subida. Aqui a leitura é
do texto dos arquivos, para pegar também o import dentro de função, que só falharia em uso.
"""

import ast
import re
from pathlib import Path

import pytest

from cmj.core.tests.processo_com_perfil import RAIZ
from cmj.settings.perfil import MODULOS

pytestmark = pytest.mark.django_db


class ModuloNoCodigo:
    """O que é de um módulo opcional no código: a pasta do app e os arquivos de fora dela que
    o catálogo cita."""

    def __init__(self, modulo):
        self.label = modulo.app.rpartition(".")[2]
        self.pontilhados = (
            modulo.app,
            modulo.views_da_api,
            modulo.serializers,
            modulo.regras,
        )
        self.caminhos = tuple(nome.replace(".", "/") for nome in self.pontilhados)
        # o label do app, como em get_app_config e na dependência de migration, e a conexão
        self.nomes = {self.label, modulo.conexao_do_solr}
        # "arq.ArqDoc", como em FK e apps.get_model
        self.model = re.compile(rf"{self.label}\.[A-Za-z]\w*")

    def e_dono(self, arquivo):
        return any(
            arquivo == f"{caminho}.py" or arquivo.startswith(f"{caminho}/")
            for caminho in self.caminhos
        )

    def tem(self, nome):
        """``nome`` é o caminho pontilhado de algo do módulo."""
        return any(f"{nome}.".startswith(f"{p}.") for p in self.pontilhados)

    def cita(self, texto):
        # antes dos dois pontos, o namespace da rota: "cmj.arq:arqclasse_list"
        return (
            texto in self.nomes
            or self.tem(texto.partition(":")[0])
            or bool(self.model.fullmatch(texto))
        )


class Arquivo:
    """O que um arquivo Python importa e cita, em qualquer ponto dele."""

    def __init__(self, caminho, codigo):
        self.caminho = caminho
        self.arvore = ast.parse(codigo)

    @property
    def pacote(self):
        return Path(self.caminho).parent.parts

    def imports(self):
        for no in ast.walk(self.arvore):
            if isinstance(no, ast.Import):
                yield from (alias.name for alias in no.names)
            elif isinstance(no, ast.ImportFrom):
                origem = self._origem(no)
                yield from (f"{origem}.{alias.name}" for alias in no.names)

    def _origem(self, no):
        if not no.level:
            return no.module
        acima = self.pacote[: len(self.pacote) - no.level + 1]
        return ".".join((*acima, *filter(None, [no.module])))

    def textos(self):
        for no in ast.walk(self.arvore):
            if isinstance(no, ast.Constant) and isinstance(no.value, str):
                yield no.value


class GuardaDosModulos:
    """Os pontos em que um arquivo comum alcança um módulo opcional. Um teste pode citar o
    nome, mas não importar: sem o módulo, o pytest nem o carregaria."""

    PACOTES = (
        "_tests",
        "autoapi",
        "autobase",
        "autocrud",
        "cmj",
        "docker",
        "sapl",
        "scripts",
    )
    FORA_DE_USO = RAIZ / "cmj/legacy_cep"
    # onde o nome do módulo aparece só como texto; ``None`` aceita qualquer um
    TEXTO_PERMITIDO = {
        # as listas, escritas inteiras, e o catálogo
        "cmj/settings/apps.py": {"cmj.arq"},
        "cmj/settings/perfil.py": None,
        "cmj/settings/project.py": {"cmjarq", "cmj.arq.search_indexes.ArqDocIndex"},
        # o nome com que a task já está nas filas (ARQ-DFT-147)
        "cmj/draft/tasks.py": {"cmj.arq.tasks.task_ocrmypdf"},
        # só comparam o label, que pode não existir: a exclusão de usuário e as migrations
        # da troca de app do Draft (ARQ-DFT-142 e 149)
        "cmj/core/admin.py": {"arq"},
        "cmj/draft/migrations/0001_initial.py": {"arq"},
        "cmj/draft/migrations/0002_limpeza_da_troca_de_app.py": {"arq"},
    }

    def __init__(self, modulos):
        self.modulos = [ModuloNoCodigo(modulo) for modulo in modulos]

    def arquivos(self):
        yield from sorted(RAIZ.glob("*.py"))
        for pacote in self.PACOTES:
            for arquivo in sorted((RAIZ / pacote).rglob("*.py")):
                if not arquivo.is_relative_to(self.FORA_DE_USO):
                    yield arquivo

    def do_projeto(self):
        for arquivo in self.arquivos():
            caminho = arquivo.relative_to(RAIZ).as_posix()
            yield from self.do_arquivo(caminho, arquivo.read_text("utf-8"))

    def do_arquivo(self, caminho, codigo):
        comuns = [modulo for modulo in self.modulos if not modulo.e_dono(caminho)]
        if not comuns:
            return
        arquivo = Arquivo(caminho, codigo)
        for modulo in comuns:
            achados = {nome for nome in arquivo.imports() if modulo.tem(nome)}
            if "tests" not in arquivo.pacote:
                achados |= {t for t in arquivo.textos() if modulo.cita(t)}
            permitidos = self.TEXTO_PERMITIDO.get(caminho, set())
            if permitidos is not None:
                yield from ((caminho, nome) for nome in sorted(achados - permitidos))


@pytest.fixture(scope="module")
def guarda():
    return GuardaDosModulos(MODULOS)


@pytest.mark.spec("INFRA-PRF-007", "INFRA-PRF-009")
def test_so_o_catalogo_leva_a_um_modulo_opcional(guarda):
    assert list(guarda.do_projeto()) == []


@pytest.mark.spec("INFRA-PRF-007")
def test_so_o_menu_do_arq_leva_a_ele_nos_templates():
    """Sem o módulo, a rota e a biblioteca de tags dele derrubam o template comum."""
    bibliotecas = [tag.stem for tag in (RAIZ / "cmj/arq/templatetags").glob("[!_]*.py")]
    assert bibliotecas
    do_arq = re.compile(rf"cmj\.arq\b|\b({'|'.join(bibliotecas)})\b")
    templates = RAIZ / "_templates"
    citam = {
        arquivo.relative_to(templates).as_posix()
        for arquivo in templates.rglob("*")
        if arquivo.suffix in (".html", ".txt", ".yaml", ".xml", ".js")
        and not arquivo.is_relative_to(templates / "v2018/arq")
        and do_arq.search(arquivo.read_text("utf-8", errors="replace"))
    }

    # confere ``modulos.arq`` antes de tudo (INFRA-PRF-022)
    assert citam == {"v2018/navbar/navbar_restrict_arq.yaml"}


@pytest.mark.spec("INFRA-PRF-007")
def test_a_varredura_alcanca_o_projeto_e_o_catalogo_existe(guarda):
    lidos = {arquivo.relative_to(RAIZ).as_posix() for arquivo in guarda.arquivos()}

    assert {
        "conftest.py",
        "cmj/urls.py",
        "cmj/arq/models.py",
        "cmj/draft/migrations/0001_initial.py",
        "sapl/api/urls.py",
        "autoapi/autoapi.py",
    } <= lidos
    # cada arquivo do módulo fora da pasta do app, e cada exceção, ainda é um arquivo
    for modulo in guarda.modulos:
        assert {f"{caminho}.py" for caminho in modulo.caminhos[1:]} <= lidos
    assert set(guarda.TEXTO_PERMITIDO) <= lidos


@pytest.mark.spec("INFRA-PRF-007")
@pytest.mark.parametrize(
    "caminho, codigo",
    [
        ("cmj/x.py", "import cmj.arq.models"),
        ("cmj/x.py", "from cmj import arq"),
        ("cmj/x.py", "from cmj.arq.models import ArqDoc"),
        ("cmj/core/views.py", "def f():\n    from cmj.arq.models import ArqDoc"),
        ("cmj/core/views.py", "from ..arq import models"),
        ("cmj/core/services/s_x.py", "from ...arq.models import ArqDoc"),
        ("cmj/x.py", "from . import arq"),
        # os arquivos do módulo fora da pasta dele também importam os models
        ("cmj/api/views.py", "from cmj.api import views_arq"),
        ("cmj/api/views.py", "from .serializers_arq import ArqDocSerializer"),
        ("cmj/globalrules/map_rules.py", "from . import map_rules_arq"),
        ("cmj/core/tests/test_x.py", "from cmj.arq.models import ArqDoc"),
        ("cmj/x.py", "import_module('cmj.arq.models')"),
        ("cmj/x.py", "import_string('cmj.api.views_arq.ArqDocViewSet')"),
        ("cmj/x.py", "ForeignKey('arq.ArqDoc')"),
        ("cmj/x.py", "apps.get_model('arq', 'ArqDoc')"),
        ("cmj/x.py", "apps.get_app_config(app_label='arq')"),
        ("cmj/x.py", "apps.app_configs['arq']"),
        ("cmj/x.py", "ContentType.objects.get(app_label='arq', model='arqdoc')"),
        ("cmj/x.py", "SearchQuerySet().using('cmjarq')"),
        ("cmj/x.py", "reverse('cmj.arq:arqclasse_list')"),
        ("cmj/x/migrations/0002_x.py", "dependencies = [('arq', '0001_initial')]"),
        ("cmj/settings/apps.py", "from cmj.arq.models import ArqDoc"),
    ],
)
def test_a_guarda_acusa_cada_forma_de_alcancar_o_modulo(guarda, caminho, codigo):
    assert [achado[0] for achado in guarda.do_arquivo(caminho, codigo)][:1] == [caminho]


@pytest.mark.spec("INFRA-PRF-007")
@pytest.mark.parametrize(
    "caminho, codigo",
    [
        ("cmj/arq/views.py", "from cmj.arq.models import ArqDoc"),
        ("cmj/arq/tests/test_x.py", "from .. import models"),
        ("cmj/api/views_arq.py", "from cmj.arq.models import ArqDoc"),
        ("cmj/x.py", "from cmj.arquivos import models"),
        ("cmj/x.py", "from cmj.draft import models"),
        ("cmj/x.py", "campo = 'arquivo'; fila = 'cq_arq'; tabela = 'arq_draft'"),
        ("cmj/core/tests/test_x.py", "assert resolve('/').app_name == 'cmj.arq'"),
        ("cmj/settings/apps.py", "APPS = ('cmj.arq',)"),
    ],
)
def test_a_guarda_nao_acusa_o_resto(guarda, caminho, codigo):
    assert list(guarda.do_arquivo(caminho, codigo)) == []
