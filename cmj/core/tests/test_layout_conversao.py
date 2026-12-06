"""Conversão dos layouts do legado (versões 1 e 2) para a version 3 do CRUD gerado
(cmj/core/services/s_layout_conversao*.py; formato em docs/specs/crud/layout.md)."""

from collections import Counter
from functools import partial
from pathlib import Path
from textwrap import dedent

import pytest
import yaml
from django import forms
from django.apps import apps
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.template import TemplateDoesNotExist, engines
from django.urls import include, re_path
from django.urls.resolvers import RegexPattern, URLResolver
from django.utils import translation
from django.views.generic import DetailView as DetailViewDoDjango

from autocrud.layouts import (
    Cell,
    Column,
    DefaultLayoutFactory,
    Diagram,
    Fieldset,
    Group,
    LayoutParser,
    LayoutPath,
    ListLayout,
    ModelLayout,
    Row,
    Table,
    TableColumn,
    UniqueKeyLoader,
)
from cmj.agenda.models import Evento, TipoEvento
from cmj.core.models import Trecho
from cmj.core.services.s_layout_conversao import (
    Categoria,
    ConversorDeLayout,
    EscritorDeLayout,
    LeitorDeLayoutLegado,
    RelatorioDeConversao,
)
from cmj.core.services.s_layout_conversao_crud import (
    CrudDoLegado,
    LocalizadorDeCrudLegado,
    TemplatesDoProjeto,
    ViewDoLegado,
)
from cmj.core.services.s_layout_conversao_lote import (
    ConversaoDeApp,
    ErroDeUso,
    LayoutIlegivel,
    PastaDeRascunhos,
)
from cmj.core.services.s_layout_conversao_model import (
    CamposRecusados,
    ConversorDeModel,
    LeituraDoRascunho,
    NomeNoModel,
)
from sapl.crispy_layout_mixin import CrispyLayoutFormMixin
from sapl.crud.base import (
    Crud,
    CrudAux,
    CrudCreateView,
    CrudDetailView,
    CrudListView,
    CrudUpdateView,
    ListWithSearchForm,
)
from sapl.norma.models import NormaJuridica, TipoNormaJuridica

pytestmark = pytest.mark.django_db


class Legado:
    """Corpo de uma chave do legado como o leitor o entrega: o YAML escrito no teste, com a
    indentação do código, já renderizado e sem a ``version``."""

    @staticmethod
    def de(texto):
        return yaml.safe_load(dedent(texto))


class Desenho:
    """O diagrama em tuplas simples, para comparar com o esperado: ``(chave do grupo,
    ((legenda, ((chave da coluna, (linha, ...)), ...)), ...))``, com cada linha como o texto
    das células (``nome|funcao:N``)."""

    @classmethod
    def de(cls, diagrama):
        return tuple(
            (
                grupo.key,
                tuple(
                    (
                        fieldset.legend,
                        tuple(
                            (coluna.key, tuple(cls.linha(r) for r in coluna.children))
                            for coluna in fieldset.children
                        ),
                    )
                    for fieldset in grupo.children
                ),
            )
            for grupo in diagrama.children
        )

    @staticmethod
    def linha(row):
        return " ".join(EscritorDeLayout.celula(cell) for cell in row.children)

    @staticmethod
    def larguras(diagrama):
        """Larguras dos grupos e das colunas, na ordem."""
        return [
            (grupo.width, [c.width for f in grupo.children for c in f.children])
            for grupo in diagrama.children
        ]


class Arquivo:
    """Lê o texto escrito como o ``LayoutFile`` do ``autocrud`` lê o arquivo: renderizado
    como template do Django, sem contexto, lido como YAML pelo leitor seguro e interpretado
    pelo ``LayoutParser``."""

    PADRAO = ModelLayout(
        listing=ListLayout(search=Diagram(), table=Table()),
        detail=Diagram(),
        create=Diagram(),
        update=Diagram(),
    )

    @classmethod
    def layout(cls, texto, chave):
        renderizado = engines["django"].from_string(texto).render()
        conteudo = yaml.load(renderizado, Loader=UniqueKeyLoader)
        assert list(conteudo) == [chave]
        caminho = LayoutPath("teste.yaml").child(chave)
        return LayoutParser().parse(conteudo[chave], cls.PADRAO, caminho)

    @classmethod
    def do_model(cls, texto, model, origem="teste.yaml"):
        """O layout do texto como o ``LayoutSource`` o dá: com o layout padrão do model nas
        partes ausentes."""
        renderizado = engines["django"].from_string(texto).render()
        conteudo = yaml.load(renderizado, Loader=UniqueKeyLoader)
        assert list(conteudo) == [model.__name__]
        caminho = LayoutPath(origem).child(model.__name__)
        padrao = DefaultLayoutFactory().build(model)
        return LayoutParser().parse(conteudo[model.__name__], padrao, caminho)

    @classmethod
    def ida_e_volta(cls, diagrama, app_label="teste", chave="Modelo"):
        texto = (
            EscritorDeLayout(app_label, chave)
            .com_diagrama("DetailView", diagrama)
            .escrever()
        )
        return texto, cls.layout(texto, chave)


class LeituraEmMemoria:
    """Leitura injetada no leitor: o conteúdo de cada arquivo, sem arquivo, e os nomes
    pedidos."""

    def __init__(self, arquivos):
        self.arquivos = arquivos
        self.pedidos = []

    def __call__(self, nome):
        self.pedidos.append(nome)
        return self.arquivos[nome]


class LeituraQueFalha:
    """Leitura injetada no leitor que levanta o erro recebido, como a do legado diante de
    arquivo ausente ou de YAML quebrado."""

    def __init__(self, erro):
        self.erro = erro

    def __call__(self, nome):
        raise self.erro


class ParserSoDoContrato:
    """Parser substituto com os cinco métodos que o conversor diz usar, e nenhum outro: se o
    conversor passar a depender de mais algum, a conversão estoura com ``AttributeError``.
    """

    def __init__(self):
        parser = LayoutParser()
        self.diagram = parser.diagram
        self.mapping = parser.mapping
        self.sequence = parser.sequence
        self.words = parser.words
        self.is_width = parser.is_width


class Montado:
    """Diagrama montado à mão, sem o conversor: um grupo, um fieldset e as colunas pedidas,
    cada uma com uma linha de uma célula."""

    @staticmethod
    def coluna(chave="12"):
        linha = Row(children=(Cell(name="nome"),))
        return Column(width=12, key=chave, children=(linha,))

    @classmethod
    def grupo(cls, chave="12", legenda="Dados", colunas=("12",)):
        fieldset = Fieldset(
            legend=legenda, children=tuple(cls.coluna(c) for c in colunas)
        )
        return Group(width=12, key=chave, children=(fieldset,))

    @classmethod
    def diagrama(cls, *grupos):
        return Diagram(children=grupos or (cls.grupo(),))


VERSAO_1 = Legado.de("""
    Data do Evento:
    - inicio fim:3 solicitante
    Descrição:
    - titulo:6 tipo caracteristica
    - descricao|markdown
    """)

VERSAO_2 = Legado.de("""
    col-12 1:
      Dados Gerais:
        col-md-8:
        - tipo:4 fase:8
        - materia|fk_urlize_for_detail
        col-sm-4:
        - valor
        col-12:
        - finalidade
    col-12 2:
      Documentos:
        col-lg-6 1:
        - registroajusteloa_set
        col-lg-6 2:
        - documentos_acessorios
        col-xl-3:
        - arquivo
    """)


# Conversor


def test_versao_1_vira_um_grupo_com_um_fieldset_por_legenda():
    diagrama, relatorio = ConversorDeLayout().converter(VERSAO_1, 1, "Evento")

    assert isinstance(diagrama, Diagram)
    assert Desenho.de(diagrama) == (
        (
            "12",
            (
                ("Data do Evento", (("12", ("inicio fim:3 solicitante",)),)),
                (
                    "Descrição",
                    (("12", ("titulo:6 tipo caracteristica", "descricao|markdown")),),
                ),
            ),
        ),
    )
    assert Desenho.larguras(diagrama) == [(12, [12, 12])]
    assert relatorio == RelatorioDeConversao()


def test_versao_2_mantem_larguras_e_o_sufixo_das_chaves_repetidas():
    diagrama, relatorio = ConversorDeLayout().converter(VERSAO_2, 2, "EmendaLoa")

    assert Desenho.de(diagrama) == (
        (
            "12 1",
            (
                (
                    "Dados Gerais",
                    (
                        ("8", ("tipo:4 fase:8", "materia|fk_urlize_for_detail")),
                        ("4", ("valor",)),
                        ("12", ("finalidade",)),
                    ),
                ),
            ),
        ),
        (
            "12 2",
            (
                (
                    "Documentos",
                    (
                        ("6 1", ("registroajusteloa_set",)),
                        ("6 2", ("documentos_acessorios",)),
                        ("3", ("arquivo",)),
                    ),
                ),
            ),
        ),
    )
    assert Desenho.larguras(diagrama) == [(12, [8, 4, 12]), (12, [6, 6, 3])]
    assert relatorio.avisos == ()


def test_classe_css_sem_largura_vira_12_com_aviso():
    corpo = Legado.de("""
        row:
          Dados:
            col-md-6:
            - nome
            text-right:
            - valor
        """)

    diagrama, relatorio = ConversorDeLayout().converter(
        corpo, 2, "Modelo", origem="app/layouts.yaml"
    )

    assert Desenho.de(diagrama) == (
        ("12 row", (("Dados", (("6", ("nome",)), ("12 text-right", ("valor",)))),)),
    )
    assert Desenho.larguras(diagrama) == [(12, [6, 12])]
    assert relatorio.avisos == (
        "app/layouts.yaml, Modelo > row: a classe 'row' não tem largura "
        "reconhecível; a largura fica 12",
        "app/layouts.yaml, Modelo > row > Dados > text-right: a classe 'text-right' "
        "não tem largura reconhecível; a largura fica 12",
    )


