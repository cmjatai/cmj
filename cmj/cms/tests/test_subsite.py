"""Subsite (docs/specs/cms/subsite.md)."""

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import Bloco, Caminho, Divergencia, Pagina, Secao
from cmj.cms.services.s_caminhos import ResolvedorDeCaminhos
from cmj.cms.services.s_listagem import (
    ListaDaSecao,
    MontadorDaListagem,
    NumeroDaPagina,
    RelacionadasDaSecao,
)
from cmj.cms.services.s_subsite import (
    MioloDaCapa,
    MioloPronto,
    MontadorDoSubsite,
    TemasDeSubsite,
)
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, Documento
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db

NOTICIA = Documento.TD_NEWS
RESTRITA = Documento.STATUS_RESTRICT
CAPA_DE_SUBSITE = 501


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


def secao_de(classe):
    return Secao.objects.get(origem_papel="sigad.classe", origem_id=classe.id)


class Escola:
    """Um subsite com capa, sob Institucional, e notícias relacionadas a ele."""

    def __init__(self, titulo="Egel", **campos):
        s = self.sigad = CenarioDoSigad()
        self.institucional = s.classe("Institucional")
        self.noticias = s.classe("Noticias")
        self.classe = s.classe(
            titulo, pai=self.institucional, template_classe=500, **campos
        )
        self.capa = s.pagina_simples(
            self.classe,
            "Quem Somos",
            template_doc=CAPA_DE_SUBSITE,
            texto="<p>Equipe da <b>escola</b></p>",
        )
        self.classe.capa = self.capa
        self.classe.save()
        self.dia = timezone.now() - timezone.timedelta(days=200)

    def noticia(self, titulo, dias, relacionada=True, classe=None, **campos):
        campos.setdefault("public_date", self.dia + timezone.timedelta(days=dias))
        raiz = self.sigad.pagina_simples(
            classe or self.noticias, titulo, tipo=NOTICIA, **campos
        )
        if relacionada:
            raiz.classes_relacionadas.add(self.classe)
        return raiz


@pytest.fixture
def escola():
    return Escola()


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser(email="s@cms.teste", password="x")


@pytest.fixture
def leitor(django_user_model):
    usuario = django_user_model.objects.create_user(email="l@cms.teste", password="x")
    usuario.groups.add(Group.objects.get(name=GROUP_SIGAD_VIEW_STATUS_RESTRITOS))
    return django_user_model.objects.get(pk=usuario.pk)


@pytest.fixture
def abrir(superusuario, monkeypatch):
    monkeypatch.setattr(
        DespachanteDoPortal, "_despacho_padrao", DespachoDoCms().despacho()
    )

    def pedir(endereco, usuario=None, metodo="get"):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
            "value"
        ]
        return getattr(cliente, metodo)(f"/{endereco}")

    return pedir


def trecho(html, marca, fim):
    inicio = html.index(marca)
    return html[inicio : html.index(fim, inicio)]


# --- Cópia e despacho --------------------------------------------------------------


@pytest.mark.spec("CMS-SUB-001")
@pytest.mark.spec("CMS-SUB-002")
@pytest.mark.spec("CMS-SUB-005")
@pytest.mark.spec("CMS-SUB-022")
def test_capa_de_subsite_e_copiada_e_a_secao_recebe_o_tema_dela(escola):
    s = escola.sigad
    escola.classe.metadata = {"styles": ".bg-subsite-capa { display: none }"}
    escola.classe.save()
    outro = s.classe(
        "Campanha",
        pai=escola.institucional,
        template_classe=500,
        metadata={"styles": "body { background: url(//mal.exemplo/x) }"},
    )
    resultado = migrar()

    capa = Pagina.objects.get(origem_papel="sigad.documento", origem_id=escola.capa.id)
    assert capa.tipo == "pagina"
    assert resultado.contagens.get("paginas_adiadas", 0) == 0
    secao = secao_de(escola.classe)
    assert (secao.apresentacao, secao.tema, secao.capa_id) == (
        "subsite",
        "egel",
        capa.pk,
    )
    assert secao_de(outro).tema == "padrao"
    # só a seção sem tema próprio sai como divergência; nenhum estilo é copiado
    assert list(
        Divergencia.objects.filter(tipo="estilo_livre_nao_copiado").values_list(
            "origem_id", flat=True
        )
    ) == [outro.id]
    assert not Secao.objects.filter(tema__contains="mal.exemplo").exists()

    resolvedor = ResolvedorDeCaminhos()
    for classe in (escola.classe, outro):
        alvo = resolvedor.resolver(classe.slug, AnonymousUser())
        assert alvo.tipo == "secao:subsite" == DespachoDoCms.TIPO_SUBSITE
    assert resolvedor.resolver(escola.capa.slug, AnonymousUser()).tipo == "pagina"
    assert DespachoDoCms().tipos().tela_de("secao:subsite") is not None

    temas = TemasDeSubsite()
    assert temas.de("egel").com_faixa is False
    assert temas.de("procuradoria-da-mulher").com_faixa is True
    assert temas.de('x" onload="alert(1)').nome == "padrao"
    assert temas.de("").nome == "padrao"
    assert set(TemasDeSubsite.TEMAS) == set(Secao.Tema.values)


