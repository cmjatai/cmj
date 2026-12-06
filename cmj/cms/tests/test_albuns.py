"""Álbuns (docs/specs/cms/albuns.md)."""

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import Album, Bloco, Caminho, Divergencia, Midia, Pagina, Secao
from cmj.cms.services.s_albuns import AlbunsQueOUsuarioLe, MontadorDeAlbuns
from cmj.cms.services.s_caminhos import ResolvedorDeCaminhos
from cmj.cms.services.s_listagem import NumeroDaPagina
from cmj.cms.tests.test_galeria import Redacao
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, Documento
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db

RESTRITO = Documento.STATUS_RESTRICT
GALERIA = Documento.TD_GALERIA_PUBLICA


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


def pagina_de(documento):
    return Pagina.objects.get(origem_papel="sigad.documento", origem_id=documento.id)


class Acervo(Redacao):
    """O cenário da galeria, mais a seção de álbuns e documentos de galeria."""

    def __init__(self):
        super().__init__()
        s = self.sigad
        self.galerias = s.classe("Galerias", template_classe=2)
        self.imagens = s.classe("Imagens", pai=self.galerias, template_classe=2)
        self.dia = timezone.now() - timezone.timedelta(days=300)

    def album_publico(self, titulo, dias, fotos=None, **campos):
        """Documento de galeria, com uma parte de galeria que cita fotos do acervo."""
        campos.setdefault("public_date", self.dia + timezone.timedelta(days=dias))
        raiz = self.sigad.pagina(self.imagens, titulo, tipo=GALERIA, **campos)
        conteiner = self.sigad.conteiner(raiz)
        parte = self.sigad.parte(conteiner, Documento.TPD_GALLERY, ordem=1)
        for ordem, foto in enumerate(self.fotos if fotos is None else fotos, 1):
            self.citar(parte, foto, ordem)
        return raiz

    def noticia_com_galeria(self, titulo, dias, fotos=None, **campos):
        campos.setdefault("public_date", self.dia + timezone.timedelta(days=dias))
        raiz = self.noticia(titulo, **campos)
        self.galeria(raiz, self.fotos[:2] if fotos is None else fotos)
        return raiz


@pytest.fixture
def acervo():
    return Acervo()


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


@pytest.mark.spec("CMS-ALB-001")
@pytest.mark.spec("CMS-ALB-002")
@pytest.mark.spec("CMS-ALB-003")
def test_documento_de_galeria_vira_pagina_de_album_com_a_galeria(acervo):
    raiz = acervo.album_publico(
        "Sessão solene",
        5,
        descricao="<p>Fotos da sessão</p>",
        texto="<p>Foi assim.</p>",
    )
    resultado = migrar()

    assert resultado.contagens.get("paginas_adiadas", 0) == 0
    pagina = pagina_de(raiz)
    assert (pagina.tipo, pagina.titulo, pagina.inicio) == (
        "galeria",
        "Sessão solene",
        raiz.public_date,
    )
    assert [b.tipo for b in pagina.blocos.order_by("ordem")] == ["texto", "galeria"]
    galeria = pagina.blocos.get(tipo="galeria")
    assert galeria.itens.count() == 3
    # as imagens citadas são do acervo: mídias de álbum, só com os registros
    assert Album.objects.count() == 1
    assert Midia.objects.filter(album__isnull=False).count() == 3

    # a seção de álbuns e a do Banco de Imagens têm apresentações diferentes
    secoes = dict(Secao.objects.values_list("titulo", "apresentacao"))
    assert secoes["Imagens"] == "galerias"
    banco = acervo.sigad.classe("Acervo 2026", template_classe=5)
    migrar()
    assert Secao.objects.get(origem_id=banco.id).apresentacao == "acervo"

    resolvedor = ResolvedorDeCaminhos()
    assert resolvedor.resolver(raiz.slug, AnonymousUser()).tipo == "pagina:galeria"
    assert resolvedor.resolver(acervo.imagens.slug, None).tipo == "secao:galerias"
    assert resolvedor.resolver(banco.slug, None).tipo == "secao:acervo"
    ligados = DespachoDoCms().tipos()
    assert ligados.tela_de("pagina:galeria") is not None
    assert ligados.tela_de("secao:galerias") is not None
    # a seção do acervo tem a tela dela (docs/specs/cms/acervo.md)
    assert ligados.tela_de("secao:acervo") is not None


# --- Página de álbum ---------------------------------------------------------------


@pytest.mark.spec("CMS-ALB-010")
@pytest.mark.spec("CMS-ALB-011")
def test_endereco_do_album_abre_a_pagina_com_a_grade_de_miniaturas(
    acervo, abrir, leitor
):
    raiz = acervo.album_publico("Sessão solene", 5, descricao="<p>Fotos da sessão</p>")
    reservado = acervo.album_publico("Reunião interna", 6, visibilidade=RESTRITO)
    migrar()

    resposta = abrir(raiz.slug)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    assert "<h1>Sessão solene</h1>" in html
    assert "Fotos da sessão" in html
    galeria = pagina_de(raiz).blocos.get(tipo="galeria")
    assert (
        f'data-cms-bloco="galeria" data-largura="normal" id="galeria-{galeria.pk}"'
        in html
    )
    assert html.count("<li>\n            <a href=") == 3 or html.count('.256"') == 3

    assert abrir(reservado.slug).status_code == 404
    assert abrir(reservado.slug, leitor).status_code == 200


# --- Lista de álbuns ---------------------------------------------------------------


