import pytest

from cmj.core.models import Municipio
from cmj.transferegov.coleta.configuracao import (
    ConfiguracaoDaColeta,
    EntradaDaAbrangencia,
)
from cmj.transferegov.tests.dubles import (
    ApiFalsa,
    Cenario,
    FabricaDeCliente,
    MontadorDoServico,
    RelogioParado,
)

JATAI = 5211909
RIO_VERDE = 5218805
MINEIROS = 5213103
MINEIROS_DO_TIETE = 3529807
REGIAO_FALSA = 9999001


@pytest.fixture
def municipios(db):
    """O cadastro de municípios dos testes: o real vem de migration de dados, que os
    testes não rodam. Inclui uma linha com UF de região, como as do cadastro real."""
    for ibge, nome, uf, regiao in (
        (JATAI, "Jataí", "GO", "CO"),
        (RIO_VERDE, "Rio Verde", "GO", "CO"),
        (MINEIROS, "Mineiros", "GO", "CO"),
        (MINEIROS_DO_TIETE, "Mineiros do Tietê", "SP", "SD"),
        (REGIAO_FALSA, "Região de teste", "CO", "CO"),
    ):
        Municipio.objects.update_or_create(
            pk=ibge, defaults={"nome": nome, "uf": uf, "regiao": regiao}
        )


@pytest.fixture
def configuracao():
    return ConfiguracaoDaColeta(
        abrangencia_inicial=EntradaDaAbrangencia.ler("5211909:UFJ")
    )


@pytest.fixture
def api():
    return ApiFalsa()


@pytest.fixture
def cenario(api):
    return Cenario(api)


@pytest.fixture
def relogio():
    return RelogioParado()


@pytest.fixture
def fabrica_de_cliente(api, relogio):
    return FabricaDeCliente(api, relogio)


@pytest.fixture
def montador(configuracao, fabrica_de_cliente, municipios):
    return MontadorDoServico(configuracao, fabrica_de_cliente)
