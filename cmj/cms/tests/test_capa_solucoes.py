"""Capa do portal no v8: as soluções da Câmara e as de terceiros
(docs/specs/cms/capa-solucoes.md)."""

import re
from pathlib import Path

import pytest
from django.contrib.auth.models import AnonymousUser, Permission
from django.db import connection
from django.template.loader import render_to_string
from django.test.utils import CaptureQueriesContext
from django.urls import resolve

from cmj.cms.services.s_capa import BlocosDaCapa, MontadorDaCapa
from cmj.cms.services.s_capa_solucoes import (
    AcaoDaSolucao,
    BlocoDeSolucoesDaCamara,
    BlocoDeSolucoesDeTerceiros,
    CatalogoDaCamara,
    CatalogoDeTerceiros,
    Logo,
    Nota,
    Solucao,
)
from cmj.cms.tests.test_capa import abrir, ligada, miolo  # noqa: F401
from cmj.cms.tests.varredura import VarreduraDoCodigo
from cmj.transferegov.views.v_telas import ExploradorView
from cmj.v8.services.s_fontawesome import IconePronto
from cmj.zoneamento.views.v_mapa import MapaView

pytestmark = pytest.mark.django_db

RAIZ = Path(__file__).resolve().parents[3]
CSS = RAIZ / "_frontend/v8/src/css/temas/oficial/capa.css"
IMAGENS = RAIZ / "_frontend/v8/src/assets/imgs"
MODULO = RAIZ / "cmj/cms/services/s_capa_solucoes.py"
PASTA = "v8/partials/cms/capa/"
PARCIAL = "v8/partials/cms/solucoes.html"
DA_CAMARA = "capa-solucoes-da-camara"
DE_TERCEIROS = "capa-solucoes-de-terceiros"
EXTERNO = 'target="_blank" rel="noopener noreferrer"'
SETA = 'data-cms="externo" role="img" aria-label="abre em outra aba"'
TODAS = (*CatalogoDaCamara.SOLUCOES, *CatalogoDeTerceiros.SOLUCOES)


class IconesDeTeste:
    """No lugar dos arquivos de ícones: um desenho para os nomes conhecidos."""

    def __init__(self, conhecidos=()):
        self.conhecidos = conhecidos
        self.pedidos = []

    def icone(self, nome):
        self.pedidos.append(nome)
        if nome in self.conhecidos:
            return IconePronto(16, 16, "M0 0h16v16H0z")
        return None


class CatalogoDeTeste:
    def __init__(self, *solucoes):
        self.solucoes = solucoes

    def todas(self):
        return self.solucoes


def solucao(**campos):
    padrao = dict(
        marca="Serviço",
        url="https://servico.exemplo.invalid/",
        logo=Logo("solucoes/spl.png", 157, 82),
        descricao=("Apresentação.",),
        nota=Nota("Importante:", "A Câmara não responde por ele."),
    )
    return Solucao(**{**padrao, **campos})


def bloco_de_teste(*solucoes, classe=BlocoDeSolucoesDeTerceiros, **opcoes):
    opcoes.setdefault("icones", IconesDeTeste())
    return classe(catalogo=CatalogoDeTeste(*solucoes), **opcoes)


def desenhar(bloco, usuario=None):
    return render_to_string(
        f"{PASTA}{bloco.NOME}.html", {"dados": bloco.dados(usuario or AnonymousUser())}
    )


def secao(html, nome):
    """O HTML de uma das duas seções, na capa."""
    capa = miolo(html)
    inicio = capa.index(f'<section data-cms="{nome}"')
    return capa[inicio : capa.index("</section>", inicio)]


def placas(html):
    """Por solução, os atributos e o conteúdo do link da marca."""
    return re.findall(r'<div data-cms="placa">\s*<h3><a ([^>]*)>(.*?)</a></h3>', html)


@pytest.fixture
def leitora(django_user_model):
    """Quem tem só as permissões de leitura das telas a que as soluções levam."""
    usuaria = django_user_model.objects.create_user(
        email="leitora@cms.teste", password="x"
    )
    usuaria.user_permissions.add(
        *Permission.objects.filter(
            codename__in=("list_transferencia", "list_zona"),
            content_type__app_label__in=("transferegov", "zoneamento"),
        )
    )
    return usuaria


