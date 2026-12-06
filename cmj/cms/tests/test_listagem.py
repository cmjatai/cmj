"""Listagem de seção (docs/specs/cms/listagem.md)."""

import re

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
    FaixaDePaginas,
    ListaDaSecao,
    MontadorDaListagem,
    NumeroDaPagina,
    PaginaInexistente,
)
from cmj.cms.services.s_noticia import PrimeiraImagem
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.tests.test_galeria import Redacao as RedacaoComGaleria
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, Documento
from cmj.v8.services import s_portal
from sapl.parlamentares.models import Parlamentar

pytestmark = pytest.mark.django_db

NOTICIA = Documento.TD_NEWS
RESTRITA = Documento.STATUS_RESTRICT


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


def secao_de(classe):
    return Secao.objects.get(origem_papel="sigad.classe", origem_id=classe.id)


class Redacao:
    """Uma seção de notícias do sigad, com datas em sequência."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        self.noticias = s.classe("Noticias")
        self.ana = Parlamentar.objects.create(
            pk=990001, nome_completo="Ana da Silva", nome_parlamentar="Ana", sexo="F"
        )
        self.da_ana = s.classe("Ana", pai=s.classe("Parlamentar"), parlamentar=self.ana)
        self.dia = timezone.now() - timezone.timedelta(days=200)

    def noticia(self, titulo, dias, classe=None, parlamentares=(), **campos):
        campos.setdefault("public_date", self.dia + timezone.timedelta(days=dias))
        raiz = self.sigad.pagina_simples(
            classe or self.noticias, titulo, tipo=NOTICIA, **campos
        )
        raiz.parlamentares.set(parlamentares)
        return raiz

    def muitas(self, quantidade, classe=None, prefixo="Notícia"):
        return [
            self.noticia(f"{prefixo} {n:02d}", n, classe=classe)
            for n in range(quantidade)
        ]


@pytest.fixture
def redacao():
    return Redacao()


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


def so_a_listagem(html):
    """O trecho da tela que é da listagem, sem o cabeçalho e o rodapé do portal."""
    return html[html.index('<section data-cms="listagem"') : html.index("</section>")]


def titulos_dos_cartoes(html):
    return re.findall(r"<h2><a href=\"[^\"]+\">([^<]+)</a></h2>", html)


# --- Cópia e despacho --------------------------------------------------------------


@pytest.mark.spec("CMS-LIS-001")
@pytest.mark.spec("CMS-LIS-005")
@pytest.mark.spec("CMS-LIS-006")
def test_cada_secao_sem_capa_tem_o_tipo_da_apresentacao_dela(redacao):
    s = redacao.sigad
    transparencia = s.classe("Transparencia", template_classe=998)
    parlamentares = s.classe("Vereadores", template_classe=3)
    mapa = s.classe("Mapa", template_classe=999)
    do_parlamentar = s.classe("Gabinete", template_classe=4)
    institucional = s.classe("Institucional")
    capa = s.pagina_simples(institucional, "Sobre a casa")
    institucional.capa = capa
    institucional.save()
    migrar()

    resolvedor = ResolvedorDeCaminhos()

    def tipo(classe):
        return resolvedor.resolver(classe.slug, AnonymousUser()).tipo

    assert secao_de(redacao.noticias).apresentacao == "lista"
    assert secao_de(transparencia).apresentacao == "transparencia"
    assert secao_de(parlamentares).apresentacao == "parlamentares"
    assert secao_de(mapa).apresentacao == "mapa"
    assert tipo(redacao.noticias) == "secao:lista" == DespachoDoCms.TIPO_LISTAGEM
    assert tipo(transparencia) == "secao:transparencia"
    assert tipo(parlamentares) == "secao:parlamentares"
    assert tipo(mapa) == "secao:mapa"
    assert tipo(do_parlamentar) == "secao:parlamentar"
    assert tipo(institucional) == "pagina"

    ligados = DespachoDoCms().tipos()
    assert ligados.tela_de("secao:lista") is not None
    # a página de parlamentar tem tela própria (docs/specs/cms/parlamentar.md)
    assert ligados.tela_de("secao:parlamentar") is not None
    # a de Transparência também (docs/specs/cms/transparencia.md)
    assert ligados.tela_de("secao:transparencia") is not None
    assert ligados.tela_de("secao:parlamentares") is None


# --- Lista -------------------------------------------------------------------------


@pytest.mark.spec("CMS-LIS-010")
@pytest.mark.spec("CMS-LIS-011")
@pytest.mark.spec("CMS-LIS-014")
@pytest.mark.spec("CMS-LIS-031")
def test_lista_tem_as_noticias_da_secao_que_o_usuario_le_na_ordem(redacao, leitor):
    s = redacao.sigad
    abaixo = s.classe("Arquivo", pai=redacao.noticias)
    redacao.noticia("Antiga", 1)
    redacao.noticia("Nova", 9)
    redacao.noticia("Do meio", 5)
    redacao.noticia("Interna", 7, visibilidade=RESTRITA)
    redacao.noticia("Embargada", 900)
    redacao.noticia("Fora da lista", 8, listar=False)
    redacao.noticia("Da seção abaixo", 6, classe=abaixo)
    s.pagina_simples(redacao.noticias, "Página institucional")
    migrar()
    secao = secao_de(redacao.noticias)
    lista = ListaDaSecao()

    def titulos(usuario):
        return [pagina.titulo for pagina in lista.da(secao, usuario)]

    assert titulos(AnonymousUser()) == ["Nova", "Do meio", "Antiga"]
    assert titulos(leitor) == ["Nova", "Interna", "Do meio", "Antiga"]

    # empate na publicação: a criada por último vem antes; sem data, no fim
    paginas = Pagina.objects.filter(titulo__in=["Nova", "Do meio", "Antiga"])
    paginas.update(inicio=timezone.now() - timezone.timedelta(days=3))
    Pagina.objects.filter(titulo="Interna").update(inicio=None)
    criadas = sorted(paginas, key=lambda pagina: (pagina.created, pagina.pk))
    assert titulos(leitor) == [p.titulo for p in reversed(criadas)] + ["Interna"]

    # a notícia sem endereço canônico não entra
    Caminho.objects.filter(pagina__titulo="Nova").update(canonico=False)
    assert "Nova" not in titulos(leitor)


@pytest.mark.spec("CMS-LIS-012")
@pytest.mark.spec("CMS-LIS-013")
@pytest.mark.spec("CMS-LIS-033")
def test_numero_da_pagina_e_conferido_antes_de_qualquer_consulta():
    assert NumeroDaPagina.de(None).valor == 1
    assert NumeroDaPagina.de("").valor == 1
    assert NumeroDaPagina.de("7").valor == 7
    with CaptureQueriesContext(connection) as consultas:
        for invalido in ("0", "-1", "abc", "1.5", "1 or 1=1", "²", "9999999", " 2"):
            with pytest.raises(PaginaInexistente):
                NumeroDaPagina.de(invalido)
    assert len(consultas) == 0
    assert MontadorDaListagem.POR_PAGINA == 24


@pytest.mark.spec("CMS-LIS-023")
def test_faixa_de_paginas_mostra_as_pontas_e_as_vizinhas():
    faixa = FaixaDePaginas()
    assert faixa.numeros(1, 1) == (1,)
    assert faixa.numeros(1, 3) == (1, 2, 3)
    assert faixa.numeros(1, 40) == (1, 2, 3, None, 40)
    assert faixa.numeros(20, 40) == (1, None, 18, 19, 20, 21, 22, None, 40)
    assert faixa.numeros(40, 40) == (1, None, 38, 39, 40)


@pytest.mark.spec("CMS-LIS-012")
@pytest.mark.spec("CMS-LIS-013")
@pytest.mark.spec("CMS-LIS-020")
@pytest.mark.spec("CMS-LIS-023")
@pytest.mark.spec("CMS-LIS-026")
def test_tela_pagina_a_lista_de_24_em_24(redacao, abrir):
    redacao.muitas(30)
    vazia = redacao.sigad.classe("Avisos")
    migrar()
    endereco = redacao.noticias.slug

    primeira = abrir(endereco)
    assert primeira.status_code == 200
    html = primeira.content.decode()
    assert 'data-cms="listagem"' in html
    assert "<h1>Noticias</h1>" in html
    titulos = titulos_dos_cartoes(html)
    assert titulos == [f"Notícia {n:02d}" for n in range(29, 5, -1)]
    assert f'href="/{endereco}?page=2" rel="next"' in html
    assert 'rel="prev"' not in html
    assert f'href="/{endereco}?page=1" aria-current="page"' in html

    segunda = abrir(f"{endereco}?page=2").content.decode()
    assert titulos_dos_cartoes(segunda) == [
        f"Notícia {n:02d}" for n in range(5, -1, -1)
    ]
    assert "Noticias - página 2" in segunda
    assert f'href="/{endereco}?page=1" rel="prev"' in segunda
    assert 'rel="next"' not in segunda
    # o tamanho da página não vem da requisição, e nenhum outro parâmetro vai ao link
    com_extra = so_a_listagem(
        abrir(f"{endereco}?page=2&paginate_by=1&x=%22%3E").content.decode()
    )
    assert titulos_dos_cartoes(com_extra) == titulos_dos_cartoes(segunda)
    assert "paginate_by" not in com_extra and "x=%22" not in com_extra, [
        linha for linha in com_extra.splitlines() if "paginate_by" in linha
    ]

    for invalida in ("3", "0", "abc", "-1"):
        assert abrir(f"{endereco}?page={invalida}").status_code == 404

    sem_noticia = abrir(vazia.slug)
    assert sem_noticia.status_code == 200
    html = sem_noticia.content.decode()
    assert 'data-cms="vazia"' in html
    assert 'data-cms="paginacao"' not in html
    assert abrir(f"{vazia.slug}?page=2").status_code == 404


@pytest.mark.spec("CMS-LIS-021")
@pytest.mark.spec("CMS-LIS-022")
@pytest.mark.spec("CMS-LIS-024")
@pytest.mark.spec("CMS-LIS-025")
@pytest.mark.spec("CMS-LIS-032")
@pytest.mark.spec("CMS-LIS-034")
def test_cartao_mostra_a_noticia_e_a_tela_as_secoes_abaixo(redacao, abrir, leitor):
    s = redacao.sigad
    pai = s.classe("Comunicacao")
    classe = s.classe("Boletins", pai=pai, descricao="<p>Boletins da <b>casa</b>.</p>")
    s.classe("Arquivo", pai=classe, apelido="Anteriores")
    s.classe("Reservado", pai=classe, visibilidade=Classe.STATUS_RESTRICT)
    com_imagem = redacao.noticia(
        "Praça & Cia",
        2,
        classe=classe,
        parlamentares=[redacao.ana],
        descricao="<p>Obra <i>entregue</i></p>",
    )
    redacao.noticia("Só interna", 1, classe=classe, visibilidade=RESTRITA)
    migrar()

    html = abrir(classe.slug).content.decode()
    assert "<h1>Boletins</h1>" in html
    assert "Boletins da <b>casa</b>." in html
    assert "Praça &amp; Cia" in html
    assert "Obra entregue" in html and "<i>entregue</i>" not in html
    imagem = Caminho.objects.get(
        midia__blocos__pagina__titulo="Praça & Cia", canonico=True
    )
    assert f'src="/{imagem.endereco}.512"' in html
    assert f'href="/{com_imagem.slug}"' in html
    assert f'<a href="/{redacao.da_ana.slug}">' in html
    assert "<span>Ana</span>" in html
    assert "Ana da Silva" not in html
    assert redacao.sigad.dono.email not in html
    # seções abaixo: só as que o usuário lê, com o rótulo quando há
    assert 'data-cms="subsecoes"' in html
    assert ">Anteriores</a>" in html
    assert "Reservado" not in html
    # a restrita só aparece para quem a lê, e marcada
    assert "Só interna" not in html and "data-restrita" not in html
    do_leitor = abrir(classe.slug, leitor).content.decode()
    assert "Só interna" in do_leitor
    assert do_leitor.count("data-restrita") == 1
    assert "Reservado" in do_leitor
    # trilha: Início, a seção acima com link e a seção por último, sem link
    assert f'href="/{pai.slug}"' in html
    assert f'<a href="/{classe.slug}">Boletins' not in html


# --- Segurança ---------------------------------------------------------------------


@pytest.mark.spec("CMS-LIS-030")
@pytest.mark.spec("CMS-LIS-031")
@pytest.mark.spec("CMS-LIS-036")
def test_secao_restrita_responde_como_inexistente_a_quem_nao_a_le(
    redacao, abrir, leitor
):
    interna = redacao.sigad.classe("Interna", visibilidade=Classe.STATUS_RESTRICT)
    redacao.muitas(25, classe=interna, prefixo="Reservada")
    redacao.muitas(3)
    for n in range(30):
        redacao.noticia(f"Restrita {n}", 50 + n, visibilidade=RESTRITA)
    migrar()

    resposta = abrir(interna.slug)
    assert resposta.status_code == 404
    assert "Reservada" not in resposta.content.decode()
    do_leitor = abrir(interna.slug, leitor)
    assert do_leitor.status_code == 200
    assert "private" in do_leitor["Cache-Control"]
    assert "private" in abrir(redacao.noticias.slug)["Cache-Control"]

    # o número de páginas não revela o que o usuário não lê
    publica = abrir(redacao.noticias.slug).content.decode()
    assert 'data-cms="paginacao"' not in publica
    assert abrir(f"{redacao.noticias.slug}?page=2").status_code == 404
    assert abrir(f"{redacao.noticias.slug}?page=2", leitor).status_code == 200

    antes = {m: m.objects.count() for m in (Pagina, Caminho, Bloco, Divergencia)}
    assert abrir(redacao.noticias.slug, metodo="head").status_code == 200
    assert (
        "data-cms" not in abrir(redacao.noticias.slug, metodo="post").content.decode()
    )
    assert antes == {m: m.objects.count() for m in antes}


@pytest.mark.spec("CMS-LIS-035")
def test_tela_faz_numero_fixo_de_consultas(redacao, abrir):
    conteiner = None
    for n in range(26):
        noticia = redacao.noticia(f"Com tudo {n}", n, parlamentares=[redacao.ana])
        conteiner = redacao.sigad.conteiner(noticia, ordem=2)
        redacao.sigad.imagem(conteiner, ordem=1)
    redacao.noticia("Sem imagem", 40)
    migrar()

    def consultas_de(endereco):
        abrir(endereco)
        with CaptureQueriesContext(connection) as consultas:
            assert abrir(endereco).status_code == 200
        return [c["sql"] for c in consultas if '"cms_' in c["sql"]]

    endereco = redacao.noticias.slug
    antes = len(consultas_de(endereco))
    redacao.muitas(60)
    migrar()
    # sem cache, como nos testes, o menu do site soma as consultas dele (CMS-MEN-034)
    assert len(consultas_de(endereco)) <= antes <= 20
    assert len(consultas_de(f"{endereco}?page=3")) <= antes
    # nunca lê mais de 24 notícias
    pronta = MontadorDaListagem().montar(
        secao_de(redacao.noticias), AnonymousUser(), NumeroDaPagina.de("2")
    )
    assert len(pronta.cartoes) == 24


@pytest.mark.spec("CMS-LIS-021")
def test_noticia_sem_bloco_de_imagem_usa_a_primeira_imagem_da_galeria():
    com_galeria = RedacaoComGaleria()
    noticia = com_galeria.noticia("Sessão em fotos")
    _, citacoes = com_galeria.galeria(noticia, com_galeria.fotos[:2])
    so_texto = com_galeria.noticia("Só texto")
    migrar()
    paginas = {
        pagina.titulo: pagina.pk
        for pagina in Pagina.objects.filter(titulo__in=["Sessão em fotos", "Só texto"])
    }
    assert so_texto.titulo in paginas
    imagens = PrimeiraImagem()
    do_bloco = imagens.de(paginas.values(), 512)
    assert set(do_bloco) == set(paginas.values())

    Bloco.objects.filter(pagina_id__in=paginas.values(), tipo="imagem").delete()
    da_citacao = Caminho.objects.get(
        origem_papel=PrimeiraImagem.PAPEL_DA_CITACAO, origem_id=citacoes[0].id
    )
    with CaptureQueriesContext(connection) as consultas:
        achadas = imagens.de(paginas.values(), 512)
    assert achadas == {paginas["Sessão em fotos"]: f"/{da_citacao.endereco}.512"}
    assert len(consultas) == 3


@pytest.mark.spec("CMS-LIS-002")
@pytest.mark.spec("CMS-LIS-007")
@pytest.mark.spec("CMS-LIS-037")
def test_secao_com_destino_redireciona_como_hoje(redacao, abrir, leitor):
    s = redacao.sigad
    interno = s.classe("Portarias", url_redirect="/transparencia/portarias")
    do_portal = s.classe(
        "Painel", url_redirect="https://www.jatai.go.leg.br/atividade/painel?ano=1"
    )
    externo = s.classe("Obras", url_redirect="https://exemplo.leg.br/obras")
    vazio = s.classe("Agrupador", url_redirect="__sem_link")
    invalidos = [
        s.classe(f"Ruim {n}", url_redirect=destino)
        for n, destino in enumerate(
            ("javascript:alert(1)", "//exemplo.leg.br/x", "ftp://exemplo.leg.br/x")
        )
    ]
    reservado = s.classe(
        "Reservado",
        visibilidade=Classe.STATUS_RESTRICT,
        url_redirect="/interno/destino",
    )
    migrar()

    assert secao_de(interno).destino == "/transparencia/portarias"
    assert secao_de(do_portal).destino == "/atividade/painel?ano=1"
    assert secao_de(externo).destino == "https://exemplo.leg.br/obras"
    assert secao_de(redacao.noticias).destino == ""
    for classe in (vazio, *invalidos):
        assert secao_de(classe).destino == ""
        assert abrir(classe.slug).status_code == 200

    for classe in (interno, do_portal, externo):
        resposta = abrir(f"{classe.slug}?page=abc&next=//mal.exemplo")
        assert resposta.status_code == 302
        assert resposta["Location"] == secao_de(classe).destino
        assert "private" in resposta["Cache-Control"]
    # quem não lê a seção não descobre o destino dela
    resposta = abrir(reservado.slug)
    assert resposta.status_code == 404
    assert "Location" not in resposta
    assert abrir(reservado.slug, leitor)["Location"] == "/interno/destino"
