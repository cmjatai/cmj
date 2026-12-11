"""Quando um save marca e enfileira a extração das assinaturas
(docs/specs/core/extracao-assinaturas.md).

O envio da task é trocado por um gravador: nenhum teste fala com o broker."""

import pytest

from cmj.core.services.s_extracao_assinaturas import GravacaoComArquivos

pytestmark = pytest.mark.django_db


class ModelComArquivos:
    FIELDFILE_NAME = ("texto_original", "texto_articulado")
    metadata = None


class ModelSemArquivos:
    metadata = None


class EnviosDaExtracao:
    """Fica no lugar do ``apply_async`` da task e guarda o que seria enfileirado."""

    def __init__(self):
        self.enviados = []

    def __call__(self, args=None, kwargs=None, **opcoes):
        self.enviados.append(tuple(args or ()))


@pytest.fixture
def envios(monkeypatch, settings):
    settings.DEBUG = False
    gravador = EnviosDaExtracao()
    monkeypatch.setattr("cmj.core.tasks.signed_files_extraction.apply_async", gravador)
    return gravador


@pytest.fixture
def usuario(django_user_model):
    return django_user_model.objects.create_user(
        email="extracao@assinaturas.teste", password="senha-de-teste"
    )


# --- Regra ----------------------------------------------------------------------------


@pytest.mark.spec("CORE-EXT-001")
def test_model_sem_campos_de_arquivo_nao_pede_extracao():
    assert not GravacaoComArquivos(ModelSemArquivos()).pede_extracao


@pytest.mark.spec("CORE-EXT-001")
def test_save_completo_pede_extracao():
    assert GravacaoComArquivos(ModelComArquivos(), None).pede_extracao


@pytest.mark.spec("CORE-EXT-002")
@pytest.mark.parametrize(
    "update_fields",
    [{"texto_original"}, {"texto_articulado", "ano"}, {"metadata"}, ["metadata"]],
)
def test_save_parcial_com_arquivo_ou_metadata_pede_extracao(update_fields):
    assert GravacaoComArquivos(ModelComArquivos(), update_fields).pede_extracao


@pytest.mark.spec("CORE-EXT-002")
@pytest.mark.parametrize(
    "update_fields",
    [{"last_login"}, {"checkcheck", "em_tramitacao"}, frozenset({"finalidade"})],
)
def test_save_parcial_sem_arquivo_nem_metadata_nao_pede_extracao(update_fields):
    assert not GravacaoComArquivos(ModelComArquivos(), update_fields).pede_extracao


# --- Signals --------------------------------------------------------------------------


@pytest.mark.spec("CORE-EXT-003")
def test_login_nao_marca_nem_enfileira_a_extracao(client, usuario, envios):
    metadata_antes = usuario.metadata

    client.force_login(usuario)

    usuario.refresh_from_db()
    assert usuario.last_login is not None
    assert usuario.metadata == metadata_antes
    assert envios.enviados == []


@pytest.mark.spec("CORE-EXT-002")
def test_save_parcial_sem_arquivo_nao_altera_o_metadata_em_memoria(usuario, envios):
    metadata_antes = usuario.metadata

    usuario.first_name = "Outro"
    usuario.save(update_fields=["first_name"])

    assert usuario.metadata == metadata_antes
    assert envios.enviados == []


@pytest.mark.spec("CORE-EXT-001")
def test_save_completo_continua_enfileirando(usuario, envios):
    usuario.save()

    assert envios.enviados == [("core", "user", usuario.pk)]


@pytest.mark.spec("CORE-EXT-002")
def test_save_do_metadata_continua_enfileirando(usuario, envios):
    usuario.save(update_fields=["metadata"])

    assert envios.enviados == [("core", "user", usuario.pk)]