# --- Catálogo e bloco ----------------------------------------------------------------


@pytest.mark.spec("CMS-CSO-001")
def test_catalogo_de_terceiros_tem_as_duas_da_capa_do_portal_atual_na_ordem():
    portal, aplicativo = CatalogoDeTerceiros().todas()
    assert portal.marca == "Portal do Cidadão"
    assert portal.url.startswith("https://portalcidadao.tcmgo.tc.br/")
    assert "municipio=Jata%C3%AD" in portal.url
    assert portal.acao is None
    assert (aplicativo.logo.texto, aplicativo.marca) == ("SPL", "Câmara")
    assert aplicativo.url == "https://sapl.app"
    assert aplicativo.acao.rotulo == "Baixe o app"
    assert aplicativo.acao.url == "https://movasp.com/redirectapp/splcamara"
    assert "é uma solução" in aplicativo.descricao[0]
    # o aviso de que a Câmara não responde pelo serviço
    for item in (portal, aplicativo):
        assert item.nota.rotulo == "Importante:"
        assert item.nota.texto.startswith(
            "Não é de responsabilidade da Câmara Municipal de Jataí"
        )


@pytest.mark.spec("CMS-CSO-003")
def test_catalogo_da_camara_tem_o_assinalegis_as_transferencias_e_o_zoneamento():
    assinador, transferencias, zoneamento = CatalogoDaCamara().todas()
    assert assinador.marca == "AssinaLegis"
    assert assinador.url == "https://github.com/cmjatai/AssinaLegis"
    # sempre o da última versão publicada
    assert assinador.acao.url == f"{assinador.url}/releases/latest"
    assert assinador.nota.rotulo == "Software livre:"
    assert transferencias.marca == "Transferências Federais"
    assert transferencias.logo.texto == "Transferegov"
    # a fonte, e que a consulta oficial não é esta
    assert transferencias.nota.rotulo == "Fonte:"
    assert "A consulta oficial é a do próprio Transferegov." in (
        transferencias.nota.texto
    )
    # o endereço é o da tela do transferegov, que existe com a troca de portal
    rota = resolve(transferencias.url, urlconf="cmj.v8.urls_raiz")
    assert rota.url_name == "transferegov_explorador"
    assert zoneamento.marca == "Zoneamento de Jataí"
    assert zoneamento.nota.rotulo == "Mapa informativo:"
    assert zoneamento.nota.texto.startswith("vale o texto da lei.")
    rota = resolve(zoneamento.url, urlconf="cmj.v8.urls_raiz")
    assert rota.url_name == "zoneamento_mapa"


@pytest.mark.spec("CMS-CSO-002")
@pytest.mark.parametrize(
    "classe", [BlocoDeSolucoesDaCamara, BlocoDeSolucoesDeTerceiros]
)
def test_bloco_sem_solucao_nao_aparece(classe):
    vazio = bloco_de_teste(classe=classe)
    assert not vazio.dados(AnonymousUser())
    fechado = bloco_de_teste(solucao(exige="core.x"), classe=classe)
    for bloco in (vazio, fechado):
        capa = MontadorDaCapa(BlocosDaCapa((bloco,))).montar(AnonymousUser())
        assert capa.blocos == ()
    # com solução, o bloco entra com o parcial dele
    capa = MontadorDaCapa(BlocosDaCapa((classe(),))).montar(AnonymousUser())
    assert [(b.nome, b.parcial) for b in capa.blocos] == [
        (classe.NOME, f"{PASTA}{classe.NOME}.html")
    ]


# --- Tela ----------------------------------------------------------------------------


@pytest.mark.spec("CMS-CSO-010")
@pytest.mark.spec("CMS-CSO-011")
def test_as_duas_secoes_fecham_a_capa_com_titulo_e_frase(abrir, ligada):
    assert [bloco.NOME for bloco in BlocosDaCapa.padrao().blocos[-2:]] == [
        BlocoDeSolucoesDaCamara.NOME,
        BlocoDeSolucoesDeTerceiros.NOME,
    ]
    capa = miolo(abrir().content.decode())
    da_camara = f'<h2 id="cms-{DA_CAMARA}">Soluções da Câmara</h2>'
    de_terceiros = f'<h2 id="cms-{DE_TERCEIROS}">Soluções de Terceiros</h2>'
    assert capa.index(da_camara) < capa.index(de_terceiros)
    assert (
        '<p data-cms="subtitulo">Feitas pela nossa equipe, vão além do PortalCMJ e '
        "conversam com ele.</p>" in capa
    )
    assert (
        '<p data-cms="subtitulo">Colaboram com a transparência da Câmara de Jataí.</p>'
        in capa
    )
    # nenhum bloco vem depois
    assert "<section" not in capa[capa.index(de_terceiros) :]


