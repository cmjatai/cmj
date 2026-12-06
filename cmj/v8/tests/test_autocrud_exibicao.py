"""Funções de exibição do legado no CRUD gerado do v8 (docs/specs/crud/telas-v8.md)."""

import datetime
from textwrap import dedent

import pytest
from django.template.loader import render_to_string
from django.urls import reverse, set_urlconf
from django.utils.safestring import SafeData, mark_safe
from model_bakery import baker

from autocrud.autocrud import AutoCrudConstructor, customize_crud
from autocrud.layouts import Cell
from autocrud.values import ValuePresenter
from cmj.core.models import Bairro, Cep, Logradouro, Municipio, Trecho
from cmj.v8.autocrud_exibicao import (
    ExibicaoDoLegadoMixin,
    LinkDoRegistro,
    TextoEmMarkdown,
)
from cmj.v8.services import s_portal
from cmj.v8.tests.conftest import cliente_http, html_de
from cmj.v8.tests.test_autocrud import RotasDeTeste, TemplatesComLayouts
from sapl.materia.models import Anexada, MateriaLegislativa
from sapl.sanitize import sanitize_html

pytestmark = pytest.mark.django_db

HOSTIL = "<script>alert(1)</script>"
HOSTIL_ESCAPADO = "&lt;script&gt;alert(1)&lt;/script&gt;"

LAYOUT_DO_TRECHO = dedent("""
    Trecho:
      version: 3
      ListView:
        tabela:
        - lado
        - bairro|fk_urlize_for_detail
      DetailView:
        12:
          Trecho:
            12:
            - bairro|fk_urlize_for_detail municipio|fk_urlize_for_detail
            - logradouro|fk_urlize_for_detail
            - cep|m2m_urlize_for_detail
    """).lstrip("\n")


LAYOUT_DO_BAIRRO = dedent("""
    Bairro:
      version: 3
      ListView:
        tabela:
        - nome
      DetailView:
        12:
          Bairro:
            12:
            - nome
            - outros_nomes|markdown
    """).lstrip("\n")

# o que a política do sanitizador tem de tirar: script, estilo, evento e endereço javascript
MARKDOWN_HOSTIL = dedent("""
    # Equipe

    * **Fulano** <script>alert(1)</script>
    * [fora](javascript:alert(1)) e [dentro](https://exemplo.leg.br)

    <p onclick="alert(1)">parágrafo</p>
    """).strip()
MARKDOWN_HOSTIL_LIMPO = (
    "<h1>Equipe</h1>\n<ul>\n<li><strong>Fulano</strong> </li>\n"
    '<li><a rel="noopener noreferrer">fora</a> e '
    '<a href="https://exemplo.leg.br" rel="noopener noreferrer">dentro</a></li>\n'
    "</ul>\n<p>parágrafo</p>"
)


class Conteiner(ExibicaoDoLegadoMixin):
    """Contêiner só com as funções de exibição, como o ``ValuePresenter`` o recebe."""


class SemEndereco(LinkDoRegistro):
    """Link que nunca acha a tela de detalhe."""

    def endereco(self, registro):
        return ""


class Cenario:
    """Registros dos testes."""

    @staticmethod
    def trecho(bairro=None, municipio="Jataí", **campos):
        return Trecho.objects.create(
            bairro=bairro,
            municipio=Municipio.objects.create(nome=municipio, uf="GO", regiao="CO"),
            lado="AL",
            **campos,
        )

    @staticmethod
    def bairro(nome="Centro", codigo=1):
        return Bairro.objects.create(nome=nome, codigo=codigo)

    @staticmethod
    def valor(obj, celula):
        nome, funcao = celula.split("|")
        return ValuePresenter(Conteiner()).value(obj, Cell(name=nome, display=funcao))

    @staticmethod
    def desenhado(valor):
        return render_to_string(
            "v8/partials/autocrud/valor.html", {"valor": valor}
        ).strip()


@pytest.fixture
def registro(monkeypatch):
    monkeypatch.setattr(AutoCrudConstructor, "_built_sets", {})
    return AutoCrudConstructor


