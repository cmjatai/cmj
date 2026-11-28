"""Layout version 3 do CRUD gerado (docs/specs/crud/layout.md).

Cada peça tem um papel, nomeado pelo padrão de projeto que ela segue:

- ``Diagram``, ``Group``, ``Fieldset``, ``Column``, ``Row`` e ``Cell`` (Composite, Value
  Object): a árvore imutável do diagrama. Cada nó dá os nomes que contém e se restringe a um
  conjunto de nomes.
- ``Table``, ``TableColumn``, ``ListLayout`` e ``ModelLayout`` (Value Object): a tabela, a
  listagem e o layout de um model, com o diagrama de cada view já resolvido.
- ``LayoutParser`` (Interpreter): lê a version 3 da chave de um model.
- ``UniqueKeyLoader``: o leitor seguro do YAML, que recusa chave idêntica repetida.
- ``LayoutFile``, ``ModelLayoutFile`` e ``AppLayoutFile`` (Repository, Template Method):
  acham e leem um arquivo pelo carregador de templates do Django, uma vez por arquivo.
- ``LayoutSourceChain`` (Chain of Responsibility): pergunta aos arquivos, em ordem, pelo
  layout do model e, sem layout escrito, entrega o padrão.
- ``DefaultLayoutFactory`` (Factory, Null Object): o layout do model sem layout escrito.

O layout é estrutura neutra, sem marcação nem classe CSS: o desenho fica com os templates.
O pacote é genérico: não importa nada de ``sapl`` nem de ``cmj``.
"""

from dataclasses import dataclass, field, replace
from math import ceil

import yaml
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.template import TemplateDoesNotExist, TemplateSyntaxError
from django.template import loader as template_loader
from django.utils.text import capfirst

from autocrud.model_fields import ModelFields

GRID = 12


@dataclass(frozen=True, kw_only=True)
class LayoutNode:
    """Nó do Composite: os filhos são nós ou células."""

    children: tuple = ()

    def names(self):
        for child in self.children:
            yield from child.names()

    def cells(self):
        for child in self.children:
            yield from child.cells()

    def restricted_to(self, names):
        """O nó só com os nomes de ``names``; ``None`` se não sobra nada."""
        kept = tuple(
            child
            for child in (child.restricted_to(names) for child in self.children)
            if child is not None
        )
        return replace(self, children=kept) if kept else None

    def excluding(self, names):
        """O nó sem os nomes de ``names``; vazio, e não ``None``, se não sobra nada."""
        if not set(names) & set(self.names()):
            return self
        kept = set(self.names()) - set(names)
        return self.restricted_to(kept) or replace(self, children=())

    def with_cells(self, binder):
        """A mesma árvore com cada célula trocada pelo que ``binder(célula)`` devolve: é
        assim que o template recebe o campo do form ou o valor do registro de cada uma.
        """
        return replace(
            self, children=tuple(child.with_cells(binder) for child in self.children)
        )


@dataclass(frozen=True, kw_only=True)
class Cell:
    """``nome``, ``nome:N`` ou ``nome|funcao:N`` (CRUD-LAY-009). A largura é a escrita;
    ``None`` quando a linha a distribui."""

    name: str
    width: int | None = None
    display: str = ""
    # o que a tela desenha na célula: campo do form, filtro ou valor do registro
    bound: object = field(default=None, compare=False)

    def names(self):
        yield self.name

    def cells(self):
        yield self

    def restricted_to(self, names):
        return self if self.name in names else None

    def with_cells(self, binder):
        return binder(self)


@dataclass(frozen=True, kw_only=True)
class Row(LayoutNode):
    """Linha de células. As células sem largura dividem igualmente o que falta para 12,
    como no legado; com o que falta esgotado, cada uma fica com 1."""

    def spans(self):
        widths = [cell.width for cell in self.children]
        remaining = GRID - sum(width for width in widths if width)
        pending = widths.count(None)
        spans = []
        for width in widths:
            if width is None:
                width = max(1, ceil(remaining / pending))
                remaining -= width
                pending -= 1
            spans.append(width)
        return tuple(spans)

    def items(self):
        """``(célula, largura)`` de cada célula, para o template."""
        return tuple(zip(self.children, self.spans()))