@pytest.mark.spec("CMS-CSO-012")
def test_cada_solucao_tem_a_placa_com_a_marca_o_texto_e_a_nota(abrir, ligada):
    html = abrir(usuario=abrir.superusuario).content.decode()
    da_camara, de_terceiros = secao(html, DA_CAMARA), secao(html, DE_TERCEIROS)
    for parte, solucoes in (
        (da_camara, CatalogoDaCamara.SOLUCOES),
        (de_terceiros, CatalogoDeTerceiros.SOLUCOES),
    ):
        assert parte.count('<article data-cms="solucao">') == len(solucoes)
        assert len(placas(parte)) == len(solucoes)
        for item, (atributos, conteudo) in zip(solucoes, placas(parte)):
            assert f'href="{item.url}"' in atributos
            assert f"<span>{item.marca}" in conteudo
            # o logotipo é uma imagem do v8, com o tamanho e o que ele diz
            assert (IMAGENS / item.logo.arquivo).is_file()
            assert re.search(
                rf'<img src="[^"]*imgs/{re.escape(item.logo.arquivo)}" '
                rf'alt="{item.logo.texto}" width="{item.logo.largura}" '
                rf'height="{item.logo.altura}"',
                conteudo,
            )
            for paragrafo in item.descricao:
                assert f"<p>{paragrafo}</p>" in parte
            assert (
                f'<p data-cms="nota"><strong>{item.nota.rotulo}</strong> '
                f"{item.nota.texto}</p>" in parte
            )


@pytest.mark.spec("CMS-CSO-013")
def test_so_o_link_que_sai_do_portal_abre_em_outra_aba_com_a_seta(abrir, ligada):
    html = abrir(usuario=abrir.superusuario).content.decode()
    links = []
    for nome in (DA_CAMARA, DE_TERCEIROS):
        links += re.findall(r"<a ([^>]*)>(.*?)</a>", secao(html, nome))
    assert len(links) == 7
    for atributos, conteudo in links:
        de_fora = 'href="https://' in atributos
        assert (EXTERNO in atributos) == de_fora
        assert (SETA in conteudo) == de_fora
    # as telas das transferências e do zoneamento são do portal: abrem na mesma aba
    internos = [a for a, _ in links if 'href="/' in a]
    assert internos == ['href="/transferencias-federais"', 'href="/zoneamento"']


@pytest.mark.spec("CMS-CSO-014")
def test_link_de_instalacao_com_os_icones_e_sem_o_que_o_pacote_nao_tem():
    icones = IconesDeTeste(conhecidos=("fa-brands fa-google-play",))
    html = desenhar(BlocoDeSolucoesDeTerceiros(icones=icones))
    assert icones.pedidos == ["fa-brands fa-app-store-ios", "fa-brands fa-google-play"]
    ((atributos, conteudo),) = re.findall(
        r'<a data-cms="acao-da-solucao" ([^>]*)>(.*?)</a>', html
    )
    assert 'href="https://movasp.com/redirectapp/splcamara"' in atributos
    assert "<strong>Baixe o app<svg" in conteudo
    assert "<span>Disponível para Android e iOS.</span>" in conteudo
    # só o ícone que existe é desenhado, e decorativo
    plataformas = conteudo[conteudo.index('<span data-cms="plataformas">') :]
    assert plataformas.count("<svg") == 1 and 'aria-hidden="true"' in plataformas
    # sem nenhum ícone, o link continua, sem o espaço deles
    html = desenhar(BlocoDeSolucoesDaCamara(icones=IconesDeTeste()))
    assert "<strong>Baixe o instalador<svg" in html
    assert "<span>Disponível para Windows e Linux.</span>" in html
    assert 'data-cms="plataformas"' not in html
    # a solução sem ação não tem o segundo link
    assert 'data-cms="acao-da-solucao"' not in desenhar(bloco_de_teste(solucao()))


