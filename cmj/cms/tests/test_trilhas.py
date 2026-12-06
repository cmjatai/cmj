"""Orquestrador de trilhas: registro, resolução, porta no v8, telas, grupo e carga
inicial (docs/specs/cms/trilhas.md)."""

from io import StringIO
from unittest import mock

import pytest
from django.contrib.auth.models import AnonymousUser, Group, Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.test.utils import CaptureQueriesContext

from cmj.cms.migrador.trilhas import CargaInicialDeTrilhas
from cmj.cms.models import ItemDeNavegacao, Navegacao, Pagina, Secao, TrilhaDeRota
from cmj.cms.services.s_trilha_registro import (
    CatalogoDeRotas,
    ParametrosDeTrilha,
    ServicoDaTrilhaDeRota,
)
from cmj.cms.services.s_trilhas import (
    ConferenciaDeTrilhas,
    OrquestradorDeTrilhas,
    RepositorioDeTrilhas,
)
from cmj.cms.tests.test_navegacao import Portal, apagar_classe, migrar
from cmj.cms.views.v_trilhas import EscolhasDeRota, TrilhaDeRotaForm
from cmj.globalrules import GROUP_CMS_ESTRUTURA, map_rules
from cmj.sigad.models import Classe
from cmj.v8.services import s_global, s_menu, s_portal, s_trilha
from cmj.v8.services.s_trilha import (
    FonteDeTrilhaPadrao,
    PedidoDeTrilha,
    PortaDeTrilha,
    TrilhaPronta,
)
from cmj.v8.views import dados_layout

pytestmark = pytest.mark.django_db

INICIO = ("Início", "/")
ROTA_DA_LISTA = "autocrud:cms:trilhaderota_list"
URL_DA_LISTA = "/admin/cms/trilhaderota"
URL_DA_CONFERENCIA = "/admin/cms/trilhas/conferencia"


@pytest.fixture
def portal():
    portal = Portal()
    migrar()
    return portal


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser(email="s@cms.teste", password="x")


@pytest.fixture
def da_estrutura(django_user_model):
    usuario = django_user_model.objects.create_user(email="e@cms.teste", password="x")
    usuario.groups.add(Group.objects.get(name=GROUP_CMS_ESTRUTURA))
    return django_user_model.objects.get(pk=usuario.pk)


@pytest.fixture
def comum(django_user_model):
    return django_user_model.objects.create_user(email="c@cms.teste", password="x")


@pytest.fixture
def navegar(superusuario):
    """Cliente HTTP com o cookie da troca de portal."""

    def criar(usuario=None):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
            "value"
        ]
        return cliente

    return criar


def item_de(classe, chave):
    return ItemDeNavegacao.objects.get(
        navegacao__chave=chave,
        origem_papel=f"sigad.classe:{chave}",
        origem_id=classe.id,
    )


def registro(nome, ancora=None, **campos):
    campos.setdefault("alcance", "rota")
    return TrilhaDeRota.objects.create(nome=nome, ancora=ancora, **campos)


def trilha(rota, usuario=None, **pedido):
    pedido.setdefault("titulo", "Tela")
    return OrquestradorDeTrilhas().trilha(
        PedidoDeTrilha(rota=rota, usuario=usuario or AnonymousUser(), **pedido)
    )


# --- Registro ----------------------------------------------------------------------


@pytest.mark.spec("CMS-TRI-001")
@pytest.mark.spec("CMS-TRI-002")
def test_registro_guarda_alcance_nome_parametros_ancora_rotulo_e_ativo(portal):
    campos = {campo.name for campo in TrilhaDeRota._meta.fields}
    assert {"alcance", "nome", "parametros", "ancora", "rotulo", "ativo"} <= campos
    assert not campos & {"origem_papel", "origem_id", "endereco", "url"}
    registro(ROTA_DA_LISTA)
    registro(ROTA_DA_LISTA, parametros="a=1")
    registro(ROTA_DA_LISTA, alcance="namespace")
    with pytest.raises(IntegrityError), transaction.atomic():
        TrilhaDeRota.objects.bulk_create(
            [TrilhaDeRota(alcance="rota", nome=ROTA_DA_LISTA, parametros="a=1")]
        )


