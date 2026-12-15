"""Telas de cadastro de classe do arq."""

import pytest
from django.urls import reverse
from model_bakery import baker

from cmj.arq.models import ArqClasse

pytestmark = [pytest.mark.django_db, pytest.mark.portal]


@pytest.fixture
def gestor(client, django_user_model):
    user = django_user_model.objects.create_superuser(
        email="gestor@exemplo.invalid", password="senha-de-teste-123"
    )
    client.force_login(user)
    return user


def test_cadastro_de_classe_geral_abre_e_grava(client, gestor):
    url = reverse("cmj.arq:arqclasse_create")

    assert client.get(url).status_code == 200

    resposta = client.post(
        url, {"codigo": 1, "titulo": "Recursos Humanos", "perfil": 100}
    )

    classe = ArqClasse.objects.get()
    assert resposta.status_code == 302
    assert (classe.titulo, classe.parent, classe.owner) == (
        "Recursos Humanos",
        None,
        gestor,
    )


def test_cadastro_de_subclasse_segue_conferindo_a_trava_da_classe_pai(
    client, django_user_model
):
    pai = baker.make(ArqClasse, checkcheck=True, owner=baker.make(django_user_model))
    operador = baker.make(django_user_model)
    client.force_login(operador)

    resposta = client.get(reverse("cmj.arq:subarqclasse_create", kwargs={"pk": pai.pk}))

    assert resposta.status_code == 403


def test_edicao_de_classe_geral_abre_e_grava(client, gestor):
    classe = baker.make(ArqClasse, owner=gestor, perfil=100, codigo=1, titulo="RH")
    url = reverse("cmj.arq:arqclasse_edit", kwargs={"pk": classe.pk})

    assert client.get(url).status_code == 200

    resposta = client.post(url, {"codigo": 1, "titulo": "Pessoal", "perfil": 100})

    classe.refresh_from_db()
    assert resposta.status_code == 302
    assert classe.titulo == "Pessoal"


@pytest.mark.parametrize("perfil", [100, 200])
def test_classe_aberta_mostra_os_botoes_de_adicionar_documento_sem_depender_de_marca(
    client, gestor, perfil
):
    classe = baker.make(ArqClasse, owner=gestor, perfil=perfil, can_arqdoc=False)

    resposta = client.get(
        reverse("cmj.arq:subarqclasse_list", kwargs={"pk": classe.pk})
    )

    conteudo = resposta.content.decode()
    assert reverse("cmj.arq:arqdoc_create", args=[classe.pk]) in conteudo
    assert reverse("cmj.arq:arqdoc_bulk_create", args=[classe.pk]) in conteudo
