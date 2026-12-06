"""Mapa do site (docs/specs/cms/mapa-do-site.md)."""

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from cmj.cms.models import Atalho, Caminho, ItemDeNavegacao, Navegacao, Secao
from cmj.cms.models import Visibilidade as V
from cmj.cms.services.s_mapa import MontadorDoMapa
from cmj.cms.tests.test_menu_do_site import MenuGeral
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db


class Navegacoes(MenuGeral):
    """O menu geral e outras navegações, com raiz, para o mapa juntar."""

    def outra(self, chave, titulo, raiz=None, itens=()):
        navegacao = Navegacao.objects.create(
            chave=chave,
            titulo=titulo,
            raiz=Atalho.objects.create(rotulo=titulo, caminho=raiz) if raiz else None,
        )
        for ordem, (rotulo, caminho) in enumerate(itens, 1):
            ItemDeNavegacao.objects.create(
                navegacao=navegacao,
                ordem=ordem,
                atalho=Atalho.objects.create(
                    rotulo=rotulo,
                    **(
                        {"externo": caminho}
                        if caminho.startswith("http")
                        else {"caminho": caminho}
                    ),
                ),
            )
        return navegacao

    def montar(self):
        super().montar()
        self.transparencia = self.item(rotulo="Transparência", caminho="/transparencia")
        self.outra(
            "transparencia",
            "Transparência",
            "/transparencia",
            (("Despesas", "/transparencia/despesas"), ("Diárias", "/t/diarias")),
        )
        # todos os links já estão no menu geral: não entra de novo
        self.outra("repetida", "Repetida", "/repetida", (("Leis", "/leis"),))
        # traz link novo: entra como bloco a mais
        self.outra(
            "acesso-rapido",
            "Acesso Rápido",
            "/acesso-rapido",
            (("Leis", "/leis"), ("WebMail", "https://mail.exemplo.leg.br/")),
        )
        self.outra("vazia", "Vazia")
        secao = Secao.objects.create(
            titulo="Mapa do Site",
            apresentacao="mapa",
            visibilidade=V.PUBLICA,
            visibilidade_efetiva=V.PUBLICA,
        )
        Caminho.objects.create(endereco="mapa-do-site", secao=secao)
        return self


@pytest.fixture
def navegacoes():
    return Navegacoes().montar()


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


def arvore(itens):
    return [
        (
            ("# " if item.subtitulo else "") + item.rotulo,
            item.url,
            arvore(item.filhos),
        )
        for item in itens
    ]


@pytest.mark.spec("CMS-MAP-001")
@pytest.mark.spec("CMS-MAP-002")
@pytest.mark.spec("CMS-MAP-003")
@pytest.mark.spec("CMS-MAP-004")
@pytest.mark.spec("CMS-MAP-005")
@pytest.mark.spec("CMS-MAP-020")
def test_mapa_junta_as_navegacoes_que_o_usuario_le(navegacoes, leitor):
    mapa = MontadorDoMapa().montar(AnonymousUser())
    assert [(b.titulo, b.url) for b in mapa.blocos] == [
        ("Notícias <b>", "/noticias"),
        ("Atos Normativos", ""),
        ("Atividade", "/atividade"),
        ("Transparência", "/transparencia"),
        ("Acesso Rápido", "/acesso-rapido"),
    ]
    noticias, atos, atividade, transparencia, acesso = mapa.blocos
    # grupo: título sem link; cabeçalho: subtítulo; separador: não aparece
    assert arvore(atos.itens) == [
        ("# Leis Municipais", "", []),
        ("Leis", "/leis", []),
        ("Diário", "https://diario.exemplo.leg.br/", []),
    ]
    assert [item.externo for item in atos.itens] == [False, False, True]
    # o atalho com itens abaixo é link, com os itens dele abaixo
    assert arvore(atividade.itens) == [("Matérias", "/materias", [])]
    # a navegação cuja raiz o item aponta fica pendurada nele
    assert arvore(transparencia.itens) == [
        ("Despesas", "/transparencia/despesas", []),
        ("Diárias", "/t/diarias", []),
    ]
    # a que sobra entra no fim, inteira, com o link da raiz
    assert arvore(acesso.itens) == [
        ("Leis", "/leis", []),
        ("WebMail", "https://mail.exemplo.leg.br/", []),
    ]
    titulos = [bloco.titulo for bloco in mapa.blocos]
    assert "Repetida" not in titulos and "Vazia" not in titulos
    assert "Intranet" not in titulos and "Desligado" not in str(mapa)

    # o alvo restrito só aparece para quem o lê
    do_leitor = MontadorDoMapa().montar(leitor)
    assert ("Intranet", "/intranet") in [(b.titulo, b.url) for b in do_leitor.blocos]


