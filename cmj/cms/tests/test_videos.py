"""Vídeos (docs/specs/cms/videos.md)."""

from datetime import datetime
from datetime import timezone as fuso

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from model_bakery import baker

from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import Bloco, Caminho, Divergencia, Pagina, Secao
from cmj.cms.services import s_videos
from cmj.cms.services.s_caminhos import ResolvedorDeCaminhos
from cmj.cms.services.s_listagem import NumeroDaPagina
from cmj.cms.services.s_videos import (
    DadosDoVideo,
    LeitorDoVideo,
    ListaDeVideosDaSecao,
    MiniaturasAceitas,
    MontadorDeVideos,
    MontadorDoVideo,
    VideosDoCanal,
)
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.tests.varredura import VarreduraDoCodigo
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, Documento
from cmj.v8.services import s_portal
from cmj.videos.models import Video, VideoParte

pytestmark = pytest.mark.django_db

RESTRITO = Documento.STATUS_RESTRICT
VIDEO = Documento.TD_VIDEO_NEWS
PLAYER = "https://www.youtube.com/embed/{}"
IFRAME = '<iframe src="https://player.exemplo.invalid/antigo"></iframe>'
MINIATURA = "https://i.ytimg.com/vi/{}/hqdefault.jpg"


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


def pagina_de(documento):
    return Pagina.objects.get(origem_papel="sigad.documento", origem_id=documento.id)


def dados_do_canal(vid, **mudancas):
    """Os dados de um vídeo gravado, como o app de vídeos os guarda."""
    dados = {
        "id": vid,
        "etag": "segredo-da-coleta",
        "snippet": {
            "title": "Título no canal",
            "description": "Descrição no canal",
            "channelId": "canal-interno",
            "liveBroadcastContent": "none",
            "thumbnails": {
                "default": {"url": f"https://i.ytimg.com/vi/{vid}/default.jpg"},
                "high": {"url": MINIATURA.format(vid)},
            },
        },
        "statistics": {"viewCount": "1234", "likeCount": "56", "commentCount": "7"},
        "contentDetails": {"duration": "PT1H2M3S"},
    }
    for caminho, valor in mudancas.items():
        alvo = dados
        *acima, ultimo = caminho.split("__")
        for chave in acima:
            alvo = alvo.setdefault(chave, {})
        alvo[ultimo] = valor
    return dados


