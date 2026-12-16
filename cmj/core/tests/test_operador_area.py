"""Um usuário opera uma única área de trabalho (PADM-ACS-037,
docs/specs/protocoloadm/acesso-documentos.md)."""

from importlib import import_module
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError, connection, transaction
from django.urls import reverse

from cmj.core.forms_auth import CmjUserAdminForm
from cmj.core.models import AreaTrabalho, OperadorAreaTrabalho

pytestmark = [pytest.mark.django_db, pytest.mark.spec("PADM-ACS-037")]

MENSAGEM = "Este usuário já é operador de uma Área de Trabalho."


@pytest.fixture
def superusuario():
    return get_user_model().objects.create_superuser(
        email="super@operador-area.teste", password="senha-de-teste"
    )


class Cadastro:
    """Áreas, contas e vínculos dos testes, gravados pelo ORM."""

    def __init__(self, autor):
        self.autoria = {"owner": autor, "modifier": autor}
        self.grupo = Group.objects.create(name="Grupo do operador")

    def area(self, nome):
        return AreaTrabalho.objects.create(nome=nome, **self.autoria)

    def conta(self, nome, ativa=True):
        usuario = get_user_model().objects.create_user(
            email=f"{nome}@operador-area.teste", password="senha-de-teste"
        )
        if not ativa:
            usuario.is_active = False
            usuario.save(update_fields=["is_active"])
        return usuario

    def vinculo(self, usuario, area):
        return OperadorAreaTrabalho.objects.create(
            user=usuario, areatrabalho=area, **self.autoria
        )


@pytest.fixture
def cadastro(superusuario):
    return Cadastro(superusuario)


def _areas_de(usuario):
    return list(
        OperadorAreaTrabalho.objects.filter(user=usuario).values_list(
            "areatrabalho_id", flat=True
        )
    )


@pytest.mark.portal
@pytest.mark.parametrize("destino", ["mesma", "outra"])
def test_cadastro_de_operadores_recusa_quem_ja_opera(
    client, superusuario, cadastro, destino
):
    areas = {"mesma": cadastro.area("Uma"), "outra": cadastro.area("Outra")}
    usuario = cadastro.conta("operador")
    cadastro.vinculo(usuario, areas["mesma"])
    client.force_login(superusuario)

    resposta = client.post(
        reverse("cmj.core:operadorareatrabalho_create", args=[areas[destino].pk]),
        {"user": usuario.pk, "grupos_associados": [cadastro.grupo.pk]},
    )

    assert resposta.status_code == 200
    assert resposta.context["form"].errors["user"] == [MENSAGEM]
    assert _areas_de(usuario) == [areas["mesma"].pk]
    assert not usuario.groups.filter(pk=cadastro.grupo.pk).exists()


@pytest.mark.portal
def test_edicao_do_vinculo_recusa_quem_ja_opera(client, superusuario, cadastro):
    primeira, segunda = cadastro.area("Uma"), cadastro.area("Outra")
    ocupado, livre = cadastro.conta("ocupado"), cadastro.conta("livre")
    cadastro.vinculo(ocupado, primeira)
    vinculo = cadastro.vinculo(livre, segunda)
    client.force_login(superusuario)
    url = reverse("cmj.core:operadorareatrabalho_update", args=[vinculo.pk])

    recusada = client.post(
        url, {"user": ocupado.pk, "grupos_associados": [cadastro.grupo.pk]}
    )

    assert recusada.context["form"].errors["user"] == [MENSAGEM]
    assert _areas_de(ocupado) == [primeira.pk]

    aceita = client.post(
        url, {"user": livre.pk, "grupos_associados": [cadastro.grupo.pk]}
    )

    assert aceita.status_code == 302
    assert _areas_de(livre) == [segunda.pk]


def test_cadastro_de_usuario_troca_a_area(superusuario, cadastro):
    primeira, segunda = cadastro.area("Uma"), cadastro.area("Outra")
    usuario = cadastro.conta("operador")
    cadastro.vinculo(usuario, primeira)

    form = CmjUserAdminForm(
        instance=usuario,
        user_session=superusuario,
        data={
            "email": usuario.email,
            "is_active": "True",
            "areatrabalho": segunda.pk,
        },
    )
    assert form.is_valid(), form.errors
    form.save()

    assert _areas_de(usuario) == [segunda.pk]


def test_api_recusa_o_segundo_vinculo(client, superusuario, cadastro):
    primeira, segunda = cadastro.area("Uma"), cadastro.area("Outra")
    usuario = cadastro.conta("operador")
    cadastro.vinculo(usuario, primeira)
    client.force_login(superusuario)

    resposta = client.post(
        "/api/core/operadorareatrabalho/",
        {
            "user": usuario.pk,
            "areatrabalho": segunda.pk,
            "grupos_associados": [cadastro.grupo.pk],
        },
        content_type="application/json",
    )

    assert resposta.status_code == 400, resposta.content
    assert MENSAGEM in resposta.json()["user"]
    assert _areas_de(usuario) == [primeira.pk]


def test_banco_recusa_o_segundo_vinculo(cadastro):
    primeira, segunda = cadastro.area("Uma"), cadastro.area("Outra")
    usuario = cadastro.conta("operador")
    cadastro.vinculo(usuario, primeira)

    with pytest.raises(IntegrityError), transaction.atomic():
        cadastro.vinculo(usuario, segunda)


class LimpezaDaMigration:
    """A função da migration que roda antes da restrição, num banco sem ela."""

    MODULO = "cmj.core.migrations.0014_operadorareatrabalho_remove_vinculo_repetido"

    @staticmethod
    def retirar_restricao():
        (restricao,) = OperadorAreaTrabalho._meta.constraints
        # a transação do teste desfaz a retirada
        with connection.schema_editor() as editor:
            editor.remove_constraint(OperadorAreaTrabalho, restricao)

    @classmethod
    def rodar(cls):
        modulo = import_module(cls.MODULO)
        modulo.remove_vinculo_repetido(apps, SimpleNamespace(connection=connection))


def test_migration_deixa_o_vinculo_mais_recente_da_conta_inativa(cadastro):
    LimpezaDaMigration.retirar_restricao()
    primeira, segunda = cadastro.area("Uma"), cadastro.area("Outra")
    inativo = cadastro.conta("inativo", ativa=False)
    ativo = cadastro.conta("ativo")
    cadastro.vinculo(inativo, primeira)
    cadastro.vinculo(inativo, segunda)
    cadastro.vinculo(ativo, primeira)

    LimpezaDaMigration.rodar()

    assert _areas_de(inativo) == [segunda.pk]
    assert _areas_de(ativo) == [primeira.pk]


def test_migration_para_se_a_conta_repetida_esta_ativa(cadastro):
    LimpezaDaMigration.retirar_restricao()
    primeira, segunda = cadastro.area("Uma"), cadastro.area("Outra")
    inativo = cadastro.conta("inativo", ativa=False)
    ativo = cadastro.conta("ativo")
    for usuario in (inativo, ativo):
        cadastro.vinculo(usuario, primeira)
        cadastro.vinculo(usuario, segunda)

    with pytest.raises(RuntimeError, match=rf"\[{ativo.pk}\]"):
        LimpezaDaMigration.rodar()

    assert OperadorAreaTrabalho.objects.count() == 4
