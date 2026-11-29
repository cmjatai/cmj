import pytest
from django.contrib.auth import get_user_model
from django.template.loader import render_to_string

from cmj.sigad.models import Classe, Documento
from cmj.sigad.templatetags.sigad_filters import sigad_url_video

pytestmark = pytest.mark.django_db

VID = "abcDEF12345"

IFRAME = (
    '<iframe width="560" height="315"'
    'src="https://www.youtube.com/embed/%s" '
    'frameborder="0" '
    'allow="autoplay; encrypted-media" allowfullscreen '
    'referrerpolicy="strict-origin-when-cross-origin">'
    "</iframe>" % VID
)


class PaginaDeVideo:
    """Monta a página de vídeo como o espelho do YouTube monta: raiz, contêiner e parte."""

    def __init__(self, texto="", extra_raiz=None, extra_parte=None):
        dono = get_user_model().objects.create_user(
            email="redacao@exemplo.invalid", password="x"
        )
        classe = Classe.objects.create(
            titulo="Vídeos",
            owner=dono,
            visibilidade=Classe.STATUS_PUBLIC,
            perfil=Classe.CLASSE_MISTA,
        )
        self.raiz = Documento.objects.create(
            titulo="Sessão ordinária",
            owner=dono,
            classe=classe,
            tipo=Documento.TD_VIDEO_NEWS,
            template_doc=1,
            visibilidade=Documento.STATUS_PUBLIC,
            extra_data=extra_raiz,
        )
        conteiner = Documento.objects.create(
            titulo="",
            owner=dono,
            classe=classe,
            raiz=self.raiz,
            parent=self.raiz,
            tipo=Documento.TPD_CONTAINER_SIMPLES,
            ordem=1,
            visibilidade=Documento.STATUS_PUBLIC,
        )
        self.parte = Documento.objects.create(
            titulo="",
            owner=dono,
            classe=classe,
            raiz=self.raiz,
            parent=conteiner,
            tipo=Documento.TPD_VIDEO,
            ordem=1,
            visibilidade=Documento.STATUS_PUBLIC,
            texto=texto,
            extra_data=extra_parte,
        )

    def html(self):
        raiz = Documento.objects.get(pk=self.raiz.pk)
        return render_to_string("path/path_fragments.html", {"object": raiz})


def test_parte_de_video_gravada_guarda_o_player():
    pagina = PaginaDeVideo(texto=IFRAME)
    pagina.parte.refresh_from_db()
    assert 'src="https://www.youtube.com/embed/%s"' % VID in pagina.parte.texto


def test_regravar_a_raiz_nao_apaga_o_player_da_parte():
    """A atualização dos dados do vídeo regrava a raiz, que regrava as partes."""
    pagina = PaginaDeVideo(texto=IFRAME)
    raiz = Documento.objects.get(pk=pagina.raiz.pk)
    raiz.descricao = "Descrição nova"
    raiz.save()
    pagina.parte.refresh_from_db()
    assert 'src="https://www.youtube.com/embed/%s"' % VID in pagina.parte.texto


def test_pagina_mostra_o_player_gravado_no_texto():
    html = PaginaDeVideo(texto=IFRAME).html()
    assert html.count("<iframe") == 1
    assert 'src="https://www.youtube.com/embed/%s"' % VID in html
    assert "ytplayer" not in html


@pytest.mark.parametrize(
    "extra_raiz, extra_parte",
    [
        ({"id": VID}, None),
        (None, {"id": VID}),
        ({"id": {"kind": "youtube#video", "videoId": VID}}, None),
    ],
)
def test_pagina_sem_texto_monta_o_player_pelo_identificador(extra_raiz, extra_parte):
    html = PaginaDeVideo(extra_raiz=extra_raiz, extra_parte=extra_parte).html()
    assert html.count("<iframe") == 1
    assert 'src="https://www.youtube.com/embed/%s?start=0"' % VID in html


def test_pagina_sem_texto_e_sem_identificador_fica_sem_player():
    html = PaginaDeVideo().html()
    assert "<iframe" not in html


def test_pagina_sem_texto_mostra_as_estatisticas_do_video():
    extra = {
        "id": VID,
        "snippet": {"liveBroadcastContent": "none"},
        "statistics": {"viewCount": "42", "likeCount": "0"},
    }
    pagina = PaginaDeVideo(extra_raiz=extra)
    Documento.objects.filter(pk=pagina.raiz.pk).update(
        public_date="2026-01-01T12:00:00Z"
    )
    assert "42 Visualizações" in pagina.html()


@pytest.mark.parametrize(
    "extra",
    [
        None,
        {},
        "abcDEF12345",
        {"id": None},
        {"id": 123},
        {"id": {}},
        {"id": "abc"},
        {"id": 'abcDEF12345"><script>'},
        {"id": "abcDEF12345?autoplay=1"},
        {"id": "../../evil"},
        {"id": {"videoId": "a b"}},
    ],
)
def test_identificador_invalido_nao_vira_endereco(extra):
    parte = Documento(tipo=Documento.TPD_VIDEO, extra_data=extra)
    assert sigad_url_video(parte) == ""
    assert sigad_url_video(parte, Documento(extra_data=extra)) == ""


def test_endereco_prefere_o_identificador_da_parte():
    parte = Documento(tipo=Documento.TPD_VIDEO, extra_data={"id": "parte_12345"})
    raiz = Documento(extra_data={"id": "raiz_123456"})
    assert sigad_url_video(parte, raiz) == "https://youtu.be/parte_12345"
    assert sigad_url_video(Documento(), raiz) == "https://youtu.be/raiz_123456"
    assert sigad_url_video(Documento(), None) == ""