@pytest.fixture
def rotas(settings, registro):
    TemplatesComLayouts(settings)
    montador = RotasDeTeste(settings)
    yield montador
    montador.desmontar()


@pytest.fixture
def portal_v8():
    """As rotas do portal com o v8 ligado, como o ``PortalV8Middleware`` as escolhe para a
    requisição; o registro dos CRUDs é o real."""
    set_urlconf(s_portal.URLCONF_RAIZ)
    yield
    set_urlconf(None)


# Endereço do detalhe


@pytest.mark.spec("CRUD-TEL-022")
def test_link_do_registro_pela_rota_do_legado_ou_vazio():
    link = LinkDoRegistro()
    centro = Cenario.bairro()
    municipio = Municipio.objects.create(nome="Jataí", uf="GO", regiao="CO")

    assert link.endereco(centro) == reverse("cmj.core:bairro_detail", args=(centro.pk,))
    assert link.endereco(centro) == f"/sistema/core/bairro/{centro.pk}"
    # model sem tela de detalhe, registro que ainda não foi gravado e o que não é registro
    assert link.endereco(municipio) == ""
    assert link.endereco(Bairro(nome="Novo", codigo=2)) == ""
    assert link.endereco("texto") == ""
    assert link.endereco(None) == ""


@pytest.mark.spec("CRUD-TEL-022")
def test_link_do_registro_prefere_a_rota_do_crud_gerado(registro, rotas):
    centro = Cenario.bairro()
    trecho = Cenario.trecho(centro)
    link = LinkDoRegistro()

    registro.build_class([Bairro, Trecho])
    rotas.montar("core")
    assert link.endereco(centro) == f"/t/core/bairro/{centro.pk}"
    assert link.endereco(trecho) == f"/t/core/trecho/{trecho.pk}"

    # CRUD gerado sem a tela de detalhe: a do legado
    @customize_crud(Bairro)
    class _Bairro:
        DetailView = None

    rotas.montar("core")
    assert link.endereco(centro) == f"/sistema/core/bairro/{centro.pk}"
    assert link.endereco(trecho) == f"/t/core/trecho/{trecho.pk}"


@pytest.mark.spec("CRUD-TEL-022")
def test_link_do_registro_com_crud_gerado_fora_das_rotas_em_uso(registro, rotas):
    centro = Cenario.bairro()
    registro.build_class([Bairro])

    # registrado, mas as rotas do app não foram montadas: a do legado
    rotas.montar()
    assert LinkDoRegistro().endereco(centro) == f"/sistema/core/bairro/{centro.pk}"


@pytest.mark.spec("CRUD-TEL-022")
def test_link_do_registro_nas_rotas_reais_do_v8(portal_v8):
    # trava a convenção de nomes do cmj/v8/urls_raiz.py: autocrud:<app_label>:<rota>
    centro = Cenario.bairro()
    trecho = Cenario.trecho(centro)
    link = LinkDoRegistro()

    assert link.rota_do_crud_gerado(Trecho) == "autocrud:core:trecho_detail"
    assert link.endereco(trecho) == f"/admin/core/trecho/{trecho.pk}"
    # model que só tem o CRUD do legado
    assert link.endereco(centro) == f"/sistema/core/bairro/{centro.pk}"

    # sem a troca de portal, as telas do CRUD gerado não respondem: a do legado
    set_urlconf(None)
    assert link.endereco(trecho) == f"/sistema/core/trecho/{trecho.pk}"


# Registro relacionado


