"""Formulário da pesquisa de documentos administrativos
(docs/specs/protocoloadm/pesquisa-documentos.md). Só valida a entrada e a traduz em
``CriteriosDaPesquisa``: a regra da pesquisa fica em ``services/s_pesquisa.py``.
"""

from crispy_forms.layout import HTML, Div, Field, Fieldset, Layout, Submit
from django import forms
from django.utils.translation import gettext_lazy as _

from sapl.crispy_layout_mixin import SaplFormHelper, to_row
from sapl.protocoloadm.services.s_pesquisa import (
    CriteriosDaPesquisa,
    OrdenacaoDaPesquisa,
)


class EntradaDaPesquisa:
    """Traduz os nomes antigos de parâmetro para os de hoje (PADM-PSQ-056, 057, 061 e
    076): ``tipo`` vale como ``documento``, e ``assunto`` e ``numero`` valem como texto
    da caixa única (``q``)."""

    def __init__(self, dados):
        self.dados = dados.copy()

    def traduzida(self):
        dados = self.dados
        if dados.get("tipo") and not dados.get("documento"):
            dados["documento"] = dados["tipo"]
        for antigo in ("assunto", "numero"):
            if dados.get(antigo):
                dados["q"] = " ".join(filter(None, [dados.get("q", ""), dados[antigo]]))
        for antigo in ("tipo", "assunto", "numero"):
            if antigo in dados:
                del dados[antigo]
        return dados