@pytest.mark.spec("CMS-MAP-004")
def test_sem_menu_geral_cada_navegacao_e_um_bloco():
    Navegacoes().outra("servicos", "Serviços", "/servicos", (("Protocolo", "/p"),))
    mapa = MontadorDoMapa().montar(AnonymousUser())
    assert [(b.titulo, b.url) for b in mapa.blocos] == [("Serviços", "/servicos")]
    assert arvore(mapa.blocos[0].itens) == [("Protocolo", "/p", [])]


@pytest.mark.spec("CMS-MAP-010")
@pytest.mark.spec("CMS-MAP-011")
@pytest.mark.spec("CMS-MAP-012")
@pytest.mark.spec("CMS-MAP-020")
@pytest.mark.spec("CMS-MAP-021")
def test_endereco_do_mapa_abre_o_mapa_no_v8(navegacoes, abrir, leitor):
    assert DespachoDoCms.TIPO_MAPA == "secao:mapa"
    resposta = abrir("mapa-do-site")
    assert resposta.status_code == 200
    html = resposta.content.decode()
    inicio = html.index('<section data-cms="mapa">')
    mapa = html[inicio : html.index("</section>\n\n", inicio)]
    assert "<h1>Mapa do Site</h1>" in mapa
    assert mapa.count('data-cms="mapa-bloco"') == 5
    assert '<h2><a href="/noticias">Notícias &lt;b&gt;</a></h2>' in mapa
    assert "<h2>Atos Normativos</h2>" in mapa
    assert '<li data-cms="mapa-subtitulo">Leis Municipais</li>' in mapa
    assert (
        '<a href="https://diario.exemplo.leg.br/" target="_blank" '
        'rel="noopener noreferrer">Diário</a>' in mapa
    )
    assert '<a href="/transparencia/despesas">Despesas</a>' in mapa
    assert "Intranet" not in mapa and "<b>" not in mapa
    assert "<script" not in mapa
    # o parâmetro de página e outros valores da requisição não entram na tela
    com_parametros = abrir("mapa-do-site?page=7&x=%3Cy%3E").content.decode()
    assert com_parametros.count('data-cms="mapa-bloco"') == 5
    assert "página 7" not in com_parametros and "<y>" not in com_parametros
    assert "Intranet" in abrir("mapa-do-site", leitor).content.decode()
    # trilha: a seção do mapa por último, sem link
    assert '<a href="/mapa-do-site">Mapa do Site' not in html.replace(mapa, "")


@pytest.mark.spec("CMS-MAP-020")
def test_mapa_restrito_responde_como_inexistente(navegacoes, abrir, leitor):
    Secao.objects.filter(apresentacao="mapa").update(
        visibilidade=V.RESTRITA, visibilidade_efetiva=V.RESTRITA
    )
    assert abrir("mapa-do-site").status_code == 404
    assert abrir("mapa-do-site", leitor).status_code == 200


@pytest.mark.spec("CMS-MAP-022")
def test_mapa_faz_numero_fixo_de_consultas(navegacoes):
    montador = MontadorDoMapa()
    with CaptureQueriesContext(connection) as consultas:
        montador.montar(AnonymousUser())
    antes = len(consultas)
    for n in range(40):
        navegacoes.item(pai=navegacoes.grupo, rotulo=f"Mais {n}", caminho=f"/m/{n}")
    navegacoes.outra("nova", "Nova", "/nova", (("Item novo", "/nova/item"),))
    with CaptureQueriesContext(connection) as consultas:
        mapa = montador.montar(AnonymousUser())
    assert len(consultas) == antes <= 8
    assert "Nova" in [bloco.titulo for bloco in mapa.blocos]