@pytest.mark.spec("CRUD-TEL-022", "CRUD-TEL-042")
def test_fk_com_rota_do_legado_e_link_com_o_texto_escapado(monkeypatch):
    hostil = Cenario.bairro(HOSTIL)
    trecho = Cenario.trecho(hostil)
    esperado = f'<a href="/sistema/core/bairro/{hostil.pk}">{HOSTIL_ESCAPADO}</a>'

    saida = Conteiner().exibir_fk_urlize_for_detail(trecho, "bairro")
    assert isinstance(saida, SafeData)
    assert saida == esperado

    valor = Cenario.valor(trecho, "bairro|fk_urlize_for_detail")
    assert valor.kind == "html"
    assert valor.label == "Bairro"
    assert Cenario.desenhado(valor) == esperado

    # nem o __str__ que se diz seguro passa sem escape
    monkeypatch.setattr(Bairro, "__str__", lambda self: mark_safe(self.nome))
    assert isinstance(str(hostil), SafeData)
    assert Conteiner().exibir_fk_urlize_for_detail(trecho, "bairro") == esperado


@pytest.mark.spec("CRUD-TEL-022")
def test_fk_sem_valor_e_celula_vazia():
    trecho = Cenario.trecho()

    saida = Conteiner().exibir_fk_urlize_for_detail(trecho, "bairro")
    assert saida == "" and not isinstance(saida, SafeData)
    assert Cenario.valor(trecho, "bairro|fk_urlize_for_detail").is_empty
    # nome que o registro não tem
    assert Cenario.valor(trecho, "inexistente|fk_urlize_for_detail").is_empty


@pytest.mark.spec("CRUD-TEL-022", "CRUD-TEL-042")
def test_fk_sem_rota_e_so_o_texto_escapado_na_tela(monkeypatch):
    trecho = Cenario.trecho(municipio=HOSTIL)
    texto = str(trecho.municipio)
    assert HOSTIL in texto

    saida = Conteiner().exibir_fk_urlize_for_detail(trecho, "municipio")
    assert saida == texto and not isinstance(saida, SafeData)

    valor = Cenario.valor(trecho, "municipio|fk_urlize_for_detail")
    assert valor.kind == "text"
    desenhado = Cenario.desenhado(valor)
    assert HOSTIL_ESCAPADO in desenhado
    assert "<" not in desenhado

    # o __str__ que se diz seguro continua texto, e não marcação
    monkeypatch.setattr(Municipio, "__str__", lambda self: mark_safe(self.nome))
    saida = Conteiner().exibir_fk_urlize_for_detail(trecho, "municipio")
    assert saida == HOSTIL and not isinstance(saida, SafeData)


@pytest.mark.spec("CRUD-TEL-022")
def test_fk_com_relacao_multipla_ou_metodo_e_celula_vazia():
    centro = Cenario.bairro()
    trecho = Cenario.trecho(centro)
    trecho.cep.add(Cep.objects.create(numero="75800-000"))

    # o manager e o método não saem pelo nome interno deles
    for obj, nome in (
        (centro, "trechos_set"),
        (trecho, "cep"),
        (trecho, "get_lado_display"),
    ):
        assert Conteiner().exibir_fk_urlize_for_detail(obj, nome) == "", nome
        assert Cenario.valor(obj, f"{nome}|fk_urlize_for_detail").is_empty, nome


# Relação múltipla


@pytest.mark.spec("CRUD-TEL-022", "CRUD-TEL-042")
def test_m2m_lista_um_link_por_item_com_o_texto_escapado():
    trecho = Cenario.trecho()
    hostil = Cep.objects.create(numero="<b>1</b>")
    comum = Cep.objects.create(numero="75800-000")
    trecho.cep.add(hostil, comum)

    saida = Conteiner().exibir_m2m_urlize_for_detail(trecho, "cep")
    assert isinstance(saida, SafeData)
    itens = sorted(
        [
            f'<li><a href="/sistema/core/cep/{comum.pk}">75800-000</a></li>',
            f'<li><a href="/sistema/core/cep/{hostil.pk}">&lt;b&gt;1&lt;/b&gt;</a></li>',
        ],
        key=saida.index,
    )
    assert saida == f"<ul>{''.join(itens)}</ul>"
    assert Cenario.valor(trecho, "cep|m2m_urlize_for_detail").kind == "html"


