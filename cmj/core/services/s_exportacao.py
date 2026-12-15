"""Exportação do resultado de uma tela em CSV, XLSX, JSON e PDF.

Regras em ``docs/specs/core/saida-multiformato.md`` (CORE-MFO). O
``MultiFormatOutputMixin`` (``cmj/mixins.py``) é a porta de entrada das telas e
monta estas peças; aqui ficam a montagem do relatório, a política de quem passa
pela verificação, a própria verificação e os geradores de cada formato.
"""

import csv
import datetime
import io
import json
from dataclasses import dataclass, field
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import F
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from xlsxwriter.workbook import Workbook


@dataclass(frozen=True)
class Celula:
    """Value Object: uma célula do relatório, com o valor, o link e a classe
    css que o PDF usa (CORE-MFO-010). ``valor`` é uma lista quando a célula
    reúne vários valores (CORE-MFO-015)."""

    valor: object = None
    link: str = ""
    classe: str = ""

    @classmethod
    def do_gancho(cls, retorno):
        """Tupla é ``(valor, link, classe)``; lista é uma célula de vários
        valores; qualquer outro retorno é o valor."""
        if isinstance(retorno, tuple):
            return cls(*retorno[:3])
        if isinstance(retorno, list):
            return cls(list(retorno))
        return cls(retorno)

    @property
    def valores(self):
        return list(self.valor) if isinstance(self.valor, list) else [self.valor]

    def juntar(self, outra):
        """A célula que reúne os valores das duas, sem repetir e sem os vazios,
        com o link e a classe desta."""
        valores = self.valores
        for valor in outra.valores:
            if valor not in valores:
                valores.append(valor)
        preenchidos = [v for v in valores if v not in (None, "")]
        if len(preenchidos) > 1:
            return Celula(preenchidos, self.link, self.classe)
        return Celula(
            preenchidos[0] if preenchidos else self.valor, self.link, self.classe
        )

    def como_lista(self):
        return [self.valor, self.link, self.classe]


@dataclass(frozen=True)
class Cabecalho:
    """Value Object: o rótulo e a classe css de uma coluna (CORE-MFO-011)."""

    campo: str
    rotulo: str
    classe: str = ""

    @classmethod
    def do_gancho(cls, campo, retorno):
        """Tupla ou lista é ``(rótulo, classe)``; texto é o rótulo inteiro."""
        if isinstance(retorno, (tuple, list)):
            rotulo = retorno[0] if retorno else ""
            classe = retorno[1] if len(retorno) > 1 else ""
            return cls(campo, str(rotulo), classe or "")
        return cls(campo, str(retorno))


@dataclass(frozen=True)
class Relatorio:
    """Value Object: cabeçalhos e linhas, já prontos para qualquer formato."""

    cabecalhos: tuple
    linhas: tuple

    def como_json(self):
        """Formato do JSON exportado e do ``json_results`` do PDF
        (CORE-MFO-012)."""
        return {
            "headers": {c.campo: [c.rotulo, c.classe] for c in self.cabecalhos},
            "results": [[c.como_lista() for c in linha] for linha in self.linhas],
        }