def test_classe_que_repetiria_outra_chave_ganha_numero_com_aviso():
    corpo = Legado.de("""
        col-12:
          Dados:
            col-md-6:
            - nome
            col-6:
            - valor
        """)

    diagrama, relatorio = ConversorDeLayout().converter(corpo, 2, "Modelo")

    assert Desenho.de(diagrama) == (
        ("12", (("Dados", (("6", ("nome",)), ("6 2", ("valor",)))),)),
    )
    assert len(relatorio.avisos) == 1
    assert "'6' repetiria outra do mesmo nível; ficou '6 2'" in relatorio.avisos[0]


def test_largura_de_celula_fora_de_1_a_12_fica_sem_largura_com_aviso():
    corpo = Legado.de("""
        Identificação:
        - ano:2 materia:0
        - codigo:2 modalidade:col
        """)

    diagrama, relatorio = ConversorDeLayout().converter(corpo, 1, "Loa")

    assert Desenho.de(diagrama) == (
        (
            "12",
            (("Identificação", (("12", ("ano:2 materia", "codigo:2 modalidade")),)),),
        ),
    )
    assert relatorio.avisos == (
        "layouts.yaml, Loa > Identificação: a largura da célula 'materia:0' não é um "
        "número de 1 a 12; a célula fica sem largura e, na linha 'ano:2 materia:0', "
        "recebe 10",
        "layouts.yaml, Loa > Identificação: a largura da célula 'modalidade:col' não é "
        "um número de 1 a 12; a célula fica sem largura e, na linha "
        "'codigo:2 modalidade:col', recebe 10",
    )


@pytest.mark.parametrize(
    "linha, convertida, larguras, sem_largura",
    [
        # no legado, a célula sem largura da linha já cheia ficava com 0
        ("a:6 b:6 c", "a:6 b:6 c", (6, 6, 1), "c"),
        ("a:12 b", "a:12 b", (12, 1), "b"),
        ("a:10 b c d", "a:10 b c d", (10, 1, 1, 1), "b, c, d"),
        (
            "ano:2 tipo:5 numero:5 materia:0",
            "ano:2 tipo:5 numero:5 materia",
            (2, 5, 5, 1),
            "materia",
        ),
    ],
)
def test_linha_cheia_com_celula_sem_largura_passa_de_12_com_aviso(
    linha, convertida, larguras, sem_largura
):
    diagrama, relatorio = ConversorDeLayout().converter({"Dados": [linha]}, 1, "Loa")

    row = diagrama.children[0].children[0].children[0].children[0]
    assert Desenho.linha(row) == convertida
    assert row.spans() == larguras
    assert relatorio.avisos[-1] == (
        f"layouts.yaml, Loa > Dados: a linha {linha!r} soma 13, mais que 12; cada "
        f"célula sem largura ({sem_largura}) fica com 1, o mínimo da version 3"
    )


def test_celula_com_largura_0_na_linha_cheia_avisa_a_largura_que_recebe():
    linha = "ano:2 tipo:5 numero:5 materia:0"

    _, relatorio = ConversorDeLayout().converter({"Dados": [linha]}, 1, "Loa")

    assert len(relatorio.avisos) == 2
    assert relatorio.avisos[0].endswith(f"na linha {linha!r}, recebe 1")


def test_linha_de_larguras_escritas_que_passa_de_12_avisa_a_soma():
    _, relatorio = ConversorDeLayout().converter({"Dados": ["a:8 b:8"]}, 1, "Loa")

    assert relatorio.avisos == (
        "layouts.yaml, Loa > Dados: a linha 'a:8 b:8' soma 16, mais que 12",
    )


@pytest.mark.parametrize("linha", ["a:6 b c", "a b c", "a:6 b:6", "a", "a:11 b"])
def test_linha_que_cabe_em_12_nao_avisa(linha):
    _, relatorio = ConversorDeLayout().converter({"Dados": [linha]}, 1, "Loa")

    assert relatorio.avisos == ()


def test_classe_com_mais_de_uma_largura_fica_com_a_primeira_com_aviso():
    corpo = Legado.de("""
        col-12 col-md-6:
          Dados:
            col-sm-12 col-md-4:
            - nome
            col-sm-12 col-md-8:
            - valor
        """)

    diagrama, relatorio = ConversorDeLayout().converter(corpo, 2, "Modelo")

    assert Desenho.de(diagrama) == (
        (
            "12 col-md-6",
            (("Dados", (("12 col-md-4", ("nome",)), ("12 col-md-8", ("valor",)))),),
        ),
    )
    assert Desenho.larguras(diagrama) == [(12, [12, 12])]
    assert [aviso.split(": ", 1)[1] for aviso in relatorio.avisos] == [
        "a classe 'col-12 col-md-6' tem mais de uma largura (col-12, col-md-6); a "
        "largura fica 12, a da primeira, e as outras ficam na chave, sem efeito",
        "a classe 'col-sm-12 col-md-4' tem mais de uma largura (col-sm-12, col-md-4); "
        "a largura fica 12, a da primeira, e as outras ficam na chave, sem efeito",
        "a classe 'col-sm-12 col-md-8' tem mais de uma largura (col-sm-12, col-md-8); "
        "a largura fica 12, a da primeira, e as outras ficam na chave, sem efeito",
    ]


def test_palavra_da_classe_que_nao_e_largura_nem_numero_fica_na_chave_com_aviso():
    corpo = Legado.de("""
        col-md-6 offset-md-3:
          Dados:
            col-md-6 1:
            - nome
            col-md-6 2:
            - valor
        """)

    diagrama, relatorio = ConversorDeLayout().converter(corpo, 2, "Modelo")

    assert Desenho.de(diagrama) == (
        ("6 offset-md-3", (("Dados", (("6 1", ("nome",)), ("6 2", ("valor",)))),)),
    )
    assert relatorio.avisos == (
        "layouts.yaml, Modelo > col-md-6 offset-md-3: a classe 'col-md-6 offset-md-3' "
        "tem palavras que não são largura nem número (offset-md-3); ficam na chave, e "
        "a version 3 não as desenha",
    )


def test_conversor_so_usa_do_parser_os_metodos_do_contrato():
    conversor = ConversorDeLayout(ParserSoDoContrato())

    da_versao_1, _ = conversor.converter(VERSAO_1, 1, "Evento")
    da_versao_2, _ = conversor.converter(VERSAO_2, 2, "EmendaLoa")
    com_avisos, relatorio = conversor.converter(
        {"row": {"Dados": {"col-6 col-md-4 x": ["a:6 b:6 c:0"], "col-6": ["d"]}}},
        2,
        "Modelo",
    )

    assert da_versao_1 == ConversorDeLayout().converter(VERSAO_1, 1, "Evento")[0]
    assert da_versao_2 == ConversorDeLayout().converter(VERSAO_2, 2, "EmendaLoa")[0]
    assert Desenho.de(com_avisos) == (
        ("12 row", (("Dados", (("6 col-md-4 x", ("a:6 b:6 c",)), ("6", ("d",)))),)),
    )
    assert len(relatorio.avisos) == 5


def test_versao_que_nao_e_1_nem_2_interrompe():
    with pytest.raises(ImproperlyConfigured, match="o conversor lê as versões 1 e 2"):
        ConversorDeLayout().converter(VERSAO_1, 3, "Evento")


def test_corpo_fora_do_formato_interrompe_com_o_erro_do_parser():
    corpo = Legado.de("""
        Dados:
          col-md-6:
          - nome
        """)

    with pytest.raises(ImproperlyConfigured, match="esperava uma lista"):
        ConversorDeLayout().converter(corpo, 1, "Modelo")


# Escritor


def test_ida_e_volta_do_escritor_da_o_mesmo_diagrama():
    diagrama, _ = ConversorDeLayout().converter(VERSAO_2, 2, "EmendaLoa")

    texto, layout = Arquivo.ida_e_volta(diagrama, "loa", "EmendaLoa")

    assert layout.detail == diagrama
    assert layout.create == diagrama and layout.update == diagrama
    assert texto.startswith(
        "{% load i18n %}\n"
        "{% comment %}\n"
        "  Layout version 3 do CRUD gerado (autocrud) do model loa.EmendaLoa; um "
        "arquivo por model.\n"
        "  Formato em docs/specs/crud/layout.md.\n"
        "{% endcomment %}\n"
        "EmendaLoa:\n"
        "  version: 3\n"
        "  DetailView:\n"
        "    12 1:\n"
        "      {% trans 'Dados Gerais' %}:\n"
        "        8:\n"
        "        - tipo:4 fase:8\n"
        "        - materia|fk_urlize_for_detail\n"
    )


def test_escritor_escreve_as_views_na_ordem_do_parser():
    detalhe, _ = ConversorDeLayout().converter(VERSAO_1, 1, "Evento")
    alteracao, _ = ConversorDeLayout().converter(VERSAO_2, 2, "Evento")

    texto = (
        EscritorDeLayout("agenda", "Evento")
        .com_diagrama("UpdateView", alteracao)
        .com_diagrama("DetailView", detalhe)
        .escrever()
    )
    layout = Arquivo.layout(texto, "Evento")

    assert texto.index("DetailView:") < texto.index("UpdateView:")
    assert layout.detail == detalhe
    assert layout.create == detalhe
    assert layout.update == alteracao


def test_escritor_so_recebe_views_de_diagrama():
    with pytest.raises(ValueError, match="ListView não é view de diagrama"):
        EscritorDeLayout("agenda", "Evento").com_diagrama("ListView", Diagram())


@pytest.mark.parametrize(
    "legenda",
    [
        "Dados d'água",
        "'Entre apóstrofos'",
        "Ano: exercício",
        "Ano:2020",
        "Nota #1",
        "50% do total",
        'Diz "sim"',
        "Barra \\ invertida",
        "2020",
        "",
        " espaço antes",
        "espaço depois ",
        "Tabulação\tno meio",
        "A & B <c>",
        "100%% certo",
        "- item",
        "? dúvida",
        "[lista]",
        "&ancora *alias !tag",
        "true",
        "~",
    ],
)
def test_legenda_volta_igual_pelo_trans(legenda):
    corpo = {legenda: ["nome"]}
    diagrama, _ = ConversorDeLayout().converter(corpo, 1, "Modelo")

    _, layout = Arquivo.ida_e_volta(diagrama)

    assert layout.detail == diagrama
    assert layout.detail.children[0].children[0].legend == legenda