@pytest.mark.spec("CMS-TRI-004")
@pytest.mark.spec("CMS-TRI-030")
def test_servico_grava_em_somente_leitura_e_recusa_o_que_nao_existe(
    portal, da_estrutura, settings
):
    assert settings.CMS_SOMENTE_LEITURA is True
    servico = TrilhaDeRota.service
    assert isinstance(servico, ServicoDaTrilhaDeRota) and servico.proprio_do_cms
    for acao in ("create", "update", "delete"):
        assert servico.pode(da_estrutura, acao) is True
    novo = TrilhaDeRota(nome=ROTA_DA_LISTA, parametros=" b=2&a=1 ", rotulo=" Trilhas ")
    servico.salvar(da_estrutura, novo, {}, True)
    assert (novo.parametros, novo.rotulo, novo.owner) == (
        "a=1&b=2",
        "Trilhas",
        da_estrutura,
    )

    for campos, campo in (
        ({"nome": "nao:existe"}, "nome"),
        ({"nome": "autocrud:cms", "alcance": "rota"}, "nome"),
        ({"nome": ROTA_DA_LISTA, "alcance": "namespace"}, "nome"),
        ({"nome": ROTA_DA_LISTA, "parametros": "sem-sinal"}, "parametros"),
        ({"nome": ROTA_DA_LISTA, "parametros": "a=&b=1"}, "parametros"),
        (
            {"nome": "autocrud:cms", "alcance": "namespace", "parametros": "a=1"},
            "parametros",
        ),
        ({"nome": ROTA_DA_LISTA, "alcance": "outro"}, "alcance"),
    ):
        with pytest.raises(ValidationError) as recusa:
            servico.salvar(da_estrutura, TrilhaDeRota(**campos), {}, True)
        assert campo in recusa.value.message_dict, campos
    assert TrilhaDeRota.objects.count() == 1
    servico.salvar(
        da_estrutura, TrilhaDeRota(nome="autocrud:cms", alcance="namespace"), {}, True
    )
    servico.excluir(da_estrutura, novo)
    assert list(TrilhaDeRota.objects.values_list("alcance", flat=True)) == ["namespace"]


@pytest.mark.spec("CMS-TRI-074")
def test_parametros_sao_pares_comparados_por_igualdade():
    parametros = ParametrosDeTrilha()
    assert parametros.ler("tipo=1&ano=2026") == {"tipo": "1", "ano": "2026"}
    assert parametros.normalizar("") == ""
    assert parametros.normalizar("b=.*&a=(x)") == "a=(x)&b=.*"
    with pytest.raises(ValueError):
        parametros.ler("=1")
    registro(ROTA_DA_LISTA, parametros="q=.*", rotulo="Com expressão")
    # o valor do registro não é expressão regular: só casa com o texto igual
    assert trilha(ROTA_DA_LISTA, argumentos={"q": "qualquer"}).niveis[-1] == (
        "Tela",
        None,
    )
    assert trilha(ROTA_DA_LISTA, argumentos={"q": ".*"}).niveis[-1] == (
        "Com expressão",
        None,
    )


# --- Resolução ---------------------------------------------------------------------


@pytest.mark.spec("CMS-TRI-011")
def test_vale_o_registro_mais_especifico_e_so_o_ativo(portal):
    registro("autocrud", alcance="namespace", rotulo="Do namespace maior")
    registro("autocrud:cms", alcance="namespace", rotulo="Do namespace")
    assert trilha(ROTA_DA_LISTA).niveis[-1][0] == "Do namespace"
    assert trilha("autocrud:core:trecho_list").niveis[-1][0] == "Do namespace maior"
    da_rota = registro(ROTA_DA_LISTA, rotulo="Da rota")
    registro(ROTA_DA_LISTA, parametros="tipo=1", rotulo="Com um parâmetro")
    registro(ROTA_DA_LISTA, parametros="ano=2026&tipo=1", rotulo="Com dois")
    assert trilha(ROTA_DA_LISTA).niveis[-1][0] == "Da rota"
    assert trilha(ROTA_DA_LISTA, argumentos={"tipo": "2"}).niveis[-1][0] == "Da rota"
    um = {"tipo": "1", "pagina": "3"}
    assert trilha(ROTA_DA_LISTA, argumentos=um).niveis[-1][0] == "Com um parâmetro"
    dois = {"tipo": "1", "ano": "2026"}
    assert trilha(ROTA_DA_LISTA, argumentos=dois).niveis[-1][0] == "Com dois"
    TrilhaDeRota.objects.filter(pk=da_rota.pk).update(ativo=False)
    TrilhaDeRota.service.salvar(
        None, TrilhaDeRota.objects.get(pk=da_rota.pk), {}, False
    )
    TrilhaDeRota.objects.filter(pk=da_rota.pk).update(ativo=False)
    RepositorioDeTrilhas._memoria = (None, ())
    assert trilha(ROTA_DA_LISTA).niveis[-1][0] == "Do namespace"


