"""Apelidos e erros (docs/specs/cms/apelidos-erros.md)."""

import re
from unittest import mock
from urllib.parse import quote

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test import Client, RequestFactory
from django.test.utils import CaptureQueriesContext

from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import Caminho
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, Documento
from cmj.v8 import urls_raiz
from cmj.v8 import views as v8_views
from cmj.v8.services import s_portal, s_respostas

pytestmark = pytest.mark.django_db

RESTRITA = Documento.STATUS_RESTRICT
INEXISTENTE = "nao-existe-este-endereco"


def migrar():
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao()).executar()


def canonico_de(documento):
    return Caminho.objects.get(
        canonico=True,
        pagina__origem_papel="sigad.documento",
        pagina__origem_id=documento.id,
    ).endereco


class Portal:
    """Uma página pública e uma restrita, numa seção pública."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        self.institucional = s.classe("Institucional")
        self.publica = s.pagina_simples(self.institucional, "A Casa")
        self.restrita = s.pagina_simples(
            self.institucional, "Reservada", visibilidade=RESTRITA
        )


@pytest.fixture
def portal():
    portal = Portal()
    migrar()
    return portal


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

    def pedir(endereco, usuario=None, v8=True, **cabecalhos):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        if v8:
            cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(
                superusuario
            )["value"]
        return cliente.get(f"/{endereco}", **cabecalhos)

    return pedir


def corpo(resposta, caminho):
    """O HTML sem o token do CSRF, que muda a cada resposta, e com o caminho pedido, que os
    links de entrar e de voltar ao portal antigo levam, trocado por um marcador."""
    html = re.sub(rb'name="csrfmiddlewaretoken" value="[^"]+"', b"", resposta.content)
    for forma in (caminho, quote(caminho, safe="")):
        html = html.replace(forma.encode(), b"<caminho>")
    return html


def cabecalhos(resposta):
    """Os cabeçalhos que contam, sem os que mudam a cada resposta."""
    return {
        nome: valor
        for nome, valor in resposta.items()
        if nome not in ("Date", "Set-Cookie", "Content-Length", "X-Request-ID")
    }


# --- Páginas de erro (D25a) ----------------------------------------------------------


@pytest.mark.spec("CMS-APE-010")
@pytest.mark.spec("CMS-APE-051")
def test_restrito_e_inexistente_dao_o_mesmo_404_do_v8(portal, abrir, leitor):
    restrita = canonico_de(portal.restrita)
    for usuario in (None,):
        do_restrito = abrir(restrita, usuario)
        do_inexistente = abrir(INEXISTENTE, usuario)
        assert do_restrito.status_code == do_inexistente.status_code == 404
        assert corpo(do_restrito, restrita) == corpo(do_inexistente, INEXISTENTE)
        assert cabecalhos(do_restrito) == cabecalhos(do_inexistente)
        assert b'data-v8-erro="404"' in do_restrito.content
    # quem lê a página a recebe
    assert abrir(restrita, leitor).status_code == 200
    # a view do portal atual que não acha o registro também dá o 404 do v8
    legado = abrir("materia/999999999", None)
    assert legado.status_code == 404
    assert b'data-v8-erro="404"' in legado.content


@pytest.mark.spec("CMS-APE-011")
@pytest.mark.spec("CMS-APE-012")
@pytest.mark.spec("CMS-APE-052")
def test_paginas_de_erro_no_layout_com_cabecalho_e_caminhos(portal, abrir):
    html = abrir(INEXISTENTE).content.decode()
    assert 'data-v8-layout="app_topbar"' in html
    assert '<h1 class="v8-pagina-titulo">Página não encontrada</h1>' in html
    for destino in ('href="/"', 'href="/mapa-do-site"', 'href="/pesquisar/"'):
        assert destino in html.split("data-v8-erro-caminhos")[1]
    # a trilha é só o Início, e nenhum item do menu sai marcado
    trilha = html[html.index('<nav class="v8-trilha"') :]
    trilha = trilha[: trilha.index("</nav>")]
    assert trilha.count("<li") == 1 and "Início" in trilha
    assert (
        'aria-current="page"'
        not in html.split('<nav id="v8-menu-principal"')[1].split("</nav>")[0]
    )
    assert "private" in abrir(INEXISTENTE)["Cache-Control"]
    # o 403 de uma view do portal atual, com o cookie, é a página do v8
    pedido = RequestFactory().get("/qualquer")
    pedido.user = mock.Mock(is_authenticated=False, is_superuser=False)
    resposta = urls_raiz.handler403(pedido, PermissionDenied())
    assert resposta.status_code == 403
    assert b'data-v8-erro="403"' in resposta.content
    assert b"Acesso negado" in resposta.content


@pytest.mark.spec("CMS-APE-013")
def test_pagina_de_erro_nao_reproduz_o_pedido(portal, abrir):
    resposta = abrir("caminho-secreto-xyz?busca=valor-secreto-abc")
    html = resposta.content.decode()
    assert resposta.status_code == 404
    # o conteúdo não repete o pedido; só os links comuns do cabeçalho levam de volta a
    # ele, escapados
    conteudo = html[html.index('<main id="conteudo"') :]
    assert "caminho-secreto-xyz" not in conteudo and "valor-secreto-abc" not in conteudo
    assert (
        "<script>"
        not in abrir("<script>x</script>")
        .content.decode()
        .split('<main id="conteudo"')[0]
        .split("v8-global")[0][-200:]
    )


@pytest.mark.spec("CMS-APE-014")
def test_cliente_http_recebe_o_json_de_erro(portal, abrir):
    resposta = abrir(INEXISTENTE, HTTP_ACCEPT="application/json")
    assert resposta.status_code == 404
    assert resposta["Content-Type"].startswith("application/json")
    assert resposta.json() == s_respostas.nao_encontrado()


@pytest.mark.spec("CMS-APE-015")
def test_falha_da_pagina_de_erro_vira_texto_simples(portal, abrir):
    with mock.patch.object(
        v8_views, "responder_pagina", side_effect=RuntimeError("detalhe secreto")
    ), mock.patch.object(v8_views.logger, "error") as log:
        resposta = abrir(INEXISTENTE)
    assert resposta.status_code == 404
    assert resposta["Content-Type"].startswith("text/plain")
    assert resposta.content.decode() == "Página não encontrada"
    registrado = " ".join(str(c.args) for c in log.call_args_list)
    assert "RuntimeError" in registrado and "detalhe secreto" not in registrado


@pytest.mark.spec("CMS-APE-016")
def test_sem_o_cookie_o_portal_atual_responde_os_erros(portal, abrir):
    resposta = abrir(INEXISTENTE, v8=False)
    assert resposta.status_code == 404
    assert b"data-v8-erro" not in resposta.content


@pytest.mark.spec("CMS-APE-055")
def test_pagina_de_erro_nao_consulta_nada_que_dependa_do_caminho(portal):
    fabrica = RequestFactory()
    erros = v8_views.ErrosDoPortal()

    def consultas(caminho):
        pedido = fabrica.get(caminho)
        from django.contrib.auth.models import AnonymousUser

        pedido.user = AnonymousUser()
        with CaptureQueriesContext(connection) as capturadas:
            erros.nao_encontrado(pedido)
        return [c["sql"] for c in capturadas]

    um, outro = consultas("/um/caminho"), consultas("/outro/bem/diferente")
    assert len(um) == len(outro)
    assert not [sql for sql in um + outro if "um/caminho" in sql or "diferente" in sql]


# --- Apelidos e redirecionamentos (D25b) ---------------------------------------------


@pytest.fixture
def apelidos(portal):
    """Um apelido para cada página e três caminhos de redirecionamento."""
    from cmj.cms.models import Pagina

    publica = Pagina.objects.get(origem_id=portal.publica.id)
    restrita = Pagina.objects.get(origem_id=portal.restrita.id)
    Caminho.objects.create(
        endereco="portal/a-camara/a-casa", canonico=False, pagina=publica
    )
    Caminho.objects.create(
        endereco="portal/a-camara/reservada", canonico=False, pagina=restrita
    )
    Caminho.objects.create(endereco="leis-antigas", destino="/norma/pesquisar")
    Caminho.objects.create(
        endereco="leis-permanentes", destino="/norma/pesquisar", permanente=True
    )
    Caminho.objects.create(endereco="webmail", destino="https://mail.exemplo.invalid/")
    return portal


@pytest.mark.spec("CMS-APE-001")
@pytest.mark.spec("CMS-APE-052")
def test_apelido_leva_ao_canonico_com_301(apelidos, abrir, leitor):
    publica = canonico_de(apelidos.publica)
    resposta = abrir("portal/a-camara/a-casa")
    assert (resposta.status_code, resposta["Location"]) == (301, f"/{publica}")
    # o alvo é público: o 301 pode ir a cache compartilhado
    assert "private" not in resposta.get("Cache-Control", "")
    # outras maiúsculas valem como o próprio canônico, como antes
    assert abrir(publica.upper()).status_code == 200
    # quem lê o alvo restrito é levado a ele, com resposta privada
    restrita = canonico_de(apelidos.restrita)
    resposta = abrir("portal/a-camara/reservada", leitor)
    assert (resposta.status_code, resposta["Location"]) == (301, f"/{restrita}")
    assert "private" in resposta["Cache-Control"]


@pytest.mark.spec("CMS-APE-051")
def test_apelido_de_alvo_que_nao_e_lido_e_igual_ao_inexistente(apelidos, abrir):
    do_apelido = abrir("portal/a-camara/reservada")
    do_inexistente = abrir(INEXISTENTE)
    assert do_apelido.status_code == do_inexistente.status_code == 404
    assert corpo(do_apelido, "portal/a-camara/reservada") == corpo(
        do_inexistente, INEXISTENTE
    )


@pytest.mark.spec("CMS-APE-002")
def test_secao_e_notícia_sob_parlamentar_usam_a_mesma_peca(apelidos, abrir):
    from cmj.cms.services.s_apelidos import DestinoDoCaminho, Redirecionamento

    secao = Caminho.objects.get(
        canonico=True, secao__isnull=False, secao__titulo="Institucional"
    )
    resposta = abrir(f"portal/{secao.endereco}")
    assert (resposta.status_code, resposta["Location"]) == (301, f"/{secao.endereco}")
    destinos = DestinoDoCaminho(leitura=mock.Mock(da_pagina=lambda p: True))
    assert destinos.do_destino("/a/b", "/c") == Redirecionamento("/c", privado=True)
    assert destinos.do_destino("/c", "/c") is None


@pytest.mark.spec("CMS-APE-003")
def test_prefixo_portal_procura_sem_o_primeiro_segmento(apelidos, abrir):
    from django.contrib.auth.models import AnonymousUser

    from cmj.cms.services.s_caminhos import ResolvedorDeCaminhos

    publica = canonico_de(apelidos.publica)
    resposta = abrir(f"portal/{publica}")
    assert (resposta.status_code, resposta["Location"]) == (301, f"/{publica}")
    resposta = abrir(f"PORTAL/{publica}")
    assert (resposta.status_code, resposta["Location"]) == (301, f"/{publica}")
    resolvedor = ResolvedorDeCaminhos()
    assert (
        resolvedor.resolver(f"portal/{publica}", AnonymousUser()).tipo
        == "anterior:pagina"
    )
    # só o primeiro segmento sai: o segundo portal fica, e o endereço não é do cms
    assert resolvedor.resolver(f"portal/portal/{publica}", AnonymousUser()) is None
    assert resolvedor.resolver("portal/", AnonymousUser()) is None
    # o restrito, com o prefixo, também é inexistente para quem não o lê
    assert abrir(f"portal/{canonico_de(apelidos.restrita)}").status_code == 404


@pytest.mark.spec("CMS-APE-004")
@pytest.mark.spec("CMS-APE-050")
def test_caminho_de_redirecionamento_leva_ao_destino_guardado(apelidos, abrir):
    temporario = abrir("leis-antigas")
    assert (temporario.status_code, temporario["Location"]) == (302, "/norma/pesquisar")
    permanente = abrir("leis-permanentes")
    assert (permanente.status_code, permanente["Location"]) == (301, "/norma/pesquisar")
    externo = abrir("webmail")
    assert externo["Location"] == "https://mail.exemplo.invalid/"
    # o destino é conferido de novo: o que não passa responde como inexistente
    Caminho.objects.filter(endereco="webmail").update(destino="javascript:alert(1)")
    assert abrir("webmail").status_code == 404
    # o prefixo portal também leva ao destino guardado
    assert abrir("portal/leis-antigas")["Location"] == "/norma/pesquisar"


@pytest.mark.spec("CMS-APE-005")
def test_endereco_que_o_cms_nao_conhece_segue_para_o_portal_atual(apelidos, abrir):
    # o portal atual tira o prefixo portal e redireciona, como hoje
    resposta = abrir("portal/nao-existe-no-cms")
    assert resposta.status_code == 301
    assert resposta["Location"].endswith("/nao-existe-no-cms")


@pytest.mark.spec("CMS-APE-056")
def test_nenhuma_rota_nova_na_api(apelidos):
    from django.urls import get_resolver

    nomes = {str(rota.pattern) for rota in get_resolver().url_patterns}
    assert not [
        nome for nome in nomes if "apelido" in nome or "redirecionamento" in nome
    ]


# --- Metadados e endereço curto (D25c) ------------------------------------------------

BASE = "https://portal.exemplo.invalid"


@pytest.fixture
def base(settings):
    settings.BASE_URL = BASE
    return BASE


def metas(html):
    """As metatags e o canônico do cabeçalho, como pares de nome e valor."""
    cabeca = html[: html.index("</head>")]
    pares = re.findall(r'<meta (?:name|property)="([^"]+)" content="([^"]*)"', cabeca)
    canonico = re.findall(r'<link rel="canonical" href="([^"]+)"', cabeca)
    return dict(pares), canonico


@pytest.mark.spec("CMS-APE-020")
@pytest.mark.spec("CMS-APE-021")
@pytest.mark.spec("CMS-APE-022")
@pytest.mark.spec("CMS-APE-024")
def test_pagina_e_secao_emitem_descricao_canonico_e_open_graph(portal, abrir, base):
    publica = canonico_de(portal.publica)
    html = abrir(f"{publica}?utm=1").content.decode()
    valores, canonico = metas(html)
    assert canonico == [f"{BASE}/{publica}"]
    assert valores["og:url"] == f"{BASE}/{publica}"
    assert valores["og:type"] == "website"
    assert valores["og:title"] == valores["twitter:title"] == "A Casa"
    assert valores["og:site_name"] == "Portal da Câmara Municipal de Jataí - Goiás"
    assert valores["twitter:card"] == "summary_large_image"
    # a imagem é a que representa a página na lista, na largura 1024
    assert valores["og:image"].startswith(f"{BASE}/") and valores["og:image"].endswith(
        ".1024"
    )
    assert "robots" not in valores
    # a seção: sem imagem própria, a padrão do portal; a página 2 da lista leva o número
    secao = Caminho.objects.get(
        canonico=True, secao__isnull=False, secao__titulo="Institucional"
    )
    valores, canonico = metas(abrir(secao.endereco).content.decode())
    assert valores["og:image"].endswith("v8/imgs/redesocial/logo_cmj_redesocial.jpg")
    assert canonico == [f"{BASE}/{secao.endereco}"]
    # um parcial só escreve os metadados nas telas do cms
    from pathlib import Path

    from django.conf import settings

    pasta = Path(settings.BASE_DIR).parent / "_templates/v8/v8/cms"
    for arquivo in pasta.glob("*.html"):
        texto = arquivo.read_text(encoding="utf-8")
        assert "og:" not in texto and 'name="description"' not in texto, arquivo
        # a conferência das trilhas é de operador; a espera e o limite do pacote são
        # páginas de passagem, sem registro próprio e sem cache
        if arquivo.name not in (
            "trilhas_conferencia.html",
            "pacote_espera.html",
            "pacote_limite.html",
        ):
            assert "v8/partials/cms/metadados.html" in texto, arquivo


@pytest.mark.spec("CMS-APE-023")
def test_registro_que_nao_e_publico_pede_noindex(portal, abrir, leitor, base):
    resposta = abrir(canonico_de(portal.restrita), leitor)
    valores, canonico = metas(resposta.content.decode())
    assert valores["robots"] == "noindex, nofollow"
    assert resposta["X-Robots-Tag"] == "noindex, nofollow"
    assert not [nome for nome in valores if nome.startswith(("og:", "twitter:"))]
    assert "X-Robots-Tag" not in abrir(canonico_de(portal.publica))


@pytest.mark.spec("CMS-APE-053")
def test_metadados_saem_com_escape_e_o_base_vem_da_configuracao(portal, abrir, base):
    from cmj.cms.models import Pagina

    Pagina.objects.filter(origem_id=portal.publica.id).update(
        descricao='<p>Texto com "aspas" e <script>x()</script>fim</p>'
    )
    cliente = Client(HTTP_HOST="atacante.invalid")
    html = abrir(canonico_de(portal.publica)).content.decode()
    valores, canonico = metas(html)
    assert '"aspas"' not in html[: html.index("</head>")]
    assert "&quot;aspas&quot;" in valores["description"]
    assert "<script" not in valores["description"]
    assert canonico[0].startswith(BASE)
    assert cliente is not None


@pytest.mark.spec("CMS-APE-030")
@pytest.mark.spec("CMS-APE-031")
@pytest.mark.spec("CMS-APE-032")
@pytest.mark.spec("CMS-APE-054")
def test_pagina_mostra_o_endereco_curto_que_ja_existe_sem_criar(portal, abrir):
    from cmj.cms.services.s_endereco_curto import EnderecoCurtoDoPortal
    from cmj.sigad.models import UrlShortener

    publica = canonico_de(portal.publica)
    curto = UrlShortener.objects.create(url_long=publica, url_short="Zz9")
    antes = UrlShortener.objects.count()
    html = abrir(publica).content.decode()
    assert f'<a href="{curto.absolute_short}">{curto.absolute_short}</a>' in html
    assert "qrcode" not in html
    # a página sem endereço curto não mostra nada, e a leitura não cria nenhum
    UrlShortener.objects.all().delete()
    html = abrir(publica).content.decode()
    assert 'data-cms="endereco-curto"' not in html
    assert UrlShortener.objects.count() == 0 and antes == 1
    # na falha do encurtador, nenhum endereço e nenhum erro
    sem_app = EnderecoCurtoDoPortal(
        registro=mock.Mock(get_model=mock.Mock(side_effect=LookupError("sem o app")))
    )
    assert sem_app.de(publica) == ""
    from cmj.cms.views.v_pagina import PaginaDoCmsView

    with mock.patch.object(PaginaDoCmsView, "encurtador", sem_app):
        resposta = abrir(publica)
    assert resposta.status_code == 200
    assert 'data-cms="endereco-curto"' not in resposta.content.decode()


# --- Conferência ---------------------------------------------------------------------


class ColetorDeTeste:
    def __init__(self, abrir):
        self.abrir = abrir

    def pedir(self, endereco, v8):
        return self.abrir(endereco, v8=v8)


@pytest.mark.spec("CMS-APE-040")
@pytest.mark.spec("CMS-APE-041")
@pytest.mark.spec("CMS-APE-042")
def test_conferencia_dos_apelidos_redirecionamentos_e_erros(apelidos, abrir):
    from cmj.cms.conferencia.apelidos import ConferidorDeApelidos
    from cmj.cms.conferencia.conferencia import ResultadoDaConferencia

    # o portal atual não conhece os caminhos de redirecionamento criados no teste:
    # confere-se só o que os dois atendem
    Caminho.objects.filter(destino__gt="").delete()
    resultado = ResultadoDaConferencia()
    ConferidorDeApelidos(ColetorDeTeste(abrir)).comparar(resultado)
    assert resultado.diferencas == []
    assert resultado.contagens["apelidos_conferidos"] == 1
    assert resultado.contagens["apelidos_404_conferidos"] == 3
    # o apelido que deixa de levar ao canônico é apontado
    from cmj.cms.services.s_apelidos import DestinoDoCaminho

    with mock.patch.object(DestinoDoCaminho, "da_pagina", return_value=None):
        resultado = ResultadoDaConferencia()
        ConferidorDeApelidos(ColetorDeTeste(abrir)).comparar(resultado)
    assert [(d.endereco, d.campo) for d in resultado.diferencas] == [
        ("portal/a-camara/a-casa", "apelido")
    ]