def test_legenda_com_apostrofo_sai_escapada_no_trans():
    diagrama, _ = ConversorDeLayout().converter({"Dados d'água": ["nome"]}, 1, "Modelo")

    texto, layout = Arquivo.ida_e_volta(diagrama)

    assert "      {% trans 'Dados d\\'água' %}:\n" in texto
    assert layout.detail.children[0].children[0].legend == "Dados d'água"


def test_celula_com_funcao_e_largura_volta_igual():
    corpo = {"Dados": ["campo|funcao:4 outro", "materia|fk_urlize_for_detail:12"]}
    diagrama, _ = ConversorDeLayout().converter(corpo, 1, "Modelo")

    texto, layout = Arquivo.ida_e_volta(diagrama)

    assert "        - campo|funcao:4 outro\n" in texto
    assert "        - materia|fk_urlize_for_detail:12\n" in texto
    assert layout.detail == diagrama
    celula = layout.detail.children[0].children[0].children[0].children[0].children[0]
    assert (celula.name, celula.display, celula.width) == ("campo", "funcao", 4)


def test_escritor_recusa_o_que_nao_sabe_escrever():
    diagrama, _ = ConversorDeLayout().converter(
        {"Legenda {% x %}": ["nome"]}, 1, "Modelo"
    )

    with pytest.raises(ValueError, match="delimitador de template"):
        Arquivo.ida_e_volta(diagrama)


def test_escritor_recusa_app_label_com_delimitador_de_template():
    app_label = "x {% endcomment %}{% trans 'INJETADO' %}{% comment %}"

    with pytest.raises(ValueError, match="delimitador de template"):
        Arquivo.ida_e_volta(Montado.diagrama(), app_label)


def test_escritor_recusa_legenda_que_as_aspas_duplas_do_yaml_mudariam():
    # precisa de aspas no YAML (tem `: `) e tem aspas duplas
    diagrama = Montado.diagrama(Montado.grupo(legenda='Ano: "x"'))

    with pytest.raises(ValueError, match="legenda que o escritor não sabe escrever"):
        Arquivo.ida_e_volta(diagrama)


@pytest.mark.parametrize(
    "legenda, voltaria",
    [
        # o {% trans %} do Django desfaz o escape do literal duas vezes
        ("a\\\\b", "a\\b"),
        ("a\\'b", "a'b"),
        ("\\'", "'"),
        ("\\\\'", "\\'"),
    ],
)
def test_escritor_recusa_legenda_que_o_trans_desfaz_duas_vezes(legenda, voltaria):
    diagrama = Montado.diagrama(Montado.grupo(legenda=legenda))

    with pytest.raises(ValueError) as erro:
        Arquivo.ida_e_volta(diagrama)

    assert str(erro.value) == (
        f"legenda que o {{% trans %}} não devolve igual: {legenda!r} voltaria "
        f"{voltaria!r}"
    )


def test_escritor_recusa_legenda_que_a_renderizacao_devolve_diferente():
    traduzidas = {"{% load i18n %}{% trans 'Password' %}": "Senha"}
    escritor = EscritorDeLayout("teste", "Modelo", renderizacao=traduzidas.__getitem__)
    escritor.com_diagrama(
        "DetailView", Montado.diagrama(Montado.grupo(legenda="Password"))
    )

    with pytest.raises(
        ValueError, match="não devolve igual: 'Password' voltaria 'Senha'"
    ):
        escritor.escrever()


def test_escritor_recusa_legenda_com_traducao_no_idioma_ativo():
    # `Yes` é msgid do catálogo do próprio Django, traduzido em pt-br
    diagrama = Montado.diagrama(Montado.grupo(legenda="Yes"))

    with translation.override("pt-br"):
        with pytest.raises(ValueError, match="não devolve igual: 'Yes' voltaria 'Sim'"):
            Arquivo.ida_e_volta(diagrama)


@pytest.mark.parametrize(
    "corpo, legenda",
    [
        ({None: ["a"], "": ["b"]}, ""),
        ({1: ["a"], "1": ["b"]}, "1"),
        ({True: ["a"], "True": ["b"]}, "True"),
    ],
)
def test_escritor_recusa_legenda_repetida_no_grupo(corpo, legenda):
    # chaves distintas do legado que o LayoutParser lê como a mesma legenda
    diagrama, _ = ConversorDeLayout().converter(corpo, 1, "Modelo")

    with pytest.raises(ValueError) as erro:
        Arquivo.ida_e_volta(diagrama)

    assert str(erro.value) == (
        f"legenda no grupo '12' de DetailView repetida: {legenda!r}"
    )


def test_escritor_recusa_chave_de_grupo_e_de_coluna_repetida():
    grupos = Montado.diagrama(Montado.grupo("12"), Montado.grupo("12"))
    colunas = Montado.diagrama(Montado.grupo(colunas=("6", "6")))

    with pytest.raises(ValueError, match="chave de grupo em DetailView repetida: '12'"):
        Arquivo.ida_e_volta(grupos)
    with pytest.raises(
        ValueError,
        match="chave de coluna no fieldset 'Dados' de DetailView repetida: '6'",
    ):
        Arquivo.ida_e_volta(colunas)


@pytest.mark.parametrize(
    "legenda",
    [
        "a\nb",
        "a\rb",
        "a\x85b",
        "a\u2028b",
        "a\u2029b",
        "a\x00b",
        "a\x07b",
        "a\x0cb",
        "a\x1bb",
        "a\x7fb",
        "x" * 1030,
    ],
)
def test_escritor_recusa_legenda_que_o_yaml_nao_le_igual(legenda):
    # quebra de linha (também as do Unicode), caractere que o leitor do YAML recusa e
    # chave acima do limite de 1024 caracteres
    diagrama = Montado.diagrama(Montado.grupo(legenda=legenda))

    with pytest.raises(ValueError, match="legenda que"):
        Arquivo.ida_e_volta(diagrama)


@pytest.mark.parametrize("sufixo", ["a\nb", "a\x85b", "a\u2028b", "a\x07b", "x" * 1030])
def test_escritor_recusa_chave_e_linha_que_o_yaml_nao_le_igual(sufixo):
    no_grupo = Montado.diagrama(Montado.grupo(chave=f"12 {sufixo}"))
    na_coluna = Montado.diagrama(Montado.grupo(colunas=(f"12 {sufixo}",)))

    for diagrama in (no_grupo, na_coluna):
        with pytest.raises(ValueError, match="texto que o escritor não sabe escrever"):
            Arquivo.ida_e_volta(diagrama)


def test_escritor_recusa_linha_com_caractere_que_o_yaml_recusa():
    linha = Row(children=(Cell(name="a\x07b"),))
    coluna = Column(width=12, key="12", children=(linha,))
    fieldset = Fieldset(legend="Dados", children=(coluna,))
    diagrama = Diagram(children=(Group(width=12, key="12", children=(fieldset,)),))

    with pytest.raises(ValueError, match="texto que o escritor não sabe escrever"):
        Arquivo.ida_e_volta(diagrama)


@pytest.mark.parametrize(
    "chave", ["12 a: b", "12 #x", "12 'x'", "12 x ", "12 [x]", "12 x, y", "12 a\tb"]
)
def test_chave_de_grupo_e_de_coluna_com_sinal_do_yaml_volta_igual(chave):
    diagrama = Montado.diagrama(Montado.grupo(chave=chave, colunas=(chave,)))

    _, layout = Arquivo.ida_e_volta(diagrama)

    assert layout.detail == diagrama


# Leitor


def test_leitor_lista_as_chaves_e_devolve_corpo_e_versao():
    leitura = LeituraEmMemoria(
        {
            "agenda/layouts.yaml": {
                "Evento": {"Dados": ["titulo"]},
                "EventoDetail": {"version": 2, "col-12": {"Dados": {"col-6": ["a"]}}},
            }
        }
    )
    leitor = LeitorDeLayoutLegado(leitura)

    assert leitor.chaves("agenda") == ("Evento", "EventoDetail")
    assert leitor.ler("agenda", "Evento") == ({"Dados": ["titulo"]}, 1)
    assert leitor.ler("agenda", "EventoDetail") == (
        {"col-12": {"Dados": {"col-6": ["a"]}}},
        2,
    )
    # o corpo sai sem a version, e o conteúdo lido não muda
    assert leitor.ler("agenda", "EventoDetail")[1] == 2
    assert leitura.pedidos == ["agenda/layouts.yaml"]


def test_leitor_sem_a_chave_avisa():
    leitor = LeitorDeLayoutLegado(LeituraEmMemoria({"agenda/layouts.yaml": {}}))

    with pytest.raises(KeyError, match="agenda/layouts.yaml não tem a chave Evento"):
        leitor.ler("agenda", "Evento")


@pytest.mark.parametrize(
    "erro",
    [
        TemplateDoesNotExist("agenda/layouts.yaml"),
        yaml.YAMLError("YAML quebrado"),
    ],
)
def test_leitor_nao_engole_o_erro_de_leitura(erro):
    # ao contrário do read_layout_from_yaml do legado, que devolve layout vazio
    leitor = LeitorDeLayoutLegado(LeituraQueFalha(erro))

    with pytest.raises(type(erro)) as levantado:
        leitor.chaves("agenda")
    assert levantado.value is erro
    with pytest.raises(type(erro)) as levantado:
        leitor.ler("agenda", "Evento")
    assert levantado.value is erro


def test_leitor_nao_engole_o_arquivo_ausente_pela_leitura_padrao():
    with pytest.raises(TemplateDoesNotExist, match="app_que_nao_existe/layouts.yaml"):
        LeitorDeLayoutLegado().chaves("app_que_nao_existe")


def test_leitor_recusa_chave_que_nao_e_mapa():
    leitura = LeituraEmMemoria({"agenda/layouts.yaml": {"Evento": ["a", "b"]}})
    leitor = LeitorDeLayoutLegado(leitura)

    with pytest.raises(ValueError) as erro:
        leitor.ler("agenda", "Evento")

    assert str(erro.value) == (
        "agenda/layouts.yaml, Evento: esperava um mapa, achou list"
    )


