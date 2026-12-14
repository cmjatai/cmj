"""As telas do arq no perfil ``isolado``, com o shell dele (docs/specs/infra/perfis.md)."""

from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.core.management import call_command
from model_bakery import baker

from cmj.arq.models import ARQCLASSE_FISICA, ARQCLASSE_LOGICA, ArqClasse, ArqDoc
from cmj.core.management.commands.conta_habilitar import SenhaNoTerminal
from cmj.core.tests.telas_do_isolado import Tela, isolado  # noqa: F401
from cmj.draft.models import Draft, DraftMidia
from cmj.globalrules import GROUP_ARQ_OPERADOR, GROUP_SOCIAL_USERS

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("isolado")]

# o menu do módulo, com o Draft dentro, e o Draft de quem só usa ele
MENU_DO_ARQ = [
    "/arqadmin/pesquisa/",
    "/arqadmin/classe",
    "/arqadmin/classe?view=tree2",
    "/v6/draft",
]
MENU_DO_OPERADOR = [*MENU_DO_ARQ, "/v6/draft"]
MENU_DO_SUPERUSUARIO = [
    *MENU_DO_OPERADOR,
    "/sistema/usuario",
    "/sistema/auditlog/",
    "/django-admin/",
]

TELAS = {
    "lista": "/arqadmin/classe",
    "abertas": "/arqadmin/classe?view=tree",
    "mapa": "/arqadmin/classe?view=tree2",
    "classe": "/arqadmin/classe/{classe}",
    "nova classe": "/arqadmin/classe/{classe}/create",
    "editar classe": "/arqadmin/classe/{classe}/edit",
    "excluir classe": "/arqadmin/classe/{classe}/delete",
    "documento": "/arqadmin/classe/{classe}/doc/{doc}",
    "novo documento": "/arqadmin/classe/{classe}/doc/create",
    "lote": "/arqadmin/classe/{classe}/doc/bulk_create",
    "editar documento": "/arqadmin/classe/{classe}/doc/{doc}/edit",
    "excluir documento": "/arqadmin/classe/{classe}/doc/{doc}/delete",
}


@pytest.fixture
def operador(django_user_model):
    usuario = django_user_model.objects.create_user(
        email="operador@exemplo.invalid", password="senha-de-teste-123"
    )
    usuario.groups.set([Group.objects.get(name=str(GROUP_ARQ_OPERADOR))])
    return usuario


@pytest.fixture(params=["operador", "superusuario"])
def pessoa(request, client):
    """Quem abre as telas, já com o login feito, e o menu que precisa ver."""
    if request.param == "operador":
        usuario, menu = request.getfixturevalue("operador"), MENU_DO_OPERADOR
    else:
        usuario, menu = request.getfixturevalue("admin_user"), MENU_DO_SUPERUSUARIO
    client.force_login(usuario)
    usuario.menu = menu
    return usuario


@pytest.mark.spec("INFRA-PRF-039", "INFRA-PRF-063", "INFRA-PRF-065")
def test_a_conta_habilitada_para_o_arq_entra_e_trabalha(
    client, django_user_model, settings, monkeypatch
):
    settings.CONTAS_POR_COMANDO = True
    email, senha = "nova@exemplo.invalid", "Canoa-azul-71"
    monkeypatch.setattr(SenhaNoTerminal, "ler", lambda self: senha)
    conta = django_user_model(email=email, is_active=False)
    conta.save()

    call_command("conta_habilitar", email, "--acesso", "arq")

    nomes = conta.groups.values_list("name", flat=True)
    assert list(nomes) == [str(GROUP_ARQ_OPERADOR)]
    entrou = client.post("/login/", {"username": email, "password": senha}, follow=True)
    assert [url for url, _ in entrou.redirect_chain] == ["/", "/arqadmin/classe"]
    assert Tela(entrou).menu == MENU_DO_OPERADOR


@pytest.fixture
def acervo(operador, nova_midia):
    nova_midia(estado=DraftMidia.METADATA_PDFA_PDFA)
    sala = baker.make(
        ArqClasse, owner=operador, perfil=ARQCLASSE_FISICA, titulo="Sala", codigo=1
    )
    caixa = baker.make(
        ArqClasse,
        owner=operador,
        perfil=ARQCLASSE_FISICA,
        titulo="Caixa <i>1</i>",
        parent=sala,
        codigo=1,
    )
    atas = baker.make(
        ArqClasse, owner=operador, perfil=ARQCLASSE_LOGICA, titulo="Atas", codigo=2
    )
    return baker.make(
        ArqDoc,
        owner=operador,
        classe_estrutural=caixa,
        classe_logica=atas,
        titulo="Ata <i>2</i>",
        descricao="Ata da sessão",
        codigo=1,
    )


