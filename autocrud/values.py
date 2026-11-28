"""O que as telas mostram em cada célula (docs/specs/crud/telas-v8.md).

- ``Value`` (Value Object): rótulo, tipo e conteúdo de uma célula do detalhe ou da tabela.
- ``ValuePresenter`` (Strategy): tira o valor de uma célula do registro, pelo tipo, ou da
  função de exibição do contêiner.
- ``ValueBinder`` e ``FieldBinder`` (Strategy, para o ``with_cells`` do layout): ligam cada
  célula ao valor do registro ou ao campo do form.
- ``TablePresenter`` (Strategy): cabeçalhos e linhas da tabela da listagem.

Nada aqui chama método do registro: um nome do layout lê campo, caminho, atributo ou
propriedade, e o que precisa de código fica numa função de exibição. Todo texto sai sem
marcação, para o template escapar; só a função de exibição devolve marcação, por
``format_html``. O pacote é genérico: não importa nada de ``sapl`` nem de ``cmj``.
"""

import datetime
from dataclasses import dataclass, replace
from decimal import Decimal

from django.core.exceptions import (
    FieldDoesNotExist,
    ImproperlyConfigured,
    ObjectDoesNotExist,
)
from django.db import models
from django.db.models.fields.files import FieldFile
from django.utils.safestring import SafeData
from django.utils.text import capfirst


@dataclass(frozen=True)
class Value:
    """Valor de uma célula. ``kind`` diz como desenhá-lo: ``text``, ``html`` (só de função
    de exibição), ``number``, ``bool``, ``date``, ``datetime``, ``time``, ``list``,
    ``file`` ou ``empty``."""

    label: str
    kind: str
    text: str = ""
    value: object = None
    items: tuple = ()
    more: bool = False
    url: str = ""

    @property
    def is_empty(self):
        return self.kind == "empty"


@dataclass(frozen=True)
class TableRow:
    """Uma linha da tabela: o registro, o endereço do detalhe (vazio se o usuário não pode
    vê-lo) e as colunas, com as células já ligadas aos valores."""

    record: object
    url: str
    columns: tuple


class ValuePresenter:
    """Strategy: o valor de uma célula (CRUD-TEL-020 a 022).

    ``container`` é a instância do contêiner do CRUD, dona das funções de exibição
    ``exibir_<funcao>(obj, nome)``.
    """

    RECORD = "__str__"
    LIST_LIMIT = 20

    def __init__(self, container=None):
        self.container = container

    def label(self, model, cell):
        """O rótulo, já traduzido, como texto."""
        return str(capfirst(self.label_source(model, cell)))

    def label_source(self, model, cell):
        if cell.name == self.RECORD:
            return model._meta.verbose_name
        field = self.last_field(model, cell.name)
        if field is None:
            return cell.name.split("__")[-1].replace("_", " ")
        if field.auto_created and not field.concrete:
            return field.related_model._meta.verbose_name_plural
        return field.verbose_name

    def value(self, obj, cell):
        label = self.label(type(obj), cell)
        if cell.display:
            return self.displayed(obj, cell, label)
        if cell.name == self.RECORD:
            return Value(label, "text", text=self.plain(obj))
        owner = obj
        parts = cell.name.split("__")
        for part in parts[:-1]:
            owner = self.attribute(owner, part)
            if owner is None or isinstance(owner, models.Manager):
                return Value(label, "empty")
        return self.of_attribute(owner, parts[-1], label)

    def displayed(self, obj, cell, label):
        function = getattr(self.container, f"exibir_{cell.display}", None)
        if function is None:
            raise ImproperlyConfigured(
                f"autocrud: o contêiner do CRUD não tem exibir_{cell.display}"
            )
        result = function(obj, cell.name)
        if isinstance(result, Value):
            return result
        if isinstance(result, SafeData):
            return Value(label, "html", text=result)
        return self.of(result, label)

    def of_attribute(self, owner, name, label):
        field = self.model_field(type(owner), name)
        if (
            field is not None
            and getattr(field, "choices", None)
            and not field.is_relation
        ):
            if getattr(owner, name, None) in (None, ""):
                return Value(label, "empty")
            display = getattr(owner, f"get_{name}_display")()
            return Value(label, "text", text=self.plain(display))
        return self.of(self.attribute(owner, name), label)

    def of(self, raw, label):
        """O valor pelo tipo do que o registro guarda."""
        if raw is None or raw == "":
            return Value(label, "empty")
        if isinstance(raw, models.Manager):
            return self.of_manager(raw, label)
        if callable(raw):
            # método do registro não é chamado: o que pede código é função de exibição
            return Value(label, "empty")
        if isinstance(raw, bool):
            return Value(label, "bool", text="Sim" if raw else "Não", value=raw)
        for kind, klass in (
            ("datetime", datetime.datetime),
            ("date", datetime.date),
            ("time", datetime.time),
        ):
            if isinstance(raw, klass):
                return Value(label, kind, value=raw)
        if isinstance(raw, FieldFile):
            return self.of_file(raw, label)
        if isinstance(raw, (int, float, Decimal)):
            return Value(label, "number", value=raw)
        return Value(label, "text", text=self.plain(raw))

    def of_manager(self, manager, label):
        records = list(manager.all()[: self.LIST_LIMIT + 1])
        if not records:
            return Value(label, "empty")
        items = tuple(self.plain(record) for record in records[: self.LIST_LIMIT])
        return Value(label, "list", items=items, more=len(records) > self.LIST_LIMIT)

    def of_file(self, file, label):
        if not file:
            return Value(label, "empty")
        try:
            url = file.url
        except ValueError:
            url = ""
        return Value(label, "file", text=file.name.rsplit("/", 1)[-1], url=url)

    @staticmethod
    def attribute(owner, name):
        try:
            return getattr(owner, name)
        except (AttributeError, ObjectDoesNotExist):
            return None

    @staticmethod
    def model_field(model, name):
        try:
            return model._meta.get_field(name)
        except (FieldDoesNotExist, AttributeError):
            return None

    def last_field(self, model, name):
        field, current = None, model
        for part in name.split("__"):
            if current is None:
                return None
            field = self.model_field(current, part)
            if field is None:
                return None
            current = field.related_model if field.is_relation else None
        return field

    @staticmethod
    def plain(value):
        """Texto sem marca de seguro: o template o escapa (CRUD-TEL-042)."""
        return str.__str__(str(value))


class ValueBinder:
    """Liga cada célula ao valor dela no registro."""

    def __init__(self, presenter, obj):
        self.presenter = presenter
        self.obj = obj

    def __call__(self, cell):
        return replace(cell, bound=self.presenter.value(self.obj, cell))


class FieldBinder:
    """Liga cada célula ao campo do form que tem o nome dela (``None`` se não tiver)."""

    def __init__(self, form):
        self.form = form

    def __call__(self, cell):
        bound = self.form[cell.name] if cell.name in self.form.fields else None
        return replace(cell, bound=bound)


class TablePresenter:
    """Strategy: cabeçalhos e linhas da tabela da listagem (CRUD-TEL-010)."""

    def __init__(self, presenter, table):
        self.presenter = presenter
        self.table = table

    def headers(self, model):
        return tuple(
            " / ".join(self.presenter.label(model, cell) for cell in column.children)
            for column in self.table.children
        )

    def rows(self, records, url_for):
        return tuple(
            TableRow(
                record=record,
                url=url_for(record),
                columns=self.table.with_cells(
                    ValueBinder(self.presenter, record)
                ).children,
            )
            for record in records
        )