@pytest.mark.spec("CMS-ALB-020")
@pytest.mark.spec("CMS-ALB-021")
@pytest.mark.spec("CMS-ALB-023")
@pytest.mark.spec("CMS-ALB-030")
@pytest.mark.spec("CMS-ALB-031")
def test_lista_tem_as_galerias_de_todo_o_portal_que_o_usuario_le(acervo, leitor):
    acervo.album_publico("Álbum antigo", 1)
    acervo.noticia_com_galeria("Notícia com fotos", 9)
    acervo.album_publico("Álbum novo", 5)
    acervo.album_publico("Álbum interno", 7, visibilidade=RESTRITO)
    acervo.album_publico("Fora da lista", 8, listar=False)
    acervo.album_publico("Embargado", 900)
    acervo.album_publico("Sem fotos", 6, fotos=[])
    acervo.noticia("Notícia sem galeria")
    migrar()
    albuns = AlbunsQueOUsuarioLe()

    def titulos(usuario):
        return [bloco.pagina.titulo for bloco in albuns.do(usuario)]

    assert titulos(AnonymousUser()) == [
        "Notícia com fotos",
        "Álbum novo",
        "Álbum antigo",
    ]
    assert titulos(leitor) == [
        "Notícia com fotos",
        "Álbum interno",
        "Álbum novo",
        "Álbum antigo",
    ]
    # o álbum interno do acervo continua fora do alcance: só a página que o cita aparece
    assert not Album.service.visiveis(AnonymousUser(), Album.objects.all()).exists()

    pronto = MontadorDeAlbuns().montar(
        Secao.objects.get(titulo="Imagens"), leitor, NumeroDaPagina()
    )
    assert [c.restrita for c in pronto.cartoes] == [False, True, False, False]


@pytest.mark.spec("CMS-ALB-020")
@pytest.mark.spec("CMS-ALB-021")
@pytest.mark.spec("CMS-ALB-022")
@pytest.mark.spec("CMS-ALB-024")
@pytest.mark.spec("CMS-ALB-032")
@pytest.mark.spec("CMS-ALB-033")
def test_tela_mostra_os_cartoes_paginados_com_link_para_a_galeria(acervo, abrir):
    primeiro = acervo.album_publico(
        "Posse & festa", 50, descricao="<p>Fotos da <i>posse</i></p>"
    )
    for n in range(25):
        acervo.album_publico(f"Álbum {n:02d}", n, fotos=acervo.fotos[:1])
    migrar()
    endereco = acervo.imagens.slug

    resposta = abrir(endereco)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    inicio = html.index('<section data-cms="albuns">')
    lista = html[inicio : html.index("</section>", inicio)]
    assert "<h1>Imagens</h1>" in lista
    assert lista.count('data-cms="cartao-de-album"') == 24
    galeria = pagina_de(primeiro).blocos.get(tipo="galeria")
    assert (
        f'<a href="/{primeiro.slug}#galeria-{galeria.pk}">Posse &amp; festa</a>'
        in lista
    )
    assert "Fotos da posse" in lista and "<i>posse</i>" not in lista
    assert '<span data-cms="fotos">3 fotos</span>' in lista
    assert '<span data-cms="fotos">1 foto</span>' in lista
    citacao = Caminho.objects.filter(
        origem_papel=MontadorDeAlbuns.PAPEL_DA_CITACAO,
        midia__itens_de_galeria__bloco=galeria,
    ).order_by("midia__itens_de_galeria__ordem")
    assert f'src="/{citacao.first().endereco}.512"' in lista
    assert f'href="/{endereco}?page=2" rel="next"' in lista
    assert acervo.sigad.dono.email not in lista and "sigad/2026" not in lista
    # trilha: a seção acima com link e a seção da lista por último
    assert f'href="/{acervo.galerias.slug}"' in html

    segunda = abrir(f"{endereco}?page=2&x=%3Cy%3E").content.decode()
    assert segunda.count('data-cms="cartao-de-album"') == 2
    assert "<y>" not in segunda
    for invalida in ("3", "0", "abc"):
        assert abrir(f"{endereco}?page={invalida}").status_code == 404
    # a seção acima, também de galerias, abre a mesma lista
    assert (
        abrir(acervo.galerias.slug).content.decode().count('data-cms="cartao-de-album"')
        == 24
    )


@pytest.mark.spec("CMS-ALB-030")
def test_secao_restrita_responde_como_inexistente(acervo, abrir, leitor):
    interna = acervo.sigad.classe(
        "Interna", template_classe=2, visibilidade=Classe.STATUS_RESTRICT
    )
    acervo.album_publico("Sessão solene", 5)
    migrar()
    assert abrir(interna.slug).status_code == 404
    assert abrir(interna.slug, leitor).status_code == 200

    antes = {m: m.objects.count() for m in (Pagina, Caminho, Bloco, Divergencia)}
    assert abrir(acervo.imagens.slug).status_code == 200
    assert antes == {m: m.objects.count() for m in antes}


@pytest.mark.spec("CMS-ALB-034")
def test_lista_faz_numero_fixo_de_consultas(acervo):
    for n in range(26):
        acervo.album_publico(f"Álbum {n:02d}", n, fotos=acervo.fotos[:1])
    migrar()
    secao = Secao.objects.get(titulo="Imagens")
    montador = MontadorDeAlbuns()

    def consultas():
        with CaptureQueriesContext(connection) as feitas:
            pronto = montador.montar(secao, AnonymousUser(), NumeroDaPagina())
        return len(feitas), pronto

    antes, _ = consultas()
    for n in range(30):
        acervo.album_publico(f"Mais {n:02d}", 100 + n)
    migrar()
    depois, pronto = consultas()
    assert depois == antes <= 8
    assert len(pronto.cartoes) == 24
    assert pronto.cartoes[0].fotos == 3
