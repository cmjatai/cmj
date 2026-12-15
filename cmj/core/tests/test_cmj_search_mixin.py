"""Busca do ``CmjSearchMixin`` com relação múltipla no ``fields_search`` (o CEP do trecho)."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from cmj.core.models import Cep, Municipio, Trecho
from cmj.core.services.s_model import CmjServicoDoModel
from cmj.v8 import urls_raiz
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db


@pytest.fixture
def municipio():
    return Municipio.objects.create(nome="Jataí", uf="GO", regiao="CO")


@pytest.fixture
def ceps():
    return Cep.objects.create(numero="75800-001"), Cep.objects.create(
        numero="75800-002"
    )


def busca(trecho):
    trecho.refresh_from_db()
    return trecho.search


@pytest.mark.spec("CORE-TRE-001", "CORE-TRE-002", "CORE-TRE-003")
def test_cep_do_trecho_entra_no_search_pelos_numeros(municipio, ceps):
    um, dois = ceps
    trecho = Trecho.objects.create(municipio=municipio, lado="AL")
    # sem CEP ainda: a relação não existe antes da gravação
    assert "core.Cep" not in busca(trecho)

    trecho.cep.add(um)
    assert "75800-001" in busca(trecho)
    assert "Jatai" in busca(trecho) and "GO" in busca(trecho)

    trecho.cep.set([dois])
    assert "75800-002" in busca(trecho)
    assert "75800-001" not in busca(trecho)

    trecho.cep.clear()
    assert "75800-00" not in busca(trecho)


@pytest.mark.spec("CORE-TRE-002")
def test_cep_pelo_outro_lado_da_relacao_tambem_atualiza(municipio, ceps):
    um, _dois = ceps
    trecho = Trecho.objects.create(municipio=municipio, lado="AL")

    um.trechos_set.add(trecho)

    assert "75800-001" in busca(trecho)


@pytest.mark.spec("CORE-TRE-001")
def test_save_de_trecho_gravado_mantem_os_ceps(municipio, ceps):
    um, _dois = ceps
    trecho = Trecho.objects.create(municipio=municipio, lado="AL")
    trecho.cep.add(um)

    trecho = Trecho.objects.get(pk=trecho.pk)
    trecho.numero_inicial = 10
    trecho.save()

    assert "75800-001" in busca(trecho)
    assert "core.Cep.None" not in busca(trecho)


@pytest.mark.spec("CORE-TRE-002")
def test_gravacao_pelo_servico_do_model_leva_os_ceps(municipio, ceps):
    um, dois = ceps
    trecho = CmjServicoDoModel().salvar(
        None, Trecho(municipio=municipio, lado="AL"), {"cep": [um, dois]}, True
    )

    assert "75800-001" in busca(trecho) and "75800-002" in busca(trecho)


@pytest.mark.portal
@pytest.mark.spec("CORE-TRE-012")
def test_tela_do_v8_grava_o_cep_no_search(client, municipio, ceps):
    um, _dois = ceps
    super_ = get_user_model().objects.create_superuser(
        email="super@trecho.teste", password="senha-de-teste"
    )
    client.force_login(super_)
    client.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(super_)["value"]

    resposta = client.post(
        reverse("autocrud:core:trecho_create", urlconf=urls_raiz),
        {"municipio": municipio.pk, "lado": "AL", "cep": [um.pk]},
    )

    assert resposta.status_code == 302
    assert "75800-001" in Trecho.objects.get().search


@pytest.mark.portal
@pytest.mark.spec("CORE-TRE-012")
def test_tela_do_legado_grava_o_cep_no_search_sem_view_propria(client, municipio, ceps):
    um, _dois = ceps
    client.force_login(
        get_user_model().objects.create_superuser(
            email="super@trecho.teste", password="senha-de-teste"
        )
    )

    resposta = client.post(
        reverse("cmj.core:trecho_create"),
        {"municipio": municipio.pk, "lado": "AL", "cep": [um.pk]},
    )

    assert resposta.status_code == 302, resposta.context["form"].errors
    assert "75800-001" in Trecho.objects.get().search
