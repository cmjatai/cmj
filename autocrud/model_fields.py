"""O que o gerador precisa saber dos campos de um model (docs/specs/crud/layout.md).

- ``ModelFields`` (Strategy): os campos que um ``ModelForm`` do model oferece e quais deles
  são relação com o model de usuário.
- ``FilterNames`` (Strategy): separa o nome de filtro do django-filter (``campo`` ou
  ``campo__lookup``, também através de relações) em caminho do campo e lookup.

O pacote é genérico: não importa nada de ``sapl`` nem de ``cmj``.
"""

from django.contrib.auth import get_user_model
from django.core.exceptions import FieldDoesNotExist
from django.forms.models import fields_for_model


class ModelFields:
    """Campos editáveis de um model, na ordem do ``ModelForm`` com ``fields = "__all__"``,
    lidos uma vez por model. O model de usuário é injetável; sem ele, vale o do projeto.
    """

    def __init__(self, user_model=None):
        self._user_model = user_model
        self._editable = {}

    @property
    def user_model(self):
        return self._user_model or get_user_model()

    def editable(self, model):
        if model not in self._editable:
            self._editable[model] = tuple(fields_for_model(model))
        return self._editable[model]

    def is_user_relation(self, model, name):
        try:
            field = model._meta.get_field(name)
        except FieldDoesNotExist:
            return False
        return getattr(field, "related_model", None) is self.user_model


class FilterNames:
    """``campo`` é igualdade e ``campo__lookup`` é o lookup do último campo do caminho,
    como nos nomes que o django-filter dá aos filtros gerados (CRUD-LAY-015)."""

    EXACT = "exact"

    def split(self, model, name):
        """``(caminho, lookup)``, ou ``None`` quando o nome não é campo e lookup do model."""
        parts = name.split("__")
        path, field, current = [], None, model
        for part in parts:
            if current is None:
                break
            try:
                field = current._meta.get_field(part)
            except FieldDoesNotExist:
                break
            path.append(part)
            current = field.related_model if field.is_relation else None

        rest = parts[len(path) :]
        if not path or len(rest) > 1:
            return None
        if not rest:
            return "__".join(path), self.EXACT
        get_lookup = getattr(field, "get_lookup", None)
        if get_lookup is None or get_lookup(rest[0]) is None:
            return None
        return "__".join(path), rest[0]

    def fields_for(self, model, names):
        """``Meta.fields`` em dicionário (``{caminho: [lookups]}``), na ordem dos nomes;
        o nome que não é campo e lookup do model fica de fora."""
        fields = {}
        for name in names:
            split = self.split(model, name)
            if split is None:
                continue
            path, lookup = split
            lookups = fields.setdefault(path, [])
            if lookup not in lookups:
                lookups.append(lookup)
        return fields
