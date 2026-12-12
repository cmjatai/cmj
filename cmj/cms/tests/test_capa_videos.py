"""Capa do portal no v8: a transmissão ao vivo e a TV Câmara
(docs/specs/cms/capa-videos.md)."""

import re
from dataclasses import fields, replace
from datetime import timezone as fuso
from pathlib import Path
from unittest import mock

import pytest
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.template.loader import render_to_string
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from model_bakery import baker

from cmj.cms.conferencia.capa import ConferidorDaCapa
from cmj.cms.conferencia.conferencia import ResultadoDaConferencia
from cmj.cms.models import Caminho, Pagina, Secao, Visibilidade
from cmj.cms.services import s_capa
from cmj.cms.services.s_acesso_rapido import BlocoDeAcessoRapido
from cmj.cms.services.s_capa import (
    BlocoDeDestaquesPrincipais,
    BlocoDeNoticiasDosParlamentares,
    BlocosDaCapa,
    MontadorDaCapa,
)
from cmj.cms.services.s_capa_videos import (
    BlocoDaTransmissaoAoVivo,
    BlocoDaTvCamara,
    CandidatoDaTvCamara,
    CandidatosDaTvCamara,
    EscolhaDaTvCamara,
    JanelaDoRegistro,
    ProgramasDiarios,
    SecaoDoCanal,
    TransmissaoAoVivo,
)
from cmj.cms.services.s_videos import CartaoDeVideo, DadosDoVideo
from cmj.cms.tests.test_capa import abrir, ligada, miolo  # noqa: F401
from cmj.cms.tests.test_videos import (  # noqa: F401
    IFRAME,
    MINIATURA,
    Canal,
    dados_do_canal,
    leitor,
    migrar,
    pagina_de,
)
from cmj.cms.tests.varredura import VarreduraDoCodigo
from cmj.sigad.models import Classe, Documento
from cmj.sigad.views import PaginaInicialView
from cmj.videos.models import Video

pytestmark = pytest.mark.django_db

RESTRITO = Documento.STATUS_RESTRICT
HORA = timezone.timedelta(hours=1)
CSS = (
    Path(__file__).resolve().parents[3]
    / "_frontend/v8/src/css/temas/oficial/elementos.css"
)
GRAVADO, AO_VIVO, AGENDADO = "none", "live", "upcoming"