@dataclass(frozen=True, kw_only=True)
class Column(LayoutNode):
    """Coluna de um fieldset: a largura e a chave escrita (``6 1``)."""

    width: int = GRID
    key: str = ""


@dataclass(frozen=True, kw_only=True)
class Fieldset(LayoutNode):
    legend: str = ""


@dataclass(frozen=True, kw_only=True)
class Group(LayoutNode):
    """Grupo de colunas: a largura e a chave escrita (``12 1``)."""

    width: int = GRID
    key: str = ""

    @classmethod
    def of_fields(cls, names, legend=""):
        """Um fieldset, uma coluna e um campo por linha."""
        rows = tuple(Row(children=(Cell(name=name),)) for name in names)
        column = Column(width=GRID, key=str(GRID), children=rows)
        fieldset = Fieldset(legend=legend, children=(column,))
        return cls(width=GRID, key=str(GRID), children=(fieldset,))


@dataclass(frozen=True, kw_only=True)
class Diagram(LayoutNode):
    """Diagrama de uma tela: grupos de colunas, fieldsets, colunas, linhas e células
    (CRUD-LAY-008)."""

    @classmethod
    def of_fields(cls, names, legend=""):
        names = tuple(names)
        return cls(children=(Group.of_fields(names, legend),) if names else ())

    def restricted_to(self, names):
        return super().restricted_to(names) or Diagram()

    def adjusted_to(self, names):
        """O diagrama só com os nomes de ``names``; os que ele não cita entram no fim, num
        fieldset sem legenda, um por linha (CRUD-LAY-012)."""
        names = tuple(dict.fromkeys(names))
        diagram = self.restricted_to(set(names))
        cited = set(diagram.names())
        missing = tuple(name for name in names if name not in cited)
        if not missing:
            return diagram
        return replace(diagram, children=(*diagram.children, Group.of_fields(missing)))


@dataclass(frozen=True, kw_only=True)
class TableColumn(LayoutNode):
    """Coluna da tabela: uma célula por nome; mais de um nome divide a mesma célula."""


@dataclass(frozen=True, kw_only=True)
class Table(LayoutNode):
    """As colunas da listagem, na ordem do layout (CRUD-LAY-017)."""

    @classmethod
    def of_names(cls, names):
        return cls(children=tuple(TableColumn(children=(Cell(name=n),)) for n in names))


@dataclass(frozen=True, kw_only=True)
class ListLayout:
    """A busca (diagrama do form de filtros) e a tabela da listagem (CRUD-LAY-007)."""

    search: Diagram
    table: Table


@dataclass(frozen=True, kw_only=True)
class ModelLayout:
    """O layout do model, com o diagrama de cada view já resolvido (CRUD-LAY-006).
    ``origin`` é o arquivo de onde ele veio, vazio no layout padrão."""

    listing: ListLayout
    detail: Diagram
    create: Diagram
    update: Diagram
    origin: str = ""

    def for_action(self, action):
        """Diagrama da view de detalhe, criação ou alteração."""
        return getattr(self, action)

    def without_server_fields(self, names):
        """O layout sem os campos que o servidor preenche no detalhe, nos forms e na
        tabela; a busca continua podendo citá-los (CRUD-LAY-024). O diagrama
        compartilhado entre views continua compartilhado."""
        if not names:
            return self
        diagrams = {}
        for diagram in (self.detail, self.create, self.update):
            diagrams.setdefault(id(diagram), diagram.excluding(names))
        return replace(
            self,
            listing=replace(self.listing, table=self.listing.table.excluding(names)),
            detail=diagrams[id(self.detail)],
            create=diagrams[id(self.create)],
            update=diagrams[id(self.update)],
        )


