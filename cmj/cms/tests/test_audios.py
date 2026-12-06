"""Áudios e rádio (docs/specs/cms/audios.md)."""

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from model_bakery import baker

from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.migrador.transformacao import Acertos
from cmj.cms.models import Bloco, Caminho, Divergencia, Pagina, Secao
from cmj.cms.services.s_audios import MontadorDoAudio
from cmj.cms.services.s_caminhos import ResolvedorDeCaminhos
from cmj.cms.services.s_listagem import ListaDaSecao, MontadorDaListagem, NumeroDaPagina
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.tests.varredura import VarreduraDoCodigo
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, Documento
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db

RESTRITO = Documento.STATUS_RESTRICT
AUDIO = Documento.TD_AUDIO_NEWS
FAIXA = "https://w.soundcloud.com/player/?url=faixa"
TRANSMISSAO = "https://player.exemplo.invalid/radio"
ISOLAMENTO = (
    'sandbox="allow-scripts allow-same-origin allow-forms allow-presentation '
    'allow-popups allow-popups-to-escape-sandbox"'
)


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


def pagina_de(documento):
    return Pagina.objects.get(origem_papel="sigad.documento", origem_id=documento.id)


def codigo(endereco):
    return (
        f'<iframe height="40" src="{endereco}" onload="alert(1)"></iframe>'
        "<script>alert(2)</script>"
    )


