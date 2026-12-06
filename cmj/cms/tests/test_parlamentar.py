"""Página do parlamentar (docs/specs/cms/parlamentar.md)."""

import datetime
from dataclasses import fields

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
from cmj.cms.models import Caminho, Pagina, Secao
from cmj.cms.services.s_caminhos import (
    EnderecosSobParlamentar,
    NoticiaSobParlamentar,
    ResolvedorDeCaminhos,
)
from cmj.cms.services.s_listagem import NumeroDaPagina
from cmj.cms.services.s_parlamentar import (
    CadastroDoParlamentar,
    DestinoSobParlamentar,
    FichaDoParlamentar,
    MenuDoParlamentar,
    MioloDoParlamentar,
    NoticiasDoParlamentar,
)
from cmj.cms.services.s_subsite import MontadorDoSubsite, TemasDeSubsite
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.cms.views.v_parlamentar import ParlamentarDoCmsView
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, Documento
from cmj.v8.services import s_portal
from sapl.base.models import Autor
from sapl.comissoes.models import (
    CargoComissao,
    Comissao,
    Composicao,
    Participacao,
    Periodo,
)
from sapl.parlamentares.models import (
    CargoMesa,
    ComposicaoMesa,
    Parlamentar,
    SessaoLegislativa,
)

pytestmark = pytest.mark.django_db

NOTICIA = Documento.TD_NEWS
RESTRITA = Documento.STATUS_RESTRICT
PAGINA_DE_PARLAMENTAR = 4
LISTA_DE_PARLAMENTARES = 3


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


def secao_de(classe):
    return Secao.objects.get(origem_papel="sigad.classe", origem_id=classe.id)


def canonico_de(documento):
    return Caminho.objects.get(
        canonico=True,
        pagina__origem_papel="sigad.documento",
        pagina__origem_id=documento.id,
    ).endereco


