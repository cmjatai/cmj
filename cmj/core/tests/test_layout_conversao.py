"""Conversão dos layouts do legado (versões 1 e 2) para a version 3 do CRUD gerado
(cmj/core/services/s_layout_conversao.py; formato em docs/specs/crud/layout.md)."""

from textwrap import dedent

import pytest
import yaml
from django.core.exceptions import ImproperlyConfigured
from django.template import TemplateDoesNotExist, engines
from django.utils import translation

from autocrud.layouts import (
    Cell,
    Column,
    Diagram,
    Fieldset,
    Group,
    LayoutParser,
    LayoutPath,
    ListLayout,
    ModelLayout,
    Row,
    Table,
    UniqueKeyLoader,
)
from cmj.core.services.s_layout_conversao import (
    ConversorDeLayout,
    EscritorDeLayout,
    LeitorDeLayoutLegado,
    RelatorioDeConversao,
)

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
