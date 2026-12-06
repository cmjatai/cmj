"""Registros do app e o serviço deles (docs/specs/transferegov/coleta.md, TGV-COL-005 e
006; a leitura pela permissão, docs/specs/transferegov/telas.md, TGV-TEL-002)."""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError

from cmj.globalrules import GROUP_V8_TESTADORES
from cmj.transferegov.models import (
    Captura,
    ExecucaoDaColeta,
    MunicipioMonitorado,
    ResultadoDaColeta,
    Transferencia,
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


@pytest.fixture
def testador(db):
    """Conta comum só no grupo "Testadores do V8" (telas.md, TGV-TEL-002)."""
    modelo = get_user_model()
    usuario = modelo.objects.create_user("testador-tgv@exemplo.invalid", "x")
    usuario.groups.add(Group.objects.get(name=GROUP_V8_TESTADORES))
    return modelo.objects.get(pk=usuario.pk)


@pytest.mark.spec("TGV-COL-005")
def test_cinco_registros_com_o_servico_do_app():
    for model in MODELS:
        assert isinstance(model.service, ServicoDeRegistroDoTransferegov)
        assert model.service.model is model


@pytest.mark.parametrize("model", (*MODELS, Transferencia))
@pytest.mark.spec("TGV-COL-006", "TGV-ROT-021")
def test_ninguem_grava_e_le_quem_tem_a_permissao(model, usuarios, testador):
    comum, super_ = usuarios
    servico = model.service
    for usuario in (None, comum, testador, super_):
        for acao in ("create", "update", "delete"):
            assert servico.pode(usuario, acao) is False
    assert servico.pode(super_, "list") and servico.pode(super_, "detail")
    assert not servico.pode(comum, "list") and not servico.pode(None, "detail")
    queryset = model.objects.all()
    assert servico.visiveis(super_, queryset) is queryset
    assert list(servico.visiveis(comum, queryset)) == []
    # o grupo de testadores lê só a transferência, pela permissão dela
    le = model is Transferencia
    assert servico.pode(testador, "list") is le
    assert servico.pode(testador, "detail") is le
    assert (servico.visiveis(testador, queryset) is queryset) is le
    assert servico.permissao("list") == (f"transferegov.list_{model._meta.model_name}")
    obj = model()
    with pytest.raises(ValidationError):
        servico.validar(super_, obj, {}, True)
    with pytest.raises(ValidationError):
        servico.salvar(super_, obj, {}, True)
    with pytest.raises(ValidationError):
        servico.excluir(super_, obj)
