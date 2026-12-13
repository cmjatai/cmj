import pytest
from django.db.models.signals import pre_save
from django.template import Context, Template
from django.urls import reverse
from model_bakery import baker

from cmj.sigad.models import CLASSE_TEMPLATES_CHOICE, Classe, Documento
from sapl.compilacao.forms import TipoDispositivoForm
from sapl.compilacao.models import TipoDispositivo, TipoTextoArticulado
from sapl.crispy_layout_mixin import CrispyLayoutFormMixin, get_field_display
from sapl.lexml.models import LexmlProvedor
from sapl.parlamentares.models import Parlamentar
from sapl.protocoloadm.models import TramitacaoAdministrativo
from sapl.sanitize import (
    EMBED_POLICY,
    EMBED_TEXT_FIELDS,
    html_fragment_is_balanced,
    sanitize_field,
    sanitize_html,
    sanitize_scope,
)
from sapl.sessao.models import ExpedienteSessao


@pytest.mark.django_db
def test_plain_remove_marcacao_e_preserva_texto():
    assert sanitize_html("<script>alert(1)</script>Ciente") == "Ciente"
    assert sanitize_html("Encaminhado <b>ao</b> setor") == "Encaminhado ao setor"
    assert sanitize_html("<img src=x onerror=alert(1)>") == ""
    assert sanitize_html("<div>a</div><div>b</div>") == "ab"


@pytest.mark.django_db
def test_plain_guarda_texto_puro_sem_escape():
    """O escape é da renderização; gravado escapado, apareceria &amp; na tela."""
    assert sanitize_html("Valor < 10 & prazo > 5") == "Valor < 10 & prazo > 5"
    assert sanitize_html("ALFA &amp; BETA") == "ALFA & BETA"


@pytest.mark.django_db
def test_plain_preserva_quebras_de_linha():
    # get_field_display converte \n em <br/> depois de sanitizar
    assert sanitize_html("linha1\nlinha2") == "linha1\nlinha2"


@pytest.mark.django_db
def test_valores_vazios_atravessam():
    assert sanitize_html("") == ""
    assert sanitize_html(None) is None
    assert sanitize_html("", rich=True) == ""


@pytest.mark.django_db
@pytest.mark.parametrize(
    "valor",
    [
        "<script>alert(1)</script>Ciente",
        "Valor < 10 & prazo > 5",
        'Encaminhado <b>ao</b> <a href="https://x">setor</a>',
        "texto &amp; cia",
    ],
)
def test_plain_e_idempotente(valor):
    """Salvar de novo um registro já sanitizado não altera o texto."""
    uma_vez = sanitize_html(valor)
    assert sanitize_html(uma_vez) == uma_vez


@pytest.mark.django_db
@pytest.mark.parametrize(
    "valor",
    [
        '<a href="https://camara.gov.br" target="_blank">Portal</a>',
        '<p style="text-align: center;">centro</p>',
        '<table><tr><td colspan="2">c</td></tr></table>',
        "<script>alert(1)</script><b>ok</b>",
    ],
)
def test_rich_e_idempotente(valor):
    uma_vez = sanitize_html(valor, rich=True)
    assert sanitize_html(uma_vez, rich=True) == uma_vez


@pytest.mark.django_db
def test_rich_preserva_links():
    saida = sanitize_html(
        '<a href="https://camara.gov.br" target="_blank">Portal</a>', rich=True
    )
    assert 'href="https://camara.gov.br"' in saida
    assert 'target="_blank"' in saida
    assert 'rel="noopener noreferrer"' in saida
    assert ">Portal</a>" in saida

    assert 'href="/materia/123"' in sanitize_html(
        '<a href="/materia/123">Matéria</a>', rich=True
    )
    assert 'href="mailto:a@b.c"' in sanitize_html(
        '<a href="mailto:a@b.c">mail</a>', rich=True
    )


@pytest.mark.django_db
def test_rich_remove_href_perigosa_mas_mantem_o_texto():
    saida = sanitize_html('<a href="javascript:alert(1)">clique</a>', rich=True)
    assert "javascript" not in saida
    assert "clique" in saida


@pytest.mark.django_db
def test_rich_remove_script_e_manipuladores_de_evento():
    saida = sanitize_html("<script>alert(1)</script><b>ok</b>", rich=True)
    assert saida == "<b>ok</b>"

    assert "onclick" not in sanitize_html(
        '<a href="#" onclick="steal()">x</a>', rich=True
    )
    assert "onerror" not in sanitize_html('<img src="x" onerror="alert(1)">', rich=True)