@pytest.mark.spec("CMS-TRI-003")
@pytest.mark.spec("CMS-TRI-012")
@pytest.mark.spec("CMS-TRI-013")
@pytest.mark.spec("CMS-TRI-015")
@pytest.mark.spec("CMS-TRI-016")
@pytest.mark.spec("CMS-TRI-018")
def test_trilha_passa_pelos_itens_acima_da_ancora(portal):
    niveis = (("Lista", "/lista"),)
    # sem registro: o Início, os níveis da tela e a tela; nunca a trilha de outra tela
    assert trilha(ROTA_DA_LISTA, niveis=niveis) == TrilhaPronta(
        (INICIO, ("Lista", "/lista"), ("Tela", None))
    )
    # o registro sem âncora pendura a tela direto no Início
    sem_ancora = registro(ROTA_DA_LISTA, rotulo="Trilhas")
    assert trilha(ROTA_DA_LISTA, niveis=niveis) == TrilhaPronta(
        (INICIO, ("Lista", "/lista"), ("Trilhas", None))
    )
    # a âncora é um atalho dentro de um grupo do menu, depois de um separador
    ancora = item_de(portal.externo, "menu")
    TrilhaDeRota.objects.filter(pk=sem_ancora.pk).update(ancora=ancora, rotulo="")
    RepositorioDeTrilhas._memoria = (None, ())
    assert trilha(ROTA_DA_LISTA, niveis=niveis) == TrilhaPronta(
        (
            INICIO,
            ("Legislativo", None),
            ("Webmail", "https://webmail.exemplo.invalid/entrar"),
            ("Lista", "/lista"),
            ("Tela", None),
        ),
        ancora.pk,
    )
    # a âncora no separador: ele não sai, e o grupo acima sai sem link
    separador = ItemDeNavegacao.objects.get(origem_id=portal.separador.id)
    registro("portal_admin", ancora=separador)
    assert trilha("portal_admin").niveis == (
        INICIO,
        ("Legislativo", None),
        ("Tela", None),
    )


@pytest.mark.spec("CMS-TRI-014")
def test_ancora_que_e_a_propria_tela_nao_se_repete(portal):
    ancora = item_de(portal.materias, "menu")
    registro(ROTA_DA_LISTA, ancora=ancora)
    na_tela = {
        "caminho": "/materia/pesquisar-materia",
        "argumentos": {"tipo": "1", "p": "2"},
    }
    assert trilha(ROTA_DA_LISTA, **na_tela).niveis == (
        INICIO,
        ("Legislativo", None),
        ("Matérias", None),
    )
    # com outro filtro, a tela não é o alvo da âncora
    outra = {"caminho": "/materia/pesquisar-materia", "argumentos": {"tipo": "2"}}
    assert trilha(ROTA_DA_LISTA, **outra).niveis[-2:] == (
        ("Matérias", "/materia/pesquisar-materia?tipo=1"),
        ("Tela", None),
    )
    # o nível da tela que é o alvo da âncora sai uma vez só
    niveis = (("Matérias", "/materia/pesquisar-materia?tipo=1"), ("PL 1", "/materia/1"))
    assert trilha(ROTA_DA_LISTA, niveis=niveis, **outra).niveis[-3:] == (
        ("Matérias", "/materia/pesquisar-materia?tipo=1"),
        ("PL 1", "/materia/1"),
        ("Tela", None),
    )


@pytest.mark.spec("CMS-TRI-017")
def test_pagina_do_cms_nao_usa_registro(portal):
    raiz = portal.sigad.pagina_simples(portal.institucional, "Sobre a casa")
    migrar()
    pagina = Pagina.objects.get(origem_id=raiz.id)
    registro("cmj.sigad:path_view", rotulo="Não vale")
    assert trilha(
        "cmj.sigad:path_view", objeto=pagina, titulo="Sobre a casa"
    ).niveis == (
        INICIO,
        ("Institucional", f"/{portal.institucional.slug}"),
        ("Sobre a casa", None),
    )