def test_leitor_le_arquivo_vazio_como_sem_chaves():
    leitor = LeitorDeLayoutLegado(LeituraEmMemoria({"agenda/layouts.yaml": None}))

    assert leitor.chaves("agenda") == ()
    with pytest.raises(KeyError, match="agenda/layouts.yaml não tem a chave Evento"):
        leitor.ler("agenda", "Evento")


def test_leitor_recusa_arquivo_que_nao_e_mapa():
    leitor = LeitorDeLayoutLegado(LeituraEmMemoria({"agenda/layouts.yaml": ["a"]}))

    with pytest.raises(ValueError) as erro:
        leitor.chaves("agenda")

    assert str(erro.value) == (
        "agenda/layouts.yaml: esperava um mapa de chaves, achou list"
    )


# Ponta a ponta, com chaves reais do legado.
#
# Estes testes leem os layouts.yaml vivos do legado (_templates/v2018/agenda e
# _templates/v2018/loa), que são justamente os arquivos que o conversor migra. Por isso só
# afirmam o que é do conversor (a versão lida, o diagrama não vazio e a ida e volta igual),
# e não as chaves, as legendas e as larguras escritas lá: essas ficam nos testes com layout
# escrito aqui. Quando o app for migrado e a chave sair do layouts.yaml, o caso falha com
# TemplateDoesNotExist ou KeyError: troque a chave por outra ainda no legado, ou tire o caso.


def test_leitor_le_o_layouts_yaml_real_pela_leitura_padrao():
    leitor = LeitorDeLayoutLegado()

    assert "Evento" in leitor.chaves("agenda")
    corpo, versao = leitor.ler("agenda", "Evento")
    assert versao == 1
    assert corpo and "version" not in corpo


@pytest.mark.parametrize(
    "app_label, chave, versao",
    [("agenda", "Evento", 1), ("loa", "EmendaLoaDetail", 2)],
)
def test_chave_real_converte_e_passa_pelo_parser(app_label, chave, versao):
    leitor = LeitorDeLayoutLegado()
    corpo, lida = leitor.ler(app_label, chave)

    diagrama, _ = ConversorDeLayout().converter(
        corpo, lida, chave, origem=leitor.nome(app_label)
    )
    _, layout = Arquivo.ida_e_volta(diagrama, app_label, chave)

    assert lida == versao
    assert isinstance(diagrama, Diagram) and diagrama.children
    assert layout.detail == diagrama


# Escritor: a listagem


def test_ida_e_volta_do_arquivo_completo_pelo_parser():
    detalhe, _ = ConversorDeLayout().converter(VERSAO_2, 2, "Trecho")
    alteracao, _ = ConversorDeLayout().converter(VERSAO_1, 1, "Trecho")
    busca = Diagram.of_fields(["search"], "Pesquisar")
    tabela = Tabela.de("tipo logradouro", "bairro|fk_urlize_for_detail", "cep")

    texto = (
        EscritorDeLayout("core", "Trecho")
        .com_tabela(tabela)
        .com_diagrama("UpdateView", alteracao)
        .com_busca(busca)
        .com_diagrama("DetailView", detalhe)
        .escrever()
    )

    assert Arquivo.layout(texto, "Trecho") == ModelLayout(
        listing=ListLayout(search=busca, table=tabela),
        detail=detalhe,
        create=detalhe,
        update=alteracao,
        origin="teste.yaml",
    )
    # o formato de _templates/v8/yamls/core/trecho_layout.yaml
    assert (
        "Trecho:\n"
        "  version: 3\n"
        "  ListView:\n"
        "    busca:\n"
        "      12:\n"
        "        {% trans 'Pesquisar' %}:\n"
        "          12:\n"
        "          - search\n"
        "    tabela:\n"
        "    - tipo logradouro\n"
        "    - bairro|fk_urlize_for_detail\n"
        "    - cep\n"
        "  DetailView:\n"
    ) in texto
    assert texto.index("DetailView:") < texto.index("UpdateView:")


def test_escritor_escreve_so_a_parte_da_listagem_que_recebeu():
    tabela = Tabela.de("nome", "codigo")
    busca = Diagram.of_fields(["search"], "Pesquisar")

    so_tabela = EscritorDeLayout("teste", "Modelo").com_tabela(tabela).escrever()
    so_busca = EscritorDeLayout("teste", "Modelo").com_busca(busca).escrever()
    sem_listagem = EscritorDeLayout("teste", "Modelo").escrever()

    assert "busca:" not in so_tabela and "tabela:" not in so_busca
    assert "ListView" not in sem_listagem
    # a parte ausente fica com a do layout padrão
    assert Arquivo.layout(so_tabela, "Modelo").listing == ListLayout(
        search=Arquivo.PADRAO.listing.search, table=tabela
    )
    assert Arquivo.layout(so_busca, "Modelo").listing == ListLayout(
        search=busca, table=Arquivo.PADRAO.listing.table
    )
    assert Arquivo.layout(sem_listagem, "Modelo").listing == Arquivo.PADRAO.listing


def test_escritor_escreve_busca_e_tabela_vazias_como_vazias():
    # sem o valor vazio explícito, o parser trocaria a parte pela do layout padrão
    padrao = ModelLayout(
        listing=ListLayout(
            search=Diagram.of_fields(["search"]), table=Table.of_names(["__str__"])
        ),
        detail=Diagram(),
        create=Diagram(),
        update=Diagram(),
    )
    texto = (
        EscritorDeLayout("teste", "Modelo")
        .com_busca(Diagram())
        .com_tabela(Table())
        .escrever()
    )

    conteudo = yaml.load(
        engines["django"].from_string(texto).render(), Loader=UniqueKeyLoader
    )
    layout = LayoutParser().parse(
        conteudo["Modelo"], padrao, LayoutPath("teste.yaml").child("Modelo")
    )

    assert "    busca: {}\n    tabela: []\n" in texto
    assert layout.listing == ListLayout(search=Diagram(), table=Table())


def test_escritor_recusa_chave_repetida_na_busca():
    busca = Montado.diagrama(Montado.grupo("12"), Montado.grupo("12"))

    with pytest.raises(
        ValueError, match="chave de grupo em ListView > busca repetida: '12'"
    ):
        EscritorDeLayout("teste", "Modelo").com_busca(busca).escrever()


def test_escritor_recusa_coluna_da_tabela_que_o_yaml_nao_le_igual():
    tabela = Table(children=(TableColumn(children=(Cell(name="a\x07b"),)),))

    with pytest.raises(ValueError, match="texto que o escritor não sabe escrever"):
        EscritorDeLayout("teste", "Modelo").com_tabela(tabela).escrever()


# Relatório


def test_relatorio_junta_avisos_e_pendencias_por_categoria():
    relatorio = (
        RelatorioDeConversao(avisos=("largura fica 12",))
        .com(Categoria.TABELA, "coluna combinada")
        .com(Categoria.BUSCA, "sem busca")
        .com(Categoria.TABELA, "coluna que é método")
    )

    assert relatorio.da_categoria(Categoria.CONVERSAO) == ("largura fica 12",)
    assert relatorio.da_categoria(Categoria.TABELA) == (
        "coluna combinada",
        "coluna que é método",
    )
    assert relatorio.da_categoria(Categoria.HOOK) == ()
    assert relatorio.contagem() == {
        Categoria.CONVERSAO: 1,
        Categoria.TABELA: 2,
        Categoria.BUSCA: 1,
    }
    assert relatorio.texto("  ") == (
        "  conversão do diagrama (1):\n"
        "    - largura fica 12\n"
        "  coluna da tabela (2):\n"
        "    - coluna combinada\n"
        "    - coluna que é método\n"
        "  busca (1):\n"
        "    - sem busca"
    )
    assert RelatorioDeConversao().texto() == "nada a revisar"


# CRUDs do legado de teste
#
# Os CRUDs abaixo são do legado (sapl.crud.base), montados aqui sobre models do projeto e
# postos num conjunto de rotas só do teste. Os layouts deles estão em memória (LAYOUTS), e
# não nos layouts.yaml vivos: o que se afirma é o que o conversor faz com cada declaração.


class FormDoEvento(forms.ModelForm):
    """Form próprio com um campo que o layout não cita."""

    confirmacao = forms.BooleanField(required=False)

    class Meta:
        model = Evento
        fields = ["titulo", "descricao"]


class FiltroDeTeste:
    """Só o nome importa: o conversor não monta o filterset do legado."""


class CrudSimples(Crud):
    """Todas as telas na chave do model, sem colunas declaradas."""

    model = Evento
    help_topic = ""


class CrudComDetalheProprio(Crud):
    """A ``DetailView`` com chave própria."""

    model = Evento
    help_topic = ""

    class DetailView(Crud.DetailView):
        layout_key = "EventoDetail"


class CrudComFormCrispy(Crud):
    """A ``CreateView`` sem chave: o form monta o layout no ``__init__``."""

    model = Evento
    help_topic = ""

    class CreateView(Crud.CreateView):
        layout_key = None
        form_class = FormDoEvento


class CrudComColunas(Crud):
    """Colunas declaradas no ``BaseMixin``, com tupla."""

    model = Evento
    help_topic = ""

    class BaseMixin(Crud.BaseMixin):
        list_field_names = ("inicio", ("titulo", "tipo"), ("descricao", ""))


class CrudComExtras(Crud):
    """O que o relatório lista para a revisão: hooks, template, filterset, form, chave e
    colunas calculadas na requisição."""

    model = Evento
    help_topic = ""

    class BaseMixin(Crud.BaseMixin):
        @property
        def list_field_names(self):
            return ["titulo"] if self.request.user.is_superuser else ["inicio"]

    class ListView(Crud.ListView):
        filterset_class = FiltroDeTeste
        form_search_class = FormDoEvento

        def hook_titulo(self, obj, ss, url):
            return ss, url

        def hook_header_titulo(self):
            return "Título"

    class DetailView(Crud.DetailView):
        template_name = "agenda/evento_de_teste.html"

    class UpdateView(Crud.UpdateView):
        form_class = FormDoEvento

        @property
        def layout_key(self):
            return f"Evento{self.object.pk}"


