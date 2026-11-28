"""Camada do projeto sobre o contrato do serviço do model
(docs/specs/servico/contrato.md)."""

import pytest

from cmj.core.models import AreaTrabalho, RegiaoMunicipal
from cmj.core.services.s_model import CmjServicoDoModel

pytestmark = pytest.mark.django_db


class Servicos:
    """Serviço da camada do projeto ligado a um model, como se fosse declarado nele."""

    @staticmethod
    def de(model):
        servico = CmjServicoDoModel()
        servico.__set_name__(model, "service")
        return servico


@pytest.fixture
def usuarios(django_user_model):
    return [
        django_user_model.objects.create_user(email=f"{nome}@s-model.teste")
        for nome in ("dono", "editor", "outro")
    ]


@pytest.mark.spec("SRV-CTR-014")
def test_owner_e_modifier_sao_do_servidor(usuarios):
    dono, editor, outro = usuarios
    servico = Servicos.de(AreaTrabalho)

    area = servico.salvar(dono, AreaTrabalho(nome="Gabinete"), {}, True)
    assert (area.owner, area.modifier) == (dono, dono)

    # um owner vindo do cliente não vale na alteração
    area.owner = outro
    area.nome = "Gabinete Novo"
    servico.salvar(editor, area, {}, False)

    area.refresh_from_db()
    assert (area.nome, area.owner, area.modifier) == ("Gabinete Novo", dono, editor)


@pytest.mark.spec("SRV-CTR-014")
def test_model_sem_auditoria_grava_sem_mudanca(usuarios):
    regiao = Servicos.de(RegiaoMunicipal).salvar(
        usuarios[0], RegiaoMunicipal(nome="Centro", tipo="AU"), {}, True
    )

    assert RegiaoMunicipal.objects.get(pk=regiao.pk).nome == "Centro"