@dataclass(frozen=True)
class LayoutPath:
    """Onde está o trecho lido: o arquivo e as chaves até ele, para a mensagem de erro."""

    file: str
    keys: tuple = ()

    def child(self, key):
        return LayoutPath(self.file, (*self.keys, str(key)))

    def error(self, problem):
        where = " > ".join(self.keys)
        place = f"{self.file}, {where}" if where else self.file
        return ImproperlyConfigured(f"autocrud: layout {place}: {problem}")


class LayoutParser:
    """Interpreter da version 3 (CRUD-LAY-004 a 009). Recebe o conteúdo da chave de um
    model e o layout padrão, que completa as partes ausentes (CRUD-LAY-018)."""

    VERSION = 3
    VIEWS = ("ListView", "DetailView", "CreateView", "UpdateView")
    LIST_PARTS = ("busca", "tabela")

    def parse(self, raw, default, path):
        body = self.mapping(raw, path)
        version = body.get("version")
        if version != self.VERSION:
            raise path.error(f"falta `version: {self.VERSION}` (achou {version!r})")
        self.check_keys(body, ("version", *self.VIEWS), path)

        detail = self.part(body, "DetailView", self.diagram, default.detail, path)
        return ModelLayout(
            listing=self.listing(body.get("ListView"), default.listing, path),
            detail=detail,
            create=self.part(body, "CreateView", self.diagram, detail, path),
            update=self.part(body, "UpdateView", self.diagram, detail, path),
            origin=path.file,
        )

    def listing(self, raw, default, path):
        if raw is None:
            return default
        path = path.child("ListView")
        body = self.mapping(raw, path)
        self.check_keys(body, self.LIST_PARTS, path)
        return ListLayout(
            search=self.part(body, "busca", self.diagram, default.search, path),
            table=self.part(body, "tabela", self.table, default.table, path),
        )

    def part(self, body, key, parse, default, path):
        """Parte ausente, ou vazia (``chave:`` sem nada), usa a do padrão."""
        if body.get(key) is None:
            return default
        return parse(body[key], path.child(key))

    def diagram(self, raw, path):
        groups = []
        for key, fieldsets in self.mapping(raw, path).items():
            group_path = path.child(key)
            groups.append(
                Group(
                    width=self.width(key, group_path),
                    key=str(key),
                    children=tuple(
                        self.fieldset(legend, columns, group_path.child(legend))
                        for legend, columns in self.mapping(
                            fieldsets, group_path
                        ).items()
                    ),
                )
            )
        return Diagram(children=tuple(groups))

    def fieldset(self, legend, raw, path):
        return Fieldset(
            legend="" if legend is None else str(legend),
            children=tuple(
                self.column(key, lines, path.child(key))
                for key, lines in self.mapping(raw, path).items()
            ),
        )

    def column(self, key, raw, path):
        return Column(
            width=self.width(key, path),
            key=str(key),
            children=tuple(self.row(line, path) for line in self.sequence(raw, path)),
        )

    def row(self, line, path):
        return Row(
            children=tuple(self.cell(text, path) for text in self.words(line, path))
        )

    def table(self, raw, path):
        return Table(
            children=tuple(
                TableColumn(
                    children=tuple(
                        self.cell(text, path) for text in self.words(item, path)
                    )
                )
                for item in self.sequence(raw, path)
            )
        )

    def cell(self, text, path):
        name, _, width = text.partition(":")
        name, _, display = name.partition("|")
        if not name:
            raise path.error(f"célula sem nome: {text!r}")
        if width and not self.is_width(width):
            raise path.error(
                f"a largura da célula {text!r} deve ser um número de 1 a {GRID}"
            )
        return Cell(name=name, width=int(width) if width else None, display=display)

    def width(self, key, path):
        """A primeira palavra da chave do grupo ou da coluna é a largura; o resto só
        diferencia larguras iguais no mesmo nível (CRUD-LAY-008)."""
        first = str(key).split(maxsplit=1)[0] if str(key).strip() else ""
        if not self.is_width(first):
            raise path.error(
                f"a chave {key!r} deve começar pela largura, um número de 1 a {GRID}"
            )
        return int(first)

    @staticmethod
    def is_width(text):
        return text.isdigit() and 1 <= int(text) <= GRID

    @staticmethod
    def check_keys(body, allowed, path):
        unknown = [str(key) for key in body if key not in allowed]
        if unknown:
            raise path.error(
                f"chave desconhecida {', '.join(unknown)}; aceitas: {', '.join(allowed)}"
            )

    @staticmethod
    def mapping(raw, path):
        if raw is None:
            return {}
        if not isinstance(raw, dict):
            raise path.error(f"esperava um mapa, achou {type(raw).__name__}")
        return raw

    @staticmethod
    def sequence(raw, path):
        if raw is None:
            return []
        if not isinstance(raw, list):
            raise path.error(f"esperava uma lista, achou {type(raw).__name__}")
        return raw

    @staticmethod
    def words(line, path):
        if not isinstance(line, (str, int)):
            raise path.error(f"esperava uma linha de nomes, achou {line!r}")
        return str(line).split()