@pytest.mark.spec("CMS-TRI-012")
@pytest.mark.spec("CMS-TRI-070")
def test_item_que_o_usuario_nao_le_nao_aparece_na_trilha(portal, superusuario):
    Classe.objects.filter(pk=portal.receitas.pk).update(
        visibilidade=Classe.STATUS_RESTRICT
    )
    migrar()
    ItemDeNavegacao.objects.update(ativo=True)
    ancora = ItemDeNavegacao.objects.get(
        navegacao__chave="acesso-rapido", atalho__origem_id=portal.receitas.id
    )
    registro(ROTA_DA_LISTA, ancora=ancora)
    # a trilha começa pela raiz da navegação da âncora
    raiz = ("Acesso Rapido", f"/{portal.acesso.slug}")
    assert trilha(ROTA_DA_LISTA, superusuario).niveis == (
        INICIO,
        raiz,
        ("Cidadãos", f"/{portal.cidadaos.slug}"),
        ("Receitas", f"/{portal.receitas.slug}"),
        ("Tela", None),
    )
    do_anonimo = trilha(ROTA_DA_LISTA)
    assert do_anonimo.niveis == (
        INICIO,
        raiz,
        ("Cidadãos", f"/{portal.cidadaos.slug}"),
        ("Tela", None),
    )
    assert do_anonimo.ancora is None


@pytest.mark.spec("CMS-TRI-032")
@pytest.mark.spec("CMS-TRI-076")
def test_registros_ficam_em_memoria_por_versao_e_a_trilha_tem_custo_fixo(
    portal, da_estrutura
):
    def consultas(rota):
        with CaptureQueriesContext(connection) as feitas:
            trilha(rota)
        return len(feitas)

    servico = TrilhaDeRota.service
    primeiro = TrilhaDeRota(nome=ROTA_DA_LISTA, rotulo="Um")
    servico.salvar(da_estrutura, primeiro, {}, True)
    assert trilha(ROTA_DA_LISTA).niveis[-1][0] == "Um"
    # sem âncora: só a consulta da versão
    assert consultas(ROTA_DA_LISTA) == 1
    primeiro.rotulo = "Dois"
    servico.salvar(da_estrutura, primeiro, {}, False)
    assert trilha(ROTA_DA_LISTA).niveis[-1][0] == "Dois"
    servico.excluir(da_estrutura, primeiro)
    assert trilha(ROTA_DA_LISTA).niveis[-1][0] == "Tela"

    # com âncora, o custo não cresce com a profundidade nem com o número de itens
    registro(ROTA_DA_LISTA, ancora=item_de(portal.institucional, "menu"))
    registro("portal_admin", ancora=item_de(portal.externo, "menu"))
    consultas(ROTA_DA_LISTA)  # relê os registros: a versão mudou
    raso, fundo = consultas(ROTA_DA_LISTA), consultas("portal_admin")
    assert raso == fundo <= 10
    for n in range(5):
        portal.sigad.classe(f"Mais {n}", pai=portal.institucional, list_in_menu=True)
    migrar()
    assert consultas("portal_admin") == fundo


@pytest.mark.spec("CMS-TRI-033")
def test_ancora_que_deixa_de_existir_solta_o_registro(portal):
    com_ancora = registro(ROTA_DA_LISTA, ancora=item_de(portal.externo, "menu"))
    Classe.objects.filter(pk=portal.externo.pk).update(list_in_menu=False)
    assert migrar().situacao == "concluida"
    com_ancora.refresh_from_db()
    assert com_ancora.ancora_id is None
    orfaos, sem_ancora = ConferenciaDeTrilhas().pendencias()
    assert list(sem_ancora) == [com_ancora] and list(orfaos) == []
    # o migrador não altera mais nada no registro
    assert (com_ancora.nome, com_ancora.ativo) == (ROTA_DA_LISTA, True)


# --- Porta no v8 -------------------------------------------------------------------