@pytest.mark.django_db
def test_rich_preserva_formatacao_do_tinymce():
    """Protege contra regressão visual no conteúdo já cadastrado."""
    assert 'style="text-align: center;"' in sanitize_html(
        '<p style="text-align: center;">centro</p>', rich=True
    )

    saida = sanitize_html('<table><tr><td colspan="2">c</td></tr></table>', rich=True)
    assert "<table>" in saida and 'colspan="2"' in saida

    assert (
        sanitize_html("<ul><li>a</li><li>b</li></ul>", rich=True)
        == "<ul><li>a</li><li>b</li></ul>"
    )


@pytest.mark.django_db
def test_sanitize_scope():
    assert sanitize_scope(TramitacaoAdministrativo, "texto") == "plain"
    assert sanitize_scope(ExpedienteSessao, "conteudo") == "rich"
    # assert sanitize_scope(LexmlProvedor, "xml") == "exempt"
    assert sanitize_scope(TipoTextoArticulado, "rodape_global") == "exempt"
    assert sanitize_scope(Parlamentar, "biografia") == "rich"


@pytest.mark.django_db
def test_sanitize_field_respeita_isencao():
    xml = '<xml><a href="javascript:x">y</a></xml>'
    assert sanitize_field(LexmlProvedor, "xml", xml) == xml


@pytest.mark.django_db
def test_pre_save_sanitiza_campo_simples():
    t = baker.make(
        TramitacaoAdministrativo, texto="<script>alert(1)</script>Ciente <b>ok</b>"
    )
    t.refresh_from_db()
    assert t.texto == "Ciente ok"


@pytest.mark.django_db
def test_pre_save_sanitiza_campo_rico_preservando_html():
    e = baker.make(
        ExpedienteSessao,
        conteudo="<b>x</b><script>alert(1)</script>"
        '<a href="https://a.b" target="_blank">l</a>',
    )
    e.refresh_from_db()
    assert "<script>" not in e.conteudo
    assert "<b>x</b>" in e.conteudo
    assert 'href="https://a.b"' in e.conteudo


@pytest.mark.django_db
def test_pre_save_nao_toca_modelo_isento():
    xml = "<xml>a &amp; b <script>x</script></xml>"
    p = baker.make(LexmlProvedor, xml=xml)
    p.refresh_from_db()
    assert p.xml == xml


@pytest.mark.django_db
def test_get_field_display_nao_devolve_script():
    t = TramitacaoAdministrativo(texto="<script>alert(1)</script>Ciente")
    __, display = get_field_display(t, "texto")
    assert "<script>" not in display
    assert "Ciente" in display


@pytest.mark.django_db
def test_get_field_display_protege_linha_legada():
    """Linhas gravadas antes do pre_save não passam pela camada de entrada."""
    t = baker.make(TramitacaoAdministrativo, texto="ok")
    TramitacaoAdministrativo.objects.filter(pk=t.pk).update(
        texto="<script>alert(1)</script>legado"
    )
    t.refresh_from_db()
    assert t.texto == "<script>alert(1)</script>legado"

    __, display = get_field_display(t, "texto")
    assert "<script>" not in display


@pytest.mark.django_db
def test_pre_save_ignora_raw():
    """loaddata (inclusive em migrations) grava o objeto literalmente."""
    t = TramitacaoAdministrativo(texto="<b>fixture</b>")
    pre_save.send(sender=TramitacaoAdministrativo, instance=t, raw=True)
    assert t.texto == "<b>fixture</b>"


@pytest.mark.django_db
def test_get_field_display_escapa_texto_puro_uma_unica_vez():
    t = TramitacaoAdministrativo(texto="ALFA & BETA < 30")
    __, display = get_field_display(t, "texto")
    assert "ALFA &amp; BETA &lt; 30" in display
    assert "&amp;amp;" not in display


@pytest.mark.django_db
def test_get_field_display_escapa_campo_isento():
    p = LexmlProvedor(xml="<xml><script>x</script></xml>")
    __, display = get_field_display(p, "xml")
    assert "<script>" not in display
    assert "&lt;xml&gt;" in display