class CrudSoComLista(Crud):
    """Outro CRUD do mesmo model, com menos views."""

    model = Evento
    help_topic = ""
    DetailView, CreateView, UpdateView, DeleteView = None, None, None, None


class CrudDoTrecho(Crud):
    model = Trecho
    help_topic = ""


class BuscaComFiltro(ListWithSearchForm):
    """Form de busca do legado com um filtro além do ``q`` e do ``o``."""

    tipo = forms.CharField(required=False)


class CrudDoTrechoComFiltro(Crud):
    """Model com o ``CmjSearchMixin`` e form de busca com filtro próprio."""

    model = Trecho
    help_topic = ""

    class ListView(Crud.ListView):
        form_search_class = BuscaComFiltro


class CrudDoTrechoComBuscaPadrao(Crud):
    """Model com o ``CmjSearchMixin`` e o form de busca padrão do legado."""

    model = Trecho
    help_topic = ""

    class ListView(Crud.ListView):
        form_search_class = ListWithSearchForm


class CrudComDetalheDoDjango(Crud):
    """A ``DetailView`` herda só da ``DetailView`` do Django, e não da view base do legado:
    o ``Crud.get_urls`` a serve assim mesmo, com o ``BaseMixin`` e o ``crud``."""

    model = Evento
    help_topic = ""

    class DetailView(DetailViewDoDjango):
        layout_key = "EventoDetail"

        @classmethod
        def get_url_regex(cls):
            return r"^/(?P<pk>\d+)$"


class CrudComTemplateNoMetodo(Crud):
    """A ``DetailView`` dá o nome do template pelo ``get_template_names``."""

    model = Evento
    help_topic = ""

    class DetailView(Crud.DetailView):
        def get_template_names(self):
            return ["agenda/painel_do_evento.html"]


class DetalheQueLeARequisicao(DetailViewDoDjango):
    """View que só dá os nomes dos templates com a requisição."""

    model = Evento

    def get_template_names(self):
        return [f"agenda/{self.request.GET['tela']}.html"]


class DetalheSoltoDoEvento(CrispyLayoutFormMixin, DetailViewDoDjango):
    """View das rotas que lê o ``layouts.yaml`` pelo mixin do layout sem ser de um CRUD."""

    model = Evento
    layout_key = "EventoLayoutForForm"


class CrudDaNorma(Crud):
    """Model com o par ``ip`` e ``user``, com método e com coluna que só o hook preenche."""

    model = NormaJuridica
    help_topic = ""

    class BaseMixin(Crud.BaseMixin):
        list_field_names = [
            "numero",
            "user",
            "ip",
            "is_revogado",
            "situacao",
            "epigrafe",
        ]

    class ListView(Crud.ListView):
        def hook_situacao(self, obj, ss, url):
            return "vigente", url


LAYOUTS = {
    "agenda/layouts.yaml": {
        "Evento": Legado.de("""
            Data do Evento:
            - inicio fim solicitante
            Descrição:
            - titulo:6 tipo
            - descricao
            """),
        "EventoDetail": Legado.de("""
            version: 2
            col-12:
              Dados:
                col-md-8:
                - titulo tipo|outra
                col-md-4:
                - inicio fim
            """),
        "EventoLayoutForForm": Legado.de("""
            Dados:
            - titulo
            """),
        "Solta": Legado.de("""
            Dados:
            - titulo
            """),
    },
    "core/layouts.yaml": {
        "Trecho": Legado.de("""
            Trecho:
            - tipo logradouro:8
            - cep search
            """),
    },
    "norma/layouts.yaml": {
        "NormaJuridica": Legado.de("""
            Identificação:
            - tipo numero ano
            - ementa|outra materia|fk_urlize_for_detail
            - user ip
            """),
    },
}


class Rotas:
    """Conjunto de rotas só do teste, com os CRUDs do legado recebidos, cada um incluído
    sob um prefixo, como em ``cmj/urls.py``, e as views soltas, cada uma na sua rota."""

    @staticmethod
    def de(*cruds, views=()):
        rotas = [
            re_path(rf"^teste{numero}", include(crud.get_urls()))
            for numero, crud in enumerate(cruds)
        ]
        rotas.extend(
            re_path(rf"^solta{numero}$", view.as_view())
            for numero, view in enumerate(views)
        )
        return URLResolver(RegexPattern(r"^/"), rotas)


class TemplatesEmMemoria:
    """Os templates que o carregador acharia, sem carregador: só os nomes recebidos."""

    def __init__(self, nomes=()):
        self.nomes = frozenset(nomes)

    def existe(self, nome):
        return nome in self.nomes


class Montagem:
    """O ``ConversorDeModel`` do teste: os layouts em memória, as rotas do teste, os campos
    do servidor do projeto e os templates em memória (só os do CRUD do legado, a menos que
    o teste diga outros)."""

    DO_CRUD = ("crud/list.html", "crud/detail.html", "crud/form.html")

    @classmethod
    def conversor(cls, *cruds, layouts=None, views=(), templates=()):
        return ConversorDeModel(
            leitor=LeitorDeLayoutLegado(LeituraEmMemoria(layouts or LAYOUTS)),
            localizador=LocalizadorDeCrudLegado(Rotas.de(*cruds, views=views)),
            recusados=CamposRecusados(("ip", "search")),
            adaptador=cls.adaptador(templates),
        )

    @classmethod
    def adaptador(cls, templates=()):
        """A ``ViewDoLegado`` com os templates em memória."""
        em_memoria = TemplatesEmMemoria((*cls.DO_CRUD, *templates))
        return partial(ViewDoLegado, templates=em_memoria)

    @staticmethod
    def diagrama(app_label, chave, layouts=None):
        """O diagrama da chave, como o ``ConversorDeLayout`` o dá."""
        corpo, versao = LeitorDeLayoutLegado(LeituraEmMemoria(layouts or LAYOUTS)).ler(
            app_label, chave
        )
        return ConversorDeLayout().converter(corpo, versao, chave)[0]


class Tabela:
    """A ``Table`` das colunas escritas como no arquivo: os nomes de cada uma."""

    @staticmethod
    def de(*colunas):
        return LayoutParser().table(list(colunas), LayoutPath("teste.yaml"))

    @staticmethod
    def nomes(tabela):
        return [
            " ".join(EscritorDeLayout.celula(celula) for celula in coluna.children)
            for coluna in tabela.children
        ]


# Localizador


def test_localizador_acha_o_crud_e_as_quatro_views_no_urlconf_de_teste():
    localizador = LocalizadorDeCrudLegado(Rotas.de(CrudComDetalheProprio))

    achado = localizador.do_model(Evento)

    assert achado and achado.crud is CrudComDetalheProprio
    assert achado.nome == f"{__name__}.CrudComDetalheProprio"
    assert issubclass(achado.lista, CrudListView)
    assert issubclass(achado.detalhe, CrudComDetalheProprio.DetailView)
    assert issubclass(achado.criacao, CrudCreateView)
    assert issubclass(achado.alteracao, CrudUpdateView)
    assert list(achado.views()) == [
        "ListView",
        "DetailView",
        "CreateView",
        "UpdateView",
    ]
    # as views são as que as rotas servem, já com o BaseMixin e o crud
    assert issubclass(achado.detalhe.crud, CrudComDetalheProprio)
    assert achado.outros == ()


def test_localizador_devolve_vazio_para_model_sem_crud_do_legado():
    localizador = LocalizadorDeCrudLegado(Rotas.de(CrudSimples))

    achado = localizador.do_model(TipoEvento)

    assert not achado
    assert achado == CrudDoLegado()
    assert achado.views() == {} and achado.nome == ""
    assert localizador.todos_do_model(TipoEvento) == ()


def test_localizador_escolhe_o_crud_de_mais_views_e_cita_os_outros():
    localizador = LocalizadorDeCrudLegado(Rotas.de(CrudSoComLista, CrudSimples))

    achado = localizador.do_model(Evento)

    assert achado.crud is CrudSimples
    assert achado.outros == (f"{__name__}.CrudSoComLista",)
    assert len(localizador.todos_do_model(Evento)) == 2


def test_localizador_conta_uma_vez_o_crud_posto_duas_vezes_nas_rotas():
    localizador = LocalizadorDeCrudLegado(Rotas.de(CrudSimples, CrudSimples))

    assert len(localizador.todos_do_model(Evento)) == 1
    assert localizador.do_model(Evento).outros == ()


def test_localizador_acha_a_tela_que_nao_herda_da_view_base_do_legado():
    localizador = LocalizadorDeCrudLegado(Rotas.de(CrudComDetalheDoDjango))

    achado = localizador.do_model(Evento)

    assert not issubclass(achado.detalhe, CrudDetailView)
    assert issubclass(achado.detalhe, CrudComDetalheDoDjango.DetailView)
    assert achado.detalhe is achado.detalhe.crud.DetailView
    assert list(achado.views()) == [
        "ListView",
        "DetailView",
        "CreateView",
        "UpdateView",
    ]
    assert ViewDoLegado(achado.detalhe).layout_key().valor == "EventoDetail"
    # a view de exclusão não é tela que a conversão lê
    assert achado.detalhe.crud.DeleteView not in achado.views().values()


def test_tela_que_nao_herda_da_view_base_do_legado_entra_no_rascunho():
    rascunho = Montagem.conversor(CrudComDetalheDoDjango).converter(Evento)

    assert rascunho.layout.detail == Montagem.diagrama("agenda", "EventoDetail")
    assert rascunho.relatorio.da_categoria(Categoria.CRUD) == ()
    assert "EventoDetail" not in rascunho.relatorio.da_categoria(
        Categoria.CHAVE_SEM_USO
    )


def test_localizador_guarda_as_views_das_rotas_com_o_mixin_do_layout_sem_crud():
    rotas = Rotas.de(CrudSimples, views=(DetalheSoltoDoEvento, DetalheSoltoDoEvento))
    localizador = LocalizadorDeCrudLegado(rotas)

    assert localizador.views_sem_crud(Evento) == (DetalheSoltoDoEvento,)
    assert localizador.views_sem_crud(TipoEvento) == ()
    # a view solta não é CRUD do legado do model
    assert len(localizador.todos_do_model(Evento)) == 1