# --- Exibição ----------------------------------------------------------------------


@pytest.mark.spec("CMS-SUB-006")
@pytest.mark.spec("CMS-SUB-010")
@pytest.mark.spec("CMS-SUB-011")
@pytest.mark.spec("CMS-SUB-012")
@pytest.mark.spec("CMS-SUB-015")
@pytest.mark.spec("CMS-SUB-016")
def test_tela_tem_a_faixa_o_miolo_a_apresentacao_e_as_noticias():
    escola = Escola("Procuradoria da Mulher")
    escola.noticia("Curso aberto", 3)
    escola.noticia("Sem relação", 4, relacionada=False)
    migrar()
    Secao.objects.filter(pk=secao_de(escola.classe).pk).update(
        tema="procuradoria-da-mulher"
    )
    secao = secao_de(escola.classe)
    pronto = MontadorDoSubsite().montar(secao, AnonymousUser(), NumeroDaPagina())
    imagem = Caminho.objects.get(midia__blocos__pagina=secao.capa, canonico=True)
    assert pronto.moldura.tema == "procuradoria-da-mulher"
    assert pronto.moldura.imagem_de_capa == f"/{imagem.endereco}"
    assert "Equipe da <b>escola</b>" in pronto.miolo.apresentacao
    # a apresentação e a imagem da faixa não se repetem no miolo
    assert [bloco.tipo for bloco in pronto.miolo.blocos] == ["texto"]
    assert "Primeiro" in pronto.miolo.blocos[0].texto
    assert [cartao.titulo for cartao in pronto.listagem.cartoes] == ["Curso aberto"]

    # sem faixa, a imagem fica no conteúdo
    Secao.objects.filter(pk=secao.pk).update(tema="egel")
    sem_faixa = MontadorDoSubsite().montar(secao_de(escola.classe), AnonymousUser())
    assert sem_faixa.moldura.imagem_de_capa == ""
    assert [bloco.tipo for bloco in sem_faixa.miolo.blocos] == ["texto", "imagem"]


@pytest.mark.spec("CMS-SUB-006")
@pytest.mark.spec("CMS-SUB-010")
@pytest.mark.spec("CMS-SUB-012")
@pytest.mark.spec("CMS-SUB-015")
@pytest.mark.spec("CMS-SUB-016")
@pytest.mark.spec("CMS-SUB-021")
def test_endereco_da_secao_abre_o_subsite_e_o_da_capa_leva_a_ele(escola, abrir):
    for n in range(26):
        escola.noticia(f"Relacionada {n:02d}", n)
    migrar()
    endereco = escola.classe.slug

    resposta = abrir(endereco)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    assert '<section data-cms="subsite" data-tema="egel">' in html
    assert "<h1>Egel</h1>" in html
    lateral = trecho(html, '<aside data-cms="lateral">', "</aside>")
    assert "Equipe da <b>escola</b>" in lateral
    assert lateral.count('data-cms="cartao"') == 24
    assert "Relacionada 25" in lateral and "Relacionada 01" not in lateral
    assert f'href="/{endereco}?page=2" rel="next"' in lateral
    miolo = trecho(html, '<div data-cms="miolo">', "<aside")
    assert "Primeiro <strong>parágrafo</strong>." in miolo
    assert "Equipe da" not in miolo
    # trilha: a seção acima com link e o subsite por último, sem link
    assert f'href="/{escola.institucional.slug}"' in html
    assert f'<a href="/{endereco}">Egel' not in html

    segunda = abrir(f"{endereco}?page=2").content.decode()
    assert segunda.count('data-cms="cartao"') == 2
    assert "Egel - página 2" in segunda
    for invalida in ("3", "0", "abc"):
        assert abrir(f"{endereco}?page={invalida}").status_code == 404

    pela_capa = abrir(escola.capa.slug)
    assert pela_capa.status_code == 302
    assert pela_capa["Location"] == f"/{endereco}"


