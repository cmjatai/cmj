"""Abrangência (docs/specs/transferegov/coleta.md, TGV-COL-015 a 018)."""

import pytest
from django.core.exceptions import ValidationError

from cmj.transferegov.coleta.alcance import MunicipioDaAbrangencia
from cmj.transferegov.coleta.configuracao import (
    ConfiguracaoDaColeta,
    EntradaDaAbrangencia,
)
from cmj.transferegov.models import ExecucaoDaColeta, MunicipioMonitorado
from cmj.transferegov.services.s_abrangencia import ServicoDeAbrangencia
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.tests.conftest import (
    JATAI,
    MINEIROS,
    MINEIROS_DO_TIETE,
    REGIAO_FALSA,
    RIO_VERDE,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def abrangencia(configuracao, municipios):
    return ServicoDeAbrangencia(configuracao)


@pytest.mark.spec("TGV-COL-015")
def test_municipio_monitorado_aponta_o_cadastro_e_guarda_as_unidades(abrangencia):
    abrangencia.monitorar(JATAI, ["ufj", " UFJ", "IF-GO"])

    registro = MunicipioMonitorado.objects.get()
    assert registro.municipio_id == JATAI
    assert registro.unidades_ted == ["UFJ", "IF-GO"]
    assert abrangencia.ativos() == (
        MunicipioDaAbrangencia(JATAI, "Jataí", "GO", ("UFJ", "IF-GO")),
    )


@pytest.mark.spec("TGV-COL-016")
def test_monitorar_exige_municipio_do_cadastro_com_uf_valida(abrangencia):
    with pytest.raises(ValidationError):
        abrangencia.monitorar(1234567)
    with pytest.raises(ValidationError):
        abrangencia.monitorar(REGIAO_FALSA)

    assert not MunicipioMonitorado.objects.exists()


@pytest.mark.spec("TGV-COL-016")
def test_monitorar_respeita_o_teto_de_municipios(municipios):
    abrangencia = ServicoDeAbrangencia(ConfiguracaoDaColeta(teto_de_municipios=2))
    abrangencia.monitorar(JATAI)
    abrangencia.monitorar(RIO_VERDE)
    # monitorar de novo um ativo não conta duas vezes
    abrangencia.monitorar(RIO_VERDE, ["IFGOIANO"])

    with pytest.raises(ValidationError):
        abrangencia.monitorar(MINEIROS)

    abrangencia.deixar_de_monitorar(RIO_VERDE)
    abrangencia.monitorar(MINEIROS)
    with pytest.raises(ValidationError):
        abrangencia.monitorar(RIO_VERDE)
    assert [m.ibge for m in abrangencia.ativos()] == [JATAI, MINEIROS]


@pytest.mark.spec("TGV-COL-016")
def test_deixar_de_monitorar_desativa_sem_apagar(abrangencia):
    abrangencia.monitorar(JATAI, ["UFJ"])

    abrangencia.deixar_de_monitorar(JATAI)

    registro = MunicipioMonitorado.objects.get()
    assert registro.ativo is False
    assert registro.unidades_ted == ["UFJ"]
    assert abrangencia.ativos() == ()
    with pytest.raises(ValidationError):
        abrangencia.deixar_de_monitorar(MINEIROS)


@pytest.mark.spec("TGV-COL-017")
def test_abrangencia_inicial_so_quando_nao_ha_registro_algum(municipios):
    configuracao = ConfiguracaoDaColeta(
        abrangencia_inicial=EntradaDaAbrangencia.ler(
            "1234567;5211909:UFJ;9999001;5218805"
        )
    )
    abrangencia = ServicoDeAbrangencia(configuracao)

    assert abrangencia.semear_se_vazia() == (JATAI, RIO_VERDE)
    assert [m.ibge for m in abrangencia.ativos()] == [JATAI, RIO_VERDE]

    abrangencia.deixar_de_monitorar(JATAI)
    abrangencia.deixar_de_monitorar(RIO_VERDE)
    assert abrangencia.semear_se_vazia() == ()
    assert abrangencia.ativos() == ()


@pytest.mark.spec("TGV-COL-017")
def test_abrangencia_inicial_pode_ser_lida_sem_gravar(abrangencia):
    assert abrangencia.ativos_ou_inicial() == (
        MunicipioDaAbrangencia(JATAI, "Jataí", "GO", ("UFJ",)),
    )
    assert not MunicipioMonitorado.objects.exists()


@pytest.mark.spec("TGV-COL-018")
def test_ativos_acima_do_teto_nao_coletam_nada(montador, api, cenario):
    cenario.municipio_completo(JATAI, "Jataí", "GO", sigla="UFJ")
    abrangencia = ServicoDeAbrangencia(montador.configuracao)
    for ibge in (JATAI, RIO_VERDE, MINEIROS):
        abrangencia.monitorar(ibge)
    configuracao = ConfiguracaoDaColeta(teto_de_municipios=2)

    relato = montador.montar(configuracao).executar(PedidoDaColeta())

    assert relato.situacao == ExecucaoDaColeta.Resultado.ABRANGENCIA_ACIMA_DO_TETO
    assert api.chamadas == []
    execucao = ExecucaoDaColeta.objects.get()
    assert execucao.resultado == ExecucaoDaColeta.Resultado.ABRANGENCIA_ACIMA_DO_TETO
    assert "teto de 2" in execucao.mensagem


@pytest.mark.spec("TGV-COL-016")
def test_municipio_homonimo_de_outra_uf_e_outro_registro(abrangencia):
    abrangencia.monitorar(MINEIROS)
    abrangencia.monitorar(MINEIROS_DO_TIETE)

    assert [(m.ibge, m.uf) for m in abrangencia.ativos()] == [
        (MINEIROS_DO_TIETE, "SP"),
        (MINEIROS, "GO"),
    ]
