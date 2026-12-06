"""Vídeo e áudio no texto: bloco de incorporação (docs/specs/cms/incorporacao.md)."""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.test import Client
from model_bakery import baker

from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import Bloco, Divergencia, Pagina
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_incorporacao import (
    EnderecosDeIncorporacao,
    FormatoDeIncorporacao,
    LeitorDeIframe,
)
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.sigad.models import Documento
from cmj.v8.services import s_portal
from cmj.videos.models import Video, VideoParte

pytestmark = pytest.mark.django_db

PLAYER = "https://www.youtube.com/embed/abcDEF12345"
IFRAME = (
    '<p onclick="x()">antes</p><script>alert(1)</script>'
    f'<iframe width="560" height="315" src="{PLAYER}?start=5&amp;rel=0" '
    'onload="alert(2)" srcdoc="<b>x</b>" allowfullscreen></iframe>'
    '<iframe src="https://outro.exemplo.invalid/segundo"></iframe>'
)


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


class Redacao:
    def __init__(self):
        self.sigad = CenarioDoSigad()
        self.classe = self.sigad.classe("Noticias")

    def noticia(self, titulo, **campos):
        campos.setdefault("tipo", Documento.TD_NEWS)
        return self.sigad.pagina_simples(self.classe, titulo, **campos)

    def parte(self, raiz, tipo, texto="", **campos):
        conteiner = Documento.objects.filter(
            raiz=raiz, tipo=Documento.TPD_CONTAINER_SIMPLES
        ).first()
        return self.sigad.parte(conteiner, tipo, ordem=5, texto=texto, **campos)

    def video(self, raiz, texto="", **campos):
        return self.parte(raiz, Documento.TPD_VIDEO, texto, **campos)


@pytest.fixture
def redacao():
    return Redacao()


@pytest.fixture
def abrir(django_user_model, monkeypatch):
    superusuario = django_user_model.objects.create_superuser(
        email="s@cms.teste", password="x"
    )
    monkeypatch.setattr(
        DespachanteDoPortal, "_despacho_padrao", DespachoDoCms().despacho()
    )

    def pedir(endereco):
        cliente = Client(HTTP_HOST="localhost")
        cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
            "value"
        ]
        return cliente.get(f"/{endereco}")

    return pedir


def bloco_de(parte):
    return Bloco.objects.filter(
        origem_papel="sigad.documento", origem_id=parte.id
    ).first()


# --- Endereço ----------------------------------------------------------------------


@pytest.mark.spec("CMS-INC-003")
@pytest.mark.spec("CMS-INC-006")
@pytest.mark.spec("CMS-INC-020")
@pytest.mark.spec("CMS-INC-022")
@pytest.mark.parametrize(
    "codigo, endereco",
    [
        (IFRAME, f"{PLAYER}?start=5&rel=0"),
        (
            '<iframe src="//w.soundcloud.com/player/?url=x"></iframe>',
            "https://w.soundcloud.com/player/?url=x",
        ),
        (
            "<IFRAME SRC='http://exemplo.invalid/a'></IFRAME>",
            "http://exemplo.invalid/a",
        ),
        ('<iframe src="javascript:alert(1)"></iframe>', ""),
        ('<iframe src="data:text/html,<b>x</b>"></iframe>', ""),
        ('<iframe src="/relativo/no/portal"></iframe>', ""),
        ('<iframe src="ftp://exemplo.invalid/a"></iframe>', ""),
        ('<iframe src="https:///sem-host"></iframe>', ""),
        ('<iframe src="https://exemplo.invalid/com espaco"></iframe>', ""),
        ('<iframe srcdoc="<script>x</script>"></iframe>', ""),
        (
            '<blockquote class="rede">texto</blockquote><script src="https://rede.invalid/e.js"></script>',
            "",
        ),
        ('<a href="https://exemplo.invalid/video">ver</a>', ""),
        ("https://exemplo.invalid/solto", ""),
        ('<iframe src="https://exemplo.invalid/' + "a" * 600 + '"></iframe>', ""),
        ("", ""),
        (None, ""),
    ],
)
def test_endereco_sai_so_do_src_do_primeiro_iframe(codigo, endereco):
    assert EnderecosDeIncorporacao().do_codigo(codigo) == endereco