@pytest.mark.django_db
def test_striptags_apos_sanitize_nao_escapa_duas_vezes():
    """Blocos da ata: texto puro, sem entidades escapadas de novo."""
    t = Template("{% load common_tags %}{{ v|sanitize|striptags }}")
    saida = t.render(
        Context(
            {
                "v": "<p>Ofício&nbsp;12 lido &amp; arquivado</p>"
                "<script>alert(1)</script><img src=x onerror=alert(1)>"
            }
        )
    )
    assert saida == "Ofício&nbsp;12 lido &amp; arquivado"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "valor, esperado",
    [
        ("<br>", True),
        ("<br/>", True),
        ('<div class="titulo">Justificativa</div>', True),
        ("Art. ", True),
        ('<span class="x">', False),
        ("</span>", False),
        ("<b><i>x</b></i>", False),
    ],
)
def test_html_fragment_is_balanced(valor, esperado):
    assert html_fragment_is_balanced(valor) is esperado


@pytest.mark.django_db
def test_tipo_dispositivo_form_rejeita_fragmento_desbalanceado():
    td = baker.make(TipoDispositivo)
    dados = {f: getattr(td, f) or "" for f in TipoDispositivoForm.Meta.fields}
    dados["rotulo_prefixo_html"] = '<span class="rotulo">'
    dados["rotulo_sufixo_html"] = "</span>"
    form = TipoDispositivoForm(data=dados, instance=td)
    assert not form.is_valid()
    assert "rotulo_prefixo_html" in form.errors
    assert "rotulo_sufixo_html" in form.errors

    dados["rotulo_prefixo_html"] = "<br/>"
    dados["rotulo_sufixo_html"] = ""
    form = TipoDispositivoForm(data=dados, instance=td)
    assert "rotulo_prefixo_html" not in form.errors


IFRAME_YOUTUBE = (
    '<iframe width="560" height="315"'
    'src="https://www.youtube.com/embed/abcDEF12345" '
    'frameborder="0" '
    'allow="autoplay; encrypted-media" allowfullscreen '
    'referrerpolicy="strict-origin-when-cross-origin">'
    "</iframe>"
)

IFRAME_SOUNDCLOUD = (
    '<iframe width="100%" height="166" scrolling="no" frameborder="no" '
    'src="https://w.soundcloud.com/player/?url=https%3A//api.soundcloud.com/'
    'tracks/1&amp;color=%23ff5500"></iframe>'
)


def _parte(tipo, texto):
    return Documento(tipo=tipo, texto=texto)


@pytest.mark.django_db
def test_tipos_das_partes_de_incorporacao_sao_os_do_cms():
    """O módulo de saneamento não importa models: os números são conferidos aqui."""
    __, tipos = EMBED_TEXT_FIELDS["sigad.Documento"]["texto"]
    assert tipos == {Documento.TPD_VIDEO, Documento.TPD_AUDIO}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "tipo, texto, src",
    [
        (
            Documento.TPD_VIDEO,
            IFRAME_YOUTUBE,
            'src="https://www.youtube.com/embed/abcDEF12345"',
        ),
        (
            Documento.TPD_VIDEO,
            '<iframe src="https://www.youtube-nocookie.com/embed/abcDEF12345">'
            "</iframe>",
            'src="https://www.youtube-nocookie.com/embed/abcDEF12345"',
        ),
        (Documento.TPD_AUDIO, IFRAME_SOUNDCLOUD, 'src="https://w.soundcloud.com/'),
    ],
)
def test_pre_save_mantem_o_player_na_parte_de_video_e_de_audio(tipo, texto, src):
    parte = _parte(tipo, texto)
    pre_save.send(sender=Documento, instance=parte)
    assert parte.texto.startswith("<iframe ")
    assert parte.texto.endswith("></iframe>")
    assert src in parte.texto


@pytest.mark.django_db
def test_player_mantem_os_atributos_da_incorporacao():
    parte = _parte(Documento.TPD_VIDEO, IFRAME_YOUTUBE)
    pre_save.send(sender=Documento, instance=parte)
    for trecho in (
        'width="560"',
        'height="315"',
        'frameborder="0"',
        'allow="autoplay; encrypted-media"',
        "allowfullscreen",
        'referrerpolicy="strict-origin-when-cross-origin"',
    ):
        assert trecho in parte.texto


@pytest.mark.django_db
@pytest.mark.parametrize(
    "tipo",
    [
        Documento.TPD_TEXTO,
        Documento.TD_NEWS,
        Documento.TPD_CONTAINER_SIMPLES,
        Documento.TPD_IMAGE,
    ],
)
def test_pre_save_so_aceita_o_player_em_parte_de_video_e_de_audio(tipo):
    parte = _parte(tipo, "<p>antes</p>" + IFRAME_YOUTUBE)
    pre_save.send(sender=Documento, instance=parte)
    assert parte.texto == "<p>antes</p>"


