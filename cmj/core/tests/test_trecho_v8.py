"""Trecho no CRUD gerado do v8, ao lado do legado (docs/specs/core/trecho.md)."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.urls import resolve, reverse

from cmj.core.models import Cep, Municipio, Trecho
from cmj.mixins import BuscaTextual
from cmj.v8 import urls_raiz
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db

LISTA = "/admin/core/trecho"
LEGADO = "/sistema/core/trecho"


@pytest.fixture
def trechos():
    jatai = Municipio.objects.create(nome="Jataí", uf="GO", regiao="CO")
    rio = Municipio.objects.create(nome="Rio Verde", uf="GO", regiao="CO")
    um = Trecho.objects.create(municipio=jatai, lado="AL")
    um.cep.add(Cep.objects.create(numero="75800-001"))
    outro = Trecho.objects.create(municipio=rio, lado="AL")
    outro.cep.add(Cep.objects.create(numero="75900-001"))
    return um, outro


class Usuarios:
    """Usuários do teste; as permissões são do model ``Trecho``."""

    @staticmethod
    def criar(nome, *radicais, superusuario=False):
        modelo = get_user_model()
        email = f"{nome}@trecho.teste"
        if superusuario:
            return modelo.objects.create_superuser(
                email=email, password="senha-de-teste"
            )
        usuario = modelo.objects.create_user(email=email, password="senha-de-teste")
        tipo = ContentType.objects.get_for_model(Trecho)
        for radical in radicais:
            codename = f"{radical}trecho"
            permissao, _ = Permission.objects.get_or_create(
                content_type=tipo, codename=codename, defaults={"name": codename}
            )
            usuario.user_permissions.add(permissao)
        return modelo.objects.get(pk=usuario.pk)


class Portal:
    """Liga o v8 no navegador do teste, com o cookie que um superusuário emite."""

    @staticmethod
    def ligar(client):
        emissor = get_user_model().objects.filter(
            email="emissor@trecho.teste"
        ).first() or Usuarios.criar("emissor", superusuario=True)
        client.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(emissor)[
            "value"
        ]
        return client


def com_v8(client, usuario):
    client.force_login(usuario)
    return Portal.ligar(client)


# Busca textual padrão do search


@pytest.mark.spec("CORE-TRE-004")
def test_busca_textual_por_palavras_sem_acento(trechos):
    jatai, _rio = trechos
    busca = BuscaTextual()

    assert list(busca.filtrar(Trecho.objects.all(), "Jataí 75800")) == [jatai]
    assert list(busca.filtrar(Trecho.objects.all(), "jatai   GO")) == [jatai]
    assert list(busca.filtrar(Trecho.objects.all(), "Jataí 75900")) == []
    assert busca.filtrar(Trecho.objects.all(), "  ").count() == 2


@pytest.mark.spec("CORE-TRE-022")
def test_busca_textual_trata_o_texto_como_texto(trechos):
    busca = BuscaTextual()
    for curinga in ("%", "_", "%%", "jatai%", "'; --"):
        assert busca.filtrar(Trecho.objects.all(), curinga).count() == 0, curinga


@pytest.mark.spec("CORE-TRE-004")
def test_busca_textual_usa_o_indice_trigram(trechos):
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL enable_seqscan = off")
    plano = BuscaTextual().filtrar(Trecho.objects.all(), "jatai").explain()
    assert "core_trecho_search_trgm" in plano


@pytest.mark.portal
@pytest.mark.spec("CORE-TRE-005")
def test_busca_de_enderecos_do_cerimonial_usa_a_mesma_regra(client, trechos):
    jatai, _rio = trechos
    client.force_login(Usuarios.criar("comum"))

    resposta = client.get("/api/enderecos.json", {"q": "Jataí 75800"})

    assert resposta.status_code == 200
    assert [item["pk"] for item in resposta.json()["results"]] == [jatai.pk]


# Tela do v8


@pytest.mark.portal
@pytest.mark.spec("CORE-TRE-010", "CORE-TRE-011")
def test_listagem_do_v8_com_a_busca_e_as_colunas_do_legado(client, trechos):
    jatai, _rio = trechos
    cliente = com_v8(client, Usuarios.criar("super", superusuario=True))

    resposta = cliente.get(LISTA, {"search": "Jataí 75800"})

    assert resposta.status_code == 200
    assert "v8/autocrud/list.html" in [t.name for t in resposta.templates]
    assert [linha.record for linha in resposta.context["table_rows"]] == [jatai]
    assert list(resposta.context["table_headers"]) == [
        "Tipo de Logradouro / Logradouro",
        "Bairro",
        "Município",
        "Cep",
    ]


@pytest.mark.portal
@pytest.mark.spec("CORE-TRE-020")
def test_telas_do_v8_com_as_permissoes_do_legado(client, trechos):
    jatai, _rio = trechos
    anonimo = Portal.ligar(client).get(LISTA)
    assert anonimo.status_code == 302
    assert anonimo["Location"] == f"/login/?next={LISTA}"

    consulta = Usuarios.criar("consulta", "list_", "detail_")
    cliente = com_v8(client, consulta)
    assert cliente.get(LISTA).status_code == 200
    assert cliente.get(f"{LISTA}/{jatai.pk}").status_code == 200
    assert cliente.get(f"{LISTA}/novo").status_code == 403
    assert cliente.get(f"{LISTA}/{jatai.pk}/editar").status_code == 403


@pytest.mark.portal
@pytest.mark.spec("CORE-TRE-013", "CORE-TRE-021")
def test_legado_e_v8_convivem_e_so_o_menu_do_v2018_segue_a_troca_de_portal(client):
    assert reverse("cmj.core:trecho_list") == LEGADO
    assert reverse("cmj.core:trecho_list", urlconf=urls_raiz) == LEGADO
    assert reverse("autocrud:core:trecho_list", urlconf=urls_raiz) == LISTA
    # sem o cookie, o caminho do v8 não é tela nenhuma
    assert resolve(LISTA).view_name == "cmj.sigad:path_view"

    super_ = Usuarios.criar("super", superusuario=True)
    client.force_login(super_)
    sem_v8 = client.get("/sistema/")
    assert sem_v8.status_code == 200
    html = sem_v8.content.decode()
    assert html.count(f'href="{LEGADO}"') == 2
    assert f'href="{LISTA}"' not in html
    assert client.get(LEGADO).status_code == 200

    cliente = com_v8(client, super_)
    com = cliente.get("/sistema/")
    assert com.status_code == 200
    html = com.content.decode()
    # o menu da direita leva ao v8; as tabelas auxiliares, só ao legado
    assert html.count(f'href="{LISTA}"') == 1
    assert html.count(f'href="{LEGADO}"') == 1
    # com o cookie, o legado continua no ar, no caminho dele
    assert cliente.get(LEGADO).status_code == 200


@pytest.mark.portal
@pytest.mark.spec("CORE-TRE-014")
def test_form_vazio_mostra_os_erros_e_a_unicidade_com_nulos_continua(client):
    cliente = com_v8(client, Usuarios.criar("super", superusuario=True))

    resposta = cliente.post(f"{LISTA}/novo", {})

    assert resposta.status_code == 200
    erros = resposta.context["form"].errors
    assert "municipio" in erros and "cep" in erros
    assert not Trecho.objects.exists()

    # a validação do model não levanta erro do servidor com a relação obrigatória vazia
    Trecho(lado="AL").clean()


@pytest.mark.portal
@pytest.mark.spec("CORE-TRE-015")
def test_trecho_repetido_com_campos_vazios_e_recusado_em_toda_porta(client):
    jatai = Municipio.objects.create(nome="Jataí", uf="GO", regiao="CO")
    cep = Cep.objects.create(numero="75800-001")
    existente = Trecho.objects.create(municipio=jatai, lado="AL")
    dados = {"municipio": jatai.pk, "lado": "AL", "cep": [cep.pk]}

    # validação do Django: o vazio conta como valor
    with pytest.raises(ValidationError):
        Trecho(municipio=jatai, lado="AL").validate_constraints()
    Trecho(municipio=jatai, lado="LE").validate_constraints()
    existente.validate_constraints()

    # o form do v8
    cliente = com_v8(client, Usuarios.criar("super", superusuario=True))
    resposta = cliente.post(f"{LISTA}/novo", dados)
    assert resposta.status_code == 200
    assert resposta.context["form"].non_field_errors()

    # a API gerada
    api = cliente.post("/api/core/trecho/", dados, content_type="application/json")
    assert api.status_code == 400, api.content

    # o banco
    with pytest.raises(IntegrityError), transaction.atomic():
        Trecho.objects.create(municipio=jatai, lado="AL")
    assert Trecho.objects.count() == 1