@pytest.mark.spec("CMS-TRI-010")
@pytest.mark.spec("CMS-TRI-060")
@pytest.mark.spec("CMS-TRI-061")
def test_v8_pede_a_trilha_a_porta_e_a_falha_da_fonte_nao_derruba_a_pagina(
    portal, navegar, superusuario
):
    assert isinstance(PortaDeTrilha.fonte(), OrquestradorDeTrilhas)
    pedido = PedidoDeTrilha(titulo="Tela", niveis=(("Lista", "/l"),))
    padrao = TrilhaPronta((INICIO, ("Lista", "/l"), ("Tela", None)))
    assert FonteDeTrilhaPadrao().trilha(pedido) == padrao
    # a view informa só os níveis dela: sem níveis declarados, a página não tem trilha
    v8 = dados_layout("Título", niveis=[("Lista", "/l")], rotulo_na_trilha="Editar")
    assert (v8["trilha"], v8["niveis"]) == ([], [("Lista", "/l")])
    assert dados_layout("Sem trilha")["niveis"] is None

    registro("portal_admin", ancora=item_de(portal.institucional, "menu"))
    cliente = navegar(superusuario)
    resposta = cliente.get("/admin")
    assert resposta.context["v8"]["trilha"] == [
        INICIO,
        ("Institucional", f"/{portal.institucional.slug}"),
        ("Administração", None),
    ]
    assert resposta.context["v8"]["ancora"] == item_de(portal.institucional, "menu").pk
    assert "private" in resposta["Cache-Control"]
    assert cliente.get("/").context["v8"]["trilha"] == []

    class FonteComDefeito:
        def trilha(self, pedido):
            raise RuntimeError("segredo")

    fonte = PortaDeTrilha.fonte()
    try:
        PortaDeTrilha.registrar(FonteComDefeito())
        with mock.patch.object(s_trilha.logger, "error") as log:
            resposta = cliente.get("/admin")
        assert PortaDeTrilha.trilha(pedido) == padrao
    finally:
        PortaDeTrilha.registrar(fonte)
    assert resposta.status_code == 200
    assert resposta.context["v8"]["trilha"] == [INICIO, ("Administração", None)]
    assert "RuntimeError" in repr(log.call_args_list)
    assert "segredo" not in repr(log.call_args_list)


@pytest.mark.spec("CMS-TRI-020")
@pytest.mark.spec("CMS-TRI-021")
@pytest.mark.spec("CMS-TRI-073")
@pytest.mark.spec("CMS-TRI-075")
def test_crud_gerado_informa_os_niveis_e_o_registro_diz_onde_a_lista_se_pendura(
    portal, navegar, superusuario
):
    cliente = navegar(superusuario)
    assert cliente.get(URL_DA_LISTA).context["v8"]["trilha"] == [
        INICIO,
        ("Trilhas de rota", None),
    ]
    ancora = item_de(portal.institucional, "menu")
    do_app = registro(
        "autocrud:cms", ancora, alcance="namespace", rotulo='<b>Trilhas</b> "x"'
    )
    lista = cliente.get(URL_DA_LISTA)
    acima = [INICIO, ("Institucional", f"/{portal.institucional.slug}")]
    assert lista.context["v8"]["trilha"] == [*acima, ('<b>Trilhas</b> "x"', None)]
    # o rótulo é texto puro, exibido com escape
    html = lista.content.decode()
    assert "&lt;b&gt;Trilhas&lt;/b&gt;" in html and "<b>Trilhas</b>" not in html
    assert "private" in lista["Cache-Control"]
    TrilhaDeRota.objects.filter(pk=do_app.pk).update(rotulo="")
    RepositorioDeTrilhas._memoria = (None, ())
    editar = cliente.get(f"{URL_DA_LISTA}/{do_app.pk}/editar")
    assert editar.context["v8"]["trilha"] == [
        *acima,
        ("Trilhas de rota", URL_DA_LISTA),
        ("autocrud:cms", f"{URL_DA_LISTA}/{do_app.pk}"),
        ("Editar", None),
    ]
    assert editar.context["v8"]["titulo"] == "Editar autocrud:cms"
    # numa zona, o servidor entrega a trilha até a zona; o cliente acrescenta o resto
    zona = cliente.get("/v8/demo/spa/clientes/2")
    assert zona.context["v8"]["trilha"] == [INICIO, ("Demonstração SPA", None)]


# --- Telas -------------------------------------------------------------------------