@pytest.mark.spec("CMS-CSO-015")
def test_desenho_placa_na_cor_da_zona_e_colunas_pela_largura():
    css = re.sub(r"/\*.*?\*/", "", CSS.read_text("utf-8"), flags=re.S)
    placa = css[css.index('[data-cms="solucao"] > [data-cms="placa"] {') :]
    placa = placa[: placa.index("\n  }\n")]
    for declaracao in (
        "background: var(--cor-zona);",
        "color: var(--cor-sobre-zona);",
        "--v8-link-ponteiro: var(--cor-link-ponteiro-profunda);",
    ):
        assert declaracao in placa, declaracao
    # a placa ao lado do texto pela largura do item, medida em letras
    grade = css[css.index('[data-cms="solucoes"] {') :]
    grade = grade[: grade.index("\n  }\n")]
    assert re.search(r"> li \{\s*container-type: inline-size;", grade)
    # a solução sozinha na linha ocupa a largura toda
    sozinha = r"> li:last-child:nth-child\(odd\) \{\s*grid-column: 1 / -1;"
    assert re.search(sozinha, grade)
    lado_a_lado = re.search(
        r'@container \(width >= 32rem\) \{\s*\[data-cms="solucao"\] \{([^}]*)', css
    ).group(1)
    assert "grid-template-columns: minmax(13rem, 5fr) minmax(0, 7fr);" in lado_a_lado
    # duas soluções lado a lado só quando cada coluna comporta a placa ao lado do texto,
    # também pela capa medida em letras
    larga = re.search(
        r"@media \(width >= 72rem\) \{\s*@container capa \(width >= 66rem\) \{\s*"
        r'\[data-cms="solucoes"\] \{([^}]*)',
        css,
    ).group(1)
    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in larga


@pytest.mark.spec("CMS-CSO-016")
def test_logotipo_feito_para_fundo_branco_vai_na_plaquinha():
    assert [s.logo.arquivo for s in TODAS if s.logo.no_papel] == [
        "solucoes/assinalegis.png",
        "solucoes/transferegov.png",
    ]
    com, sem = (
        desenhar(bloco_de_teste(solucao(logo=Logo("solucoes/x.png", 8, 4, "", papel))))
        for papel in (True, False)
    )
    assert " data-papel>" in com and "data-papel" not in sem
    css = re.sub(r"/\*.*?\*/", "", CSS.read_text("utf-8"), flags=re.S)
    papel = re.search(r"img\[data-papel\] \{([^}]*)", css).group(1)
    assert "background: var(--cor-papel);" in papel


# --- Requisitos de segurança ---------------------------------------------------------


@pytest.mark.spec("CMS-CSO-040")
@pytest.mark.parametrize(
    "tela, endereco, nome",
    [
        (ExploradorView, "/transferencias-federais", "Transferências Federais"),
        (MapaView, "/zoneamento", "Zoneamento de Jataí"),
    ],
)
def test_solucao_que_exige_permissao_so_aparece_para_quem_abre_a_tela(
    abrir, ligada, leitora, django_user_model, tela, endereco, nome
):
    comum = django_user_model.objects.create_user(email="c@cms.teste", password="x")
    # a exigência do cartão é a da tela: aberta a tela, o cartão acompanha
    assert len([s for s in TODAS if s.exige]) == 2
    (da_tela,) = [s for s in TODAS if s.url == endereco]
    assert da_tela.exige == tela.exige
    for usuario, ve in (
        (None, False),
        (comum, False),
        (leitora, True),
        (abrir.superusuario, True),
    ):
        html = abrir(usuario=usuario).content.decode()
        da_camara = secao(html, DA_CAMARA)
        assert (f'href="{endereco}"' in da_camara) == ve, usuario
        assert (nome in da_camara) == ve, usuario
        assert "AssinaLegis" in da_camara
        # quem vê o cartão abre a tela, e quem não vê não abre
        resposta = abrir(endereco.removeprefix("/"), usuario=usuario)
        assert (resposta.status_code == 200) == ve, usuario