@pytest.mark.spec("CRUD-TEL-022")
def test_m2m_sem_itens_e_celula_vazia():
    trecho = Cenario.trecho()

    saida = Conteiner().exibir_m2m_urlize_for_detail(trecho, "cep")
    assert saida == "" and not isinstance(saida, SafeData)
    assert Cenario.valor(trecho, "cep|m2m_urlize_for_detail").is_empty
    # nome que não é relação múltipla, ou que o registro não tem
    assert Cenario.valor(trecho, "municipio|m2m_urlize_for_detail").is_empty
    assert Cenario.valor(trecho, "inexistente|m2m_urlize_for_detail").is_empty


@pytest.mark.spec("CRUD-TEL-022", "CRUD-TEL-042")
def test_m2m_sem_rota_e_item_so_com_o_texto_escapado():
    class SemLink(Conteiner):
        link_do_registro = SemEndereco()

    trecho = Cenario.trecho()
    trecho.cep.add(Cep.objects.create(numero="<b>1</b>"))

    saida = SemLink().exibir_m2m_urlize_for_detail(trecho, "cep")
    assert isinstance(saida, SafeData)
    assert saida == "<ul><li>&lt;b&gt;1&lt;/b&gt;</li></ul>"


@pytest.mark.spec("CRUD-TEL-022")
def test_m2m_por_caminho_mostra_o_campo_de_cada_item(django_assert_num_queries):
    centro = Cenario.bairro()
    rua = Logradouro.objects.create(nome="Rua <A>")
    avenida = Logradouro.objects.create(nome="Avenida B")
    Cenario.trecho(centro, logradouro=rua)
    Cenario.trecho(centro, logradouro=avenida)
    # item sem o campo preenchido não entra
    Cenario.trecho(centro)

    with django_assert_num_queries(1):
        saida = Conteiner().exibir_m2m_urlize_for_detail(
            centro, "trechos_set__logradouro"
        )
    assert f'<a href="/sistema/core/logradouro/{rua.pk}">Rua &lt;A&gt;</a>' in saida
    assert f'<a href="/sistema/core/logradouro/{avenida.pk}">Avenida B</a>' in saida
    assert saida.count("<li>") == 2

    # todos os itens são o próprio registro: nada a mostrar
    assert Conteiner().exibir_m2m_urlize_for_detail(centro, "trechos_set__bairro") == ""


@pytest.mark.spec("CRUD-TEL-022")
def test_m2m_por_caminho_ate_relacao_multipla_ou_metodo_e_celula_vazia():
    centro = Cenario.bairro()
    trecho = Cenario.trecho(centro)
    trecho.cep.add(Cep.objects.create(numero="75800-000"))

    # o campo de cada item é outra relação múltipla, ou um método: nada a mostrar
    for nome in ("trechos_set__cep", "trechos_set__get_lado_display"):
        assert Conteiner().exibir_m2m_urlize_for_detail(centro, nome) == "", nome
        assert Cenario.valor(centro, f"{nome}|m2m_urlize_for_detail").is_empty, nome


@pytest.mark.spec("CRUD-TEL-022")
def test_m2m_pula_o_proprio_registro():
    # a célula do legado: materia_anexada_set__materia_principal (MateriaLegislativa)
    materia = baker.make(MateriaLegislativa, numero=1, ano=2030)
    principal = baker.make(MateriaLegislativa, numero=2, ano=2030)
    hoje = datetime.date(2030, 1, 2)
    for de in (principal, materia):
        Anexada.objects.create(
            materia_principal=de, materia_anexada=materia, data_anexacao=hoje
        )

    saida = Conteiner().exibir_m2m_urlize_for_detail(
        materia, "materia_anexada_set__materia_principal"
    )
    assert saida.count("<li>") == 1
    assert f'<a href="/materia/{principal.pk}">' in saida
    assert f'href="/materia/{materia.pk}"' not in saida

    valor = Cenario.valor(
        materia, "materia_anexada_set__materia_principal|m2m_urlize_for_detail"
    )
    assert valor.kind == "html"
    assert valor.label == "Matéria Principal"


# Markdown