def test_localizador_acha_crud_real_do_projeto_nas_rotas_do_portal():
    # o CRUD do legado de sapl.norma (TipoNormaCrud, de CrudAux.build), em cmj.urls
    achado = LocalizadorDeCrudLegado().do_model(TipoNormaJuridica)

    assert achado and issubclass(achado.crud, CrudAux)
    assert achado.nome == "sapl.crud.base.CrudAux.build"
    assert issubclass(achado.lista, CrudListView)
    assert issubclass(achado.detalhe, CrudDetailView)
    assert issubclass(achado.criacao, CrudCreateView)
    assert issubclass(achado.alteracao, CrudUpdateView)
    assert achado.lista.crud.model is TipoNormaJuridica


# View do legado


def test_view_do_legado_le_a_chave_e_as_colunas_como_o_mixin_as_acha():
    proprio = LocalizadorDeCrudLegado(Rotas.de(CrudComDetalheProprio)).do_model(Evento)
    colunas = LocalizadorDeCrudLegado(Rotas.de(CrudComColunas)).do_model(Evento)
    montado = Crud.build(Evento, "", list_field_names=["titulo", "inicio"])
    do_crud = LocalizadorDeCrudLegado(Rotas.de(montado)).do_model(Evento)

    chave = ViewDoLegado(proprio.detalhe).layout_key()
    sem_chave = ViewDoLegado(proprio.lista).layout_key()
    do_mixin = ViewDoLegado(colunas.lista).list_field_names()
    do_build = ViewDoLegado(do_crud.lista).list_field_names()

    assert (chave.valor, chave.declarada, chave.dinamica) == (
        "EventoDetail",
        True,
        False,
    )
    assert chave.onde == f"{__name__}.CrudComDetalheProprio.DetailView"
    assert not sem_chave.declarada
    assert do_mixin.valor == ("inicio", ("titulo", "tipo"), ("descricao", ""))
    assert do_build.valor == ["titulo", "inicio"]
    assert not ViewDoLegado(proprio.lista).list_field_names().declarada


def test_view_do_legado_marca_a_propriedade_que_depende_da_requisicao():
    achado = LocalizadorDeCrudLegado(Rotas.de(CrudComExtras)).do_model(Evento)

    chave = ViewDoLegado(achado.alteracao).layout_key()
    colunas = ViewDoLegado(achado.lista).list_field_names()
    lista = ViewDoLegado(achado.lista)

    assert chave.declarada and chave.dinamica and chave.valor is None
    assert chave.onde == f"{__name__}.CrudComExtras.UpdateView"
    assert colunas.dinamica
    assert lista.hooks() == ("hook_header_titulo", "hook_titulo")
    assert lista.tem_hook("titulo") and not lista.tem_hook("inicio")
    assert lista.filterset() is FiltroDeTeste
    assert ViewDoLegado(achado.detalhe).template_proprio() == (
        "agenda/evento_de_teste.html"
    )
    # o template do próprio CRUD do legado não conta
    assert Montagem.adaptador()(achado.lista).template_proprio() == ""


def test_view_do_legado_acha_o_template_da_convencao_de_nome_do_django():
    achado = LocalizadorDeCrudLegado(Rotas.de(CrudSimples)).do_model(Evento)
    com_lista = Montagem.adaptador(["agenda/evento_list.html"])
    com_form = Montagem.adaptador(["agenda/evento_form.html"])

    # o legado tenta o nome da convenção antes do crud/<tela>.html
    assert ViewDoLegado(achado.lista).nomes_de_template() == [
        "agenda/evento_list.html",
        "crud/list.html",
    ]
    assert com_lista(achado.lista).template_declarado() == ""
    assert com_lista(achado.lista).template_achado() == "agenda/evento_list.html"
    assert com_lista(achado.lista).template_proprio() == "agenda/evento_list.html"
    assert com_lista(achado.detalhe).template_achado() == ""
    assert com_form(achado.criacao).template_achado() == "agenda/evento_form.html"
    assert com_form(achado.alteracao).template_achado() == "agenda/evento_form.html"
    assert com_form(achado.lista).template_achado() == ""


def test_view_do_legado_acha_o_template_do_get_template_names_proprio():
    achado = LocalizadorDeCrudLegado(Rotas.de(CrudComTemplateNoMetodo)).do_model(Evento)
    adaptador = Montagem.adaptador(["agenda/painel_do_evento.html"])

    assert adaptador(achado.detalhe).template_achado() == (
        "agenda/painel_do_evento.html"
    )


def test_view_do_legado_que_nao_da_os_nomes_fica_com_o_da_convencao():
    adaptador = Montagem.adaptador(["agenda/evento_detail.html"])

    assert ViewDoLegado(DetalheQueLeARequisicao).nomes_de_template() == [
        "agenda/evento_detail.html"
    ]
    assert adaptador(DetalheQueLeARequisicao).template_achado() == (
        "agenda/evento_detail.html"
    )


def test_templates_do_projeto_dizem_o_que_o_carregador_acha():
    templates = TemplatesDoProjeto()

    assert templates.existe("crud/list.html")
    assert not templates.existe("agenda/nao_existe_este_template.html")


# Conversão do model inteiro


def test_todas_as_telas_na_mesma_chave_dao_o_minimo_de_chaves():
    rascunho = Montagem.conversor(CrudSimples).converter(Evento)

    detalhe = Montagem.diagrama("agenda", "Evento")
    assert rascunho.partes == ("ListView.tabela", "DetailView")
    assert rascunho.crud == f"{__name__}.CrudSimples"
    assert "CreateView" not in rascunho.texto and "UpdateView" not in rascunho.texto
    assert rascunho.layout.detail == detalhe
    assert rascunho.layout.create == detalhe and rascunho.layout.update == detalhe
    assert not rascunho.vazio


def test_detalhe_com_chave_propria_gera_as_chaves_de_view_que_diferem():
    rascunho = Montagem.conversor(CrudComDetalheProprio).converter(Evento)

    do_model = Montagem.diagrama("agenda", "Evento")
    assert rascunho.partes == (
        "ListView.tabela",
        "DetailView",
        "CreateView",
        "UpdateView",
    )
    assert rascunho.layout.detail == Montagem.diagrama("agenda", "EventoDetail")
    assert rascunho.layout.create == do_model
    assert rascunho.layout.update == do_model
    assert Desenho.de(rascunho.layout.detail) == (
        ("12", (("Dados", (("8", ("titulo tipo|outra",)), ("4", ("inicio fim",)))),)),
    )


def test_model_sem_crud_do_legado_usa_o_nome_do_model_em_todas_as_telas():
    rascunho = Montagem.conversor().converter(Evento)

    assert rascunho.crud == ""
    assert rascunho.partes == ("ListView.tabela", "DetailView")
    assert rascunho.layout.detail == Montagem.diagrama("agenda", "Evento")
    assert Tabela.nomes(rascunho.layout.listing.table) == [
        "inicio",
        "fim",
        "solicitante",
    ]


def test_view_sem_layout_key_entra_no_relatorio_e_nao_quebra():
    rascunho = Montagem.conversor(CrudComFormCrispy).converter(Evento)

    sem_layout = rascunho.relatorio.da_categoria(Categoria.SEM_LAYOUT)
    assert rascunho.partes == ("ListView.tabela", "DetailView")
    assert len(sem_layout) == 1
    assert sem_layout[0].startswith(
        f"CreateView: layout_key = None em {__name__}.CrudComFormCrispy.CreateView"
    )
    assert "CRUD-LAY-013" in sem_layout[0]
    # sem diagrama da tela, o form próprio não é comparado com o layout
    assert rascunho.relatorio.da_categoria(Categoria.FORM) == ()


def test_chave_que_o_layouts_yaml_nao_tem_vai_para_o_relatorio():
    layouts = {
        "agenda/layouts.yaml": {
            "EventoDetail": LAYOUTS["agenda/layouts.yaml"]["EventoDetail"]
        }
    }

    rascunho = Montagem.conversor(CrudComDetalheProprio, layouts=layouts).converter(
        Evento
    )

    assert rascunho.partes == ("DetailView",)
    assert rascunho.relatorio.da_categoria(Categoria.CHAVE_AUSENTE) == (
        "agenda/layouts.yaml não tem a chave Evento, que o legado lê em ListView, "
        "CreateView, UpdateView",
    )
    assert rascunho.relatorio.da_categoria(Categoria.TABELA) == (
        "o legado não deu coluna para a tabela: vale a do layout padrão, com o "
        "registro (CRUD-LAY-018)",
    )


def test_model_sem_nada_no_legado_da_rascunho_vazio():
    rascunho = Montagem.conversor(layouts={"agenda/layouts.yaml": {}}).converter(Evento)

    assert rascunho.vazio and rascunho.partes == ()
    assert rascunho.layout == Arquivo.do_model(
        rascunho.texto, Evento, "agenda/evento_layout.yaml"
    )


# Tabela


def test_tabela_sai_do_list_field_names_declarado_no_crud():
    montado = Crud.build(Evento, "", list_field_names=["titulo", "inicio"])

    rascunho = Montagem.conversor(montado).converter(Evento)

    assert Tabela.nomes(rascunho.layout.listing.table) == ["titulo", "inicio"]
    assert "    tabela:\n    - titulo\n    - inicio\n" in rascunho.texto
    assert rascunho.relatorio.da_categoria(Categoria.TABELA) == ()


def test_tabela_sai_do_primeiro_fieldset_sem_list_field_names():
    rascunho = Montagem.conversor(CrudSimples).converter(Evento)

    # as células do primeiro fieldset, uma coluna cada, sem a largura
    assert Tabela.nomes(rascunho.layout.listing.table) == [
        "inicio",
        "fim",
        "solicitante",
    ]
    assert rascunho.relatorio.da_categoria(Categoria.TABELA) == ()


def test_tabela_do_primeiro_fieldset_de_chave_version_2_avisa():
    layouts = {
        "agenda/layouts.yaml": {
            "Evento": LAYOUTS["agenda/layouts.yaml"]["EventoDetail"]
        }
    }

    rascunho = Montagem.conversor(CrudSimples, layouts=layouts).converter(Evento)

    assert Tabela.nomes(rascunho.layout.listing.table) == [
        "titulo",
        "tipo|outra",
        "inicio",
        "fim",
    ]
    avisos = rascunho.relatorio.da_categoria(Categoria.TABELA)
    assert len(avisos) == 1 and avisos[0].startswith("a chave Evento é version 2")