@pytest.mark.spec("CMS-SUB-013")
@pytest.mark.spec("CMS-SUB-020")
def test_relacionadas_sao_as_que_o_usuario_le_de_qualquer_secao(escola, leitor):
    escola.noticia("Antiga", 1)
    escola.noticia("Nova", 9)
    escola.noticia("Da própria seção", 5, classe=escola.classe)
    escola.noticia("Da seção, sem relação", 6, relacionada=False, classe=escola.classe)
    escola.noticia("Interna", 7, visibilidade=RESTRITA)
    escola.noticia("Fora da lista", 8, listar=False)
    escola.noticia("Embargada", 900)
    migrar()
    secao = secao_de(escola.classe)
    lista = RelacionadasDaSecao()

    def titulos(usuario):
        return [pagina.titulo for pagina in lista.da(secao, usuario)]

    assert titulos(AnonymousUser()) == ["Nova", "Da própria seção", "Antiga"]
    assert titulos(leitor) == ["Nova", "Interna", "Da própria seção", "Antiga"]


@pytest.mark.spec("CMS-SUB-014")
@pytest.mark.spec("CMS-SUB-020")
def test_sem_capa_ou_sem_ler_a_capa_fica_o_titulo_e_as_noticias(escola, abrir, leitor):
    s = escola.sigad
    sem_capa = s.classe("Campanha", pai=escola.institucional, template_classe=500)
    reservado = s.classe(
        "Reservado",
        pai=escola.institucional,
        template_classe=500,
        visibilidade=Classe.STATUS_RESTRICT,
    )
    escola.noticia("Curso aberto", 3)
    migrar()
    Pagina.objects.filter(origem_id=escola.capa.id).update(visibilidade=RESTRITA)

    assert MioloDaCapa().de(secao_de(sem_capa), AnonymousUser(), True) == MioloPronto()
    resposta = abrir(sem_capa.slug)
    assert resposta.status_code == 200
    assert "<h1>Campanha</h1>" in resposta.content.decode()
    assert 'data-cms="vazia"' in resposta.content.decode()

    # a capa que o usuário não lê não entra, nem o texto de apresentação dela
    html = abrir(escola.classe.slug).content.decode()
    assert "Equipe da" not in html and "Primeiro" not in html
    assert "Curso aberto" in html
    do_leitor = abrir(escola.classe.slug, leitor).content.decode()
    assert "Equipe da" in do_leitor and "Primeiro" in do_leitor

    resposta = abrir(reservado.slug)
    assert resposta.status_code == 404
    assert "Reservado" not in resposta.content.decode()
    assert abrir(reservado.slug, leitor).status_code == 200

    antes = {m: m.objects.count() for m in (Pagina, Caminho, Bloco, Divergencia)}
    assert abrir(escola.classe.slug, metodo="head").status_code == 200
    assert "data-cms" not in abrir(escola.classe.slug, metodo="post").content.decode()
    assert antes == {m: m.objects.count() for m in antes}


@pytest.mark.spec("CMS-SUB-023")
def test_tela_faz_numero_fixo_de_consultas(escola, abrir):
    for n in range(26):
        escola.noticia(f"Relacionada {n:02d}", n)
    migrar()

    def consultas_de(endereco):
        abrir(endereco)
        with CaptureQueriesContext(connection) as consultas:
            assert abrir(endereco).status_code == 200
        return [c["sql"] for c in consultas if '"cms_' in c["sql"]]

    endereco = escola.classe.slug
    antes = len(consultas_de(endereco))
    conteiner = escola.sigad.conteiner(escola.capa, ordem=2)
    for n in range(8):
        escola.sigad.texto(conteiner, f"<p>Parágrafo {n}</p>", ordem=n + 1)
        escola.sigad.imagem(conteiner, ordem=n + 10)
    for n in range(40):
        escola.noticia(f"Mais {n:02d}", 30 + n)
    migrar()
    assert len(consultas_de(endereco)) <= antes <= 24
    pronto = MontadorDoSubsite().montar(
        secao_de(escola.classe), AnonymousUser(), NumeroDaPagina.de("2")
    )
    assert len(pronto.listagem.cartoes) == 24


@pytest.mark.spec("CMS-SUB-017")
def test_moldura_aceita_outro_miolo_e_outra_fonte_de_noticias(escola):
    """O que a página de parlamentar vai fazer: a mesma moldura, com outras peças."""
    escola.noticia("Relacionada", 1)
    propria = escola.noticia("Da própria seção", 2, relacionada=False)
    propria.classe = escola.classe
    propria.save()
    migrar()
    secao = secao_de(escola.classe)

    class MioloDeFicha:
        def de(self, secao, usuario, com_faixa):
            return MioloPronto(apresentacao="<p>Ficha</p>", imagem_de_capa="/capa.jpg")

    pronto = MontadorDoSubsite(
        miolo=MioloDeFicha(), noticias=MontadorDaListagem(lista=ListaDaSecao())
    ).montar(secao, AnonymousUser())
    assert (pronto.moldura.titulo, pronto.moldura.tema) == ("Egel", "egel")
    assert pronto.moldura.imagem_de_capa == "/capa.jpg"
    assert pronto.miolo.apresentacao == "<p>Ficha</p>"
    assert [cartao.titulo for cartao in pronto.listagem.cartoes] == ["Da própria seção"]