class MontadorDoRelatorio:
    """Builder: monta o relatório a partir da lista da tela, dos campos do
    formato e dos ganchos ``hook_<campo>`` e ``hook_header_<campo>`` de quem o
    pede (CORE-MFO-009, 010, 011, 015 e 023).

    As linhas do mesmo registro, que o ``values()`` repete quando o campo
    atravessa uma relação múltipla, viram uma linha só, em qualquer posição da
    lista (CORE-MFO-015).
    """

    CHAVE = "mfo_chave_da_linha"

    def __init__(self, model, campos, ganchos, usar_values=True):
        self.model = model
        self.campos = list(campos)
        self.ganchos = ganchos
        self.usar_values = usar_values

    def montar(self, object_list, ordem=None):
        return Relatorio(
            tuple(self.cabecalhos()), tuple(self.linhas(object_list, ordem))
        )

    def cabecalhos(self):
        for campo in self.campos:
            gancho = getattr(self.ganchos, f"hook_header_{campo}", None)
            if gancho is not None:
                yield Cabecalho.do_gancho(campo, gancho())
            else:
                yield Cabecalho(campo, self._rotulo_do_caminho(campo))

    def linhas(self, object_list, ordem=None):
        """As linhas na ordem da lista ou, com ``ordem`` (as chaves na ordem
        desejada), nessa ordem (CORE-MFO-008)."""
        registros = {}
        for posicao, item in enumerate(self._itens(object_list)):
            chave = self._chave(item, posicao)
            linha = [self._celula(item, campo) for campo in self.campos]
            if chave in registros:
                linha = [a.juntar(b) for a, b in zip(registros[chave], linha)]
            registros[chave] = linha

        chaves = list(registros)
        if ordem is not None:
            posicoes = {str(chave): i for i, chave in enumerate(ordem)}
            chaves.sort(key=lambda c: posicoes.get(str(c), len(posicoes)))
        return [tuple(registros[chave]) for chave in chaves]

    def _itens(self, object_list):
        if self.usar_values and hasattr(object_list, "values"):
            return object_list.values(*self.campos, **{self.CHAVE: F("pk")})
        return object_list

    def _chave(self, item, posicao):
        if isinstance(item, dict):
            return item.get(self.CHAVE, ("linha", posicao))
        pk = getattr(item, "pk", None)
        return pk if pk is not None else ("linha", posicao)

    def _celula(self, item, campo):
        gancho = getattr(self.ganchos, f"hook_{campo}", None)
        if gancho is not None:
            return Celula.do_gancho(gancho(item))
        if isinstance(item, dict):
            return Celula(item.get(campo))
        return Celula(self._valor_do_caminho(item, campo))

    @staticmethod
    def _valor_do_caminho(item, campo):
        """Segue os atributos separados por ``__``. Um passo vazio dá célula
        vazia; um gerenciador de relação múltipla, os itens unidos por " - "."""
        valor = item
        for parte in campo.split("__"):
            if valor is None:
                return None
            try:
                valor = getattr(valor, parte)
            except ObjectDoesNotExist:
                return None
            if hasattr(valor, "all") and callable(valor.all):
                valor = " - ".join(str(x) for x in valor.all())
        return valor

    def _rotulo_do_caminho(self, campo):
        partes = campo.split("__")
        if partes[0] == "object":
            partes = partes[1:]

        rotulos = []
        model = self.model
        for parte in partes:
            field = model._meta.get_field(parte)
            rotulo = (
                str(field.verbose_name) if hasattr(field, "verbose_name") else parte
            )
            if field.is_relation:
                model = field.related_model
                if model == self.model:
                    model = field.field.model
                if rotulo == parte:
                    rotulo = str(model._meta.verbose_name_plural)
            rotulos.append(rotulo.strip())
        return "/".join(rotulos).strip()


class ProtecaoContraFormula:
    """Strategy: no CSV, o texto que uma planilha leria como fórmula ganha um
    apóstrofo no início (CORE-MFO-013)."""

    INICIOS = ("=", "+", "-", "@", "\t", "\r")

    def texto(self, valor):
        return f"'{valor}" if valor.startswith(self.INICIOS) else valor


class GeradorDeArquivo:
    """Template Method: a resposta com o arquivo; cada formato escreve o
    conteúdo (CORE-MFO-019)."""

    extensao = ""
    content_type = ""
    disposicao = "attachment"

    def gerar(self, dados, nome):
        return self.responder(self.conteudo(dados), nome)

    def conteudo(self, dados):
        raise NotImplementedError

    def responder(self, conteudo, nome):
        resposta = HttpResponse(conteudo, content_type=self.content_type)
        resposta["Content-Disposition"] = (
            f'{self.disposicao}; filename="{nome}.{self.extensao}"'
        )
        resposta["Cache-Control"] = "no-cache"
        resposta["Pragma"] = "no-cache"
        resposta["Expires"] = "0"
        return resposta


class GeradorDePlanilha(GeradorDeArquivo):
    """Base do CSV e do XLSX: a célula de vários valores vira um valor por
    linha dentro da célula (CORE-MFO-015)."""

    @staticmethod
    def texto(valor):
        return "" if valor is None else str(valor)

    def texto_da_celula(self, celula):
        return "\n".join(self.texto(v) for v in celula.valores)

    @staticmethod
    def numero(valor):
        return isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool)


class GeradorCsv(GeradorDePlanilha):
    """CSV com ``;``, aspas em todo valor não numérico e o cabeçalho primeiro
    (CORE-MFO-013)."""

    extensao = "csv"
    content_type = "text/csv"

    def __init__(self, protecao=None):
        self.protecao = protecao or ProtecaoContraFormula()

    def conteudo(self, relatorio):
        saida = io.StringIO()
        escritor = csv.writer(saida, delimiter=";", quoting=csv.QUOTE_NONNUMERIC)
        escritor.writerow([self.protecao.texto(c.rotulo) for c in relatorio.cabecalhos])
        for linha in relatorio.linhas:
            escritor.writerow([self._valor(celula) for celula in linha])
        return saida.getvalue().encode("utf-8")

    def _valor(self, celula):
        if self.numero(celula.valor):
            return celula.valor
        return self.protecao.texto(self.texto_da_celula(celula))