def test_tupla_do_list_field_names_vira_coluna_combinada_com_aviso():
    rascunho = Montagem.conversor(CrudComColunas).converter(Evento)

    assert Tabela.nomes(rascunho.layout.listing.table) == [
        "inicio",
        "titulo tipo",
        "descricao",
    ]
    assert "    tabela:\n    - inicio\n    - titulo tipo\n    - descricao\n" in (
        rascunho.texto
    )
    avisos = rascunho.relatorio.da_categoria(Categoria.TABELA)
    assert len(avisos) == 2
    assert avisos[0].startswith("coluna combinada ('titulo', 'tipo'): virou uma coluna")
    assert avisos[1].startswith("coluna combinada ('descricao', ''):")
    assert avisos[1].endswith("o item vazio, que no legado quebrava a linha, saiu")
    # a listagem com colunas declaradas não converte a chave dela à toa
    assert rascunho.relatorio.avisos == ()


def test_coluna_que_e_metodo_ou_que_o_model_nao_tem_fica_na_tabela_com_aviso():
    rascunho = Montagem.conversor(CrudDaNorma).converter(NormaJuridica)

    # user e ip saem; a propriedade epigrafe é atributo do registro
    assert Tabela.nomes(rascunho.layout.listing.table) == [
        "numero",
        "is_revogado",
        "situacao",
        "epigrafe",
    ]
    assert rascunho.relatorio.da_categoria(Categoria.TABELA) == (
        "a coluna is_revogado é método do model, e a version 3 não chama método do "
        "registro (CRUD-TEL-046): ficou na tabela, e a célula sai vazia até uma função "
        "de exibição cuidar dela",
        "a coluna situacao não é campo nem atributo do model; no legado o valor vem do "
        "hook_situacao da listagem: ficou na tabela, e a célula sai vazia até uma "
        "função de exibição cuidar dela",
    )


def test_nome_no_model_separa_campo_atributo_metodo_e_desconhecido():
    nomes = NomeNoModel()

    assert nomes.tipo(NormaJuridica, "numero") == NomeNoModel.CAMPO
    assert nomes.tipo(NormaJuridica, "tipo__sigla") == NomeNoModel.CAMPO
    assert nomes.tipo(NormaJuridica, "__str__") == NomeNoModel.CAMPO
    assert nomes.tipo(NormaJuridica, "epigrafe") == NomeNoModel.ATRIBUTO
    assert nomes.tipo(NormaJuridica, "is_revogado") == NomeNoModel.METODO
    assert nomes.tipo(NormaJuridica, "situacao") == NomeNoModel.DESCONHECIDO
    assert nomes.tipo(NormaJuridica, "numero__x") == NomeNoModel.DESCONHECIDO


# Busca


def test_busca_textual_no_search_quando_o_model_usa_o_cmj_search_mixin():
    rascunho = Montagem.conversor(CrudDoTrecho).converter(Trecho)

    assert rascunho.layout.listing.search == Diagram.of_fields(["search"], "Pesquisar")
    assert (
        "  ListView:\n"
        "    busca:\n"
        "      12:\n"
        "        {% trans 'Pesquisar' %}:\n"
        "          12:\n"
        "          - search\n"
        "    tabela:\n"
    ) in rascunho.texto
    assert rascunho.relatorio.da_categoria(Categoria.BUSCA) == ()
    # o search é campo do servidor: sai do detalhe e da tabela, e fica na busca
    assert "search" not in set(rascunho.layout.detail.names())
    assert Tabela.nomes(rascunho.layout.listing.table) == ["tipo", "logradouro", "cep"]


def test_model_sem_o_cmj_search_mixin_fica_sem_busca_com_aviso():
    rascunho = Montagem.conversor(CrudSimples).converter(Evento)

    assert "busca:" not in rascunho.texto
    assert rascunho.layout.listing.search == Diagram()
    assert rascunho.relatorio.da_categoria(Categoria.BUSCA) == (
        "o model não usa o CmjSearchMixin: a busca ficou de fora do rascunho, e a "
        "listagem sai sem filtros",
    )


def test_form_de_busca_com_filtro_proprio_vai_para_o_relatorio_com_o_mixin_da_busca():
    rascunho = Montagem.conversor(CrudDoTrechoComFiltro).converter(Trecho)
    padrao = Montagem.conversor(CrudDoTrechoComBuscaPadrao).converter(Trecho)

    # a busca textual entra, e o filtro que ela não leva fica anotado
    assert rascunho.layout.listing.search == Diagram.of_fields(["search"], "Pesquisar")
    assert rascunho.relatorio.da_categoria(Categoria.BUSCA) == (
        "o form de busca da listagem do legado (BuscaComFiltro, form_search_class) tem "
        "filtros além da busca textual, que o rascunho não leva: tipo",
    )
    # o form de busca padrão do legado só tem o q e o o: nada a anotar
    assert padrao.relatorio.da_categoria(Categoria.BUSCA) == ()


# O que sai do rascunho


def test_campo_do_servidor_e_relacao_com_usuario_saem_com_um_aviso_por_campo():
    rascunho = Montagem.conversor(CrudDaNorma).converter(NormaJuridica)

    nomes = set(rascunho.layout.detail.names())
    assert {"tipo", "numero", "ano", "ementa", "materia"} == nomes
    assert "user" not in rascunho.texto.split("version: 3")[1]
    # o aviso separa o que a version 3 recusa do que o conversor tira por cautela
    assert rascunho.relatorio.da_categoria(Categoria.RECUSADO) == (
        "user (relação com o model de usuário) saiu do rascunho: estava em "
        "DetailView, CreateView, UpdateView, tabela; tirada por cautela do conversor: "
        "a version 3 a aceita quando o layout a cita (CRUD-LAY-021), e basta devolvê-la "
        "ao arquivo se a tela precisar dela",
        "ip (campo que o servidor preenche) saiu do rascunho: estava em DetailView, "
        "CreateView, UpdateView, tabela; a version 3 nunca o mostra no detalhe, nos "
        "forms nem na tabela, mesmo citado no layout (CRUD-LAY-024)",
    )
    assert Categoria.RECUSADO.value == "campo tirado do rascunho"
    # sem os recusados, as três telas continuam iguais: só o DetailView é escrito
    assert rascunho.partes == ("ListView.tabela", "DetailView")


def test_campos_recusados_acham_a_relacao_com_usuario_no_caminho():
    recusados = CamposRecusados(("ip", "search"))

    assert recusados.motivo(NormaJuridica, "ip") == CamposRecusados.SERVIDOR
    assert recusados.motivo(NormaJuridica, "user") == CamposRecusados.USUARIO
    assert recusados.motivo(NormaJuridica, "user__email") == CamposRecusados.USUARIO
    assert recusados.motivo(NormaJuridica, "tipo__sigla") == ""
    assert recusados.motivo(NormaJuridica, "nao_existe") == ""
    assert CamposRecusados.from_settings().do_servidor == frozenset(
        settings.AUTOCRUD["SERVER_FIELDS"]
    )
    assert "CRUD-LAY-024" in recusados.explicacao(CamposRecusados.SERVIDOR)
    assert "CRUD-LAY-021" in recusados.explicacao(CamposRecusados.USUARIO)


# O que o relatório lista para a revisão


def test_funcao_de_exibicao_diz_se_o_mixin_do_v8_a_cobre():
    rascunho = Montagem.conversor(CrudDaNorma).converter(NormaJuridica)

    assert rascunho.relatorio.da_categoria(Categoria.EXIBICAO) == (
        "ementa|outra (DetailView): a escrever: o contêiner do CRUD precisa de "
        "exibir_outra(obj, nome)",
        "materia|fk_urlize_for_detail (DetailView): coberta pelo "
        "ExibicaoDoLegadoMixin (exibir_fk_urlize_for_detail)",
    )
    assert "        - ementa|outra materia|fk_urlize_for_detail\n" in rascunho.texto


def test_relatorio_lista_hooks_template_filterset_form_e_o_que_e_dinamico():
    rascunho = Montagem.conversor(CrudComExtras, CrudSoComLista).converter(Evento)
    relatorio = rascunho.relatorio

    assert relatorio.da_categoria(Categoria.HOOK) == (
        "ListView: hook_header_titulo, hook_titulo",
    )
    assert relatorio.da_categoria(Categoria.TEMPLATE) == (
        "DetailView: agenda/evento_de_teste.html",
    )
    assert relatorio.da_categoria(Categoria.FILTERSET) == (
        f"ListView: {__name__}.FiltroDeTeste",
    )
    assert relatorio.da_categoria(Categoria.FORM) == (
        "UpdateView: o form FormDoEvento tem campos que a chave Evento não cita: "
        "confirmacao",
    )
    assert relatorio.da_categoria(Categoria.DINAMICO) == (
        "UpdateView: o layout_key é calculado na requisição "
        f"({__name__}.CrudComExtras.UpdateView); o rascunho usa a chave Evento",
        "ListView: o list_field_names é calculado na requisição "
        f"({__name__}.CrudComExtras.BaseMixin); a tabela do rascunho sai do primeiro "
        "fieldset",
    )
    assert relatorio.da_categoria(Categoria.CRUD) == (
        "o model tem outro CRUD do legado, que o rascunho não considera: "
        f"{__name__}.CrudSoComLista",
    )
    assert relatorio.da_categoria(Categoria.BUSCA) == (
        "o form de busca da listagem do legado (FormDoEvento, form_search_class) tem "
        "filtros além da busca textual, que o rascunho não leva: titulo, descricao, "
        "confirmacao",
        "o model não usa o CmjSearchMixin: a busca ficou de fora do rascunho, e a "
        "listagem sai sem filtros; a listagem do legado busca pelo campo q "
        "(FormDoEvento, form_search_class)",
    )
    # a saída em texto tem cada categoria com a quantidade
    assert "  métodos hook_* das views do legado (1):\n" in relatorio.texto("  ")