@pytest.mark.django_db
def test_player_so_e_aceito_no_campo_de_texto():
    parte = Documento(tipo=Documento.TPD_VIDEO, descricao="ok" + IFRAME_YOUTUBE)
    pre_save.send(sender=Documento, instance=parte)
    assert parte.descricao == "ok"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "src",
    [
        "https://www.facebook.com/plugins/video.php?href=x",
        "https://www.google.com/maps/embed?pb=!1m18",
        "https://docs.google.com/forms/d/e/abc/viewform?embedded=true",
        "https://exemplo.invalid/player/aovivo/827",
        "http://exemplo.invalid/v",
        "//www.youtube.com/embed/abcDEF12345",
    ],
)
def test_iframe_de_qualquer_origem_e_aceito(src):
    parte = _parte(
        Documento.TPD_VIDEO, '<iframe src="{}" width="560"></iframe>'.format(src)
    )
    pre_save.send(sender=Documento, instance=parte)
    assert parte.texto == '<iframe src="{}" width="560"></iframe>'.format(src)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "src",
    [
        "javascript:alert(1)",
        "JaVaScRiPt:alert(1)",
        " javascript:alert(1)",
        "java\tscript:alert(1)",
        "data:text/html,<b>x</b>",
        "vbscript:x",
        "",
    ],
)
def test_iframe_sem_endereco_aproveitavel_e_removido(src):
    parte = _parte(
        Documento.TPD_VIDEO, '<p>antes</p><iframe src="{}"></iframe>'.format(src)
    )
    pre_save.send(sender=Documento, instance=parte)
    assert parte.texto == "<p>antes</p>"

    sem_src = _parte(Documento.TPD_VIDEO, '<p>antes</p><iframe width="1"></iframe>')
    pre_save.send(sender=Documento, instance=sem_src)
    assert sem_src.texto == "<p>antes</p>"


@pytest.mark.django_db
def test_player_perde_o_que_nao_e_da_incorporacao():
    parte = _parte(
        Documento.TPD_VIDEO,
        '<iframe src="https://www.youtube.com/embed/abcDEF12345" '
        'onload="alert(1)" srcdoc="<script>alert(1)</script>" name="x">'
        "<script>alert(1)</script><b>dentro</b></iframe>"
        "<script>alert(2)</script>",
    )
    pre_save.send(sender=Documento, instance=parte)
    assert parte.texto == (
        '<iframe src="https://www.youtube.com/embed/abcDEF12345"></iframe>'
    )


@pytest.mark.django_db
def test_player_sem_fechamento_nao_engole_o_restante():
    parte = _parte(
        Documento.TPD_VIDEO,
        '<iframe src="https://www.youtube.com/embed/abcDEF12345">'
        "<script>alert(1)</script>",
    )
    pre_save.send(sender=Documento, instance=parte)
    assert parte.texto == (
        '<iframe src="https://www.youtube.com/embed/abcDEF12345"></iframe>'
    )


@pytest.mark.django_db
def test_titulo_do_player_com_sinais_nao_confunde_a_remocao():
    parte = _parte(
        Documento.TPD_VIDEO,
        '<iframe title=\'a > b " src="x\' src="javascript:alert(1)"></iframe>'
        "<p>depois</p>",
    )
    pre_save.send(sender=Documento, instance=parte)
    assert parte.texto == "<p>depois</p>"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "valor",
    [
        IFRAME_YOUTUBE,
        IFRAME_SOUNDCLOUD,
        "<p>antes</p>" + IFRAME_YOUTUBE + "<p>depois</p>",
        '<iframe src="https://exemplo.invalid/v"></iframe><b>ok</b>',
        '<iframe src="https://www.youtube.com/embed/abcDEF12345">x</iframe>',
    ],
)
def test_politica_de_incorporacao_e_idempotente(valor):
    uma_vez = EMBED_POLICY.clean(valor)
    assert EMBED_POLICY.clean(uma_vez) == uma_vez


@pytest.mark.django_db
def test_politica_de_incorporacao_mantem_o_que_a_rich_mantem():
    valor = (
        '<p style="text-align: center;">centro</p>'
        '<a href="https://camara.gov.br" target="_blank">Portal</a>'
        "<script>alert(1)</script>"
    )
    assert EMBED_POLICY.clean(valor) == sanitize_html(valor, rich=True)