class CampoDeInteiroEscolhido(forms.TypedChoiceField):
    """Select cujo valor é um id: vazio vira ``None``."""

    def __init__(self, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault("coerce", int)
        kwargs.setdefault("empty_value", None)
        super().__init__(**kwargs)


class CampoDeData(forms.DateField):
    def __init__(self, marcador, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault(
            "widget",
            forms.DateInput(
                format="%d/%m/%Y",
                attrs={"class": "dateinput form-control", "placeholder": marcador},
            ),
        )
        super().__init__(**kwargs)


class PesquisaDocumentoForm(forms.Form):
    VAZIO = [("", "---------")]
    AREA_PUBLICA = "publica"

    q = forms.CharField(
        required=False,
        max_length=200,
        label="",
        widget=forms.TextInput(
            attrs={
                "type": "search",
                "placeholder": _(
                    "Número, epígrafe, assunto, tipo ou palavras do documento"
                ),
            }
        ),
    )
    processo = CampoDeInteiroEscolhido(label=_("Processo"))
    documento = CampoDeInteiroEscolhido(label=_("Documento"))
    grupo = CampoDeInteiroEscolhido(widget=forms.HiddenInput())
    ano = CampoDeInteiroEscolhido(label=_("Ano"))
    data_0 = CampoDeData(_("Inicial"), label=_("Data: de"))
    data_1 = CampoDeData(_("Final"), label=_("Data: até"))
    data_vencimento_0 = CampoDeData(_("Inicial"), label=_("Vencimento: de"))
    data_vencimento_1 = CampoDeData(_("Final"), label=_("Vencimento: até"))
    dv = forms.ChoiceField(
        required=False,
        choices=[("", ""), ("1", ""), ("-1", "")],
        widget=forms.HiddenInput(),
    )
    # PADM-PSQ-063: a situação não é campo do formulário; vale pela URL
    tas = CampoDeInteiroEscolhido(label=_("Situação"))
    tramitacaoadministrativo__unidade_tramitacao_destino = CampoDeInteiroEscolhido(
        label=_("Localização atual")
    )
    interessado = forms.CharField(required=False, label=_("Interessado"))
    protocolo__numero = forms.IntegerField(
        required=False, min_value=0, label=_("Núm. Protocolo")
    )
    numero_externo = forms.IntegerField(
        required=False, min_value=0, label=_("Número externo")
    )
    # PADM-PSQ-064: a assinatura não é campo do formulário; vale pela URL
    signeds = forms.ChoiceField(
        required=False,
        label=_("Assinatura digital"),
        choices=[
            ("", _("Com ou sem")),
            ("1", _("Com assinatura digital")),
            ("0", _("Sem assinatura digital")),
        ],
    )
    o = forms.ChoiceField(required=False, label=_("Ordenação"))
    area = forms.ChoiceField(
        required=False,
        label=_("Pesquisar em"),
        choices=[("", _("Minha área de trabalho")), (AREA_PUBLICA, _("Transparência"))],
    )

    CAMPOS_DO_OPERADOR = (
        "interessado",
        "protocolo__numero",
        "numero_externo",
        "tramitacaoadministrativo__unidade_tramitacao_destino",
    )

    def __init__(self, dados, opcoes, operador):
        super().__init__(EntradaDaPesquisa(dados).traduzida())
        self.operador = operador
        self.definir_escolhas(opcoes)
        self.helper = SaplFormHelper()
        self.helper.form_method = "GET"
        self.helper.layout = self.layout()

    def definir_escolhas(self, opcoes):
        tipos = opcoes.tipos()
        self.fields["processo"].choices = self.VAZIO + opcoes.agrupados(
            [t for t in tipos if t.prioridade]
        )
        self.fields["documento"].choices = self.VAZIO + opcoes.agrupados(tipos)
        grupos = {t.grupo_id for t in tipos if t.grupo_id}
        self.fields["grupo"].choices = [(g, g) for g in grupos]
        self.fields["ano"].choices = self.VAZIO + [(a, a) for a in opcoes.anos()]
        self.fields["tas"].choices = self.VAZIO + opcoes.situacoes()
        self.fields["tramitacaoadministrativo__unidade_tramitacao_destino"].choices = (
            self.VAZIO + opcoes.localizacoes()
        )
        opcoes_de_ordem = [("", _("Automática"))] + list(OrdenacaoDaPesquisa.OPCOES)
        self.fields["o"].choices = opcoes_de_ordem + [
            (antigo, antigo) for antigo in OrdenacaoDaPesquisa.ANTIGOS
        ]
        # os valores antigos valem, mas não aparecem no select
        self.fields["o"].widget.choices = opcoes_de_ordem
        if not self.operador:
            del self.fields["area"]

    def layout(self):
        caixa = to_row(
            [
                (Field("q", css_class="form-control-lg"), 10),
                (
                    Submit(
                        "pesquisar",
                        _("Pesquisar"),
                        css_class="btn-lg btn-block",
                    ),
                    2,
                ),
            ]
        )
        filtros = to_row([("processo", 4), ("documento", 4), ("ano", 2), ("o", 2)])
        datas = to_row(
            [
                ("data_0", 3),
                ("data_1", 3),
                ("data_vencimento_0", 3),
                ("data_vencimento_1", 3),
            ]
        )
        linhas = [caixa, filtros, datas]
        if self.operador:
            linhas.append(
                to_row(
                    [
                        ("area", 2),
                        ("interessado", 3),
                        ("protocolo__numero", 2),
                        ("numero_externo", 2),
                        ("tramitacaoadministrativo__unidade_tramitacao_destino", 3),
                    ]
                )
            )
        return Layout(
            Fieldset(_("Pesquisar documentos administrativos"), *linhas),
            Field("grupo"),
            Field("dv"),
        )

    def valor(self, campo):
        """Valor validado do campo; o que veio inválido não entra na pesquisa
        (PADM-PSQ-066 e 075)."""
        self.is_valid()
        return self.cleaned_data.get(campo)

    def criterios(self):
        return CriteriosDaPesquisa(
            q=(self.valor("q") or "").strip(),
            ano=self.valor("ano"),
            processo=self.valor("processo"),
            documento=self.valor("documento"),
            grupo=self.valor("grupo"),
            data_inicial=self.valor("data_0"),
            data_final=self.valor("data_1"),
            vencimento_inicial=self.valor("data_vencimento_0"),
            vencimento_final=self.valor("data_vencimento_1"),
            dv=self.valor("dv") or "",
            situacao=self.valor("tas"),
            localizacao=self.valor(
                "tramitacaoadministrativo__unidade_tramitacao_destino"
            ),
            interessado=(self.valor("interessado") or "").strip(),
            protocolo=self.valor("protocolo__numero"),
            numero_externo=self.valor("numero_externo"),
            assinatura=self.valor("signeds") or "",
            ordem=self.valor("o") or "",
            area_publica=self.operador and self.valor("area") == self.AREA_PUBLICA,
        )


class EtiquetasDosFiltros:
    """Filtros em uso, como etiquetas que os removem (PADM-PSQ-067): rótulo, valor legível
    e o endereço da mesma pesquisa sem aquele filtro."""

    RANGES = {
        "data_0": _("Data a partir de"),
        "data_1": _("Data até"),
        "data_vencimento_0": _("Vencimento a partir de"),
        "data_vencimento_1": _("Vencimento até"),
    }
    FORA = ("o", "area", "page")
    ROTULOS = {
        "q": _("Busca"),
        "grupo": _("Grupo"),
        "dv": _("Vencimento"),
    }
    VALORES_DE_DV = {"1": _("a vencer"), "-1": _("vencidos")}

    def __init__(self, form, dados, nomes_dos_grupos):
        self.form = form
        self.dados = dados
        self.nomes_dos_grupos = nomes_dos_grupos

    def lista(self):
        self.form.is_valid()
        etiquetas = []
        for campo, valor in self.form.cleaned_data.items():
            if valor in (None, "") or campo in self.FORA:
                continue
            etiquetas.append(
                {
                    "rotulo": self.rotulo(campo),
                    "valor": self.valor(campo, valor),
                    "url": self.sem(campo),
                }
            )
        return etiquetas

    def rotulo(self, campo):
        if campo in self.RANGES:
            return self.RANGES[campo]
        if campo in self.ROTULOS:
            return self.ROTULOS[campo]
        return self.form.fields[campo].label or campo

    def valor(self, campo, valor):
        if campo == "grupo":
            return self.nomes_dos_grupos.get(valor, valor)
        if campo == "dv":
            return self.VALORES_DE_DV.get(valor, valor)
        if hasattr(valor, "strftime"):
            return valor.strftime("%d/%m/%Y")
        escolhas = getattr(self.form.fields[campo], "choices", None)
        if escolhas:
            for chave, rotulo in escolhas:
                if isinstance(rotulo, (list, tuple)):
                    for chave_do_grupo, rotulo_do_grupo in rotulo:
                        if str(chave_do_grupo) == str(valor):
                            return rotulo_do_grupo
                elif str(chave) == str(valor):
                    return rotulo
        return valor

    def sem(self, campo):
        dados = self.dados.copy()
        for nome in (campo, "page"):
            if nome in dados:
                del dados[nome]
        if campo == "documento" and "tipo" in dados:
            del dados["tipo"]
        if campo == "q":
            for antigo in ("assunto", "numero"):
                if antigo in dados:
                    del dados[antigo]
        return "?" + dados.urlencode()


class AtalhosDaPesquisa:
    """Contagens das raízes do resultado por grupo de tipos e por ano, como atalhos que
    acrescentam o filtro (PADM-PSQ-067)."""

    LIMITE = 12

    def __init__(self, resultado, dados, nomes_dos_grupos):
        self.resultado = resultado
        self.dados = dados
        self.nomes_dos_grupos = nomes_dos_grupos

    def com(self, campo, valor):
        dados = self.dados.copy()
        if "page" in dados:
            del dados["page"]
        dados[campo] = valor
        return "?" + dados.urlencode()

    def grupos(self):
        contagem = self.resultado.por_grupo()
        atalhos = [
            {
                "nome": self.nomes_dos_grupos[grupo],
                "quantidade": quantidade,
                "url": self.com("grupo", grupo),
            }
            for grupo, quantidade in contagem.most_common()
            if grupo in self.nomes_dos_grupos
        ]
        return atalhos if len(atalhos) > 1 else []

    def anos(self):
        contagem = self.resultado.por_ano()
        if len(contagem) < 2:
            return []
        return [
            {"nome": ano, "quantidade": contagem[ano], "url": self.com("ano", ano)}
            for ano in sorted(contagem, reverse=True)[: self.LIMITE]
        ]