@dataclass(frozen=True)
class Planilha:
    """Value Object: uma planilha do XLSX, com o nome da aba, o relatório, o
    formato de número de cada coluna, por campo (CORE-MFO-033), e os campos
    cujo link da célula vira hiperlink (CORE-MFO-037)."""

    nome: str
    relatorio: Relatorio
    formatos: dict = field(default_factory=dict)
    hiperlinks: frozenset = field(default_factory=frozenset)


class GeradorXlsx(GeradorDePlanilha):
    """XLSX com uma planilha por relatório: texto sempre como texto, número
    como número e data com formato de data (CORE-MFO-014, 022 e 033). Recebe um
    ``Relatorio``, que vira uma planilha só, ou uma lista de ``Planilha``."""

    extensao = "xlsx"
    content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    OPCOES = {
        "in_memory": True,
        "strings_to_formulas": False,
        "strings_to_urls": False,
        "nan_inf_to_errors": True,
    }
    FORMATOS = {
        "cabecalho": {"bold": True},
        "varios": {"text_wrap": True},
        "data": {"num_format": "dd/mm/yyyy"},
        "data_hora": {"num_format": "dd/mm/yyyy hh:mm"},
        "hora": {"num_format": "hh:mm"},
    }

    def conteudo(self, dados):
        planilhas = [Planilha("", dados)] if isinstance(dados, Relatorio) else dados
        saida = io.BytesIO()
        livro = Workbook(saida, self.OPCOES)
        estilos = {nome: livro.add_format(f) for nome, f in self.FORMATOS.items()}
        for planilha in planilhas:
            self._escrever_planilha(livro, planilha, estilos)
        livro.close()
        return saida.getvalue()

    def _escrever_planilha(self, livro, planilha, estilos):
        aba = livro.add_worksheet(planilha.nome or None)
        relatorio = planilha.relatorio
        numeros = [
            self._estilo_de_numero(livro, estilos, planilha.formatos.get(c.campo))
            for c in relatorio.cabecalhos
        ]
        for coluna, cabecalho in enumerate(relatorio.cabecalhos):
            aba.write_string(0, coluna, cabecalho.rotulo, estilos["cabecalho"])
        com_link = [c.campo in planilha.hiperlinks for c in relatorio.cabecalhos]
        for numero, linha in enumerate(relatorio.linhas, start=1):
            for coluna, celula in enumerate(linha):
                if com_link[coluna] and self._escrever_link(
                    aba, numero, coluna, celula
                ):
                    continue
                self._escrever(aba, numero, coluna, celula, estilos, numeros[coluna])
        aba.autofit()

    ESQUEMAS_DE_LINK = ("http://", "https://")

    def _escrever_link(self, planilha, linha, coluna, celula):
        """CORE-MFO-037: o link ``http`` ou ``https`` da célula vira hiperlink,
        com o valor como texto. Outro esquema, ou o link que o Excel recusa
        (longo demais, ou acima do limite de links da aba), fica de fora, e a
        célula sai como as demais. Devolve se escreveu."""
        link = celula.link or ""
        if not link.lower().startswith(self.ESQUEMAS_DE_LINK):
            return False
        texto = self.texto_da_celula(celula) or link
        return planilha.write_url(linha, coluna, link, string=texto) == 0

    @staticmethod
    def _estilo_de_numero(livro, estilos, formato):
        if not formato:
            return None
        chave = f"numero:{formato}"
        if chave not in estilos:
            estilos[chave] = livro.add_format({"num_format": formato})
        return estilos[chave]

    def _escrever(self, planilha, linha, coluna, celula, estilos, numero=None):
        valor = celula.valor
        if isinstance(valor, list):
            texto = self.texto_da_celula(celula)
            planilha.write_string(linha, coluna, texto, estilos["varios"])
        elif valor is None or valor == "":
            planilha.write_blank(linha, coluna, None)
        elif isinstance(valor, bool):
            planilha.write_boolean(linha, coluna, valor)
        elif self.numero(valor):
            planilha.write_number(linha, coluna, valor, numero)
        elif isinstance(valor, datetime.datetime):
            if timezone.is_aware(valor):
                valor = timezone.localtime(valor).replace(tzinfo=None)
            planilha.write_datetime(linha, coluna, valor, estilos["data_hora"])
        elif isinstance(valor, datetime.date):
            planilha.write_datetime(linha, coluna, valor, estilos["data"])
        elif isinstance(valor, datetime.time) and valor.tzinfo is None:
            planilha.write_datetime(linha, coluna, valor, estilos["hora"])
        else:
            planilha.write_string(linha, coluna, str(valor))


