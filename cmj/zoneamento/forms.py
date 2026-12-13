"""Formulário do envio do arquivo (docs/specs/zoneamento/atualizacao.md, ZON-ATU-001 e 007).
Só o formato dos campos: as regras estão no serviço."""

from django import forms
from django.core.exceptions import NON_FIELD_ERRORS
from django.utils.translation import gettext_lazy as _


class EnvioDeArquivoForm(forms.Form):
    titulo = forms.CharField(
        label=_("Título"),
        max_length=160,
        help_text=_("Como ele aparece na ficha da zona: “Mapa da Prefeitura”."),
    )
    data = forms.DateField(
        label=_("Data do desenho"),
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text=_("A que data o desenho se refere, e não a de hoje."),
    )
    arquivo = forms.FileField(
        label=_("Arquivo"),
        widget=forms.ClearableFileInput(attrs={"accept": ".dwg,.dxf,.geojson,.json"}),
        help_text=_("DWG, DXF ou GeoJSON, como a Prefeitura mandou."),
    )
    confirma = forms.BooleanField(
        label=_("Usar como ponto de partida, sem mostrar o que mudou desde 2018"),
        required=False,
    )

    def __init__(self, *args, primeiro=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not primeiro:
            del self.fields["confirma"]
        for campo in self.fields.values():
            if not isinstance(campo.widget, forms.CheckboxInput):
                campo.widget.attrs["class"] = "v8-entrada"

    def somar(self, erro):
        """Põe o erro do serviço no campo dele; o de campo que o form não tem é geral."""
        for campo, mensagens in (
            erro.message_dict.items()
            if hasattr(erro, "error_dict")
            else [(NON_FIELD_ERRORS, erro.messages)]
        ):
            self.add_error(campo if campo in self.fields else None, mensagens)
