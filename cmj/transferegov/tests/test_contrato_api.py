"""Teste de contrato com a API real do Transferegov (docs/specs/transferegov/coleta.md,
TGV-COL-091).

Só roda quando o ``-m`` do pytest pede o marcador:

    python -m pytest cmj/transferegov/tests/test_contrato_api.py -m transferegov_api_real

Fora disso é pulado, e o vigia de rede continua barrando todo destino externo. Com o
marcador, só o host da API é liberado, e só para este teste (TGV-COL-108).
"""

import pytest

from cmj.transferegov.coleta.alcance import MunicipioDaAbrangencia
from cmj.transferegov.coleta.catalogo import CatalogoDeFontes
from cmj.transferegov.coleta.cliente import ClienteTransferegov
from cmj.transferegov.coleta.configuracao import ConfiguracaoDaColeta
from cmj.transferegov.coleta.plano import OrcamentoDaExecucao
from cmj.transferegov.coleta.unidade import ColetaDaUnidade, ResultadoDaUnidade
from cmj.transferegov.models import ResultadoDaColeta

pytestmark = [pytest.mark.django_db, pytest.mark.transferegov_api_real]

JATAI = MunicipioDaAbrangencia(5211909, "Jataí", "GO", ("UFJ",))


@pytest.mark.spec("TGV-COL-091")
def test_cada_consulta_de_jatai_continua_filtrando():
    configuracao = ConfiguracaoDaColeta.from_settings()
    catalogo = CatalogoDeFontes.padrao()
    cliente = ClienteTransferegov.from_configuracao(configuracao)
    leitura = ColetaDaUnidade(
        catalogo,
        cliente,
        OrcamentoDaExecucao(cliente),
        configuracao.teto_de_registros_por_consulta,
        aplicador=None,
    )

    for modulo in catalogo.modulos():
        assert cliente.data_da_fonte(modulo)
        resultado = ResultadoDaUnidade(modulo, JATAI)
        lidas = leitura.ler(modulo, JATAI, resultado)
        assert lidas is not None, resultado.mensagem
        assert resultado.situacao == ResultadoDaColeta.Situacao.COLETADA
        assert resultado.lidos > resultado.descartados, modulo