@pytest.mark.spec("CMS-CSO-041")
def test_de_terceiros_e_igual_para_todos_e_nada_vem_de_parametro(abrir, ligada):
    sem = abrir().content.decode()
    com = abrir("?solucao=x&url=https://outro.exemplo.invalid").content.decode()
    logado = abrir(usuario=abrir.superusuario).content.decode()
    assert secao(sem, DE_TERCEIROS) == secao(logado, DE_TERCEIROS)
    for nome in (DA_CAMARA, DE_TERCEIROS):
        assert secao(sem, nome) == secao(com, nome)
        assert "outro.exemplo.invalid" not in secao(com, nome)


@pytest.mark.spec("CMS-CSO-042")
def test_textos_saem_com_escape_e_sem_marcacao_do_conteudo():
    perigoso = '<script>alert(1)</script>"><b>x'
    html = desenhar(
        bloco_de_teste(
            solucao(
                marca=perigoso,
                logo=Logo("solucoes/spl.png", 157, 82, texto=perigoso),
                descricao=(perigoso,),
                nota=Nota(perigoso, perigoso),
                acao=AcaoDaSolucao(
                    rotulo=perigoso, detalhe=perigoso, url="https://x.exemplo.invalid/"
                ),
            )
        )
    )
    assert "<script" not in html and "<b>x" not in html
    assert html.count("&lt;script&gt;") == 7
    for nome in (
        PARCIAL,
        f"{PASTA}solucoes-da-camara.html",
        f"{PASTA}solucoes-de-terceiros.html",
    ):
        parcial = (RAIZ / "_templates/v8" / nome).read_text("utf-8")
        assert "|safe" not in parcial and "autoescape" not in parcial


@pytest.mark.spec("CMS-CSO-043")
@pytest.mark.spec("CMS-CSO-045")
def test_servico_nao_le_banco_requisicao_arquivo_nem_configuracao():
    varredura = VarreduraDoCodigo.do_arquivo(MODULO)
    assert varredura.funcoes_com_requisicao == []
    assert varredura.acessos_a_manager == []
    assert varredura.marcas_de_seguro == []
    for pacote in (
        "cmj.cms.models",
        "cmj.transferegov",
        "cmj.zoneamento",
        "django.conf",
        "django.core.cache",
        "os",
        "pathlib",
        "requests",
        "urllib",
        "subprocess",
    ):
        assert not varredura.importa(pacote), pacote
    for item in TODAS:
        # os endereços são fixos: um caminho do portal, ou um de fora por https
        for destino in filter(None, (item, item.acao)):
            assert re.match(r"https://[a-z]|/[a-z]", destino.url), destino.url
        # o caminho do logotipo é relativo às imagens do v8, sem subir de pasta
        assert re.fullmatch(r"solucoes/[a-z-]+\.(png|svg)", item.logo.arquivo)


@pytest.mark.spec("CMS-CSO-044")
def test_secoes_nao_carregam_nada_de_outra_origem(abrir, ligada):
    html = abrir(usuario=abrir.superusuario).content.decode()
    for nome, solucoes in (
        (DA_CAMARA, CatalogoDaCamara.SOLUCOES),
        (DE_TERCEIROS, CatalogoDeTerceiros.SOLUCOES),
    ):
        parte = secao(html, nome)
        assert not re.search(r"<(script|iframe|object|embed|link|form)\b", parte)
        # os logotipos são servidos pelo próprio portal, com carregamento adiado
        imagens = re.findall(r'<img src="([^"]*)"([^>]*)>', parte)
        assert len(imagens) == len(solucoes)
        for endereco, atributos in imagens:
            assert endereco.startswith("/") and not endereco.startswith("//")
            assert 'loading="lazy"' in atributos


@pytest.mark.spec("CMS-CSO-046")
def test_secoes_nao_fazem_consulta_alem_da_permissao_de_quem_entrou(abrir, leitora):
    blocos = [
        BlocoDeSolucoesDaCamara(icones=IconesDeTeste()),
        BlocoDeSolucoesDeTerceiros(icones=IconesDeTeste()),
    ]
    with CaptureQueriesContext(connection) as consultas:
        for usuario in (AnonymousUser(), None, abrir.superusuario):
            for bloco in blocos:
                bloco.dados(usuario)
    assert len(consultas) == 0
    # a permissão é lida uma vez por pedido, e o próprio Django a guarda no usuário
    leitora.has_perm("core.x")
    with CaptureQueriesContext(connection) as consultas:
        for bloco in blocos:
            bloco.dados(leitora)
    assert len(consultas) == 0