def abrir(client, endereco, doc):
    return Tela(
        client.get(endereco.format(classe=doc.classe_estrutural_id, doc=doc.pk))
    )


@pytest.mark.spec("INFRA-PRF-052", "INFRA-PRF-053", "INFRA-PRF-054")
@pytest.mark.parametrize("nome", TELAS)
def test_as_telas_abrem_com_o_menu_e_sem_nada_de_fora(client, pessoa, acervo, nome):
    tela = abrir(client, TELAS[nome], acervo)

    assert tela.status == 200
    assert tela.menu == pessoa.menu
    assert tela.de_fora == []
    assert "None</title>" not in tela.html


@pytest.mark.spec("INFRA-PRF-053")
@pytest.mark.parametrize(
    "nome, titulo",
    [
        ("nova classe", "Caixa <i>1</i>"),
        ("excluir classe", "Caixa <i>1</i>"),
        ("documento", "Caixa <i>1</i>"),
        ("documento", "Ata <i>2</i>"),
        ("editar documento", "Ata <i>2</i>"),
        ("excluir documento", "Ata <i>2</i>"),
    ],
)
def test_o_titulo_do_registro_sai_como_texto(client, operador, acervo, nome, titulo):
    client.force_login(operador)

    html = abrir(client, TELAS[nome], acervo).html

    assert titulo not in html
    assert titulo.replace("<", "&lt;").replace(">", "&gt;") in html


@pytest.mark.spec("INFRA-PRF-053")
@pytest.mark.parametrize("nome", ["novo documento", "lote"])
def test_o_cadastro_oferece_as_midias_de_quem_abre(client, pessoa, acervo, nome):
    Draft.objects.update(owner=pessoa, descricao="Caixa <i>nova</i>")

    tela = abrir(client, TELAS[nome], acervo)

    assert f'value="{DraftMidia.objects.get().pk}"' in tela.html
    assert "Caixa <i>nova</i>" not in tela.html
    assert tela.de_fora == []


@pytest.mark.spec("INFRA-PRF-052")
def test_cancelar_a_exclusao_da_classe_volta_a_ela(client, operador, acervo):
    client.force_login(operador)

    html = abrir(client, TELAS["excluir classe"], acervo).html

    destino = f"/arqadmin/classe/{acervo.classe_estrutural_id}"
    assert f'<a href="{destino}" class="btn btn-dark">' in html


@pytest.mark.spec("INFRA-PRF-056")
def test_a_classe_trancada_leva_ao_login_quem_nao_entrou(client, operador, acervo):
    classe = acervo.classe_estrutural
    ArqClasse.objects.filter(pk=classe.pk).update(checkcheck=True)
    endereco = f"/arqadmin/classe/{classe.pk}"

    anonimo = client.get(endereco)
    assert (anonimo.status_code, anonimo.url) == (302, f"/login/?next={endereco}")

    client.force_login(operador)
    tela = Tela(client.get(endereco))
    assert tela.status == 403
    assert "Documento já no arquivo morto" in tela.html
    assert tela.menu == MENU_DO_OPERADOR


@pytest.mark.spec("INFRA-PRF-052", "INFRA-PRF-053", "INFRA-PRF-054")
def test_a_pesquisa_mostra_os_documentos(client, admin_user, acervo):
    client.force_login(admin_user)
    # a gravação limpa a marcação; a que já está no banco sai como texto
    ArqDoc.objects.update(descricao="Ata <i>da sessão</i>")

    def achar(_backend, _consulta, result_class, **_opcoes):
        achado = result_class("arq", "arqdoc", str(acervo.pk), 1.0)
        achado.highlighted = {"text": ["ata da sessão"]}
        return {"results": [achado], "hits": 1}

    with mock.patch(
        "haystack.backends.solr_backend.SolrSearchBackend.search", achar
    ), mock.patch("cmj.arq.models.ArqDoc.paginas", 1, create=True):
        tela = Tela(client.get("/arqadmin/pesquisa/", {"q": "ata"}))

    assert tela.status == 200
    assert "Foram encontrados 1 registros" in tela.html
    assert "Ata &lt;i&gt;da sessão&lt;/i&gt;" in tela.html
    assert (
        f"/arqadmin/classe/{acervo.classe_estrutural_id}/doc/{acervo.pk}" in tela.html
    )
    assert tela.menu == MENU_DO_SUPERUSUARIO
    assert tela.de_fora == []


@pytest.mark.spec("INFRA-PRF-040", "INFRA-PRF-057")
def test_o_operador_comeca_nas_classes_e_nao_vai_para_o_grupo_social(
    client, operador, acervo
):
    client.force_login(operador)

    assert client.get("/").url == "/arqadmin/classe"
    for endereco in TELAS.values():
        abrir(client, endereco, acervo)

    assert not operador.groups.filter(name=str(GROUP_SOCIAL_USERS)).exists()
