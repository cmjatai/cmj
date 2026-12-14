"""Settings do app cmj.transferegov (docs/specs/transferegov/coleta.md, TGV-COL-002).

Quem valida e aplica o padrão é ConfiguracaoDaColeta: valor ausente, que não é número ou
que é negativo vale o padrão, e endereço que não seja HTTPS com host volta ao oficial.
"""

from .perfil import PERFIL
from .zenv import config

# Endereço base da API de dados abertos do Transferegov.
TRANSFEREGOV_URL_BASE = config(
    "TRANSFEREGOV_URL_BASE",
    default="https://api-publica.transferegov.gestao.gov.br",
    cast=str,
)
# Gravada na primeira execução, enquanto não há município monitorado algum:
# código[:sigla,sigla][;código...], com as siglas das unidades do TED do município.
TRANSFEREGOV_ABRANGENCIA_INICIAL = config(
    "TRANSFEREGOV_ABRANGENCIA_INICIAL", default="5211909:UFJ", cast=str
)
# Ponto de controle do volume baixado (TGV-ROT-014).
TRANSFEREGOV_TETO_MUNICIPIOS = config(
    "TRANSFEREGOV_TETO_MUNICIPIOS", default="3", cast=str
)
TRANSFEREGOV_TETO_REGISTROS_POR_CONSULTA = config(
    "TRANSFEREGOV_TETO_REGISTROS_POR_CONSULTA", default="2000", cast=str
)
TRANSFEREGOV_TETO_CHAMADAS = config(
    "TRANSFEREGOV_TETO_CHAMADAS", default="500", cast=str
)
# Intervalo da task periódica, em segundos; zero desliga. Zero também no perfil sem saída
# externa (docs/specs/infra/perfis.md, INFRA-PRF-051).
TRANSFEREGOV_COLETA_INTERVALO = PERFIL.saidas_externas.intervalo(
    "TRANSFEREGOV_COLETA_INTERVALO", default="3600"
)