@pytest.mark.spec("CRUD-TEL-022", "CRUD-TEL-042")
def test_markdown_vira_marcacao_sem_o_que_a_politica_nao_permite():
    # sem gravar: o sinal que limpa o texto na gravação não pegou o que já estava no banco
    bairro = Bairro(nome="Centro", outros_nomes=MARKDOWN_HOSTIL)

    saida = Conteiner().exibir_markdown(bairro, "outros_nomes")
    assert isinstance(saida, SafeData)
    assert saida == MARKDOWN_HOSTIL_LIMPO

    valor = Cenario.valor(bairro, "outros_nomes|markdown")
    assert valor.kind == "html"
    assert valor.label == "Outros Nomes"
    desenhado = Cenario.desenhado(valor)
    assert desenhado == MARKDOWN_HOSTIL_LIMPO
    for proibido in ("<script", "alert(1)", "onclick", "javascript:"):
        assert proibido not in desenhado, proibido


@pytest.mark.spec("CRUD-TEL-022", "CRUD-TEL-042")
def test_markdown_entre_marcas_converte_o_trecho_e_sanitiza_o_html_de_fora():
    texto = (
        "<style>.equipe h2 { margin: 0 }</style>"
        '<div class="equipe" onmouseover="alert(1)">[[[[\n## Gabinete\n\n* Fulano\n]]]]'
        "<script>alert(1)</script></div>"
    )
    bairro = Bairro(nome="Centro", outros_nomes=texto)

    saida = Conteiner().exibir_markdown(bairro, "outros_nomes")
    assert isinstance(saida, SafeData)
    # o html de fora das marcas fica, sem o estilo, o evento e o script
    assert saida == (
        '<div class="equipe"><h2>Gabinete</h2>\n<ul>\n<li>Fulano</li>\n</ul></div>'
    )
    # o que está fora das marcas não é lido como markdown
    fora = Bairro(outros_nomes="# fora [[[[**dentro**]]]]")
    assert Conteiner().exibir_markdown(fora, "outros_nomes") == (
        "# fora <p><strong>dentro</strong></p>"
    )


@pytest.mark.spec("CRUD-TEL-042")
def test_markdown_tira_o_script_que_a_gravacao_decodifica():
    # o sinal de gravação tira as tags do texto e decodifica as entidades: o que foi
    # digitado como entidade fica guardado como tag
    bairro = Bairro.objects.create(
        nome="Centro", outros_nomes="&lt;script&gt;alert(1)&lt;/script&gt; **a**"
    )
    bairro.refresh_from_db()
    assert bairro.outros_nomes == "<script>alert(1)</script> **a**"

    saida = Conteiner().exibir_markdown(bairro, "outros_nomes")
    assert saida.strip() == "<p><strong>a</strong></p>"
    assert "script" not in saida and "alert" not in saida


@pytest.mark.spec("CRUD-TEL-022", "CRUD-TEL-042")
def test_markdown_sem_valor_ou_sem_nada_que_passe_e_celula_vazia():
    for texto in ("", "   ", "<script>alert(1)</script>", "[[[[]]]]"):
        bairro = Bairro(nome="Centro", outros_nomes=texto)
        saida = Conteiner().exibir_markdown(bairro, "outros_nomes")
        assert saida == "" and not isinstance(saida, SafeData), texto
        assert Cenario.valor(bairro, "outros_nomes|markdown").is_empty, texto

    centro = Cenario.bairro()
    # nome que o registro não tem, relação múltipla e método
    for nome in ("inexistente", "trechos_set", "__str__"):
        assert Conteiner().exibir_markdown(centro, nome) == "", nome
        assert Cenario.valor(centro, f"{nome}|markdown").is_empty, nome


