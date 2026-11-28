"""Campos de data e hora com o tipo nativo do HTML (docs/specs/crud/telas-v8.md).

- ``NativeInputs`` (Strategy): o widget de cada campo de data, de data e hora e de hora do
  model, com o valor em ISO, para o form padrão (``Meta.widgets``) e para os filtros gerados
  da busca (``Meta.filter_overrides``). Form e filterset próprios mantêm os seus widgets.

O pacote é genérico: não importa nada de ``sapl`` nem de ``cmj``.
"""

import django_filters
from django import forms
from django.core.exceptions import FieldDoesNotExist
from django.db import models


class NativeInputs:
    """Cada tipo tem o widget e o filtro do django-filter correspondentes. A ordem importa:
    ``DateTimeField`` herda de ``DateField``."""

    TYPES = (
        (models.DateTimeField, "datetime-local", "%Y-%m-%dT%H:%M", forms.DateTimeInput),
        (models.DateField, "date", "%Y-%m-%d", forms.DateInput),
        (models.TimeField, "time", "%H:%M", forms.TimeInput),
    )
    FILTERS = {
        models.DateTimeField: django_filters.DateTimeFilter,
        models.DateField: django_filters.DateFilter,
        models.TimeField: django_filters.TimeFilter,
    }

    def widget_for(self, model_field):
        for field_class, input_type, iso, widget_class in self.TYPES:
            if isinstance(model_field, field_class):
                return widget_class(attrs={"type": input_type}, format=iso)
        return None

    def widgets(self, model, names):
        """``Meta.widgets`` do form padrão: só os campos de data e hora de ``names``."""
        widgets = {}
        for name in names:
            try:
                model_field = model._meta.get_field(name)
            except FieldDoesNotExist:
                continue
            widget = self.widget_for(model_field)
            if widget is not None:
                widgets[name] = widget
        return widgets

    def filter_overrides(self):
        """``Meta.filter_overrides`` do filterset padrão."""
        return {
            model_field: {"filter_class": filter_class, "extra": self.filter_extra}
            for model_field, filter_class in self.FILTERS.items()
        }

    def filter_extra(self, model_field):
        return {"widget": self.widget_for(model_field)}
