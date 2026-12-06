"""Configuração e agenda da coleta (docs/specs/transferegov/coleta.md, TGV-COL-002, 017,
081, 082 e 105)."""

import pytest

from cmj.transferegov.coleta.configuracao import (
    AgendaDaColeta,
    ConfiguracaoDaColeta,
    EntradaDaAbrangencia,
)

pytestmark = pytest.mark.django_db

NOMES = (
    "TRANSFEREGOV_URL_BASE",
    "TRANSFEREGOV_ABRANGENCIA_INICIAL",
    "TRANSFEREGOV_TETO_MUNICIPIOS",
    "TRANSFEREGOV_TETO_REGISTROS_POR_CONSULTA",
    "TRANSFEREGOV_TETO_CHAMADAS",
    "TRANSFEREGOV_COLETA_INTERVALO",
)


@pytest.mark.spec("TGV-COL-002", "TGV-COL-105")
def test_sem_as_settings_vale_o_padrao(settings):
    for nome in NOMES:
        delattr(settings, nome)

    configuracao = ConfiguracaoDaColeta.from_settings()

    assert configuracao.url_base == "https://api-publica.transferegov.gestao.gov.br"
    assert configuracao.host == "api-publica.transferegov.gestao.gov.br"
    assert configuracao.abrangencia_inicial == (
        EntradaDaAbrangencia(5211909, ("UFJ",)),
    )
    assert configuracao.teto_de_municipios == 3
    assert configuracao.teto_de_registros_por_consulta == 2000
    assert configuracao.teto_de_chamadas == 500
    assert configuracao.intervalo == 3600
    assert configuracao.agendado


@pytest.mark.spec("TGV-COL-002", "TGV-COL-105")
def test_valor_invalido_vale_o_padrao(settings):
    settings.TRANSFEREGOV_TETO_MUNICIPIOS = "abc"
    settings.TRANSFEREGOV_TETO_REGISTROS_POR_CONSULTA = "-5"
    settings.TRANSFEREGOV_TETO_CHAMADAS = "0"
    settings.TRANSFEREGOV_COLETA_INTERVALO = "0"
    settings.TRANSFEREGOV_ABRANGENCIA_INICIAL = "lixo;12"

    configuracao = ConfiguracaoDaColeta.from_settings()

    assert configuracao.teto_de_municipios == 3
    assert configuracao.teto_de_registros_por_consulta == 2000
    assert configuracao.teto_de_chamadas == 1
    assert configuracao.intervalo == 0
    assert not configuracao.agendado
    assert configuracao.abrangencia_inicial == (
        EntradaDaAbrangencia(5211909, ("UFJ",)),
    )


@pytest.mark.parametrize(
    "endereco",
    [
        "http://api-publica.transferegov.gestao.gov.br",
        "ftp://exemplo.invalid",
        "https://",
        "https://exemplo.invalid/caminho",
        "https://usuario@exemplo.invalid",
        "",
    ],
)
@pytest.mark.spec("TGV-COL-105")
def test_endereco_que_nao_e_https_com_host_volta_ao_oficial(settings, endereco):
    settings.TRANSFEREGOV_URL_BASE = endereco

    assert (
        ConfiguracaoDaColeta.from_settings().url_base == ConfiguracaoDaColeta.URL_BASE
    )


@pytest.mark.spec("TGV-COL-002")
def test_endereco_https_com_host_e_aceito(settings):
    settings.TRANSFEREGOV_URL_BASE = "https://homologacao.exemplo.invalid/"

    configuracao = ConfiguracaoDaColeta.from_settings()

    assert configuracao.url_base == "https://homologacao.exemplo.invalid"
    assert configuracao.host == "homologacao.exemplo.invalid"


@pytest.mark.spec("TGV-COL-017")
def test_abrangencia_inicial_le_codigos_e_unidades_e_ignora_o_invalido():
    entradas = EntradaDaAbrangencia.ler(
        " 5211909:ufj, UFJ ;5218805; 123; abc:X; 5211909:OUTRA;5213103:IF-GO,"
    )

    assert entradas == (
        EntradaDaAbrangencia(5211909, ("UFJ",)),
        EntradaDaAbrangencia(5218805, ()),
        EntradaDaAbrangencia(5213103, ("IF-GO",)),
    )


@pytest.mark.spec("TGV-COL-081", "TGV-COL-082")
def test_agenda_de_hora_em_hora_que_expira_no_intervalo():
    entradas = AgendaDaColeta(ConfiguracaoDaColeta()).entradas()

    assert entradas == {
        "task-transferegov-coletar": {
            "task": "cmj.transferegov.tasks.t_coleta.task_transferegov_coletar",
            "schedule": 3600.0,
            "options": {"expires": 3600},
        }
    }


@pytest.mark.spec("TGV-COL-081")
def test_intervalo_zero_desliga_a_agenda():
    assert AgendaDaColeta(ConfiguracaoDaColeta(intervalo=0)).entradas() == {}


@pytest.mark.spec("TGV-COL-081")
def test_agenda_entra_no_celery():
    from cmj.celery import app

    entrada = app.conf.beat_schedule[AgendaDaColeta.NOME]
    assert entrada["task"] == AgendaDaColeta.TASK