class Gabinetes:
    """Duas páginas de parlamentar sob a lista, e notícias ligadas a eles."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        self.noticias = s.classe("Noticias")
        self.institucional = s.classe("Institucional")
        self.lista = s.classe("Parlamentar", template_classe=LISTA_DE_PARLAMENTARES)
        self.ana = Parlamentar.objects.create(
            pk=990001,
            nome_completo="Ana Maria da Silva",
            nome_parlamentar="Ana",
            sexo="F",
            ativo=True,
            email="ana@camara.teste",
            telefone="(64) 3000-0001",
            biografia="<p>Professora e <b>vereadora</b>.</p>",
            equipe="### Equipe\n\n* João, chefe de gabinete",
            cpf="111.111.111-11",
            rg="RG-SECRETO",
            endereco_residencia="Rua Escondida, 99",
            data_nascimento=datetime.date(1970, 1, 2),
        )
        self.bia = Parlamentar.objects.create(
            pk=990002,
            nome_completo="Beatriz Souza",
            nome_parlamentar="Bia",
            sexo="F",
            ativo=False,
            email="bia@camara.teste",
            telefone="(64) 3000-0002",
        )
        self.da_ana = s.classe(
            "Ana",
            pai=self.lista,
            template_classe=PAGINA_DE_PARLAMENTAR,
            parlamentar=self.ana,
        )
        self.da_bia = s.classe(
            "Bia",
            pai=self.lista,
            template_classe=PAGINA_DE_PARLAMENTAR,
            parlamentar=self.bia,
        )
        self.dia = timezone.now() - timezone.timedelta(days=200)

    def noticia(self, titulo, dias, parlamentares=(), classe=None, **campos):
        campos.setdefault("tipo", NOTICIA)
        campos.setdefault("public_date", self.dia + timezone.timedelta(days=dias))
        raiz = self.sigad.pagina_simples(classe or self.noticias, titulo, **campos)
        raiz.parlamentares.set(parlamentares)
        return raiz

    def autor(self, parlamentar):
        return baker.make(
            Autor,
            content_type=ContentType.objects.get_for_model(Parlamentar),
            object_id=parlamentar.pk,
            nome=parlamentar.nome_parlamentar,
        )


@pytest.fixture
def gabinetes():
    return Gabinetes()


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


def mesas_e_comissoes(parlamentar):
    """Duas participações em Mesa e duas em comissão, em períodos diferentes."""
    for ano, cargo in ((2021, "Secretária"), (2023, "Presidente")):
        ComposicaoMesa.objects.create(
            parlamentar=parlamentar,
            cargo=baker.make(CargoMesa, descricao=cargo),
            sessao_legislativa=baker.make(
                SessaoLegislativa,
                numero=ano,
                data_inicio=datetime.date(ano, 1, 1),
                data_fim=datetime.date(ano + 1, 12, 31),
            ),
        )
    composicoes = []
    for ano, sigla in ((2022, "CCJ"), (2024, "CFO")):
        composicao = Composicao.objects.create(
            comissao=baker.make(Comissao, sigla=sigla, nome=f"Comissão {sigla}"),
            periodo=Periodo.objects.create(
                data_inicio=datetime.date(ano, 1, 1),
                data_fim=None if ano == 2024 else datetime.date(ano, 12, 31),
            ),
        )
        baker.make(
            Participacao,
            composicao=composicao,
            parlamentar=parlamentar,
            cargo=baker.make(CargoComissao, nome="Relatora"),
            data_designacao=datetime.date(ano, 1, 1),
        )
        composicoes.append(composicao)
    return composicoes


# --- Despacho ----------------------------------------------------------------------


@pytest.mark.spec("CMS-PAR-001")
@pytest.mark.spec("CMS-PAR-010")
def test_secao_de_parlamentar_tem_tela_propria_mesmo_com_capa(gabinetes):
    capa = gabinetes.sigad.pagina_simples(gabinetes.da_bia, "Gabinete da Bia")
    gabinetes.da_bia.capa = capa
    gabinetes.da_bia.save()
    migrar()

    resolvedor = ResolvedorDeCaminhos()
    for classe in (gabinetes.da_ana, gabinetes.da_bia):
        alvo = resolvedor.resolver(classe.slug, AnonymousUser())
        assert alvo.tipo == "secao:parlamentar" == DespachoDoCms.TIPO_PARLAMENTAR
    assert secao_de(gabinetes.da_bia).capa_id is not None
    ligados = DespachoDoCms().tipos()
    assert ligados.tela_de(DespachoDoCms.TIPO_PARLAMENTAR) is not None
    assert ligados.tela_de(DespachoDoCms.TIPO_NOTICIA_SOB_PARLAMENTAR) is not None

    # o tema vem da apresentação: nada é gravado na seção
    secao = secao_de(gabinetes.da_ana)
    assert secao.tema in ("", "padrao")
    assert TemasDeSubsite().da_secao(secao).nome == "parlamentar"
    assert "parlamentar" not in Secao.Tema.values


# --- Moldura, ficha e notícias -----------------------------------------------------


@pytest.mark.spec("CMS-PAR-010")
@pytest.mark.spec("CMS-PAR-011")
@pytest.mark.spec("CMS-PAR-012")
@pytest.mark.spec("CMS-PAR-013")
@pytest.mark.spec("CMS-PAR-020")
@pytest.mark.spec("CMS-PAR-021")
@pytest.mark.spec("CMS-PAR-031")
@pytest.mark.spec("CMS-PAR-042")
@pytest.mark.spec("CMS-PAR-044")
@pytest.mark.spec("CMS-PAR-045")
def test_tela_tem_a_faixa_o_menu_a_ficha_e_as_noticias(gabinetes, abrir):
    ana = gabinetes.ana
    Parlamentar.objects.filter(pk=ana.pk).update(
        fotografia="sapl/public/parlamentar/990001/foto.jpg",
        capa="sapl/public/parlamentar/990001/capa/capa.jpg",
    )
    ana.refresh_from_db()
    autor = gabinetes.autor(ana)
    for n in range(26):
        gabinetes.noticia(f"Notícia {n:02d}", n, parlamentares=[ana])
    migrar()
    endereco = gabinetes.da_ana.slug

    resposta = abrir(endereco)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    assert '<section data-cms="subsite" data-tema="parlamentar">' in html
    faixa = trecho(html, '<header data-cms="faixa">', "</header>")
    assert f'<img data-cms="capa" src="{ana.capa.url}" alt="">' in faixa
    # a fotografia é o avatar do v8: a variação recortada de 256 px, sem atraso
    assert (
        '<span class="v8-avatar-base" data-tamanho="xl" data-contorno>'
        '<img class="v8-avatar-base-imagem"'
        f' src="/api/parlamentares/parlamentar/{ana.pk}/fotografia.c256.jpg"'
        ' alt="" width="256" height="256">' in faixa
    )
    assert ana.fotografia.url not in faixa
    assert "<h1>Ana</h1>" in faixa
    menu = trecho(faixa, '<nav data-cms="menu-do-parlamentar"', "</nav>")
    assert [trecho(item, 'href="', '">')[6:] for item in menu.split("<li>")[1:]] == [
        f"/parl/{ana.pk}",
        f"/pesquisar/materia?autoria_is={autor.pk}",
        f"/parl/{ana.pk}/participacao",
        f"/parl/{ana.pk}/filiacao",
        f"/parl/{ana.pk}/mandato",
        f"/parl/{ana.pk}/afastamentoparlamentar",
    ]
    assert "Proposições" not in menu and "Usuário" not in menu

    miolo = trecho(html, '<div data-cms="miolo">', "<aside")
    for valor in ("Ana Maria da Silva", "ana@camara.teste", "(64) 3000-0001", "Sim"):
        assert valor in miolo
    assert "Professora e <b>vereadora</b>." in miolo
    assert "<h3" in miolo and "João, chefe de gabinete" in miolo

    lateral = trecho(html, '<aside data-cms="lateral">', "</aside>")
    assert lateral.count('data-cms="cartao"') == 24
    assert "Notícia 25" in lateral and "Notícia 01" not in lateral
    noticia = Pagina.objects.get(titulo="Notícia 25")
    assert f'href="/{noticia.caminhos.get(canonico=True).endereco}"' in lateral
    assert f'href="/{endereco}?page=2" rel="next"' in lateral

    # trilha: a lista de parlamentares com link e a seção por último, sem link; o
    # título do documento é o da seção
    trilha = trecho(html, '<nav class="v8-trilha"', "</nav>")
    assert f'href="/{gabinetes.lista.slug}"' in trilha
    assert f'href="/{endereco}"' not in trilha and "Ana" in trilha
    assert "<title>Ana" in html
    # nada de outro site
    assert "cdn." not in html and "chart" not in html.lower()

    segunda = abrir(f"{endereco}?page=2").content.decode()
    assert segunda.count('data-cms="cartao"') == 2
    for invalida in ("3", "0", "abc", "1;drop"):
        assert abrir(f"{endereco}?page={invalida}").status_code == 404


@pytest.mark.spec("CMS-PAR-011")
@pytest.mark.spec("CMS-PAR-012")
@pytest.mark.spec("CMS-PAR-021")
@pytest.mark.spec("CMS-PAR-022")
@pytest.mark.spec("CMS-PAR-023")
@pytest.mark.spec("CMS-PAR-032")
def test_o_que_o_cadastro_nao_tem_nao_aparece(gabinetes, abrir):
    Parlamentar.objects.filter(pk=gabinetes.bia.pk).update(
        biografia="<p> </p>", equipe="  "
    )
    migrar()

    html = abrir(gabinetes.da_bia.slug).content.decode()
    faixa = trecho(html, '<header data-cms="faixa">', "</header>")
    # sem capa, a faixa fica sem imagem; sem fotografia, as iniciais (V8-AVT-004)
    assert 'data-cms="capa"' not in faixa
    assert '<span class="v8-avatar-base-iniciais" aria-hidden="true">B</span>' in faixa
    # sem registro de autor, sem a atividade legislativa
    assert "Atividade Legislativa" not in faixa and "Mandatos" in faixa

    miolo = trecho(html, '<div data-cms="miolo">', "<aside")
    # inativa: sem e-mail e sem telefone
    assert "bia@camara.teste" not in miolo and "3000-0002" not in miolo
    assert "<dd>Não</dd>" in miolo
    for quadro in ("equipe", "biografia", "mesas", "comissoes"):
        assert f'data-cms="{quadro}"' not in miolo
    assert "Não há notícias deste parlamentar." in html


@pytest.mark.spec("CMS-PAR-022")
@pytest.mark.spec("CMS-PAR-043")
def test_biografia_e_equipe_saem_pela_politica_de_html(gabinetes, abrir):
    Parlamentar.objects.filter(pk=gabinetes.ana.pk).update(
        nome_parlamentar="Ana <b>Forte</b>",
        biografia=(
            '<p style="color: red; text-align: center" class="x" onclick="y()">Bio</p>'
            '<script>alert(1)</script><iframe src="https://mal.exemplo"></iframe>'
        ),
        equipe="### Equipe\n\n* João <script>alert(2)</script>\n* [Site](javascript:alert(3))",
    )
    migrar()

    ficha = CadastroDoParlamentar().ficha(gabinetes.ana.pk)
    for saida in (ficha.biografia, ficha.equipe):
        for proibido in (
            "<script",
            "onclick",
            "<iframe",
            "class=",
            "color",
            "javascript:",
        ):
            assert proibido not in saida
    assert 'style="text-align:center"' in ficha.biografia
    assert "<h3" in ficha.equipe and "<li>João" in ficha.equipe

    html = abrir(gabinetes.da_ana.slug).content.decode()
    assert "Ana &lt;b&gt;Forte&lt;/b&gt;" in html and "<b>Forte</b>" not in html
    assert "alert(" not in trecho(html, '<div data-cms="miolo">', "<aside")


@pytest.mark.spec("CMS-PAR-023")
@pytest.mark.spec("CMS-PAR-024")
def test_mesas_e_comissoes_na_ordem_com_o_link_da_composicao(gabinetes, abrir):
    # o número do registro não faz exceção: o 7 também mostra os quadros
    sete = Parlamentar.objects.create(
        pk=7, nome_completo="Sete", nome_parlamentar="Sete", sexo="M"
    )
    da_sete = gabinetes.sigad.classe(
        "Sete",
        pai=gabinetes.lista,
        template_classe=PAGINA_DE_PARLAMENTAR,
        parlamentar=sete,
    )
    ccj, cfo = mesas_e_comissoes(sete)
    migrar()

    ficha = CadastroDoParlamentar().ficha(7)
    assert [(m.cargo, m.inicio.year) for m in ficha.mesas] == [
        ("Presidente", 2023),
        ("Secretária", 2021),
    ]
    assert [(c.sigla, c.url) for c in ficha.comissoes] == [
        ("CFO", f"/comissao/composicao/{cfo.pk}"),
        ("CCJ", f"/comissao/composicao/{ccj.pk}"),
    ]

    miolo = trecho(
        abrir(da_sete.slug).content.decode(), '<div data-cms="miolo">', "<aside"
    )
    mesas = trecho(miolo, 'data-cms="mesas"', "</section>")
    assert mesas.index("Presidente") < mesas.index("Secretária")
    assert "01/2023 a 12/2024" in mesas
    comissoes = trecho(miolo, 'data-cms="comissoes"', "</section>")
    assert (
        f'<a href="/comissao/composicao/{cfo.pk}"><strong>CFO</strong> - Comissão CFO</a>'
        in comissoes
    )
    # período sem fim: só o início
    assert "Relatora: 01/2024</small>" in comissoes
    assert "Relatora: 01/2022 a 12/2022</small>" in comissoes


@pytest.mark.spec("CMS-PAR-041")
def test_ficha_le_so_os_campos_da_lista_fechada(gabinetes, abrir):
    migrar()
    assert {campo.name for campo in fields(FichaDoParlamentar)} == {
        "nome_parlamentar",
        "nome_completo",
        "ativo",
        "email",
        "telefone",
        "equipe",
        "biografia",
        "fotografia",
        "capa",
        "mesas",
        "comissoes",
    }
    with CaptureQueriesContext(connection) as consultas:
        CadastroDoParlamentar().ficha(gabinetes.ana.pk)
    do_cadastro = [
        c["sql"] for c in consultas if 'FROM "parlamentares_parlamentar"' in c["sql"]
    ]
    assert len(do_cadastro) == 1
    for coluna in ("cpf", "rg", "endereco_residencia", "data_nascimento", "metadata"):
        assert f'"{coluna}"' not in do_cadastro[0]

    html = abrir(gabinetes.da_ana.slug).content.decode()
    for segredo in ("111.111.111-11", "RG-SECRETO", "Rua Escondida", "1970"):
        assert segredo not in html


@pytest.mark.spec("CMS-PAR-030")
@pytest.mark.spec("CMS-PAR-040")
def test_noticias_sao_as_ligadas_ao_parlamentar_que_o_usuario_le(gabinetes, leitor):
    ana, bia = gabinetes.ana, gabinetes.bia
    gabinetes.noticia("Antiga", 1, [ana])
    gabinetes.noticia("De outra seção", 5, [ana], classe=gabinetes.institucional)
    gabinetes.noticia("Das duas", 6, [ana, bia])
    gabinetes.noticia("Só da Bia", 7, [bia])
    gabinetes.noticia("Sem parlamentar", 8)
    gabinetes.noticia("Interna", 9, [ana], visibilidade=RESTRITA)
    gabinetes.noticia("Fora da lista", 10, [ana], listar=False)
    gabinetes.noticia("Embargada", 900, [ana])
    gabinetes.noticia("Áudio", 11, [ana], tipo=Documento.TD_AUDIO_NEWS)
    gabinetes.noticia("Página", 12, [ana], tipo=Documento.TD_DOC)
    migrar()
    lista = NoticiasDoParlamentar()

    def titulos(classe, usuario):
        return [pagina.titulo for pagina in lista.da(secao_de(classe), usuario)]

    assert titulos(gabinetes.da_ana, AnonymousUser()) == [
        "Das duas",
        "De outra seção",
        "Antiga",
    ]
    assert titulos(gabinetes.da_ana, leitor) == [
        "Interna",
        "Das duas",
        "De outra seção",
        "Antiga",
    ]
    assert titulos(gabinetes.da_bia, AnonymousUser()) == ["Só da Bia", "Das duas"]


@pytest.mark.spec("CMS-PAR-002")
@pytest.mark.spec("CMS-PAR-040")
def test_secao_sem_parlamentar_e_secao_restrita(gabinetes, abrir, leitor):
    s = gabinetes.sigad
    sem_parlamentar = s.classe(
        "Gabinete vago", pai=gabinetes.lista, template_classe=PAGINA_DE_PARLAMENTAR
    )
    Classe.objects.filter(pk=gabinetes.da_bia.pk).update(
        visibilidade=Classe.STATUS_RESTRICT
    )
    gabinetes.noticia("Notícia sem dono", 1)
    migrar()

    vaga = secao_de(sem_parlamentar)
    assert vaga.parlamentar_id is None
    assert list(NoticiasDoParlamentar().da(vaga, AnonymousUser())) == []
    pronto = MontadorDoSubsite(miolo=MioloDoParlamentar()).montar(vaga, AnonymousUser())
    assert pronto.miolo.ficha is None and pronto.miolo.menu == ()
    resposta = abrir(sem_parlamentar.slug)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    assert "<h1>Gabinete vago</h1>" in html
    assert 'data-cms="vazia"' in html and 'data-cms="ficha"' not in html
    assert "Notícia sem dono" not in html

    resposta = abrir(gabinetes.da_bia.slug)
    assert resposta.status_code == 404 and "Location" not in resposta
    assert "Bia" not in resposta.content.decode()
    assert abrir(gabinetes.da_bia.slug, leitor).status_code == 200


# --- Endereço da notícia sob a página do parlamentar -------------------------------


@pytest.mark.spec("CMS-PAR-003")
@pytest.mark.spec("CMS-PAR-040")
@pytest.mark.spec("CMS-PAR-042")
def test_endereco_da_noticia_sob_o_parlamentar_leva_ao_canonico(
    gabinetes, abrir, leitor
):
    ana = gabinetes.ana
    noticia = gabinetes.noticia("Ana propõe praça", 1, [ana])
    interna = gabinetes.noticia("Interna", 2, [ana], visibilidade=RESTRITA)
    institucional = gabinetes.sigad.pagina_simples(gabinetes.institucional, "Sobre")
    Classe.objects.filter(pk=gabinetes.da_bia.pk).update(
        visibilidade=Classe.STATUS_RESTRICT
    )
    migrar()
    da_ana, da_bia = gabinetes.da_ana.slug, gabinetes.da_bia.slug
    canonico = canonico_de(noticia)

    resposta = abrir(f"{da_ana}/{canonico}")
    # 301 e privado, pela peça única dos redirecionamentos (apelidos-erros.md, D1)
    assert resposta.status_code == 301
    assert resposta["Location"] == f"/{canonico}"
    assert "private" in resposta["Cache-Control"]
    # a caixa do endereço pedido não muda o destino, que vem do cms
    assert abrir(f"{da_ana.upper()}/{canonico.upper()}")["Location"] == f"/{canonico}"
    # o endereço anterior da notícia também leva ao canônico
    Caminho.objects.create(
        pagina=Pagina.objects.get(origem_id=noticia.id),
        endereco="antigo/ana-propoe-praca",
        canonico=False,
    )
    assert abrir(f"{da_ana}/antigo/ana-propoe-praca")["Location"] == f"/{canonico}"

    # a notícia que o usuário não lê, ou sob a seção que ele não lê: inexistente
    assert abrir(f"{da_ana}/{canonico_de(interna)}").status_code == 404
    assert abrir(f"{da_ana}/{canonico_de(interna)}", leitor).status_code == 301
    assert abrir(f"{da_bia}/{canonico}").status_code == 404
    assert abrir(f"{da_bia}/{canonico}", leitor)["Location"] == f"/{canonico}"

    # o que não é notícia sob página de parlamentar não é desta tela
    sob = EnderecosSobParlamentar()
    assert sob.resolver(f"{da_ana}/{canonico_de(institucional)}") is None
    assert sob.resolver(f"{gabinetes.lista.slug}/{canonico}") is None
    assert sob.resolver(f"{gabinetes.institucional.slug}/{canonico}") is None
    assert sob.resolver(da_ana) is None
    assert sob.resolver(f"{da_ana}/nao-existe") is None
    achada = sob.resolver(f"{da_ana}/{canonico}")
    assert achada == NoticiaSobParlamentar(
        secao_id=secao_de(gabinetes.da_ana).pk,
        pagina_id=Pagina.objects.get(origem_id=noticia.id).pk,
    )
    assert DestinoSobParlamentar().de(achada, AnonymousUser()) == f"/{canonico}"


# --- Custo -------------------------------------------------------------------------


@pytest.mark.spec("CMS-PAR-046")
def test_tela_faz_numero_fixo_de_consultas(gabinetes, abrir):
    ana = gabinetes.ana
    gabinetes.autor(ana)
    for n in range(26):
        gabinetes.noticia(f"Notícia {n:02d}", n, [ana])
    migrar()

    def consultas_de(endereco):
        abrir(endereco)
        with CaptureQueriesContext(connection) as consultas:
            assert abrir(endereco).status_code == 200
        return len(consultas)

    endereco = gabinetes.da_ana.slug
    antes = consultas_de(endereco)
    mesas_e_comissoes(ana)
    mesas_e_comissoes(ana)
    for n in range(40):
        gabinetes.noticia(f"Mais {n:02d}", 30 + n, [ana, gabinetes.bia])
    migrar()
    assert consultas_de(endereco) <= antes
    pronto = (
        ParlamentarDoCmsView()
        .montador_padrao()
        .montar(secao_de(gabinetes.da_ana), AnonymousUser(), NumeroDaPagina.de("2"))
    )
    assert len(pronto.miolo.ficha.mesas) == 4 and len(pronto.miolo.ficha.comissoes) == 4
    assert len(pronto.listagem.cartoes) == 24


@pytest.mark.spec("CMS-PAR-012")
@pytest.mark.spec("CMS-PAR-044")
def test_menu_so_tem_rota_que_existe(monkeypatch):
    class Menu(MenuDoParlamentar):
        ITENS = MenuDoParlamentar.ITENS + (("Some", "sapl.nao:existe"),)

    itens = Menu().montar(5, autor_id=8)
    assert [item.rotulo for item in itens] == [
        "Parlamentar",
        "Atividade Legislativa",
        "Comissões",
        "Filiações Partidárias",
        "Mandatos",
        "Afastamentos",
    ]
    assert itens[1].url == "/pesquisar/materia?autoria_is=8"
    monkeypatch.setattr(MenuDoParlamentar, "ROTA_DA_ATIVIDADE", "sapl.nao:existe")
    assert "Atividade Legislativa" not in [
        i.rotulo for i in MenuDoParlamentar().montar(5, 8)
    ]