@pytest.mark.spec("CMS-TRI-031")
def test_escolhas_de_rota_vem_do_catalogo(portal):
    catalogo = CatalogoDeRotas()
    assert ROTA_DA_LISTA in catalogo.rotas()
    assert {"autocrud", "autocrud:cms", "cmj.sigad"} <= catalogo.namespaces()
    assert catalogo.existe("rota", ROTA_DA_LISTA) and not catalogo.existe("rota", "x")
    paginas = catalogo.rotas_de_pagina()
    assert ROTA_DA_LISTA in paginas
    assert not [rota for rota in paginas if rota.startswith(("admin:", "sapl.api:"))]
    grupos = dict(EscolhasDeRota()()[1:])
    assert ("autocrud:cms", "autocrud:cms") in grupos["Namespaces"]
    assert (ROTA_DA_LISTA, ROTA_DA_LISTA) in grupos["Rotas"]
    form = TrilhaDeRotaForm(
        data={"alcance": "rota", "nome": "digitado/à/mão", "ativo": "on"}
    )
    assert "nome" in form.errors


@pytest.mark.spec("CMS-TRI-040")
@pytest.mark.spec("CMS-TRI-042")
@pytest.mark.spec("CMS-TRI-071")
@pytest.mark.spec("CMS-TRI-072")
def test_telas_exigem_as_permissoes_do_grupo_de_estrutura(
    portal, navegar, da_estrutura, comum, settings
):
    grupo = Group.objects.get(name=GROUP_CMS_ESTRUTURA)
    do_cms = set(
        grupo.permissions.filter(content_type__app_label="cms").values_list(
            "codename", flat=True
        )
    )
    assert {
        f"{acao}_trilhaderota" for acao in ("list", "detail", "add", "change", "delete")
    } <= do_cms
    assert not [
        c
        for c in do_cms
        if c.startswith(("add_", "change_", "delete_")) and "trilha" not in c
    ]
    assert grupo.user_set.count() == 1  # só a conta deste teste: o grupo nasce vazio
    assert not [
        publicas
        for chave, publicas in map_rules.rules_patterns_public.items()
        if chave.startswith("cms:") and publicas
    ]

    for url in (URL_DA_LISTA, URL_DA_CONFERENCIA):
        assert navegar().get(url).status_code == 302
        assert navegar(comum).get(url).status_code == 403
        assert navegar(da_estrutura).get(url).status_code == 200
    # sem o cookie da troca de portal, as telas não existem
    sem_cookie = Client(HTTP_HOST="localhost")
    sem_cookie.force_login(da_estrutura)
    assert sem_cookie.get(URL_DA_CONFERENCIA).status_code == 404

    # o item do menu da Administração aparece para o grupo, e não para os demais
    def itens_do_menu(usuario):
        menu = s_menu.MenuVisivel(s_menu.MENUS, resolver_rota=lambda rota: "/x")
        grupos = menu.itens(usuario, s_global.CONTEXTO_ADMINISTRACAO)
        return [filho["id"] for grupo in grupos for filho in grupo["filhos"]]

    assert {"cms-trilhaderota", "cms-trilhas-conferencia"} <= set(
        itens_do_menu(da_estrutura)
    )
    assert "cms-trilhaderota" not in itens_do_menu(comum)

    # a tela grava com o cms em somente leitura, só por POST, e pelo serviço
    assert settings.CMS_SOMENTE_LEITURA is True
    cliente = navegar(da_estrutura)
    assert cliente.get(f"{URL_DA_LISTA}/novo").status_code == 200
    assert TrilhaDeRota.objects.count() == 0
    dados = {
        "alcance": "rota",
        "nome": ROTA_DA_LISTA,
        "parametros": "b=2&a=1",
        "ativo": "on",
    }
    criada = cliente.post(f"{URL_DA_LISTA}/novo", dados)
    assert criada.status_code == 302, criada.content[:300]
    gravada = TrilhaDeRota.objects.get()
    assert (gravada.parametros, gravada.owner) == ("a=1&b=2", da_estrutura)
    recusada = cliente.post(f"{URL_DA_LISTA}/novo", {**dados, "nome": "cmj.sigad"})
    assert recusada.status_code == 200 and TrilhaDeRota.objects.count() == 1
    assert navegar(comum).post(f"{URL_DA_LISTA}/novo", dados).status_code == 403
    assert cliente.post(f"{URL_DA_LISTA}/{gravada.pk}/apagar").status_code == 302
    assert TrilhaDeRota.objects.count() == 0