def test_relatorio_lista_o_template_achado_sem_template_name():
    rascunho = Montagem.conversor(
        CrudComTemplateNoMetodo,
        templates=["agenda/evento_list.html", "agenda/painel_do_evento.html"],
    ).converter(Evento)

    ressalva = (
        " (sem template_name: é o nome que a view dá ao carregador de templates, pela "
        "convenção de nome do Django ou por get_template_names próprio)"
    )
    assert rascunho.relatorio.da_categoria(Categoria.TEMPLATE) == (
        f"ListView: agenda/evento_list.html{ressalva}",
        f"DetailView: agenda/painel_do_evento.html{ressalva}",
    )
    # sem os templates próprios, as telas usam os do CRUD do legado, e nada é anotado
    sem = Montagem.conversor(CrudComTemplateNoMetodo).converter(Evento)
    assert sem.relatorio.da_categoria(Categoria.TEMPLATE) == ()


def test_chave_de_view_das_rotas_sem_crud_nao_sobra_como_sem_uso():
    sem_a_view = Montagem.conversor(CrudSimples).converter(Evento)
    com_a_view = Montagem.conversor(
        CrudSimples, views=(DetalheSoltoDoEvento,)
    ).converter(Evento)

    assert sem_a_view.relatorio.da_categoria(Categoria.CHAVE_SEM_USO) == (
        "EventoDetail",
        "EventoLayoutForForm",
    )
    assert com_a_view.relatorio.da_categoria(Categoria.CHAVE_SEM_USO) == (
        "EventoDetail",
    )
    # o título não afirma que a chave que sobra está sem uso
    assert Categoria.CHAVE_SEM_USO.value == (
        "chave do layouts.yaml que nenhuma view das rotas declara (pode ser lida em "
        "tempo de execução ou por outro código)"
    )


def test_chaves_sem_uso_vao_para_o_model_cujo_nome_as_comeca():
    conversor = Montagem.conversor(CrudSimples)

    rascunho = conversor.converter(Evento)

    assert rascunho.relatorio.da_categoria(Categoria.CHAVE_SEM_USO) == (
        "EventoDetail",
        "EventoLayoutForForm",
    )
    assert conversor.chaves_sem_model("agenda") == ("Solta",)
    # a chave que uma view usa não sobra
    usado = Montagem.conversor(CrudComDetalheProprio).converter(Evento)
    assert usado.relatorio.da_categoria(Categoria.CHAVE_SEM_USO) == (
        "EventoLayoutForForm",
    )


def test_tem_o_que_converter_com_crud_do_legado_ou_com_chave_no_layouts_yaml():
    com_crud = Montagem.conversor(CrudDoTrecho, layouts={"core/layouts.yaml": {}})
    com_chave = Montagem.conversor()
    sem_arquivo = ConversorDeModel(
        leitor=LeitorDeLayoutLegado(LeituraQueFalha(TemplateDoesNotExist("x"))),
        localizador=LocalizadorDeCrudLegado(Rotas.de()),
    )

    assert com_crud.tem_o_que_converter(Trecho)
    assert com_chave.tem_o_que_converter(Evento)
    assert not com_chave.tem_o_que_converter(TipoEvento)
    assert not sem_arquivo.tem_o_que_converter(Evento)
    assert sem_arquivo.chaves_sem_model("agenda") == ()


# Ida e volta do rascunho do model


@pytest.mark.parametrize(
    "crud, model",
    [
        (CrudSimples, Evento),
        (CrudComDetalheProprio, Evento),
        (CrudComColunas, Evento),
        (CrudDoTrecho, Trecho),
        (CrudDaNorma, NormaJuridica),
    ],
)
def test_rascunho_do_model_volta_igual_pelo_layout_parser(crud, model):
    rascunho = Montagem.conversor(crud).converter(model)
    origem = f"{model._meta.app_label}/{model._meta.model_name}_layout.yaml"

    assert Arquivo.do_model(rascunho.texto, model, origem) == rascunho.layout
    assert LeituraDoRascunho().layout(model, rascunho.texto, origem) == rascunho.layout


def test_rascunho_do_trecho_do_legado_real_e_o_arquivo_escrito_a_mao():
    # o Trecho foi o primeiro CRUD migrado, e o layout version 3 dele foi escrito à mão a
    # partir do CRUD do legado, que continua nas rotas (docs/specs/core/trecho.md).
    #
    # Este teste lê três conteúdos vivos: a chave Trecho de _templates/v2018/core/
    # layouts.yaml, o TrechoCrud do legado e _templates/v8/yamls/core/trecho_layout.yaml,
    # que é a configuração da tela em produção. Ele só vale enquanto esse arquivo for a
    # transcrição do legado. Quando o arquivo for revisado (coluna nova, função de
    # exibição, outra busca) ou o CRUD do legado do Trecho sair das rotas, o teste falha
    # sem que o conversor tenha mudado: remova-o. O que o conversor faz com o Trecho está
    # nos testes com o CrudDoTrecho e os layouts em memória.
    rascunho = ConversorDeModel.from_settings().converter(Trecho)
    escrito = Path(
        str(settings.PROJECT_DIR), "_templates/v8/yamls/core/trecho_layout.yaml"
    )

    assert rascunho.layout == Arquivo.do_model(
        escrito.read_text(encoding="utf-8"), Trecho, "core/trecho_layout.yaml"
    )


# Varredura real
#
# Converte todos os models de todos os apps que têm layouts.yaml no legado e estão
# instalados, para uma pasta do teste. Afirma o que é do conversor: todo arquivo gravado é
# aceito pelo LayoutParser do autocrud. O model que a conversão recusa sai com o erro
# relatado, e o app cujo layouts.yaml não pode ser lido, com o erro do pedido: os dois
# entram na contagem, e a varredura segue (o que garante isso está nos testes do serviço
# do lote, abaixo, e nos do command). As contagens ficam em contagem.txt, na pasta do
# teste, e saem na saída do pytest com -s.


@pytest.mark.slow
def test_varredura_real_de_todos_os_apps_com_layouts_yaml(tmp_path):
    legado = Path(str(settings.PROJECT_DIR), "_templates", "v2018")
    instalados = {config.label for config in apps.get_app_configs()}
    app_labels = sorted(
        pasta.name
        for pasta in legado.iterdir()
        if (pasta / "layouts.yaml").is_file() and pasta.name in instalados
    )
    conversao = ConversaoDeApp.from_settings(tmp_path / "rascunhos")

    resultados, ilegiveis = [], []
    for app_label in app_labels:
        try:
            resultados.append(conversao.executar(app_label))
        except ErroDeUso as erro:
            ilegiveis.append(f"{app_label}: {erro}")

    avisos = Counter()
    convertidos, com_erro = [], []
    for resultado in resultados:
        avisos.update(resultado.contagem())
        convertidos.extend(resultado.convertidos)
        com_erro.extend(resultado.com_erro)
    for do_model in convertidos:
        texto = do_model.arquivo.read_text(encoding="utf-8")
        nome = str(do_model.arquivo.relative_to(tmp_path / "rascunhos"))
        assert Arquivo.do_model(texto, do_model.model, nome) == do_model.rascunho.layout

    contagem = [
        f"apps: {len(app_labels)}",
        f"models convertidos: {len(convertidos)}",
        f"models com erro: {len(com_erro)}",
        *(f"  {r.model._meta.label}: {r.erro}" for r in com_erro),
        f"apps que não puderam ser lidos: {len(ilegiveis)}",
        *(f"  {ilegivel}" for ilegivel in ilegiveis),
        "avisos por categoria:",
        *(f"  {c.value}: {avisos[c]}" for c in Categoria if avisos[c]),
    ]
    (tmp_path / "contagem.txt").write_text("\n".join(contagem), encoding="utf-8")
    print("\n".join(contagem))
    assert app_labels and convertidos


# Serviço do lote: o layouts.yaml que não pode ser lido


class Lote:
    """A ``ConversaoDeApp`` do teste: a leitura do ``layouts.yaml`` injetada, as rotas do
    teste e a pasta de rascunhos do teste."""

    @staticmethod
    def com_leitura(leitura, tmp_path, *cruds):
        conversor = ConversorDeModel(
            leitor=LeitorDeLayoutLegado(leitura),
            localizador=LocalizadorDeCrudLegado(Rotas.de(*cruds)),
            adaptador=Montagem.adaptador(),
        )
        templates = tmp_path / "_templates"
        pasta = PastaDeRascunhos(
            tmp_path / "rascunhos", templates, templates / "v8" / "yamls"
        )
        return ConversaoDeApp(conversor, pasta)


@pytest.mark.parametrize(
    "leitura, motivo",
    [
        (LeituraQueFalha(yaml.YAMLError("mapa aberto")), "YAMLError: mapa aberto"),
        (
            LeituraEmMemoria({"agenda/layouts.yaml": ["Evento"]}),
            "ValueError: agenda/layouts.yaml: esperava um mapa de chaves, achou list",
        ),
    ],
)
def test_layouts_yaml_ilegivel_e_erro_do_pedido_sem_o_nome_do_model(
    tmp_path, leitura, motivo
):
    conversao = Lote.com_leitura(leitura, tmp_path, CrudSimples)

    with pytest.raises(LayoutIlegivel) as erro:
        conversao.executar("agenda")

    assert str(erro.value) == (
        f"agenda/layouts.yaml não pôde ser lido ({motivo}): nenhum model do app agenda "
        "foi convertido"
    )
    assert isinstance(erro.value, ErroDeUso)
    assert not (tmp_path / "rascunhos").exists()
    # com o nome do model, o erro é o relatado daquele model
    resultado = conversao.executar("agenda", "Evento")
    assert [r.erro.split(":")[0] for r in resultado.com_erro] == [motivo.split(":")[0]]


def test_app_sem_layouts_yaml_converte_os_models_com_crud_do_legado(tmp_path):
    leitura = LeituraQueFalha(TemplateDoesNotExist("agenda/layouts.yaml"))
    conversao = Lote.com_leitura(leitura, tmp_path, CrudSimples)

    resultado = conversao.executar("agenda")

    assert [r.model for r in resultado.resultados] == [Evento]
    assert resultado.com_erro == () and resultado.chaves_sem_model == ()