@pytest.mark.spec("CMS-INC-004")
@pytest.mark.spec("CMS-INC-011")
def test_endereco_do_video_do_canal_e_formato_pelo_host():
    enderecos = EnderecosDeIncorporacao()
    assert enderecos.do_video("abcDEF12345") == PLAYER
    assert enderecos.do_video('x"><script>') == "" and enderecos.do_video(None) == ""
    assert enderecos.dos_dados({"id": "abcDEF12345"}) == PLAYER
    assert enderecos.dos_dados({"id": {"videoId": "abcDEF12345"}}) == PLAYER
    assert enderecos.dos_dados({"id": {"kind": "x"}}) == ""
    assert enderecos.dos_dados(None) == "" and enderecos.dos_dados("texto") == ""
    assert LeitorDeIframe.src_de("<iframe>") == ""
    formato = FormatoDeIncorporacao()
    assert formato.de(PLAYER) == "video"
    assert formato.de("https://w.soundcloud.com/player/?url=x") == "audio"
    assert formato.de("https://exemplo.invalid/a") == "video"
    assert formato.de("https://docs.google.com/forms/d/e/x/viewform") == "documento"
    assert FormatoDeIncorporacao.HOSTS_DE_AUDIO == {
        "w.soundcloud.com",
        "soundcloud.com",
    }


# --- Cópia -------------------------------------------------------------------------


@pytest.mark.spec("CMS-INC-001")
@pytest.mark.spec("CMS-INC-002")
@pytest.mark.spec("CMS-INC-023")
def test_parte_de_video_e_de_audio_vira_bloco_de_incorporacao(redacao):
    com_video = redacao.noticia("Com vídeo")
    video = redacao.video(
        com_video, IFRAME, titulo="Sessão <b>ao vivo</b>", descricao="<p>Íntegra</p>"
    )
    com_audio = redacao.sigad.pagina_simples(redacao.classe, "Com áudio")
    audio = redacao.parte(
        com_audio,
        Documento.TPD_AUDIO,
        '<iframe src="//w.soundcloud.com/player/?url=faixa"></iframe>',
    )
    com_galeria = redacao.noticia("Com parte desconhecida")
    redacao.sigad.parte_desconhecida(com_galeria)
    redacao.video(com_galeria, IFRAME)
    redacao.parte(com_galeria, Documento.TPD_GALLERY)

    # a cópia não pede nada ao endereço incorporado: o vigia de rede reprovaria o teste
    resultado = migrar()
    assert resultado.contagens["paginas_adiadas"] == 1
    assert not Pagina.objects.filter(origem_id=com_galeria.id).exists()
    do_video = bloco_de(video)
    assert (do_video.tipo, do_video.endereco) == (
        "incorporacao",
        f"{PLAYER}?start=5&rel=0",
    )
    assert (do_video.titulo, do_video.descricao) == ("Sessão ao vivo", "<p>Íntegra</p>")
    assert (do_video.texto, do_video.midia_id, do_video.video_id) == ("", None, None)
    assert [b.tipo for b in do_video.pagina.blocos.order_by("ordem")] == [
        "texto",
        "imagem",
        "incorporacao",
    ]
    do_audio = bloco_de(audio)
    assert do_audio.endereco == "https://w.soundcloud.com/player/?url=faixa"
    assert do_audio.pagina.tipo == "pagina"
    assert migrar().gravacoes == 0