@pytest.mark.spec("CMS-TRI-041")
def test_conferencia_lista_as_rotas_com_a_trilha_e_a_origem(
    portal, navegar, da_estrutura
):
    ancora = item_de(portal.institucional, "menu")
    registro(ROTA_DA_LISTA, ancora=ancora, rotulo="Trilhas")
    registro("cmj.v8", alcance="namespace")
    registro("portal_admin", parametros="x=1")
    orfao = registro("rota:que:sumiu", ancora=ancora)
    cliente = navegar(da_estrutura)
    antes = TrilhaDeRota.objects.count()

    pagina = cliente.get(URL_DA_CONFERENCIA, {"q": "trilhaderota_list"})
    linhas = {linha.rota: linha for linha in pagina.context["linhas"]}
    assert linhas[ROTA_DA_LISTA].origem == "registro da rota"
    assert linhas[ROTA_DA_LISTA].trilha == ("Início", "Institucional", "Trilhas")
    html = pagina.content.decode()
    assert "Início › Institucional › Trilhas" in html
    assert list(pagina.context["orfaos"]) == [orfao]
    assert {r.nome for r in pagina.context["sem_ancora"]} == {"cmj.v8", "portal_admin"}
    assert "rota:que:sumiu" in html

    def origens(**filtros):
        resposta = cliente.get(URL_DA_CONFERENCIA, filtros)
        return {linha.rota: linha.origem for linha in resposta.context["linhas"]}

    assert origens(q="cmj.v8:demo_clientes")["cmj.v8:demo_clientes"] == (
        "registro do namespace"
    )
    assert origens(q="portal_admin")["portal_admin"] == (
        "registro da rota, só com parâmetros"
    )
    assert origens(q="portal_inicio") == {"portal_inicio": "nenhum"}
    # o filtro das sem registro tira as cobertas por rota ou por namespace
    assert origens(q="portal_", sem="1") == {"portal_inicio": "nenhum"}
    assert origens(q="cmj.v8:", sem="1") == {}
    # paginada, e só leitura
    primeira = cliente.get(URL_DA_CONFERENCIA)
    assert len(primeira.context["linhas"]) == 50
    assert primeira.context["paginator"].count > 500
    assert TrilhaDeRota.objects.count() == antes
    assert cliente.post(URL_DA_CONFERENCIA).status_code == 405


# --- Carga inicial -----------------------------------------------------------------


@pytest.mark.spec("CMS-TRI-050")
@pytest.mark.spec("CMS-TRI-051")
@pytest.mark.spec("CMS-TRI-052")
def test_carga_inicial_cria_so_o_que_falta_e_so_por_pedido(portal):
    redireciona = {"perfil": Classe.CLASSE_REDIRECT, "pntp": True}
    de_rota = portal.sigad.classe(
        "Resumo da sessão",
        pai=portal.receitas,
        perfil=Classe.CLASSE_REDIRECT_VIEWS,
        url_redirect="sapl.sessao:resumo",
    )
    repetida = portal.sigad.classe(
        "Matérias de novo",
        pai=portal.transparencia,
        codigo=9,
        url_redirect="/materia/pesquisar-materia?tipo=1",
        **redireciona,
    )
    portal.sigad.classe(
        "Conteúdo",
        pai=portal.transparencia,
        url_redirect=f"/{portal.receitas.slug}",
        **redireciona,
    )
    portal.sigad.classe(
        "Não resolve",
        pai=portal.transparencia,
        url_redirect="/nao/existe/mesmo.x",
        **redireciona,
    )
    # a migração e a task não criam registro de trilha
    migrar()
    assert TrilhaDeRota.objects.count() == 0

    simulada = CargaInicialDeTrilhas.from_settings().executar(simular=True)
    assert simulada.contagens["criadas"] == 2 and TrilhaDeRota.objects.count() == 0

    saida = StringIO()
    call_command("cms_migrar", "--carga-de-trilhas", stdout=saida)
    assert "criadas: 2" in saida.getvalue() and "repetidas: 1" in saida.getvalue()
    registros = {r.nome: r for r in TrilhaDeRota.objects.all()}
    pesquisa = next(nome for nome in registros if "materia" in nome)
    assert set(registros) == {pesquisa, "sapl.sessao:resumo"}
    assert registros[pesquisa].parametros == "tipo=1"
    assert registros[pesquisa].alcance == "rota"
    # das duas classes que levam à mesma rota, vale a primeira na ordem do portal atual
    assert registros[pesquisa].ancora.atalho.origem_id in (
        portal.materias.id,
        repetida.id,
    )
    assert registros[pesquisa].ancora.atalho.origem_id == repetida.id
    # a classe de rota não tem item: a âncora é o da classe mais próxima acima
    assert registros["sapl.sessao:resumo"].ancora == item_de(
        portal.receitas, "transparencia"
    )
    assert de_rota.id not in set(
        ItemDeNavegacao.objects.values_list("origem_id", flat=True)
    )

    # de novo: não cria, não altera e não recria
    TrilhaDeRota.objects.filter(nome=pesquisa).update(rotulo="Mexido", ancora=None)
    TrilhaDeRota.objects.filter(nome="sapl.sessao:resumo").delete()
    segunda = CargaInicialDeTrilhas.from_settings().executar()
    assert segunda.contagens["criadas"] == 1 and segunda.contagens["ja_existentes"] == 2
    mexido = TrilhaDeRota.objects.get(nome=pesquisa)
    assert (mexido.rotulo, mexido.ancora) == ("Mexido", None)