class Canal:
    """A seção que espelha o canal, uma seção de vídeos antigos e a classe que
    redireciona para a do canal."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        self.galerias = s.classe("Galerias")
        self.videos = s.classe("Videos", pai=self.galerias, template_classe=7)
        assert self.videos.slug == "galerias/videos"
        self.antigos = s.classe("Entrevistas", template_classe=7)
        self.dia = timezone.now() - timezone.timedelta(days=300)
        self.tipo_de_documento = ContentType.objects.get_for_model(Documento)

    def video(
        self, titulo, dias, classe=None, vid=None, codigo="", dados=None, **campos
    ):
        """Página de vídeo com uma parte de vídeo; com ``vid``, ligada a um registro
        do canal pelo vínculo de vídeo."""
        campos.setdefault("public_date", self.dia + timezone.timedelta(days=dias))
        raiz = self.sigad.pagina(classe or self.videos, titulo, tipo=VIDEO, **campos)
        conteiner = self.sigad.conteiner(raiz)
        self.sigad.parte(conteiner, Documento.TPD_VIDEO, ordem=1, texto=codigo)
        if vid:
            registro = baker.make(
                Video,
                vid=vid,
                titulo="Título no canal",
                json=dados_do_canal(vid) if dados is None else dados,
            )
            VideoParte.objects.create(
                video=registro, content_type=self.tipo_de_documento, object_id=raiz.id
            )
        return raiz


@pytest.fixture
def canal():
    return Canal()


@pytest.fixture
def leitor(django_user_model):
    usuario = django_user_model.objects.create_user(email="l@cms.teste", password="x")
    usuario.groups.add(Group.objects.get(name=GROUP_SIGAD_VIEW_STATUS_RESTRITOS))
    return django_user_model.objects.get(pk=usuario.pk)


@pytest.fixture
def abrir(django_user_model, monkeypatch):
    superusuario = django_user_model.objects.create_superuser(
        email="s@cms.teste", password="x"
    )
    monkeypatch.setattr(
        DespachanteDoPortal, "_despacho_padrao", DespachoDoCms().despacho()
    )

    def pedir(endereco, usuario=None):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
            "value"
        ]
        return cliente.get(f"/{endereco}")

    return pedir


# --- Cópia -------------------------------------------------------------------------


@pytest.mark.spec("CMS-VID-001")
@pytest.mark.spec("CMS-VID-002")
@pytest.mark.spec("CMS-VID-003")
def test_documento_de_video_vira_pagina_de_video_e_so_a_do_canal_aponta_o_registro(
    canal,
):
    parlamentar = baker.make("parlamentares.Parlamentar", nome_parlamentar="Fulana")
    do_canal = canal.video(
        "Sessão <b>ordinária</b>",
        5,
        vid="abcDEF12345",
        descricao="Corrigida pela redação",
        listar=True,
    )
    do_canal.parlamentares.add(parlamentar)
    antigo = canal.video(
        "Entrevista", 3, classe=canal.antigos, vid="antigo_ID_1", codigo=IFRAME
    )
    resultado = migrar()

    assert resultado.contagens.get("paginas_adiadas", 0) == 0
    pagina = pagina_de(do_canal)
    registro = Video.objects.get(vid="abcDEF12345")
    assert (pagina.tipo, pagina.inicio, pagina.listar, pagina.visibilidade) == (
        "video",
        do_canal.public_date,
        True,
        0,
    )
    assert list(pagina.parlamentares.all()) == [parlamentar]
    # a página guarda o título e a descrição do documento, e não os do registro
    assert pagina.titulo == "Sessão ordinária"
    assert "Corrigida pela redação" in pagina.descricao
    assert pagina.video == registro
    # a parte de vídeo vira o bloco do player, pelo vínculo de vídeo
    bloco = pagina.blocos.get()
    assert (bloco.tipo, bloco.endereco, bloco.video) == (
        "incorporacao",
        PLAYER.format("abcDEF12345"),
        registro,
    )

    # fora do espelho do canal, a página de vídeo é comum, mesmo com vínculo
    comum = pagina_de(antigo)
    assert (comum.tipo, comum.video) == ("video", None)
    assert comum.blocos.get().endereco == "https://player.exemplo.invalid/antigo"

    resolvedor = ResolvedorDeCaminhos()
    assert resolvedor.resolver(do_canal.slug, AnonymousUser()).tipo == "pagina:video"
    assert resolvedor.resolver(canal.videos.slug, None).tipo == "secao:videos"
    ligados = DespachoDoCms().tipos()
    assert ligados.tela_de("pagina:video") is not None
    assert ligados.tela_de("secao:videos") is not None

    # nada dos dados do vídeo é copiado: a mudança no registro não é candidata
    registro.json = dados_do_canal("abcDEF12345", statistics__viewCount="9999")
    registro.save()
    assert migrar().contagens["paginas_candidatas"] == 0


@pytest.mark.spec("CMS-VID-004")
@pytest.mark.spec("CMS-VID-034")
def test_copia_e_telas_nao_chamam_servico_de_fora():
    """A proteção de rede do ``conftest`` reprova qualquer conexão externa nos demais
    testes; aqui se confere que o código da parte nem importa cliente de rede."""
    for modulo in (
        "cmj/cms/services/s_videos.py",
        "cmj/cms/views/v_videos.py",
        "cmj/cms/migrador/origem.py",
        "cmj/cms/migrador/transformacao.py",
    ):
        varredura = VarreduraDoCodigo.do_arquivo(modulo)
        for cliente in ("requests", "urllib.request", "httpx", "googleapiclient"):
            assert not varredura.importa(cliente), (modulo, cliente)
        assert not varredura.importa("cmj.videos.functions")
        assert not varredura.importa("cmj.videos.tasks")


@pytest.mark.spec("CMS-VID-005")
def test_pagina_de_classe_de_redirecionamento_vai_para_a_secao_de_destino(canal, abrir):
    tv = canal.sigad.classe(
        "TV", perfil=Classe.CLASSE_REDIRECT, url_redirect=f"/{canal.videos.slug}"
    )
    ao_vivo = canal.sigad.pagina_simples(tv, "Ao vivo", tipo=Documento.TD_NEWS)
    sem_destino = canal.sigad.classe(
        "Fora", perfil=Classe.CLASSE_REDIRECT, url_redirect="https://exemplo.invalid/x"
    )
    perdida = canal.sigad.pagina_simples(sem_destino, "Perdida")
    canal.video("Sessão", 5, vid="abcDEF12345")
    migrar()

    pagina = pagina_de(ao_vivo)
    assert pagina.secao == Secao.objects.get(origem_id=canal.videos.id)
    assert (pagina.tipo, ao_vivo.slug) == ("noticia", "tv/ao-vivo")
    # continua abrindo no endereço dela, como notícia, e não entra na lista de vídeos
    resposta = abrir(ao_vivo.slug)
    assert resposta.status_code == 200
    assert 'data-cms-tipo="noticia"' in resposta.content.decode()
    lista = abrir(canal.videos.slug).content.decode()
    assert lista.count('data-cms="cartao-de-video"') == 1 and "Ao vivo" not in lista
    assert not Divergencia.objects.filter(
        tipo="pagina_sem_secao", origem_id=ao_vivo.id
    ).exists()

    # sem seção de destino, o caso continua saindo como divergência
    assert not Pagina.objects.filter(origem_id=perdida.id).exists()
    assert Divergencia.objects.filter(
        tipo="pagina_sem_secao", origem_id=perdida.id
    ).exists()


# --- Dados do vídeo ----------------------------------------------------------------


@pytest.mark.spec("CMS-VID-031")
@pytest.mark.spec("CMS-VID-033")
@pytest.mark.parametrize(
    "duracao, esperada",
    [
        ("PT1H2M3S", "1:02:03"),
        ("PT2M5S", "2:05"),
        ("PT45S", "0:45"),
        ("PT3H", "3:00:00"),
        ("PT", ""),
        ("P1DT2H", ""),
        ("1:02<script>", ""),
        (None, ""),
        (125, ""),
    ],
)
def test_duracao_so_sai_se_for_duracao(duracao, esperada):
    assert LeitorDoVideo().duracao(duracao) == esperada


@pytest.mark.spec("CMS-VID-022")
@pytest.mark.spec("CMS-VID-031")
@pytest.mark.spec("CMS-VID-032")
@pytest.mark.spec("CMS-VID-033")
def test_leitor_do_video_confere_cada_valor():
    leitor = LeitorDoVideo()
    assert [leitor.contagem(v) for v in ("12", 7, "0", "-1", "1e3", "<b>", None)] == [
        12,
        7,
        0,
        None,
        None,
        None,
        None,
    ]
    assert leitor.contagem(True) is None and leitor.contagem("9" * 13) is None

    aceitas = MiniaturasAceitas()
    assert aceitas.aceita(MINIATURA.format("abc"))
    for recusada in (
        "http://i.ytimg.com/vi/abc/hqdefault.jpg",
        "https://i.ytimg.com.exemplo.invalid/vi/abc.jpg",
        "https://exemplo.invalid/i.ytimg.com/abc.jpg",
        "//i.ytimg.com/vi/abc.jpg",
        "javascript:alert(1)",
        'https://i.ytimg.com/a.jpg" onerror="x',
        "https://i.ytimg.com/" + "a" * 300,
        "",
        None,
        {"url": "x"},
    ):
        assert not aceitas.aceita(recusada), recusada
    # a primeira miniatura aceita, na ordem de preferência; a de host de fora não sai
    assert leitor.miniatura(
        {
            "high": {"url": "https://exemplo.invalid/alta.jpg"},
            "medium": {"url": MINIATURA.format("m")},
        }
    ) == MINIATURA.format("m")
    assert leitor.miniatura({"high": {"url": "https://exemplo.invalid/a.jpg"}}) == ""
    assert leitor.miniatura("texto") == "" and leitor.miniatura({"high": "x"}) == ""

    gravado = leitor.ler("abcDEF12345", None, "none", "PT5M", "10", "2")
    assert (gravado.estado, gravado.duracao, gravado.visualizacoes) == (
        DadosDoVideo.GRAVADO,
        "5:00",
        10,
    )
    # em transmissão ou agendado: sem duração e sem contagens
    ao_vivo = leitor.ler("abcDEF12345", None, "live", "PT5M", "10", "2")
    assert (
        ao_vivo.estado,
        ao_vivo.duracao,
        ao_vivo.visualizacoes,
        ao_vivo.curtidas,
    ) == (
        DadosDoVideo.AO_VIVO,
        "",
        None,
        None,
    )
    agendado = leitor.ler(
        "abcDEF12345", None, "upcoming", "PT5M", "10", "2", "2026-12-01T13:00:00Z"
    )
    assert (agendado.estado, agendado.duracao, agendado.estreia) == (
        DadosDoVideo.AGENDADO,
        "",
        datetime(2026, 12, 1, 13, 0, tzinfo=fuso.utc),
    )
    assert leitor.ler("x", None, "upcoming", estreia="amanhã").estreia is None
    # estado desconhecido é tratado como gravado; identificador fora do formato não sai
    assert leitor.ler('x"><script>', None, "outro").estado == DadosDoVideo.GRAVADO
    assert leitor.ler('x"><script>').identificador == ""


# --- Página de vídeo ---------------------------------------------------------------


@pytest.mark.spec("CMS-VID-010")
@pytest.mark.spec("CMS-VID-011")
@pytest.mark.spec("CMS-VID-012")
@pytest.mark.spec("CMS-VID-031")
@pytest.mark.spec("CMS-VID-033")
def test_pagina_de_video_mostra_o_player_os_dados_e_as_vizinhas(canal, abrir):
    parlamentar = baker.make("parlamentares.Parlamentar", nome_parlamentar="Fulana")
    anterior = canal.video("Sessão de ontem", 4, vid="ontem_ID_01")
    atual = canal.video(
        "Sessão & debate",
        5,
        vid="abcDEF12345",
        descricao="Pauta do dia\n<script>alert(1)</script><b>negrito</b> a < b",
    )
    atual.parlamentares.add(parlamentar)
    proxima = canal.video("Sessão de amanhã", 6, vid="amanha_ID_1")
    # a imagem própria é só a miniatura nas listas: não aparece na página do vídeo
    canal.sigad.imagem(
        Documento.objects.get(raiz=atual, tipo=Documento.TPD_CONTAINER_SIMPLES), ordem=2
    )
    canal.video("Fora da lista", 5, vid="oculto_ID_1", listar=False)
    canal.video("De outra seção", 5, classe=canal.antigos, codigo=IFRAME)
    noticia = canal.sigad.pagina_simples(
        canal.videos, "Notícia na seção", tipo=Documento.TD_NEWS
    )
    migrar()

    resposta = abrir(atual.slug)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    inicio = html.index('<article data-cms="pagina" data-cms-tipo="video">')
    artigo = html[inicio : html.index("</article>", inicio)]
    assert "<h1>Sessão &amp; debate</h1>" in artigo
    assert f'<iframe src="{PLAYER.format("abcDEF12345")}"' in artigo
    assert "sandbox=" in artigo
    assert pagina_de(atual).blocos.filter(tipo="imagem").count() == 1
    assert 'data-cms-bloco="imagem"' not in artigo and "<img" not in artigo
    assert "Publicado em" in artigo
    assert '<span data-cms="duracao">1:02:03</span>' in artigo
    assert '<span data-cms="visualizacoes">1234 visualizações</span>' in artigo
    assert '<span data-cms="curtidas">56 curtidas</span>' in artigo
    assert "Fulana" in artigo
    # a descrição sai como texto, com escape e sem marcação
    assert "Pauta do dia" in artigo and "a &lt; b" in artigo
    assert "<script>alert" not in artigo and "<b>negrito" not in artigo
    # do registro não sai mais nada
    for sobra in (
        "segredo-da-coleta",
        "canal-interno",
        "Título no canal",
        "Descrição no canal",
        canal.sigad.dono.email,
    ):
        assert sobra not in html
    # anterior e próxima: vídeos da mesma seção, com a marca de listagem
    vizinhas = html[html.index('data-cms="vizinhas"') :]
    assert f'href="/{anterior.slug}" rel="prev"' in vizinhas
    assert f'href="/{proxima.slug}" rel="next"' in vizinhas
    assert f'src="{MINIATURA.format("ontem_ID_01")}"' in vizinhas
    assert "Fora da lista" not in html and "De outra seção" not in html
    assert noticia.slug not in vizinhas
    assert 'data-cms="relacionadas"' not in html

    # sem registro de vídeo, a tela mostra só o que a página tem
    comum = Documento.objects.get(titulo="De outra seção")
    html = abrir(comum.slug).content.decode()
    assert 'data-cms-tipo="video"' in html
    assert 'src="https://player.exemplo.invalid/antigo"' in html
    assert 'data-cms="duracao"' not in html and 'data-cms="visualizacoes"' not in html


@pytest.mark.spec("CMS-VID-011")
@pytest.mark.spec("CMS-VID-033")
def test_registro_com_dados_fora_do_formato_nao_aparece(canal, abrir):
    estranho = canal.video(
        "Com dados estranhos",
        5,
        vid="abcDEF12345",
        dados=dados_do_canal(
            "abcDEF12345",
            contentDetails__duration="<b>2h</b>",
            statistics__viewCount="muitas",
            statistics__likeCount=None,
        ),
    )
    vazio = canal.video("Sem dados", 6, vid="vazio_ID_01", dados={})
    nulo = canal.video("Dados nulos", 7, vid="nulo_ID_001")
    Video.objects.filter(vid="nulo_ID_001").update(json=None)
    migrar()
    for documento in (estranho, vazio, nulo):
        resposta = abrir(documento.slug)
        assert resposta.status_code == 200
        html = resposta.content.decode()
        assert "<b>2h</b>" not in html and "muitas" not in html
        for dado in ("duracao", "visualizacoes", "curtidas"):
            assert f'data-cms="{dado}"' not in html
    assert abrir(canal.videos.slug).status_code == 200


@pytest.mark.spec("CMS-VID-013")
@pytest.mark.spec("CMS-VID-024")
@pytest.mark.spec("CMS-VID-030")
def test_pagina_restrita_so_aparece_para_quem_a_le(canal, abrir, leitor):
    canal.video("Pública", 5, vid="publico_ID1")
    restrita = canal.video("Reservada", 6, vid="restrit_ID1", visibilidade=RESTRITO)
    privada = canal.video(
        "Rascunho", 7, vid="privado_ID1", visibilidade=Documento.STATUS_PRIVATE
    )
    migrar()

    assert abrir(restrita.slug).status_code == 404
    assert abrir(privada.slug).status_code == 404
    assert abrir(privada.slug, leitor).status_code == 404
    assert abrir(restrita.slug, leitor).status_code == 200

    do_anonimo = abrir(canal.videos.slug).content.decode()
    assert do_anonimo.count('data-cms="cartao-de-video"') == 1
    for escondido in ("Reservada", "Rascunho", "restrit_ID1", "privado_ID1"):
        assert escondido not in do_anonimo
    do_leitor = abrir(canal.videos.slug, leitor).content.decode()
    assert do_leitor.count('data-cms="cartao-de-video"') == 2
    assert 'data-cms="cartao-de-video" data-restrita' in do_leitor
    assert '<span data-cms="restrita">Restrita</span>' in do_leitor
    assert "Rascunho" not in do_leitor

    # a anterior e a próxima seguem a mesma leitura
    publica = Documento.objects.get(titulo="Pública")
    assert "Reservada" not in abrir(publica.slug).content.decode()
    assert "Reservada" in abrir(publica.slug, leitor).content.decode()

    # a contagem de páginas é feita sobre a mesma consulta
    lista = ListaDeVideosDaSecao()
    secao = Secao.objects.get(origem_id=canal.videos.id)
    assert lista.da(secao, AnonymousUser()).count() == 1
    assert lista.da(secao, leitor).count() == 2


# --- Lista de vídeos ---------------------------------------------------------------


@pytest.mark.spec("CMS-VID-020")
@pytest.mark.spec("CMS-VID-021")
@pytest.mark.spec("CMS-VID-023")
@pytest.mark.spec("CMS-VID-032")
@pytest.mark.spec("CMS-VID-034")
def test_lista_mostra_os_cartoes_paginados_da_propria_secao(canal, abrir):
    mais_novo = canal.video("Posse & festa", 50, vid="abcDEF12345")
    com_imagem = canal.video("Com imagem própria", 49, vid="imagem_ID_1")
    conteiner = Documento.objects.get(
        raiz=com_imagem, tipo=Documento.TPD_CONTAINER_SIMPLES
    )
    canal.sigad.imagem(conteiner, ordem=2)
    de_fora = canal.video(
        "Miniatura de fora",
        48,
        vid="defora_ID_1",
        dados=dados_do_canal(
            "defora_ID_1",
            snippet__thumbnails={"high": {"url": "https://exemplo.invalid/alta.jpg"}},
        ),
    )
    for n in range(23):
        canal.video(f"Sessão {n:02d}", n, vid=f"sessao_ID_{n:02d}")
    canal.video("Fora da lista", 60, vid="oculto_ID_1", listar=False)
    canal.video("De outra seção", 61, classe=canal.antigos, codigo=IFRAME)
    canal.sigad.pagina_simples(canal.videos, "Notícia na seção", tipo=Documento.TD_NEWS)
    migrar()
    endereco = canal.videos.slug

    resposta = abrir(endereco)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    inicio = html.index('<section data-cms="videos">')
    lista = html[inicio : html.index("</section>", inicio)]
    assert "<h1>Videos</h1>" in lista
    assert lista.count('data-cms="cartao-de-video"') == 24
    # da publicação mais nova para a mais antiga
    assert lista.index("Posse &amp; festa") < lista.index("Com imagem própria")
    assert lista.index("Com imagem própria") < lista.index("Sessão 22")
    assert f'<a href="/{mais_novo.slug}">Posse &amp; festa</a>' in lista
    assert f'src="{MINIATURA.format("abcDEF12345")}"' in lista
    assert '<span data-cms="duracao">1:02:03</span>' in lista
    assert '<span data-cms="visualizacoes">1234 visualizações</span>' in lista
    # a imagem da página vem antes da miniatura do registro
    imagem = Caminho.objects.get(
        canonico=True, midia__blocos__pagina=pagina_de(com_imagem)
    )
    assert f'src="/{imagem.endereco}.512"' in lista
    assert MINIATURA.format("imagem_ID_1") not in lista
    # miniatura de host fora da lista fechada: o cartão sai sem imagem
    assert "exemplo.invalid" not in lista
    assert f'<a href="/{de_fora.slug}">Miniatura de fora</a>' in lista
    for ausente in ("Fora da lista", "De outra seção", "Notícia na seção"):
        assert ausente not in lista
    assert f'href="/{endereco}?page=2" rel="next"' in lista
    # trilha: a seção acima com link
    assert f'href="/{canal.galerias.slug}"' in html

    segunda = abrir(f"{endereco}?page=2&x=%3Cy%3E").content.decode()
    assert segunda.count('data-cms="cartao-de-video"') == 2
    assert "<y>" not in segunda
    for invalida in ("3", "0", "abc"):
        assert abrir(f"{endereco}?page={invalida}").status_code == 404


@pytest.mark.spec("CMS-VID-022")
def test_cartao_marca_o_video_ao_vivo_e_o_agendado(canal, abrir):
    canal.video(
        "Transmissão",
        9,
        vid="aovivo_ID_1",
        dados=dados_do_canal("aovivo_ID_1", snippet__liveBroadcastContent="live"),
    )
    canal.video(
        "Estreia",
        8,
        vid="estreia_ID1",
        dados=dados_do_canal(
            "estreia_ID1",
            snippet__liveBroadcastContent="upcoming",
            liveStreamingDetails__scheduledStartTime="2026-12-01T13:00:00Z",
        ),
    )
    migrar()
    lista = abrir(canal.videos.slug).content.decode()
    assert '<span data-cms="ao-vivo">Ao vivo agora</span>' in lista
    assert "Estreia programada para" in lista and "01/12/2026" in lista
    # esses dois não mostram duração nem contagens
    assert 'data-cms="duracao"' not in lista and 'data-cms="visualizacoes"' not in lista


@pytest.mark.spec("CMS-VID-020")
@pytest.mark.spec("CMS-VID-023")
@pytest.mark.spec("CMS-VID-030")
def test_secao_sem_video_mostra_o_aviso_e_as_secoes_abaixo(canal, abrir, leitor):
    sessoes = canal.sigad.classe("Sessoes", pai=canal.antigos, template_classe=7)
    interna = canal.sigad.classe(
        "Interna",
        pai=canal.antigos,
        template_classe=7,
        visibilidade=Classe.STATUS_RESTRICT,
    )
    canal.video("Sessão antiga", 1, classe=sessoes, codigo=IFRAME)
    migrar()

    html = abrir(canal.antigos.slug).content.decode()
    assert '<p data-cms="vazia">Não há vídeos.</p>' in html
    assert f'<a href="/{sessoes.slug}">Sessoes</a>' in html
    assert interna.slug not in html
    assert abrir(f"{canal.antigos.slug}?page=2").status_code == 404
    # a seção restrita responde como inexistente a quem não a lê
    assert abrir(interna.slug).status_code == 404
    assert abrir(interna.slug, leitor).status_code == 200
    assert (
        f'href="/{interna.slug}"' in abrir(canal.antigos.slug, leitor).content.decode()
    )

    antes = {m: m.objects.count() for m in (Pagina, Caminho, Bloco, Divergencia)}
    assert abrir(sessoes.slug).status_code == 200
    assert antes == {m: m.objects.count() for m in antes}


@pytest.mark.spec("CMS-VID-031")
@pytest.mark.spec("CMS-VID-035")
def test_lista_e_pagina_fazem_numero_fixo_de_consultas(canal):
    for n in range(26):
        canal.video(f"Vídeo {n:02d}", n, vid=f"video_ID_{n:03d}")
    migrar()
    secao = Secao.objects.get(origem_id=canal.videos.id)
    montador, da_pagina = MontadorDeVideos(), MontadorDoVideo()
    pagina = Pagina.objects.filter(tipo="video").order_by("inicio")[10]

    def consultas():
        with CaptureQueriesContext(connection) as da_lista:
            pronto = montador.montar(secao, AnonymousUser(), NumeroDaPagina())
        with CaptureQueriesContext(connection) as do_video:
            da_pagina.montar(pagina, AnonymousUser())
        return len(da_lista), len(do_video), pronto, da_lista

    lista_antes, video_antes, _, _ = consultas()
    for n in range(30):
        canal.video(f"Mais {n:02d}", 100 + n, vid=f"mais_ID_{n:04d}")
    migrar()
    lista_depois, video_depois, pronto, feitas = consultas()
    assert lista_depois == lista_antes <= 10
    assert video_depois == video_antes <= 16
    assert len(pronto.cartoes) == 24
    assert all(cartao.dados.duracao == "1:02:03" for cartao in pronto.cartoes)

    # só os registros de vídeo da página pedida são lidos, e deles só o que a tela mostra
    tabela = Video._meta.db_table
    dos_videos = [c["sql"] for c in feitas if f'FROM "{tabela}"' in c["sql"]]
    assert len(dos_videos) == 1
    assert "owner_id" not in dos_videos[0] and '"execucao"' not in dos_videos[0]
    lidos = []
    original = VideosDoCanal.dos

    def espiao(self, ids):
        lidos.append({pk for pk in ids if pk})
        return original(self, ids)

    VideosDoCanal.dos = espiao
    try:
        montador.montar(secao, AnonymousUser(), NumeroDaPagina())
    finally:
        VideosDoCanal.dos = original
    assert len(lidos) == 1 and len(lidos[0]) == MontadorDeVideos.POR_PAGINA == 24
    assert s_videos.MontadorDeVideos.POR_PAGINA == 24