@pytest.mark.spec("CMS-INC-004")
@pytest.mark.spec("CMS-INC-005")
def test_sem_iframe_o_endereco_vem_do_video_do_canal_ou_a_parte_nao_vira_bloco(redacao):
    noticia = redacao.noticia("Do canal")
    pelo_vinculo = redacao.video(noticia)
    pelos_dados = redacao.video(noticia, extra_data={"id": {"videoId": "dados_ID_99"}})
    da_rede = redacao.video(
        noticia,
        '<blockquote>post</blockquote><script src="https://rede.invalid/e.js"></script>',
    )
    do_canal = baker.make(Video, vid="abcDEF12345")
    vinculo = VideoParte.objects.create(
        video=do_canal,
        content_type=ContentType.objects.get_for_model(Documento),
        object_id=pelo_vinculo.id,
    )
    migrar()
    assert (bloco_de(pelo_vinculo).endereco, bloco_de(pelo_vinculo).video) == (
        PLAYER,
        do_canal,
    )
    assert bloco_de(pelos_dados).endereco == "https://www.youtube.com/embed/dados_ID_99"
    assert bloco_de(pelos_dados).video is None
    # a página é copiada sem a parte que não tem endereço, e o caso sai como divergência
    assert bloco_de(da_rede) is None
    assert Pagina.objects.filter(origem_id=noticia.id).exists()
    divergencia = Divergencia.objects.get(tipo="incorporacao_sem_endereco")
    assert (divergencia.origem_id, divergencia.raiz_id) == (da_rede.id, noticia.id)

    # o vínculo que some é percebido: a parte fica sem endereço
    vinculo.delete()
    resultado = migrar()
    assert resultado.contagens["paginas_candidatas"] == 1
    assert bloco_de(pelo_vinculo) is None
    assert Divergencia.objects.filter(tipo="incorporacao_sem_endereco").count() == 2


# --- Exibição ----------------------------------------------------------------------


@pytest.mark.spec("CMS-INC-010")
@pytest.mark.spec("CMS-INC-011")
@pytest.mark.spec("CMS-INC-012")
@pytest.mark.spec("CMS-INC-021")
@pytest.mark.spec("CMS-INC-022")
def test_pagina_escreve_o_iframe_isolado_so_com_o_endereco(redacao, abrir):
    noticia = redacao.noticia("Com players")
    redacao.video(
        noticia, IFRAME, titulo='Sessão "ao vivo"', descricao="<p>Íntegra</p>"
    )
    redacao.parte(
        noticia,
        Documento.TPD_AUDIO,
        '<iframe src="https://w.soundcloud.com/player/?url=faixa"></iframe>',
    )
    # iframe colado num texto comum não passa pela política de HTML
    redacao.parte(noticia, Documento.TPD_TEXTO, f"<p>texto</p>{IFRAME}")
    migrar()
    html = abrir(noticia.slug).content.decode()
    assert html.count("<iframe") == 2
    esperado = (
        f'<iframe src="{PLAYER}?start=5&amp;rel=0" '
        'title="Sessão &quot;ao vivo&quot;" loading="lazy" allowfullscreen '
        'referrerpolicy="strict-origin-when-cross-origin" '
        'sandbox="allow-scripts allow-same-origin allow-forms allow-presentation '
        'allow-popups allow-popups-to-escape-sandbox"></iframe>'
    )
    assert esperado in html
    assert 'data-cms="incorporacao" data-formato="video"' in html
    assert 'data-cms="incorporacao" data-formato="audio"' in html
    assert 'title="Conteúdo incorporado"' in html
    assert "<p>Íntegra</p>" in html and "<h2>Sessão &quot;ao vivo&quot;</h2>" in html
    # nada do código colado além do endereço
    for sobra in ("onload", "srcdoc", "alert(", "outro.exemplo.invalid", 'width="560"'):
        assert sobra not in html
    # o isolamento não dá ao conteúdo o poder de navegar a página do portal; enviar
    # formulário dentro do próprio quadro continua permitido
    assert "allow-top-navigation" not in html and "allow-modals" not in html
    assert "<iframe" not in PoliticaDeHtml.from_settings().html(IFRAME)


@pytest.mark.spec("CMS-INC-024")
def test_bloco_segue_a_leitura_da_pagina(redacao, abrir):
    restrita = redacao.noticia("Interna", visibilidade=Documento.STATUS_RESTRICT)
    redacao.video(restrita, IFRAME)
    migrar()
    resposta = abrir(restrita.slug)
    # o emissor do cookie é superusuário, mas quem pede é anônimo
    assert resposta.status_code == 404
    # o conteúdo da página de erro não tem o vídeo; o rodapé comum tem o link do canal
    html = resposta.content.decode()
    conteudo = html[html.index('<main id="conteudo"') : html.index("</main>")]
    assert "youtube" not in conteudo and "<iframe" not in html
    from django.contrib.auth.models import AnonymousUser

    assert Bloco.service.visiveis(AnonymousUser(), Bloco.objects.all()).count() == 0