@pytest.mark.spec("CRUD-TEL-042")
def test_markdown_so_sai_pelo_sanitizador_com_a_politica_rich():
    chamadas = []

    def conversor(trecho, extensions):
        chamadas.append(("conversor", trecho, tuple(extensions)))
        return f"<convertido>{trecho}</convertido>"

    def sanitizador(html, rich=False):
        chamadas.append(("sanitizador", html, rich))
        return "<b>limpo</b>"

    texto = TextoEmMarkdown(conversor=conversor, sanitizador=sanitizador)

    # a saída é só o que o sanitizador devolve, e ele recebe tudo: o html de fora e o trecho
    saida = texto.marcacao("<i>antes</i>[[[[*meio*]]]]<i>depois</i>")
    assert saida == "<b>limpo</b>" and isinstance(saida, SafeData)
    assert chamadas == [
        ("conversor", "*meio*", TextoEmMarkdown.EXTENSOES),
        (
            "sanitizador",
            "<i>antes</i><convertido>*meio*</convertido><i>depois</i>",
            True,
        ),
    ]
    # o padrão é o sanitizador do projeto, e não um conversor solto
    assert TextoEmMarkdown().sanitizador is sanitize_html
    assert Conteiner.texto_em_markdown.sanitizador is sanitize_html


# Pelo caminho real: contêiner do CRUD gerado, layout e tela


@pytest.mark.spec("CRUD-TEL-022", "CRUD-TEL-042")
def test_celula_markdown_na_tela_do_crud_gerado(
    registro, rotas, settings, superusuario
):
    bairro = Bairro.objects.create(nome="Centro")
    # direto no banco, como o texto gravado antes de o sinal de gravação existir
    Bairro.objects.filter(pk=bairro.pk).update(outros_nomes=MARKDOWN_HOSTIL)
    TemplatesComLayouts(settings, {"yamls/core/bairro_layout.yaml": LAYOUT_DO_BAIRRO})
    registro.build_class([Bairro])

    @customize_crud(Bairro)
    class _Bairro(ExibicaoDoLegadoMixin):
        pass

    rotas.montar("core")
    detalhe = cliente_http(superusuario).get(f"/t/core/bairro/{bairro.pk}")
    assert detalhe.status_code == 200
    valores = {
        celula.name: celula.bound for celula in detalhe.context["detail_values"].cells()
    }
    assert valores["outros_nomes"].kind == "html"
    assert valores["outros_nomes"].text == MARKDOWN_HOSTIL_LIMPO
    html = html_de(detalhe)
    assert f"<dd>{MARKDOWN_HOSTIL_LIMPO}</dd>" in html
    for proibido in ("<script>alert(1)", "onclick", "javascript:"):
        assert proibido not in html, proibido


@pytest.mark.spec("CRUD-TEL-022", "CRUD-TEL-042")
def test_celulas_do_legado_na_tela_do_crud_gerado(
    registro, rotas, settings, superusuario
):
    hostil = Cenario.bairro(HOSTIL)
    cep = Cep.objects.create(numero="75800-000")
    trecho = Cenario.trecho(hostil)
    trecho.cep.add(cep)
    TemplatesComLayouts(settings, {"yamls/core/trecho_layout.yaml": LAYOUT_DO_TRECHO})
    registro.build_class([Trecho])

    @customize_crud(Trecho)
    class _Trecho(ExibicaoDoLegadoMixin):
        pass

    # com o mixin, as funções que o layout cita existem: as rotas montam
    rotas.montar("core")
    cliente = cliente_http(superusuario)
    link = f'<a href="/sistema/core/bairro/{hostil.pk}">{HOSTIL_ESCAPADO}</a>'

    detalhe = cliente.get(f"/t/core/trecho/{trecho.pk}")
    assert detalhe.status_code == 200
    valores = {
        celula.name: celula.bound for celula in detalhe.context["detail_values"].cells()
    }
    assert valores["bairro"].kind == "html" and valores["bairro"].text == link
    assert valores["bairro"].label == "Bairro"
    assert valores["municipio"].kind == "text"
    assert valores["logradouro"].kind == "empty"
    assert valores["cep"].kind == "html"
    html = html_de(detalhe)
    assert f"<dd>{link}</dd>" in html
    assert (
        f'<dd><ul><li><a href="/sistema/core/cep/{cep.pk}">75800-000</a></li></ul></dd>'
        in html
    )
    assert HOSTIL not in html

    lista = html_de(cliente.get("/t/core/trecho"))
    assert link in lista
    assert HOSTIL not in lista
