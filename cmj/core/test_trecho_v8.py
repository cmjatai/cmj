"""Trecho migrado para o CRUD gerado do v8 (docs/specs/core/trecho.md)."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.urls import NoReverseMatch, reverse

from cmj.core.models import Cep, Municipio, Trecho
from cmj.mixins import BuscaTextual
from cmj.v8 import urls_raiz
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db

LISTA = "/sistema/core/trecho/"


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


@pytest.mark.spec("CORE-TRE-005")
def test_busca_de_enderecos_do_cerimonial_usa_a_mesma_regra(client, trechos):
    jatai, _rio = trechos
    client.force_login(Usuarios.criar("comum"))

    resposta = client.get("/api/enderecos.json", {"q": "Jataí 75800"})

    assert resposta.status_code == 200
    assert [item["pk"] for item in resposta.json()["results"]] == [jatai.pk]


# Tela do v8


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


@pytest.mark.spec("CORE-TRE-020")
def test_telas_do_v8_com_as_permissoes_do_legado(client, trechos):
    jatai, _rio = trechos
    anonimo = Portal.ligar(client).get(LISTA)
    assert anonimo.status_code == 302
    assert anonimo["Location"] == f"/login/?next={LISTA}"

    consulta = Usuarios.criar("consulta", "list_", "detail_")
    cliente = com_v8(client, consulta)
    assert cliente.get(LISTA).status_code == 200
    assert cliente.get(f"{LISTA}{jatai.pk}/").status_code == 200
    assert cliente.get(f"{LISTA}novo/").status_code == 403
    assert cliente.get(f"{LISTA}{jatai.pk}/editar/").status_code == 403


@pytest.mark.spec("CORE-TRE-013", "CORE-TRE-021")
def test_rota_do_legado_saiu_e_os_links_do_v2018_so_aparecem_com_o_v8(client):
    with pytest.raises(NoReverseMatch):
        reverse("cmj.core:trecho_list")
    assert reverse("autocrud:core:trecho_list", urlconf=urls_raiz) == LISTA

    super_ = Usuarios.criar("super", superusuario=True)
    client.force_login(super_)
    sem_v8 = client.get("/sistema/")
    assert sem_v8.status_code == 200
    assert f'href="{LISTA}"' not in sem_v8.content.decode()

    com = com_v8(client, super_).get("/sistema/")
    assert com.status_code == 200
    assert com.content.decode().count(f'href="{LISTA}"') == 2