@pytest.mark.spec("CMS-TRI-043")
def test_conferencia_leva_ao_registro_ou_ao_cadastro_ja_preenchido(
    portal, navegar, da_estrutura, django_user_model
):
    da_rota = registro(ROTA_DA_LISTA, rotulo="Trilhas")
    do_app = registro("cmj.v8", alcance="namespace")
    registro("portal_admin", parametros="x=1")
    registro("portal_admin", parametros="x=2")
    orfao = registro("rota:que:sumiu")
    cliente = navegar(da_estrutura)

    def acoes(q):
        pagina = cliente.get(URL_DA_CONFERENCIA, {"q": q})
        return {
            linha.rota: [(acao.rotulo, acao.url) for acao in dela]
            for linha, dela in pagina.context["linhas_com_acoes"]
        }, pagina.content.decode()

    editar = f"{URL_DA_LISTA}/{da_rota.pk}/editar"
    por_rota, html = acoes("trilhaderota_list")
    assert por_rota[ROTA_DA_LISTA] == [("Editar registro", editar)]
    # o nome da rota é o link, e a pendência leva ao registro dela
    assert f'<a href="{editar}">{ROTA_DA_LISTA}</a>' in html
    assert f'<a href="{URL_DA_LISTA}/{orfao.pk}/editar">rota:que:sumiu</a>' in html
    assert cliente.get(editar).status_code == 200

    # a rota coberta pelo namespace leva ao registro do namespace, e pode ganhar o dela
    por_rota, _ = acoes("cmj.v8:demo_clientes")
    assert por_rota["cmj.v8:demo_clientes"] == [
        ("Editar registro", f"{URL_DA_LISTA}/{do_app.pk}/editar"),
        (
            "Criar registro da rota",
            f"{URL_DA_LISTA}/novo?alcance=rota&nome=cmj.v8%3Ademo_clientes",
        ),
    ]
    # a que só tem registros com parâmetros leva à lista deles
    por_rota, _ = acoes("portal_admin")
    assert por_rota["portal_admin"] == [
        ("Ver os 2 registros da rota", f"{URL_DA_LISTA}?nome=portal_admin")
    ]
    lista = cliente.get(f"{URL_DA_LISTA}?nome=portal_admin")
    assert lista.context["paginator"].count == 2

    # a que não tem registro leva ao cadastro, já com a rota preenchida
    por_rota, _ = acoes("portal_inicio")
    criar = f"{URL_DA_LISTA}/novo?alcance=rota&nome=portal_inicio"
    assert por_rota["portal_inicio"] == [("Criar registro da rota", criar)]
    form = cliente.get(criar).context["form"]
    assert (form.initial["alcance"], form.initial["nome"]) == ("rota", "portal_inicio")
    # nome que não existe no portal não é aceito como valor inicial, nem gravado
    invalido = cliente.get(f"{URL_DA_LISTA}/novo?alcance=rota&nome=<script>x").context[
        "form"
    ]
    assert "nome" not in invalido.initial
    assert TrilhaDeRota.objects.count() == 5

    # quem só lista não recebe link de editar nem de criar
    so_lista = django_user_model.objects.create_user(email="l@cms.teste", password="x")
    so_lista.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="cms", codename="list_trilhaderota"
        )
    )
    pagina = navegar(django_user_model.objects.get(pk=so_lista.pk)).get(
        URL_DA_CONFERENCIA, {"q": "portal_inicio"}
    )
    assert [dela for _linha, dela in pagina.context["linhas_com_acoes"]] == [()]
    assert "/editar" not in pagina.content.decode()
