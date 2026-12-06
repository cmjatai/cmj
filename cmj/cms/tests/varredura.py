"""Varredura do código-fonte para os testes de arquitetura do cms
(docs/specs/cms/fundacao.md, CMS-FUN-040 a 043)."""

import ast
from pathlib import Path


class VarreduraDoCodigo(ast.NodeVisitor):
    """Visitor sobre a árvore sintática de um módulo Python.

    Recolhe o que os testes de arquitetura vigiam: os módulos importados, os nomes que
    marcam texto como seguro, os acessos diretos a manager de model e as funções que
    recebem a requisição.
    """

    MARCAS_DE_SEGURO = frozenset({"mark_safe", "SafeString", "SafeText", "SafeData"})
    MANAGERS = frozenset({"objects", "_base_manager", "_default_manager"})
    PARAMETROS_DE_REQUISICAO = frozenset({"request", "requisicao"})

    def __init__(self):
        self.imports = set()
        self.marcas_de_seguro = []
        self.acessos_a_manager = []
        self.funcoes_com_requisicao = []

    @classmethod
    def do_codigo(cls, codigo):
        varredura = cls()
        varredura.visit(ast.parse(codigo))
        return varredura

    @classmethod
    def do_arquivo(cls, caminho):
        return cls.do_codigo(Path(caminho).read_text(encoding="utf-8"))

    def importa(self, pacote):
        """O módulo importa ``pacote`` ou algo de dentro dele."""
        return any(
            nome == pacote or nome.startswith(pacote + ".") for nome in self.imports
        )

    def visit_Import(self, node):
        self.imports.update(alias.name for alias in node.names)

    def visit_ImportFrom(self, node):
        if node.module and not node.level:
            self.imports.add(node.module)
            self.imports.update(f"{node.module}.{alias.name}" for alias in node.names)

    def visit_Name(self, node):
        if node.id in self.MARCAS_DE_SEGURO:
            self.marcas_de_seguro.append(node.lineno)

    def visit_Attribute(self, node):
        if node.attr in self.MARCAS_DE_SEGURO:
            self.marcas_de_seguro.append(node.lineno)
        if node.attr in self.MANAGERS:
            self.acessos_a_manager.append(node.lineno)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        argumentos = node.args
        nomes = {
            arg.arg
            for arg in argumentos.posonlyargs + argumentos.args + argumentos.kwonlyargs
        }
        if nomes & self.PARAMETROS_DE_REQUISICAO:
            self.funcoes_com_requisicao.append(node.name)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef


class ModulosDoPacote:
    """Lista os módulos Python de um pacote do projeto, fora dos testes."""

    RAIZ = Path(__file__).resolve().parents[3]

    def __init__(self, pacote):
        self.pasta = self.RAIZ / pacote

    def relativo(self, caminho):
        return caminho.relative_to(self.pasta).as_posix()

    def arquivos(self, fora=()):
        """Módulos do pacote, menos os de ``tests`` e os das subpastas ``fora``."""
        ignoradas = {"tests", "__pycache__", "migrations", *fora}
        return sorted(
            caminho
            for caminho in self.pasta.rglob("*.py")
            if not ignoradas & set(caminho.relative_to(self.pasta).parts[:-1])
        )