def iso(momento):
    return momento.astimezone(fuso.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Tv(Canal):
    """O espelho do canal e uma seção antiga. Cada vídeo é publicado há tantas horas;
    o estado, a estreia e o início real ficam no registro, como a coleta os grava, e a
    cópia deles no documento, que o portal atual lê."""

    def __init__(self):
        super().__init__()
        self.agora = timezone.now()

    def em(self, horas):
        return self.agora - horas * HORA

    def do_canal(
        self,
        titulo,
        horas,
        vid,
        estado=GRAVADO,
        estreia=None,
        inicio_real=None,
        miniaturas=None,
        **campos,
    ):
        dados = dados_do_canal(vid, snippet__liveBroadcastContent=estado)
        if estreia is not None:
            dados["liveStreamingDetails"] = {"scheduledStartTime": iso(estreia)}
        if inicio_real is not None:
            dados.setdefault("liveStreamingDetails", {})["actualStartTime"] = iso(
                inicio_real
            )
        if miniaturas is not None:
            dados["snippet"]["thumbnails"] = miniaturas
        campos.setdefault("public_date", self.em(horas))
        documento = self.video(titulo, 0, vid=vid, dados=dados, **campos)
        Documento.objects.filter(pk=documento.pk).update(extra_data=dados)
        return documento

    def antigo(self, titulo, horas, **campos):
        """Página de vídeo de uma seção antiga, sem registro: conta como gravado."""
        campos.setdefault("public_date", self.em(horas))
        return self.video(titulo, 0, classe=self.antigos, codigo=IFRAME, **campos)


@pytest.fixture
def tv():
    return Tv()


def titulos(usuario=None, **opcoes):
    _candidatos, escolhidos = BlocoDaTvCamara(**opcoes).escolhidos(
        usuario or AnonymousUser()
    )
    return [candidato.titulo for candidato in escolhidos]


def no_ar(usuario=None, **opcoes):
    transmissao = TransmissaoAoVivo(**opcoes).de(usuario or AnonymousUser())
    return transmissao.titulo if transmissao else None


def bloco(html, nome):
    capa = miolo(html)
    if f'data-cms="{nome}"' not in capa:
        return ""
    inicio = capa.index(f'data-cms="{nome}"')
    return capa[inicio : capa.index("</section>", inicio)]


def candidato(pk, titulo, estado=DadosDoVideo.GRAVADO, estreia=None, video_id=None):
    return CandidatoDaTvCamara(
        pk=pk,
        secao_id=1,
        inicio=None,
        titulo=titulo,
        visibilidade=Visibilidade.PUBLICA,
        video_id=video_id,
        estado=estado,
        estreia=estreia,
    )


# --- Escolha dos vídeos da TV Câmara -------------------------------------------------


@pytest.mark.spec("CMS-CVI-001")
@pytest.mark.spec("CMS-CVI-004")
@pytest.mark.spec("CMS-CVI-005")
def test_tv_camara_escolhe_os_mais_novos_com_um_de_cada_programa_diario(
    tv, leitor, abrir
):
    tv.do_canal("Reunião restrita", 0.2, "restr_ID_1", visibilidade=RESTRITO)
    tv.do_canal("Fora das listas", 0.5, "fora_ID_01", listar=False)
    tv.do_canal("1ª Sessão Ordinária de dezembro", 1, "sessao_ID1")
    tv.do_canal("Entrevista com a presidente", 2, "entrev_ID1")
    tv.do_canal("2ª sessão ordinária de novembro", 3, "sessao_ID2")
    # o título com dois nomes entra pelo que ainda não tem vídeo e conta para ele
    tv.do_canal("Manhã CMJ e sessão ordinária", 4, "manha_ID_1")
    tv.do_canal("Manhã CMJ de ontem", 5, "manha_ID_2")
    # a página sem registro, de uma seção antiga, conta como gravado
    tv.antigo("Entrevista antiga", 6)
    tv.do_canal("Depois dos quatro", 7, "depois_ID1")
    # sem data de publicação, restrita e com o nome do programa: não é candidata
    tv.antigo("Sessão ordinária 15/05/2019", 0, visibilidade=RESTRITO, public_date=None)
    # publicação futura: não é candidata para ninguém
    tv.do_canal("Publicação futura", -2, "futuro_ID1")
    migrar()

    esperados = [
        "1ª Sessão Ordinária de dezembro",
        "Entrevista com a presidente",
        "Manhã CMJ e sessão ordinária",
        "Entrevista antiga",
    ]
    assert titulos() == esperados
    # quem lê restritas vê a restrita com data (D6), e a sem data não tira a sessão
    assert titulos(leitor) == ["Reunião restrita"] + esperados[:3]
    assert titulos(abrir.superusuario) == ["Reunião restrita"] + esperados[:3]
    assert Pagina.objects.filter(titulo="Sessão ordinária 15/05/2019").exists()
    candidatas = CandidatosDaTvCamara().de(abrir.superusuario)
    assert "Sessão ordinária 15/05/2019" not in [c.titulo for c in candidatas]
    assert "Publicação futura" not in [c.titulo for c in candidatas]
    # a página sem registro conta como gravado
    (antiga,) = [c for c in candidatas if c.titulo == "Entrevista antiga"]
    assert (antiga.video_id, antiga.estado) == (None, DadosDoVideo.GRAVADO)
    assert len(CandidatosDaTvCamara(teto=3).de(AnonymousUser())) == 3

    # o empate de publicação é desfeito pela criação mais nova e pelo número da página
    entrevista = Pagina.objects.get(titulo="Entrevista com a presidente")
    Pagina.objects.filter(titulo="1ª Sessão Ordinária de dezembro").update(
        inicio=entrevista.inicio, created=entrevista.created - HORA
    )
    assert titulos()[:2] == [
        "Entrevista com a presidente",
        "1ª Sessão Ordinária de dezembro",
    ]
    Pagina.objects.filter(titulo="1ª Sessão Ordinária de dezembro").update(
        created=entrevista.created
    )
    sessao = Pagina.objects.get(titulo="1ª Sessão Ordinária de dezembro")
    primeiro = max((sessao, entrevista), key=lambda pagina: pagina.pk)
    assert titulos()[0] == primeiro.titulo


@pytest.mark.spec("CMS-CVI-004")
@pytest.mark.spec("CMS-CVI-043")
def test_programas_diarios_numa_lista_fechada_comparada_como_texto():
    programas = ProgramasDiarios()
    assert programas.nomes == (
        "manhã cmj",
        "doação de corpos",
        "nada se perde",
        "sessão ordinária",
    )
    assert programas.contidos("SESSÃO ORDINÁRIA e Manhã CMJ") == (
        "manhã cmj",
        "sessão ordinária",
    )
    assert programas.contidos("Entrevista") == ()
    # o nome é texto, não expressão
    assert ProgramasDiarios(nomes=("a.c",)).contidos("abc") == ()
    assert ProgramasDiarios(nomes=("a.c",)).contidos("xa.cx") == ("a.c",)
    # o título com mais de um nome conta para o primeiro que ainda não tem vídeo
    escolha = EscolhaDaTvCamara()
    escolhidos = escolha.dos(
        [
            candidato(1, "Sessão ordinária 1"),
            candidato(2, "Manhã CMJ e sessão ordinária"),
            candidato(3, "Manhã CMJ 2"),
            candidato(4, "Nada se perde e manhã cmj"),
            candidato(5, "Nada se perde 2"),
        ]
    )
    assert [c.pk for c in escolhidos] == [1, 2, 4]


@pytest.mark.spec("CMS-CVI-002")
@pytest.mark.spec("CMS-CVI-003")
@pytest.mark.spec("CMS-CVI-012")
def test_agendados_primeiro_so_com_estreia_na_janela(tv):
    tv.do_canal("Gravado novo", 1, "gravad_ID1")
    tv.do_canal(
        "Agendado amanhã", 2, "agenda_ID1", AGENDADO, estreia=tv.agora + 20 * HORA
    )
    tv.do_canal("Agendado sem data", 3, "agenda_ID2", AGENDADO)
    tv.do_canal("Preso no ar", 40, "preso_ID_1", AO_VIVO, inicio_real=tv.em(40))
    tv.do_canal(
        "Agendado que não aconteceu",
        50,
        "agenda_ID3",
        AGENDADO,
        estreia=tv.em(30),
    )
    tv.do_canal("Agendado atrasado", 60, "agenda_ID4", AGENDADO, estreia=tv.em(2))
    tv.do_canal("Gravado antigo", 70, "gravad_ID2")
    tv.do_canal("Gravado mais antigo", 80, "gravad_ID3")
    migrar()
    # os agendados com estreia na janela entram primeiro, mas a ordem é a das
    # candidatas; o agendado fora da janela e o registro preso não entram nem como
    # gravados
    assert titulos() == [
        "Gravado novo",
        "Agendado amanhã",
        "Agendado atrasado",
        "Gravado antigo",
    ]
    # até quatro agendados
    agendados = [
        candidato(n, f"Agendado {n}", DadosDoVideo.AGENDADO, tv.agora + n * HORA)
        for n in range(1, 7)
    ]
    escolhidos = EscolhaDaTvCamara().dos([candidato(0, "Gravado")] + agendados)
    assert [c.pk for c in escolhidos] == [1, 2, 3, 4]
    # a janela: a data existe e foi há menos de 24 horas, ou ainda não chegou
    janela = JanelaDoRegistro(relogio=lambda: tv.agora)
    assert janela.aceita(tv.em(23.9)) and janela.aceita(tv.agora + 5 * HORA)
    assert not janela.aceita(tv.em(24)) and not janela.aceita(None)
    # a data sem fuso é lida em UTC
    assert janela.aceita(tv.em(1).astimezone(fuso.utc).replace(tzinfo=None))


@pytest.mark.spec("CMS-CVI-001")
@pytest.mark.spec("CMS-CVI-010")
def test_pagina_sem_endereco_nao_e_candidata_nem_transmissao(tv):
    tv.do_canal("Sessão no ar", 1, "noar_ID_01", AO_VIVO, inicio_real=tv.em(1))
    tv.do_canal("Cópia no ar", 0.5, "noar_ID_02", AO_VIVO, inicio_real=tv.em(0.5))
    tv.do_canal("Gravado sem endereço", 0.8, "gravad_ID0")
    for n in range(1, 5):
        tv.do_canal(f"Gravado {n}", 1 + n, f"gravad_ID{n}")
    migrar()
    # a página de vídeo mais nova e a transmissão mais nova ficam sem endereço
    Caminho.objects.filter(
        pagina__titulo__in=["Cópia no ar", "Gravado sem endereço"], canonico=True
    ).delete()

    # não ocupa vaga: a TV Câmara continua com quatro cartões, sem ela
    candidatas = [c.titulo for c in CandidatosDaTvCamara().de(AnonymousUser())]
    assert "Gravado sem endereço" not in candidatas and "Cópia no ar" not in candidatas
    videos = BlocoDaTvCamara().dados(AnonymousUser())
    assert [cartao.titulo for cartao in videos.cartoes] == [
        "Gravado 1",
        "Gravado 2",
        "Gravado 3",
        "Gravado 4",
    ]
    # a transmissão passa à próxima no ar dentro da janela
    assert no_ar() == "Sessão no ar"
    ao_vivo = BlocoDaTransmissaoAoVivo().dados(AnonymousUser())
    assert [cartao.titulo for cartao in ao_vivo.cartoes] == ["Sessão no ar"]
    # sem outra no ar com endereço, o bloco some
    Caminho.objects.filter(pagina__titulo="Sessão no ar", canonico=True).delete()
    assert no_ar() is None
    assert not BlocoDaTransmissaoAoVivo().dados(AnonymousUser())


@pytest.mark.spec("CMS-CVI-006")
def test_bloco_sem_video_nao_aparece(tv, abrir, ligada):
    assert not BlocoDaTvCamara().dados(AnonymousUser())
    assert not BlocoDaTransmissaoAoVivo().dados(AnonymousUser())
    capa = miolo(abrir().content.decode())
    assert 'data-cms="capa-tv-camara"' not in capa
    assert 'data-cms="capa-ao-vivo"' not in capa


# --- Transmissão ao vivo -------------------------------------------------------------


@pytest.mark.spec("CMS-CVI-010")
@pytest.mark.spec("CMS-CVI-011")
@pytest.mark.spec("CMS-CVI-012")
def test_transmissao_e_a_que_comecou_por_ultimo_dentro_da_janela(tv, abrir):
    tv.do_canal("Sessão no ar", 1, "noar_ID_01", AO_VIVO, inicio_real=tv.em(1))
    tv.do_canal(
        "Cópia vertical no ar", 0.5, "noar_ID_02", AO_VIVO, inicio_real=tv.em(0.5)
    )
    tv.do_canal("Sem início real", 3, "noar_ID_03", AO_VIVO)
    tv.do_canal("Preso no ar", 40, "preso_ID_1", AO_VIVO, inicio_real=tv.em(40))
    # a publicação ficou muito antes do início real: vale o início real
    tv.do_canal("Agendada cedo", 50, "noar_ID_04", AO_VIVO, inicio_real=tv.em(1.5))
    # sem data de publicação, ou com publicação futura, não conta para ninguém
    tv.do_canal(
        "Sem data no ar",
        0,
        "noar_ID_05",
        AO_VIVO,
        inicio_real=tv.agora,
        visibilidade=RESTRITO,
        public_date=None,
    )
    tv.do_canal("Futura no ar", -1, "noar_ID_06", AO_VIVO, inicio_real=tv.agora)
    # o registro em transmissão sem página no cms não aparece
    baker.make(
        Video,
        vid="sem_pagina1",
        json=dados_do_canal("sem_pagina1", snippet__liveBroadcastContent=AO_VIVO),
    )
    migrar()

    # duas no ar: a de publicação mais nova (D5)
    assert no_ar() == "Cópia vertical no ar"
    assert no_ar(abrir.superusuario) == "Cópia vertical no ar"
    Pagina.objects.filter(titulo="Cópia vertical no ar").update(listar=False)
    assert no_ar() == "Sessão no ar"
    # o estado é lido a cada pedido: a coleta muda o estado e a transmissão sai
    registro = Video.objects.get(vid="noar_ID_01")
    registro.json["snippet"]["liveBroadcastContent"] = GRAVADO
    registro.save()
    # sem início real, vale a publicação da página
    assert no_ar() == "Sem início real"
    Pagina.objects.filter(titulo="Sem início real").update(inicio=tv.em(30))
    # o preso há mais de 24 horas fica de fora; a agendada cedo começou há pouco
    assert no_ar() == "Agendada cedo"
    assert no_ar(teto=2) is None
    Pagina.objects.filter(titulo="Agendada cedo").update(
        visibilidade=Visibilidade.PRIVADA
    )
    # o preso não aparece em nenhum dos dois blocos
    assert no_ar() is None
    assert "Preso no ar" not in titulos()
    assert not BlocoDaTransmissaoAoVivo().dados(AnonymousUser())


# --- Blocos na capa ------------------------------------------------------------------


@pytest.mark.spec("CMS-CVI-020")
@pytest.mark.spec("CMS-CVI-021")
@pytest.mark.spec("CMS-CVI-023")
@pytest.mark.spec("CMS-CVI-041")
@pytest.mark.spec("CMS-CVI-043")
def test_blocos_com_os_cartoes_na_capa(tv, abrir, ligada, leitor):
    no_ar = tv.do_canal(
        "Sessão no ar", 0.5, "noar_ID_01", AO_VIVO, inicio_real=tv.em(0.5)
    )
    tv.do_canal("Gravado & novo", 1, "gravad_ID1")
    tv.do_canal(
        "Agendado amanhã", 2, "agenda_ID1", AGENDADO, estreia=tv.agora + 20 * HORA
    )
    tv.do_canal("Restrito", 3, "restr_ID_1", visibilidade=RESTRITO)
    tv.do_canal("Gravado antigo", 4, "gravad_ID2")
    tv.do_canal("Gravado mais antigo", 5, "gravad_ID3")
    migrar()
    # o título que chega ao cms com marcação sai com escape
    pagina = pagina_de(no_ar)
    Pagina.objects.filter(pk=pagina.pk).update(titulo="Sessão <b>no ar</b>")
    html = abrir().content.decode()
    capa = miolo(html)
    # a ordem: a transmissão vem entre o Acesso Rápido e os destaques; a TV Câmara, depois
    # dos destaques e das sessões, antes das notícias
    assert capa.index('data-cms="capa-ao-vivo"') < capa.index(
        'data-cms="capa-tv-camara"'
    )
    nomes = [bloco.NOME for bloco in BlocosDaCapa.padrao().blocos]
    assert nomes[:3] == [
        BlocoDeAcessoRapido.NOME,
        BlocoDaTransmissaoAoVivo.NOME,
        BlocoDeDestaquesPrincipais.NOME,
    ]
    assert nomes.index(BlocoDaTvCamara.NOME) < nomes.index(
        BlocoDeNoticiasDosParlamentares.NOME
    )

    ao_vivo = bloco(html, "capa-ao-vivo")
    assert (
        '<h2 id="cms-capa-ao-vivo"><span data-cms="ao-vivo">Ao vivo agora</span> '
        "na TV Câmara</h2>"
    ) in ao_vivo
    url = f"/{pagina.caminhos.get(canonico=True).endereco}"
    # o título, com escape, a miniatura e o botão levam à página do vídeo; sem player
    assert f'<h3><a href="{url}">Sessão &lt;b&gt;no ar&lt;/b&gt;</a></h3>' in ao_vivo
    assert (
        f'<a data-cms="miniatura" href="{url}" tabindex="-1" aria-hidden="true"><img'
    ) in ao_vivo
    assert (
        f'<a data-cms="assistir" href="{url}" '
        'aria-label="Assistir agora: Sessão &lt;b&gt;no ar&lt;/b&gt;">'
    ) in ao_vivo
    assert ao_vivo.count("<a ") == ao_vivo.count(f'href="{url}"') == 3
    assert "<iframe" not in ao_vivo and "<script" not in ao_vivo
    assert ao_vivo.count('<svg class="v8-icone v8-tocar">') == 1

    videos = bloco(html, "capa-tv-camara")
    assert '<h2 id="cms-capa-tv-camara">TV Câmara</h2>' in videos
    assert re.findall(r"<h3><a href=\"[^\"]+\">([^<]+)</a></h3>", videos) == [
        "Gravado &amp; novo",
        "Agendado amanhã",
        "Gravado antigo",
        "Gravado mais antigo",
    ]
    assert videos.count('<svg class="v8-icone v8-tocar">') == videos.count("<img") > 0
    assert '<span data-cms="duracao">1:02:03</span>' in videos
    assert '<span data-cms="visualizacoes">1234 visualizações</span>' in videos
    assert "<time datetime=" in videos
    assert "Estreia programada para" in videos
    assert "Restrito" not in videos and "Restrita" not in videos
    # o identificador do vídeo só aparece dentro do endereço da miniatura
    assert videos.count("gravad_ID1") == 1
    assert f'src="{MINIATURA.format("gravad_ID1")}"' in videos
    assert "segredo-da-coleta" not in capa and "Título no canal" not in capa
    assert tv.sigad.dono.email not in capa

    # quem lê restritas vê a restrita, marcada
    do_leitor = bloco(abrir(usuario=leitor).content.decode(), "capa-tv-camara")
    (restrito,) = [c for c in do_leitor.split("<article")[1:] if "Restrito" in c]
    assert "data-restrita" in restrito
    assert '<span data-cms="restrita">Restrita</span>' in restrito
    Pagina.objects.filter(pk=pagina.pk).update(visibilidade=Visibilidade.RESTRITA)
    ao_vivo = bloco(abrir(usuario=leitor).content.decode(), "capa-ao-vivo")
    assert "data-restrita" in ao_vivo and ">Restrita</span>" in ao_vivo


@pytest.mark.spec("CMS-CVI-021")
@pytest.mark.spec("CMS-CVI-024")
def test_titulo_do_cartao_igual_na_capa_e_na_lista_e_grade(tv):
    cartao = CartaoDeVideo(titulo="Vídeo", url="/galerias/videos/video")
    na_lista = render_to_string(
        "v8/partials/cms/cartao_de_video.html", {"video": cartao}
    )
    na_capa = render_to_string(
        "v8/partials/cms/cartao_de_video.html",
        {"video": cartao, "nivel_do_titulo": 3},
    )
    # na lista de vídeos o título continua de segundo nível
    assert '<h2><a href="/galerias/videos/video">Vídeo</a></h2>' in na_lista
    assert '<h3><a href="/galerias/videos/video">Vídeo</a></h3>' in na_capa
    css = CSS.read_text()
    regra = re.search(
        r'\[data-cms="cartao-de-video"\]:not\(\[class\]\) :is\(h2, h3\) \{([^}]+)\}',
        css,
    )
    assert regra and "font-size: 1rem" in regra.group(1)
    assert '[data-cms="cartao-de-video"]:not([class]) h2 {' not in css
    # na lista de vídeos, quantas colunas couberem
    assert "repeat(auto-fill, minmax(min(100%, 16rem), 1fr))" in css
    # na capa, que tem sempre quatro, dois a dois ou os quatro lado a lado
    capa = re.sub(r"/\*.*?\*/", "", CSS.with_name("capa.css").read_text(), flags=re.S)
    assert re.findall(
        r'\[data-cms="capa-tv-camara"\] > \[data-cms="cartoes-de-video"\] \{\s*'
        r"grid-template-columns: repeat\((\d), minmax\(0, 1fr\)\);",
        capa,
    ) == ["2", "4"]


@pytest.mark.spec("CMS-CVI-024")
def test_tarja_da_transmissao_so_o_aviso_no_acento_e_o_pulso_para():
    css = re.sub(r"/\*.*?\*/", "", CSS.with_name("capa.css").read_text(), flags=re.S)
    inicio = css.index('[data-cms="capa"] > [data-cms="capa-ao-vivo"] {')
    tarja = css[inicio : css.index("\n  }\n", inicio)]
    # a única coisa na cor de acento é o aviso
    assert tarja.count("--cor-acento") == 1
    aviso = tarja[tarja.index('[data-cms="ao-vivo"] {') :]
    assert "background: var(--cor-acento);" in aviso
    botao = tarja[tarja.index('[data-cms="assistir"] {') :]
    assert "background: var(--cor-sobre-zona);" in botao
    assert "color: var(--cor-zona);" in botao
    # o pulso dura menos de cinco segundos e se zera com prefers-reduced-motion
    vezes = int(
        re.search(
            r"animation: v8-pulsa var\(--duracao-pulso\) \S+ (\d+) both;", aviso
        ).group(1)
    )
    tokens = CSS.with_name("tokens.css").read_text()
    batida, sem_movimento = re.findall(r"--duracao-pulso: (\d+)ms;", tokens)
    assert vezes * int(batida) < 5000 and int(sem_movimento) == 0
    # a miniatura ao lado do texto só em tela larga
    assert re.search(
        r"@media \(width >= 48rem\) \{\s*@container capa \(width >= 40rem\) \{\s*"
        r'\[data-cms="capa"\] > '
        r'\[data-cms="capa-ao-vivo"\]:has\(\[data-cms="miniatura"\]\) \{\s*'
        r"grid-template-columns",
        css,
    )


@pytest.mark.spec("CMS-CVI-022")
def test_veja_mais_videos_leva_a_secao_do_canal_pelos_dados(tv, abrir, ligada, leitor):
    tv.do_canal("Do canal", 2, "canal_ID_1")
    # a mais nova é de uma seção antiga, sem registro: não decide a seção
    tv.antigo("Antiga mais nova", 1)
    migrar()
    videos = bloco(abrir().content.decode(), "capa-tv-camara")
    secao = Secao.objects.get(origem_id=tv.videos.pk)
    endereco = secao.caminhos.get(canonico=True).endereco
    assert endereco == "galerias/videos"
    assert (
        f'<p data-cms="veja-mais"><a href="/{endereco}">Veja mais vídeos</a></p>'
        in (videos)
    )
    # sem candidata que aponte registro, sem link
    assert SecaoDoCanal().endereco([candidato(1, "Antiga")], AnonymousUser()) == ""
    # sem leitura da seção, sem link
    interna = tv.sigad.classe(
        "Interna", template_classe=7, visibilidade=Classe.STATUS_RESTRICT
    )
    migrar()
    restrita = Secao.objects.get(origem_id=interna.pk)
    candidata = CandidatoDaTvCamara(
        pk=1,
        secao_id=restrita.pk,
        inicio=None,
        titulo="x",
        visibilidade=Visibilidade.PUBLICA,
        video_id=1,
    )
    assert SecaoDoCanal().endereco([candidata], AnonymousUser()) == ""
    assert SecaoDoCanal().endereco([candidata], leitor) == (
        f"/{restrita.caminhos.get(canonico=True).endereco}"
    )
    # o bloco só com vídeos antigos aparece sem o link
    Pagina.objects.filter(titulo="Do canal").update(listar=False)
    videos = bloco(abrir().content.decode(), "capa-tv-camara")
    assert "Antiga mais nova" in videos and "Veja mais vídeos" not in videos


# --- Segurança -----------------------------------------------------------------------


@pytest.mark.spec("CMS-CVI-040")
@pytest.mark.spec("CMS-CVI-042")
def test_blocos_seguem_a_leitura_e_ignoram_parametros(tv, abrir, ligada):
    tv.do_canal("No ar", 0.5, "noar_ID_01", AO_VIVO, inicio_real=tv.em(0.5))
    tv.do_canal("Gravado", 1, "gravad_ID1")
    tv.do_canal(
        "Miniatura de fora",
        2,
        "defora_ID1",
        miniaturas={"high": {"url": "https://exemplo.invalid/alta.jpg"}},
    )
    migrar()
    html = abrir().content.decode()
    com = abrir("?video=x&vid=noar_ID_02&secao=1&teto=99").content.decode()
    for nome in ("capa-ao-vivo", "capa-tv-camara"):
        assert bloco(html, nome) == bloco(com, nome)
    # a miniatura de host fora da lista fechada não aparece
    videos = bloco(html, "capa-tv-camara")
    (de_fora,) = [c for c in videos.split("<article")[1:] if "Miniatura de" in c]
    assert "<img" not in de_fora and "exemplo.invalid" not in videos
    # a página que deixou de ser lida some dos dois blocos, sem cópia nova
    Pagina.objects.filter(titulo__in=["No ar", "Gravado"]).update(
        visibilidade=Visibilidade.PRIVADA
    )
    html = abrir().content.decode()
    assert bloco(html, "capa-ao-vivo") == ""
    assert re.findall(
        r"<h3><a href=\"[^\"]+\">([^<]+)</a></h3>", bloco(html, "capa-tv-camara")
    ) == ["Miniatura de fora"]


@pytest.mark.spec("CMS-CVI-041")
def test_do_registro_as_consultas_leem_so_o_estado_e_a_data(tv):
    assert [campo.name for campo in fields(CandidatoDaTvCamara)] == [
        "pk",
        "secao_id",
        "inicio",
        "titulo",
        "visibilidade",
        "video_id",
        "estado",
        "estreia",
    ]
    tv.do_canal("No ar", 0.5, "noar_ID_01", AO_VIVO, inicio_real=tv.em(0.5))
    migrar()
    with CaptureQueriesContext(connection) as candidatas:
        CandidatosDaTvCamara().de(AnonymousUser())
    with CaptureQueriesContext(connection) as transmissao:
        TransmissaoAoVivo().de(AnonymousUser())
    for capturadas, do_registro, fora in (
        (candidatas, "scheduledStartTime", "actualStartTime"),
        (transmissao, "actualStartTime", "scheduledStartTime"),
    ):
        (sql,) = [q["sql"] for q in capturadas.captured_queries]
        assert "liveBroadcastContent" in sql and do_registro in sql
        for reservado in (fora, "statistics", "thumbnails", "description", "etag"):
            assert reservado not in sql
        assert '"videos_video"."owner_id"' not in sql


@pytest.mark.spec("CMS-CVI-044")
@pytest.mark.spec("CMS-CAP-046")
def test_unico_pedido_a_outra_origem_sao_as_miniaturas(tv, abrir, ligada):
    tv.do_canal("No ar", 0.5, "noar_ID_01", AO_VIVO, inicio_real=tv.em(0.5))
    for n in range(6):
        tv.do_canal(f"Gravado {n}", 1 + n, f"gravad_ID{n}")
    migrar()
    capa = miolo(abrir().content.decode())
    # os links das soluções, que a pessoa escolhe seguir, são dos blocos delas
    # (capa-solucoes.md, CMS-CSO-044)
    capa = capa[: capa.index('data-cms="capa-solucoes-da-camara"')]
    de_fora = re.findall(r'(?:src|href)="(https?://[^"]+)"', capa)
    # até cinco imagens, de host da lista fechada, sem script nem quadro
    assert len(de_fora) == 5
    assert all(endereco.startswith("https://i.ytimg.com/") for endereco in de_fora)
    for imagem in re.findall(r'<img src="https://[^>]+>', capa):
        assert 'loading="lazy"' in imagem and 'referrerpolicy="no-referrer"' in imagem
    assert "<iframe" not in capa and "youtube.com" not in capa
    assert not re.search(r"<script[^>]+src=\"https?://", capa)


@pytest.mark.spec("CMS-CVI-045")
def test_falha_de_um_bloco_fica_registrada_so_com_a_classe_do_erro(tv, abrir, ligada):
    class Quebrada:
        def de(self, usuario):
            raise ValueError("Sessão secreta em /galerias/videos/secreta")

    montador = MontadorDaCapa(
        BlocosDaCapa(
            (
                BlocoDaTransmissaoAoVivo(transmissao=Quebrada()),
                BlocoDaTvCamara(candidatos=Quebrada()),
            )
        )
    )
    with mock.patch.object(s_capa.logger, "error") as registro:
        assert montador.montar(AnonymousUser()).blocos == ()
    mensagens = " ".join(
        chamada.args[0] % chamada.args[1:] for chamada in registro.call_args_list
    )
    assert registro.call_count == 2
    assert "ValueError" in mensagens
    assert "secreta" not in mensagens and "galerias" not in mensagens
    assert "private" in abrir()["Cache-Control"]


@pytest.mark.spec("CMS-CVI-046")
def test_blocos_fazem_numero_fixo_de_consultas_sem_servico_de_fora(tv):
    tv.do_canal("No ar", 0.5, "noar_ID_01", AO_VIVO, inicio_real=tv.em(0.5))
    tv.do_canal("Gravado 1", 1, "gravad_ID1")
    migrar()

    def consultas():
        with CaptureQueriesContext(connection) as capturadas:
            ao_vivo = BlocoDaTransmissaoAoVivo().dados(AnonymousUser())
            videos = BlocoDaTvCamara().dados(AnonymousUser())
        return len(ao_vivo.cartoes), len(videos.cartoes), capturadas

    consultas()
    um_antes, videos_antes, antes = consultas()
    for n in range(2, 9):
        tv.do_canal(f"Gravado {n}", n, f"gravad_ID{n}")
    migrar()
    um, quatro, capturadas = consultas()
    assert (um_antes, videos_antes) == (1, 1) and (um, quatro) == (1, 4)
    assert len(capturadas) == len(antes)
    # a consulta das candidatas traz no máximo 100 páginas; a da transmissão, cinco
    sql = " ".join(q["sql"] for q in capturadas.captured_queries)
    assert "LIMIT 100" in sql and "LIMIT 5" in sql
    for modulo in ("cmj/cms/services/s_capa_videos.py",):
        varredura = VarreduraDoCodigo.do_arquivo(modulo)
        for cliente in ("requests", "urllib.request", "httpx", "googleapiclient"):
            assert not varredura.importa(cliente)
        assert not varredura.importa("cmj.videos.functions")
        assert not varredura.importa("cmj.videos.tasks")


# --- Conferência ---------------------------------------------------------------------


@pytest.mark.spec("CMS-CVI-030")
def test_conferencia_compara_os_videos_e_a_transmissao(tv, abrir, ligada):
    class Coletor:
        def pedir(self, endereco, v8):
            return abrir(endereco)

    tv.do_canal("1ª sessão ordinária", 1, "sessao_ID1")
    tv.do_canal("Entrevista", 2, "entrev_ID1")
    tv.do_canal("2ª sessão ordinária", 3, "sessao_ID2")
    tv.do_canal("Manhã CMJ", 4, "manha_ID_1")
    tv.do_canal("Audiência", 5, "audien_ID1")
    tv.do_canal("Outro", 6, "outro_ID_1")
    migrar()
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert resultado.contagens["capa_videos_conferidos"] == 4
    assert resultado.contagens["capa_transmissoes_conferidas"] == 0
    assert resultado.diferencas == []

    # a transmissão: com um só registro no ar, os dois lados mostram o mesmo
    tv.do_canal("No ar", 0.5, "noar_ID_01", AO_VIVO, inicio_real=tv.em(0.5))
    migrar()
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert resultado.contagens["capa_transmissoes_conferidas"] == 1
    assert resultado.diferencas == []
    # a que só o portal atual mostra é diferença
    Pagina.objects.filter(titulo="No ar").update(listar=False)
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert [d.campo for d in resultado.diferencas] == ["transmissao_ao_vivo"]
    # um vídeo do cms que o portal atual não tem na lista é diferença
    Pagina.objects.filter(titulo="No ar").update(listar=True)
    Pagina.objects.filter(titulo="Entrevista").update(visibilidade=Visibilidade.PRIVADA)
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert sorted(d.campo for d in resultado.diferencas) == ["tv_camara"]


@pytest.mark.spec("CMS-CVI-030")
def test_conferencia_aponta_ordem_tela_e_transmissao_so_do_cms(tv, abrir, ligada):
    class Coletor:
        def pedir(self, endereco, v8):
            return abrir(endereco)

    class TituloTrocado:
        """Os escolhidos do bloco, com o primeiro título trocado: a tela mostra outro."""

        def escolhidos(self, usuario):
            candidatos, escolhidos = BlocoDaTvCamara().escolhidos(usuario)
            primeiro = replace(escolhidos[0], titulo="Título que a tela não mostra")
            return candidatos, [primeiro] + escolhidos[1:]

    for n in range(5):
        tv.do_canal(f"Gravado {n}", 1 + n, f"gravad_ID{n}")
    tv.do_canal("No ar", 0.5, "noar_ID_01", AO_VIVO, inicio_real=tv.em(0.5))
    tv.do_canal("Outra no ar", 0.8, "noar_ID_02", AO_VIVO, inicio_real=tv.em(0.8))
    migrar()

    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert resultado.diferencas == []
    assert resultado.contagens["capa_telas_conferidas"] == 1
    assert resultado.contagens["capa_videos_conferidos"] == 4
    assert resultado.contagens["capa_transmissoes_conferidas"] == 2

    # a tela com um título que o bloco do cms não escolheu
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor(), tv_camara=TituloTrocado()).comparar(resultado)
    assert resultado.contagens["capa_telas_conferidas"] == 1
    assert [d.campo for d in resultado.diferencas] == ["tv_camara_na_tela"]

    # a transmissão do cms fora dos registros que o portal atual tem em transmissão
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(
        Coletor(),
        ao_vivo_do_portal_atual=lambda _obj: Video.objects.filter(vid="noar_ID_02"),
    ).comparar(resultado)
    assert [(d.campo, d.detalhe) for d in resultado.diferencas] == [
        ("transmissao_ao_vivo", "só o cms mostra a transmissão")
    ]

    # os mesmos quatro vídeos em outra ordem
    do_atual = PaginaInicialView().get_ultimos_videos()
    invertidos = list(reversed(do_atual))
    assert len(invertidos) == 4
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor(), videos_do_portal_atual=lambda: invertidos).comparar(
        resultado
    )
    assert [d.campo for d in resultado.diferencas] == ["tv_camara"]
