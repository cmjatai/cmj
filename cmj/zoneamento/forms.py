"""Formulários do zoneamento (docs/specs/zoneamento/atualizacao.md, ZON-ATU-001, 007, 051,
063 a 066 e 070). Só o formato dos campos: as regras estão nos serviços."""

from django import forms
from django.core.exceptions import NON_FIELD_ERRORS
from django.utils.translation import gettext_lazy as _

from cmj.zoneamento.models import DesenhoDaZona, TipoDeZona, Zona
from cmj.zoneamento.services.s_cadastro import PaletaDeCores
from cmj.zoneamento.services.s_trechos import CatalogoDeTrechos


class ErrosDoServico:
    """Mixin: põe o erro do serviço no campo dele; o de campo que o form não tem é geral."""

    def somar(self, erro):
        for campo, mensagens in (
            erro.message_dict.items()
            if hasattr(erro, "error_dict")
            else [(NON_FIELD_ERRORS, erro.messages)]
        ):
            self.add_error(campo if campo in self.fields else None, mensagens)


class EnvioDeArquivoForm(ErrosDoServico, forms.Form):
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


class ConferenciaForm(ErrosDoServico, forms.Form):
    """O que a pessoa concluiu de uma zona. ``retrato`` é o que a página mostrava."""

    ROTULOS = {
        "conferida": _("Sim: conferida"),
        "divergente": _("Não: divergente"),
        "em_conferencia": _("Ainda não sei: deixar em conferência"),
    }

    conferencia = forms.ChoiceField(
        label=_("O desenho corresponde ao texto?"), widget=forms.RadioSelect
    )
    observacao = forms.CharField(
        label=_("Observação"),
        required=False,
        widget=forms.Textarea(attrs={"rows": 3, "class": "v8-entrada"}),
        help_text=_(
            "Aparece no mapa público. Na divergente, diga no que o desenho difere do texto."
        ),
    )
    retrato = forms.CharField(widget=forms.HiddenInput, max_length=64)

    def __init__(self, *args, com_texto=True, **kwargs):
        """``com_texto``: há texto vigente com que conferir (ZON-ATU-057)."""
        super().__init__(*args, **kwargs)
        self.fields["conferencia"].choices = [
            (valor, rotulo)
            for valor, rotulo in self.ROTULOS.items()
            if com_texto or valor != DesenhoDaZona.Conferencia.CONFERIDA
        ]
        self.order_fields(["conferencia", "observacao", "retrato"])


class TipoForm(forms.ModelForm):
    """Alterar um tipo: a sigla não muda depois de criada."""

    cor = forms.ChoiceField(
        label=_("Cor no mapa"),
        help_text=_("Só aparecem as que nenhum outro tipo usa."),
    )
    ordem = forms.IntegerField(
        label=_("Ordem"),
        required=False,
        min_value=1,
        max_value=9999,
        help_text=_("Em branco, vai para o fim."),
    )

    class Meta:
        model = TipoDeZona
        fields = ["nome", "cor", "grupo", "ordem"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        usadas = set(
            TipoDeZona.objects.exclude(pk=self.instance.pk).values_list(
                "cor", flat=True
            )
        )
        self.fields["cor"].choices = [
            ("", _("Escolha a cor")),
            *((c, nome) for c, nome in PaletaDeCores.CORES.items() if c not in usadas),
        ]


class NovoTipoForm(TipoForm):
    class Meta(TipoForm.Meta):
        fields = ["sigla", "nome", "cor", "grupo", "ordem"]
        help_texts = {
            "sigla": _("Como na lei: ZR-01, ZE, ZIPQ. Não muda depois de criada.")
        }


class CampoDeTrecho(forms.ModelChoiceField):
    """O trecho da lei, com a lei, o parágrafo e o começo do texto."""

    def label_from_instance(self, dispositivo):
        return CatalogoDeTrechos.rotulo(dispositivo)


class ZonaForm(forms.ModelForm):
    """Alterar uma zona: o endereço curto não muda."""

    dispositivo = CampoDeTrecho(
        label=_("Trecho da lei que a cria"),
        queryset=Zona._meta.get_field("dispositivo").related_model.objects.none(),
        required=False,
        empty_label=_("Escolha o trecho"),
    )
    ordem = forms.IntegerField(
        label=_("Ordem"),
        required=False,
        min_value=1,
        max_value=9999,
        help_text=_("Entre as zonas do tipo. Em branco, vai para o fim."),
    )

    class Meta:
        model = Zona
        fields = [
            "tipo",
            "nome",
            "dispositivo",
            "faixa",
            "citacao",
            "recortavel",
            "ordem",
        ]

    def __init__(self, *args, **kwargs):
        """O que não muda mais e o que a troca do trecho causa (ZON-ATU-066 e 070)."""
        super().__init__(*args, **kwargs)
        zona = self.instance
        if zona.pk is None:
            return
        if DesenhoDaZona.service.publicado(zona) is not None:
            self.fields["dispositivo"].help_text = _(
                "Trocar por um trecho de texto diferente devolve a zona a “em "
                "conferência”."
            )
            self.fields["citacao"].help_text = _(
                "%(ajuda)s Se as frases que a citam forem outras, a zona volta a “em "
                "conferência”."
            ) % {"ajuda": self.fields["citacao"].help_text}
        if Zona.service.travada(zona):
            for nome in ("tipo", "recortavel"):
                self.fields[nome].disabled = True
                self.fields[nome].help_text = Zona.service.TRAVADO

    def limitar_trechos(self):
        """Só os trechos que podem criar uma zona, mais o que esta já tem (ZON-ATU-065). O
        contrato do serviço não recebe o registro: quem chama é a view, com o form pronto.
        """
        atual = self.initial.get("dispositivo")
        self.fields["dispositivo"].queryset = Zona.service.trechos.para_escolher(
            [atual] if atual else []
        )


class NovaZonaForm(ZonaForm):
    slug = forms.SlugField(
        label=_("Endereço curto"),
        required=False,
        max_length=80,
        help_text=_("Em branco, sai do nome. Não muda depois."),
    )

    class Meta(ZonaForm.Meta):
        fields = [*ZonaForm.Meta.fields, "slug"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["dispositivo"].required = True