@pytest.mark.django_db
def test_rich_continua_sem_iframe():
    assert sanitize_html(IFRAME_YOUTUBE, rich=True) == ""
    assert sanitize_field(Documento, "texto", IFRAME_YOUTUBE) == ""
    assert sanitize_field(Parlamentar, "biografia", "bio" + IFRAME_YOUTUBE) == "bio"

    biografia = Parlamentar(biografia="bio" + IFRAME_YOUTUBE)
    pre_save.send(sender=Parlamentar, instance=biografia)
    assert biografia.biografia == "bio"


@pytest.mark.django_db
def test_politica_de_incorporacao_nao_se_aplica_sem_registro():
    assert EMBED_POLICY.applies_to(None, "texto") is False
    assert EMBED_POLICY.applies_to(Parlamentar(), "biografia") is False
    assert EMBED_POLICY.applies_to(_parte(Documento.TPD_VIDEO, ""), "texto") is True
    assert (
        EMBED_POLICY.applies_to(_parte(Documento.TPD_VIDEO, ""), "descricao") is False
    )


# Função markdown dos layouts (células campo|markdown)


@pytest.mark.django_db
def test_markdown_do_layout_nao_devolve_script():
    """O markdown repassa o HTML que o texto traz: a saída passa pela política rich."""
    parlamentar = Parlamentar(equipe="<script>alert(1)</script> **a**")

    __, display = CrispyLayoutFormMixin().markdown(parlamentar, "equipe")
    assert "script" not in display
    assert "alert(1)" not in display
    assert "<strong>a</strong>" in display


@pytest.mark.django_db
def test_markdown_do_layout_sanitiza_o_html_de_fora_das_marcas():
    """Entre [[[[ e ]]]] vai o markdown; o que fica fora é HTML do registro."""
    parlamentar = Parlamentar(
        equipe=(
            "<style>.equipe h2 { margin: 0 }</style>"
            '<div class="equipe" onclick="alert(1)">[[[[\n## Gabinete\n]]]]'
            "<script>alert(1)</script></div>"
        )
    )

    rotulo, display = CrispyLayoutFormMixin().markdown(parlamentar, "equipe")
    assert rotulo == Parlamentar._meta.get_field("equipe").verbose_name
    assert display == '<div class="equipe"><h2>Gabinete</h2></div>'


@pytest.mark.django_db
def test_detalhe_do_parlamentar_nao_mostra_script_do_campo_equipe(client):
    """Linhas gravadas antes do pre_save não passam pela camada de entrada."""
    parlamentar = baker.make(Parlamentar, nome_parlamentar="Fulano", ativo=True)
    Parlamentar.objects.filter(pk=parlamentar.pk).update(
        equipe="<script>alert('equipe')</script>[[[[\n## Gabinete\n\n* Beltrano\n]]]]"
    )

    resposta = client.get(
        reverse("sapl.parlamentares:parlamentar_detail", kwargs={"pk": parlamentar.pk})
    )
    assert resposta.status_code == 200
    html = resposta.content.decode()
    assert "alert('equipe')" not in html
    assert "<h2>Gabinete</h2>" in html
    assert "<li>Beltrano</li>" in html


@pytest.mark.django_db
def test_pagina_publica_do_parlamentar_nao_mostra_script_do_campo_equipe(
    client, django_user_model
):
    """A página do portal usa outro conversor, o filtro markdown dos templates."""
    parlamentar = baker.make(Parlamentar, nome_parlamentar="Fulano", ativo=True)
    Parlamentar.objects.filter(pk=parlamentar.pk).update(
        equipe=(
            "<style>.a { margin: 0 }</style><script>alert('equipe')</script>"
            "[[[[\n## Gabinete\n\n* Beltrano\n]]]]<img src=x onerror=\"alert('img')\">"
        )
    )
    redacao = django_user_model.objects.create_user(
        email="redacao@exemplo.invalid", password="senha-de-teste-123"
    )
    comum = {
        "owner": redacao,
        "visibilidade": Classe.STATUS_PUBLIC,
        "perfil": Classe.CLASSE_MISTA,
    }
    raiz = Classe.objects.create(titulo="Parlamentar", **comum)
    Classe.objects.create(
        titulo="Fulano",
        parent=raiz,
        parlamentar=parlamentar,
        template_classe=CLASSE_TEMPLATES_CHOICE.parlamentar,
        **comum,
    )

    resposta = client.get("/parlamentar/fulano")
    assert resposta.status_code == 200
    assert "path/path_parlamentar.html" in [t.name for t in resposta.templates]
    html = resposta.content.decode()
    assert "alert('equipe')" not in html
    assert "alert('img')" not in html
    assert ".a { margin: 0 }" not in html
    assert "<h2>Gabinete</h2>" in html
    assert "<li>Beltrano</li>" in html