class Estudio:
    """A seção de áudios, a seção da rádio, restrita na origem, e os áudios delas."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        self.galerias = s.classe("Galerias")
        self.audios = s.classe("Audios", pai=self.galerias, template_classe=6)
        self.radio = s.classe(
            "Radio CMJ", template_classe=6, visibilidade=Classe.STATUS_RESTRICT
        )
        assert self.radio.slug == "radio-cmj"
        self.dia = timezone.now() - timezone.timedelta(days=300)

    def audio(self, titulo, dias, classe=None, endereco=FAIXA, **campos):
        """Página de áudio com uma parte de áudio, com o código do player colado."""
        campos.setdefault("public_date", self.dia + timezone.timedelta(days=dias))
        raiz = self.sigad.pagina(classe or self.audios, titulo, tipo=AUDIO, **campos)
        conteiner = self.sigad.conteiner(raiz)
        self.sigad.parte(
            conteiner, Documento.TPD_AUDIO, ordem=1, texto=codigo(endereco)
        )
        return raiz


@pytest.fixture
def estudio():
    return Estudio()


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


@pytest.mark.spec("CMS-AUD-001")
@pytest.mark.spec("CMS-AUD-002")
def test_documento_de_audio_vira_pagina_de_audio_com_o_player(estudio):
    parlamentar = baker.make("parlamentares.Parlamentar", nome_parlamentar="Fulana")
    raiz = estudio.audio(
        "Entrevista <b>da semana</b>",
        5,
        descricao="<p>Resumo</p>",
        texto="<p>Texto do documento.</p>",
    )
    raiz.parlamentares.add(parlamentar)
    resultado = migrar()

    assert resultado.contagens.get("paginas_adiadas", 0) == 0
    pagina = pagina_de(raiz)
    assert (pagina.tipo, pagina.titulo, pagina.inicio, pagina.listar) == (
        "audio",
        "Entrevista da semana",
        raiz.public_date,
        True,
    )
    assert "Resumo" in pagina.descricao
    assert list(pagina.parlamentares.all()) == [parlamentar]
    assert [b.tipo for b in pagina.blocos.order_by("ordem")] == [
        "texto",
        "incorporacao",
    ]
    # do código colado só o endereço do iframe é aproveitado
    player = pagina.blocos.get(tipo="incorporacao")
    assert (player.endereco, player.texto, player.video) == (FAIXA, "", None)

    resolvedor = ResolvedorDeCaminhos()
    assert resolvedor.resolver(raiz.slug, AnonymousUser()).tipo == "pagina:audio"
    assert resolvedor.resolver(estudio.audios.slug, None).tipo == "secao:audios"
    ligados = DespachoDoCms().tipos()
    assert ligados.tela_de("pagina:audio") is not None
    assert ligados.tela_de("secao:audios") is not None


@pytest.mark.spec("CMS-AUD-002")
@pytest.mark.spec("CMS-AUD-034")
def test_copia_e_telas_nao_importam_cliente_de_rede():
    """A proteção de rede do ``conftest`` reprova qualquer conexão externa nos demais
    testes; aqui se confere que o código da parte nem importa cliente de rede."""
    for modulo in (
        "cmj/cms/services/s_audios.py",
        "cmj/cms/services/s_listagem.py",
        "cmj/cms/services/s_incorporacao.py",
    ):
        varredura = VarreduraDoCodigo.do_arquivo(modulo)
        for cliente in ("requests", "urllib.request", "httpx"):
            assert not varredura.importa(cliente), (modulo, cliente)


@pytest.mark.spec("CMS-AUD-003")
@pytest.mark.spec("CMS-AUD-013")
def test_secao_da_radio_migra_publica_e_a_pagina_abre_no_endereco_dela(estudio, abrir):
    ao_vivo = estudio.audio("Ao Vivo", 1, classe=estudio.radio, endereco=TRANSMISSAO)
    outra = estudio.sigad.classe(
        "Interna", template_classe=6, visibilidade=Classe.STATUS_RESTRICT
    )
    escondida = estudio.audio("Reservada pela seção", 2, classe=outra)
    migrar()

    assert Acertos().secao_publica("radio-cmj")
    radio = Secao.objects.get(origem_id=estudio.radio.id)
    assert (radio.visibilidade, radio.visibilidade_efetiva) == (0, 0)
    assert ao_vivo.slug == "radio-cmj/ao-vivo"
    resposta = abrir(ao_vivo.slug)
    assert resposta.status_code == 200
    assert f'<iframe src="{TRANSMISSAO}"' in resposta.content.decode()
    # o endereço da seção passa a abrir a lista dela, com a página da rádio
    lista = abrir(estudio.radio.slug)
    assert lista.status_code == 200
    assert f'<a href="/{ao_vivo.slug}">Ao Vivo</a>' in lista.content.decode()
    assert not Divergencia.objects.filter(
        tipo="pagina_publica_sob_secao_restrita", origem_id=ao_vivo.id
    ).exists()

    # o acerto é só da rádio: outra seção restrita continua escondendo a página dela
    assert abrir(escondida.slug).status_code == 404
    assert abrir(outra.slug).status_code == 404


# --- Página de áudio ---------------------------------------------------------------


@pytest.mark.spec("CMS-AUD-010")
@pytest.mark.spec("CMS-AUD-011")
@pytest.mark.spec("CMS-AUD-012")
@pytest.mark.spec("CMS-AUD-031")
@pytest.mark.spec("CMS-AUD-033")
def test_pagina_de_audio_usa_a_tela_da_noticia_com_o_player_baixo(estudio, abrir):
    parlamentar = baker.make("parlamentares.Parlamentar", nome_parlamentar="Fulana")
    anterior = estudio.audio("Programa de ontem", 4)
    atual = estudio.audio(
        "Programa & debate",
        5,
        endereco=TRANSMISSAO,
        descricao="<p>Resumo do <i>programa</i></p>",
    )
    atual.parlamentares.add(parlamentar)
    proxima = estudio.audio("Programa de amanhã", 6)
    estudio.audio("Fora da lista", 5, listar=False)
    estudio.audio("De outra seção", 5, classe=estudio.radio)
    noticia = estudio.sigad.pagina_simples(
        estudio.audios, "Notícia na seção", tipo=Documento.TD_NEWS
    )
    # numa notícia, o mesmo endereço continua na proporção de vídeo
    conteiner = Documento.objects.get(
        raiz=noticia, tipo=Documento.TPD_CONTAINER_SIMPLES
    )
    estudio.sigad.parte(
        conteiner, Documento.TPD_AUDIO, ordem=8, texto=codigo(TRANSMISSAO)
    )
    migrar()

    resposta = abrir(atual.slug)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    inicio = html.index('<article data-cms="pagina"')
    artigo = html[inicio : html.index("</article>", inicio)]
    assert "<h1>Programa &amp; debate</h1>" in artigo
    assert "<i>programa</i>" in artigo and "Publicada em" in artigo
    assert "Fulana" in artigo
    # o host não é de áudio, mas a página é: o player sai baixo, isolado como os outros
    assert 'data-cms="incorporacao" data-formato="audio"' in artigo
    assert 'data-formato="video"' not in artigo
    assert f'<iframe src="{TRANSMISSAO}"' in artigo and ISOLAMENTO in artigo
    for sobra in ("onload", "alert(", 'height="40"', estudio.sigad.dono.email):
        assert sobra not in html
    # anterior e próxima: áudios da mesma seção, com a marca de listagem
    vizinhas = html[html.index('data-cms="vizinhas"') :]
    assert f'href="/{anterior.slug}" rel="prev"' in vizinhas
    assert f'href="/{proxima.slug}" rel="next"' in vizinhas
    for ausente in ("Fora da lista", "De outra seção", "Notícia na seção"):
        assert ausente not in html
    assert 'data-cms="relacionadas"' not in html

    da_noticia = abrir(noticia.slug).content.decode()
    assert 'data-cms="incorporacao" data-formato="video"' in da_noticia


@pytest.mark.spec("CMS-AUD-011")
@pytest.mark.spec("CMS-AUD-030")
def test_pagina_restrita_so_aparece_para_quem_a_le(estudio, abrir, leitor):
    publica = estudio.audio("Aberto", 5)
    restrita = estudio.audio("Reservado", 6, visibilidade=RESTRITO)
    migrar()

    assert abrir(restrita.slug).status_code == 404
    assert abrir(restrita.slug, leitor).status_code == 200
    do_anonimo = abrir(estudio.audios.slug).content.decode()
    assert do_anonimo.count('data-cms="cartao"') == 1 and "Reservado" not in do_anonimo
    do_leitor = abrir(estudio.audios.slug, leitor).content.decode()
    assert do_leitor.count('data-cms="cartao"') == 2
    assert '<span data-cms="restrita">Restrita</span>' in do_leitor
    assert "Reservado" not in abrir(publica.slug).content.decode()
    assert "Reservado" in abrir(publica.slug, leitor).content.decode()

    lista = ListaDaSecao(Pagina.Tipo.AUDIO)
    secao = Secao.objects.get(origem_id=estudio.audios.id)
    assert lista.da(secao, AnonymousUser()).count() == 1
    assert lista.da(secao, leitor).count() == 2


# --- Lista de áudios ---------------------------------------------------------------


@pytest.mark.spec("CMS-AUD-020")
@pytest.mark.spec("CMS-AUD-021")
@pytest.mark.spec("CMS-AUD-022")
@pytest.mark.spec("CMS-AUD-032")
@pytest.mark.spec("CMS-AUD-033")
def test_lista_mostra_os_audios_da_secao_no_cartao_da_listagem(estudio, abrir):
    parlamentar = baker.make("parlamentares.Parlamentar", nome_parlamentar="Fulana")
    mais_novo = estudio.audio(
        "Posse & festa", 50, descricao="<p>Resumo da <i>posse</i></p>"
    )
    mais_novo.parlamentares.add(parlamentar)
    com_imagem = estudio.audio("Com imagem", 49)
    estudio.sigad.imagem(
        Documento.objects.get(raiz=com_imagem, tipo=Documento.TPD_CONTAINER_SIMPLES),
        ordem=2,
    )
    for n in range(24):
        estudio.audio(f"Programa {n:02d}", n)
    estudio.audio("Fora da lista", 60, listar=False)
    estudio.sigad.pagina_simples(
        estudio.audios, "Notícia na seção", tipo=Documento.TD_NEWS
    )
    migrar()
    endereco = estudio.audios.slug

    resposta = abrir(endereco)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    inicio = html.index('<section data-cms="listagem">')
    lista = html[inicio : html.index("</section>", inicio)]
    assert "<h1>Audios</h1>" in lista
    assert lista.count('data-cms="cartao"') == 24
    assert lista.index("Posse &amp; festa") < lista.index("Com imagem")
    assert f'<a href="/{mais_novo.slug}">Posse &amp; festa</a>' in lista
    assert "Resumo da posse" in lista and "<i>posse</i>" not in lista
    assert "Fulana" in lista
    imagem = Caminho.objects.get(
        canonico=True, midia__blocos__pagina=pagina_de(com_imagem)
    )
    assert f'src="/{imagem.endereco}.512"' in lista
    # o cartão não traz o player: a lista não carrega nada de outra origem
    assert "<iframe" not in html and "soundcloud" not in html
    for ausente in ("Fora da lista", "Notícia na seção", estudio.sigad.dono.email):
        assert ausente not in html
    assert f'href="/{endereco}?page=2" rel="next"' in lista
    assert f'href="/{estudio.galerias.slug}"' in html

    segunda = abrir(f"{endereco}?page=2&x=%3Cy%3E").content.decode()
    assert segunda.count('data-cms="cartao"') == 2 and "<y>" not in segunda
    for invalida in ("3", "0", "abc"):
        assert abrir(f"{endereco}?page={invalida}").status_code == 404


@pytest.mark.spec("CMS-AUD-022")
@pytest.mark.spec("CMS-AUD-030")
def test_secao_sem_audio_mostra_o_aviso_e_nao_grava_nada(estudio, abrir, leitor):
    interna = estudio.sigad.classe(
        "Interna", template_classe=6, visibilidade=Classe.STATUS_RESTRICT
    )
    estudio.sigad.pagina_simples(estudio.audios, "Só notícia", tipo=Documento.TD_NEWS)
    migrar()

    html = abrir(estudio.audios.slug).content.decode()
    assert '<p data-cms="vazia">Não há áudios nesta seção.</p>' in html
    assert "Só notícia" not in html
    assert abrir(interna.slug).status_code == 404
    assert abrir(interna.slug, leitor).status_code == 200

    antes = {m: m.objects.count() for m in (Pagina, Caminho, Bloco, Divergencia)}
    assert abrir(estudio.audios.slug).status_code == 200
    assert antes == {m: m.objects.count() for m in antes}


@pytest.mark.spec("CMS-AUD-034")
def test_lista_e_pagina_fazem_numero_fixo_de_consultas(estudio):
    for n in range(26):
        estudio.audio(f"Áudio {n:02d}", n)
    migrar()
    secao = Secao.objects.get(origem_id=estudio.audios.id)
    montador = MontadorDaListagem(lista=ListaDaSecao(Pagina.Tipo.AUDIO))
    da_pagina = MontadorDoAudio()
    pagina = Pagina.objects.filter(tipo="audio").order_by("inicio")[10]

    def consultas():
        with CaptureQueriesContext(connection) as da_lista:
            pronto = montador.montar(secao, AnonymousUser(), NumeroDaPagina())
        with CaptureQueriesContext(connection) as do_audio:
            da_pagina.montar(pagina, AnonymousUser())
        return len(da_lista), len(do_audio), pronto

    lista_antes, audio_antes, _ = consultas()
    for n in range(30):
        estudio.audio(f"Mais {n:02d}", 100 + n)
    migrar()
    lista_depois, audio_depois, pronto = consultas()
    assert lista_depois == lista_antes <= 12
    assert audio_depois == audio_antes <= 18
    assert len(pronto.cartoes) == 24