class UniqueKeyLoader(yaml.SafeLoader):
    """Leitor seguro do YAML, que não cria objetos Python (CRUD-LAY-023) e recusa a mesma
    chave escrita duas vezes no mesmo mapa (CRUD-LAY-019): o leitor comum guardaria só a
    última, e a outra coluna sumiria sem aviso."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _value in node.value:
            key = self.construct_object(key_node, deep=deep)
            try:
                repeated = key in seen
            except TypeError:
                continue
            if repeated:
                raise yaml.constructor.ConstructorError(
                    "ao ler um mapa",
                    node.start_mark,
                    f"chave repetida {key!r}; diferencie com um sufixo, como `6 1` e `6 2`",
                    key_node.start_mark,
                )
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


class LayoutFile:
    """Repository: um arquivo de layouts, achado pelo carregador de templates do Django na
    ordem das pastas de templates, renderizado sem contexto e lido como YAML, uma vez por
    arquivo (CRUD-LAY-002 e 003). O nome vem de um padrão com ``{app_label}`` e
    ``{model_name}``.

    ``find`` é o Template Method: o arquivo responde pelo model ou passa a vez
    (``None``), e cada subclasse diz quais chaves aceita."""

    def __init__(
        self, template_name, loader=template_loader, yaml_loader=UniqueKeyLoader
    ):
        self.template_name = template_name
        self.loader = loader
        self.yaml_loader = yaml_loader
        self.contents = {}

    @staticmethod
    def for_template(template_name, loader=template_loader):
        """O padrão com ``{model_name}`` é o arquivo de um model só; sem ele, o do app."""
        if "{model_name}" in template_name:
            return ModelLayoutFile(template_name, loader)
        return AppLayoutFile(template_name, loader)

    def name_for(self, model):
        meta = model._meta
        return self.template_name.format(
            app_label=meta.app_label, model_name=meta.model_name
        )

    def find(self, model):
        """``(conteúdo da chave do model, caminho)``, ou ``None``."""
        name = self.name_for(model)
        content = self.content(name)
        if content is None:
            return None
        path = LayoutPath(name)
        self.check_keys(model, content, path)
        key = model.__name__
        if key not in content:
            return None
        return content[key], path.child(key)

    def check_keys(self, model, content, path):
        raise NotImplementedError

    def content(self, name):
        if name not in self.contents:
            self.contents[name] = self.read(name)
        return self.contents[name]

    def read(self, name):
        path = LayoutPath(name)
        try:
            template = self.loader.get_template(name)
        except TemplateDoesNotExist:
            return None
        except TemplateSyntaxError as erro:
            raise path.error(f"template inválido: {erro}") from erro
        try:
            content = yaml.load(str(template.render()), Loader=self.yaml_loader)
        except yaml.YAMLError as erro:
            raise path.error(f"YAML inválido: {erro}") from erro
        if content is None:
            return {}
        if not isinstance(content, dict):
            raise path.error("o arquivo deve ser um mapa com as chaves dos models")
        return content


class ModelLayoutFile(LayoutFile):
    """O arquivo próprio do model: existindo, só ele vale para o model, e a única chave é
    a do model (CRUD-LAY-001)."""

    def check_keys(self, model, content, path):
        if list(content) != [model.__name__]:
            raise path.error(
                f"o arquivo próprio do model deve ter só a chave {model.__name__}; "
                f"achou {', '.join(map(str, content)) or 'nenhuma'}"
            )


class AppLayoutFile(LayoutFile):
    """O arquivo geral do app: responde pelo model que tiver a chave nele; as chaves são
    nomes de models do app (CRUD-LAY-001 e 004)."""

    def check_keys(self, model, content, path):
        models = {
            app_model.__name__ for app_model in model._meta.app_config.get_models()
        }
        unknown = [str(key) for key in content if key not in models]
        if unknown:
            raise path.error(
                f"chave que não é model do app {model._meta.app_label}: "
                f"{', '.join(unknown)}"
            )


class DefaultLayoutFactory:
    """Factory e Null Object: o layout do model sem layout escrito (CRUD-LAY-018 e 021).
    O detalhe tem os campos editáveis que não são relação com o model de usuário, num
    fieldset com o nome do model; criação e alteração usam o detalhe; a busca não tem
    filtros; e a tabela tem uma coluna, com o registro. Os geradores têm assim um caminho
    só."""

    RECORD = "__str__"

    def __init__(self, fields=None):
        self.fields = fields or ModelFields()

    def build(self, model):
        names = [
            name
            for name in self.fields.editable(model)
            if not self.fields.is_user_relation(model, name)
        ]
        detail = Diagram.of_fields(names, capfirst(model._meta.verbose_name))
        return ModelLayout(
            listing=ListLayout(search=Diagram(), table=Table.of_names([self.RECORD])),
            detail=detail,
            create=detail,
            update=detail,
        )


class LayoutSourceChain:
    """Chain of Responsibility: pergunta pelo layout do model a cada arquivo, na ordem de
    ``settings.AUTOCRUD["LAYOUT_TEMPLATES"]``; o primeiro que responde vale. Sem layout
    escrito, entrega o padrão (CRUD-LAY-001 e 018).

    Do layout que sai, lido ou padrão, tira os campos que o servidor preenche
    (``settings.AUTOCRUD["SERVER_FIELDS"]``), menos da busca (CRUD-LAY-024)."""

    DEFAULT_TEMPLATES = (
        "{app_label}/{model_name}_layouts.yaml",
        "{app_label}/autocrud_layouts.yaml",
    )

    def __init__(self, files, parser=None, defaults=None, server_fields=()):
        self.files = tuple(files)
        self.parser = parser or LayoutParser()
        self.defaults = defaults or DefaultLayoutFactory()
        self.server_fields = frozenset(server_fields)

    @classmethod
    def from_settings(cls, loader=template_loader):
        config = getattr(settings, "AUTOCRUD", None) or {}
        names = config.get("LAYOUT_TEMPLATES") or cls.DEFAULT_TEMPLATES
        return cls(
            (LayoutFile.for_template(name, loader) for name in names),
            server_fields=config.get("SERVER_FIELDS") or (),
        )

    def layout_for(self, model):
        return self.find(model).without_server_fields(self.server_fields)

    def find(self, model):
        default = self.defaults.build(model)
        for layout_file in self.files:
            found = layout_file.find(model)
            if found is not None:
                raw, path = found
                return self.parser.parse(raw, default, path)
        return default
