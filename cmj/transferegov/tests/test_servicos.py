"""Registros do app e o serviço deles (docs/specs/transferegov/coleta.md, TGV-COL-005 e
006)."""

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from cmj.transferegov.models import (
    Captura,
    ExecucaoDaColeta,
    MunicipioMonitorado,
    ResultadoDaColeta,
    VersaoDaCaptura,
)
from cmj.transferegov.services.s_registros import ServicoDeRegistroDoTransferegov

pytestmark = pytest.mark.django_db

MODELS = (
    MunicipioMonitorado,
    ExecucaoDaColeta,
    ResultadoDaColeta,
    Captura,
    VersaoDaCaptura,
)


@pytest.fixture
def usuarios(db):
    modelo = get_user_model()
    comum = modelo.objects.create_user("comum-tgv@exemplo.invalid", "x")
    super_ = modelo.objects.create_superuser("super-tgv@exemplo.invalid", "x")
    return comum, super_


@pytest.mark.spec("TGV-COL-005")
def test_cinco_registros_com_o_servico_do_app():
    for model in MODELS:
        assert isinstance(model.service, ServicoDeRegistroDoTransferegov)
        assert model.service.model is model


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.spec("TGV-COL-006", "TGV-ROT-021")
def test_ninguem_grava_e_so_o_superusuario_le(model, usuarios):
    comum, super_ = usuarios
    servico = model.service
    for usuario in (None, comum, super_):
        for acao in ("create", "update", "delete"):
            assert servico.pode(usuario, acao) is False
    assert servico.pode(super_, "list") and servico.pode(super_, "detail")
    assert not servico.pode(comum, "list") and not servico.pode(None, "detail")
    queryset = model.objects.all()
    assert servico.visiveis(super_, queryset) is queryset
    assert list(servico.visiveis(comum, queryset)) == []
    obj = model()
    with pytest.raises(ValidationError):
        servico.validar(super_, obj, {}, True)
    with pytest.raises(ValidationError):
        servico.salvar(super_, obj, {}, True)
    with pytest.raises(ValidationError):
        servico.excluir(super_, obj)