class GeradorJson(GeradorDeArquivo):
    """JSON do relatório (CORE-MFO-012)."""

    extensao = "json"
    content_type = "application/json"

    def conteudo(self, dados):
        return json.dumps(dados, cls=DjangoJSONEncoder).encode("utf-8")


class GeradorPdf(GeradorDeArquivo):
    """PDF a partir do HTML já renderizado, aberto no navegador
    (CORE-MFO-017). Recebe a função que faz o PDF."""

    extensao = "pdf"
    content_type = "application/pdf"
    disposicao = "inline"

    def __init__(self, fazer_pdf):
        self.fazer_pdf = fazer_pdf

    def gerar_do_html(self, html, base_url, nome):
        return self.responder(
            self.fazer_pdf(base_url=base_url, main_template=html), nome
        )


class PoliticaDeExportacao:
    """Strategy: quem passa pela verificação antes de exportar e o teto de
    linhas do PDF (CORE-MFO-025 e 029). Fica livre dos dois quem tem a
    permissão ``list_`` do model, o mesmo critério do ``get_all`` da API."""

    def __init__(self, limite_pdf):
        self.limite_pdf = limite_pdf

    @classmethod
    def from_settings(cls):
        return cls(settings.EXPORTACAO_PDF_MAX_ITEMS)

    @staticmethod
    def pode_listar(user, model):
        if user is None or not user.is_authenticated:
            return False
        meta = model._meta
        return user.has_perm(f"{meta.app_label}.list_{meta.model_name}")

    def exige_verificacao(self, user, model):
        return not self.pode_listar(user, model)

    def passa_do_teto(self, formato, user, model, object_list):
        if formato != "pdf" or self.pode_listar(user, model):
            return False
        # conta só até passar do teto, sem percorrer o resultado inteiro
        amostra = object_list[: self.limite_pdf + 1]
        total = len(amostra) if isinstance(amostra, (list, tuple)) else amostra.count()
        return total > self.limite_pdf


class VerificacaoRecaptcha:
    """Strategy: confere o reCAPTCHA enviado no POST da página de verificação
    (CORE-MFO-025). Recebe a função que consulta o Google."""

    exige_pagina = True
    SEM_RESPOSTA = _("Verificação do reCAPTCHA não efetuada.")
    RECUSADA = _("Ocorreu um erro na validação do reCAPTCHA.")

    def __init__(self, confirmar, chave_do_site):
        self.confirmar = confirmar
        self.chave_do_site = chave_do_site

    @classmethod
    def from_settings(cls, confirmar):
        """Em desenvolvimento (``DEBUG``) a verificação é dispensada, como no
        ``GoogleRecapthaViewMixin``."""
        if settings.DEBUG:
            return VerificacaoDispensada()
        return cls(confirmar, settings.GOOGLE_RECAPTCHA_SITE_KEY)

    def erro(self, request):
        """A mensagem de erro, ou vazio quando a verificação foi aceita."""
        resposta = request.POST.get("g-recaptcha-response", "")
        if not resposta:
            return self.SEM_RESPOSTA
        return "" if self.confirmar(resposta) else self.RECUSADA


class VerificacaoDispensada:
    """Null Object da verificação: nada a conferir."""

    exige_pagina = False
    chave_do_site = ""

    def erro(self, request):
        return ""


@dataclass(frozen=True)
class PedidoDeExportacao:
    """Value Object: o formato pedido, se a tela pediu a página de escolha e o
    endereço da tela sem esses parâmetros (CORE-MFO-002, 003, 031 e 032)."""

    PARAMETRO_DA_ESCOLHA = "exportar"

    formato: str
    url_de_retorno: str
    escolha: bool = False

    @classmethod
    def da_requisicao(cls, request, apelidos=None):
        """O formato vem do corpo do POST ou, sem ele, da query string, que é
        onde fica depois da página de verificação: o parâmetro ``format`` ou,
        sem ele, o primeiro apelido presente (``?pdf`` em ``{"pdf": "pdf"}``)."""
        apelidos = apelidos or {}
        formato = request.POST.get("format") or request.GET.get("format") or ""
        if not formato:
            formato = next((f for a, f in apelidos.items() if a in request.GET), "")

        consulta = request.GET.copy()
        for parametro in ("format", cls.PARAMETRO_DA_ESCOLHA, *apelidos):
            consulta.pop(parametro, None)
        filtros = consulta.urlencode()
        return cls(
            formato,
            request.path + (f"?{filtros}" if filtros else ""),
            cls.PARAMETRO_DA_ESCOLHA in request.GET,
        )
