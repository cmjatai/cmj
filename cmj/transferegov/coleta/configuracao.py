"""Configuração da coleta (docs/specs/transferegov/coleta.md, TGV-COL-002, 017, 081, 082
e 105).

Este módulo não importa model: o agendamento do Celery o lê antes de os apps carregarem.
"""

from dataclasses import dataclass
from urllib.parse import urlparse

from django.conf import settings


@dataclass(frozen=True)
class EntradaDaAbrangencia:
    """Value Object: um município da abrangência inicial, com as siglas das unidades do
    TED com sede nele."""

    ibge: int
    unidades_ted: tuple = ()

    SEPARADOR_DE_ENTRADAS = ";"
    SEPARADOR_DE_UNIDADES = ":"

    @classmethod
    def ler(cls, texto):
        """Lê ``código[:sigla,sigla][;código...]``. Entrada inválida é ignorada, e o
        mesmo código só vale uma vez (TGV-COL-017)."""
        entradas = []
        vistos = set()
        for pedaco in str(texto or "").split(cls.SEPARADOR_DE_ENTRADAS):
            entrada = cls.de_pedaco(pedaco)
            if entrada is None or entrada.ibge in vistos:
                continue
            vistos.add(entrada.ibge)
            entradas.append(entrada)
        return tuple(entradas)

    @classmethod
    def de_pedaco(cls, pedaco):
        codigo, _, unidades = pedaco.strip().partition(cls.SEPARADOR_DE_UNIDADES)
        codigo = codigo.strip()
        if not (codigo.isdigit() and len(codigo) == 7):
            return None
        return cls(int(codigo), UnidadesDoTed.ler(unidades))


class UnidadesDoTed:
    """Lê a lista de siglas das unidades do TED: maiúsculas, sem espaços e sem
    repetição, na ordem em que vieram."""

    @classmethod
    def ler(cls, texto):
        siglas = []
        for sigla in str(texto or "").split(","):
            sigla = sigla.strip().upper()
            if sigla and sigla.replace("-", "").isalnum() and sigla not in siglas:
                siglas.append(sigla)
        return tuple(siglas)


@dataclass(frozen=True)
class ConfiguracaoDaColeta:
    """Value Object: os valores da coleta, já validados. É a única peça que lê as
    settings do app. Valor ausente, que não é número ou que é negativo vale o padrão,
    e endereço que não seja HTTPS com host volta ao oficial (TGV-COL-105)."""

    URL_BASE = "https://api-publica.transferegov.gestao.gov.br"
    ABRANGENCIA_INICIAL = "5211909:UFJ"
    TETO_DE_MUNICIPIOS = 3
    TETO_DE_REGISTROS_POR_CONSULTA = 2000
    # 500 desde o lote de emendas (2026-12-04): a carga completa dos três municípios de
    # desenvolvimento passou de 300
    TETO_DE_CHAMADAS = 500
    INTERVALO = 3600
    # limite de tempo da task, em segundos (TGV-COL-082)
    LIMITE_DE_TEMPO = 1800
    # dias que fica a execução em que nenhuma unidade foi lida (TGV-COL-064)
    RETENCAO_EM_DIAS = 7

    url_base: str = URL_BASE
    abrangencia_inicial: tuple = ()
    teto_de_municipios: int = TETO_DE_MUNICIPIOS
    teto_de_registros_por_consulta: int = TETO_DE_REGISTROS_POR_CONSULTA
    teto_de_chamadas: int = TETO_DE_CHAMADAS
    intervalo: int = INTERVALO

    @classmethod
    def from_settings(cls):
        return cls(
            url_base=cls.endereco("TRANSFEREGOV_URL_BASE"),
            abrangencia_inicial=EntradaDaAbrangencia.ler(
                getattr(
                    settings,
                    "TRANSFEREGOV_ABRANGENCIA_INICIAL",
                    cls.ABRANGENCIA_INICIAL,
                )
            )
            or EntradaDaAbrangencia.ler(cls.ABRANGENCIA_INICIAL),
            teto_de_municipios=cls.inteiro(
                "TRANSFEREGOV_TETO_MUNICIPIOS", cls.TETO_DE_MUNICIPIOS, minimo=1
            ),
            teto_de_registros_por_consulta=cls.inteiro(
                "TRANSFEREGOV_TETO_REGISTROS_POR_CONSULTA",
                cls.TETO_DE_REGISTROS_POR_CONSULTA,
                minimo=1,
            ),
            teto_de_chamadas=cls.inteiro(
                "TRANSFEREGOV_TETO_CHAMADAS", cls.TETO_DE_CHAMADAS, minimo=1
            ),
            intervalo=cls.inteiro("TRANSFEREGOV_COLETA_INTERVALO", cls.INTERVALO),
        )

    @classmethod
    def inteiro(cls, nome, padrao, minimo=0):
        try:
            valor = int(str(getattr(settings, nome, padrao)).strip())
        except (TypeError, ValueError):
            return padrao
        if valor < 0:
            return padrao
        return max(valor, minimo)

    @classmethod
    def endereco(cls, nome):
        valor = str(getattr(settings, nome, cls.URL_BASE) or "").strip().rstrip("/")
        partes = urlparse(valor)
        if partes.scheme != "https" or not partes.hostname:
            return cls.URL_BASE
        if partes.path or partes.query or partes.fragment or partes.username:
            return cls.URL_BASE
        return valor

    @property
    def host(self):
        return urlparse(self.url_base).hostname

    @property
    def agendado(self):
        return self.intervalo > 0


class AgendaDaColeta:
    """Builder: monta a entrada do agendamento do Celery (TGV-COL-081 e 082)."""

    NOME = "task-transferegov-coletar"
    TASK = "cmj.transferegov.tasks.t_coleta.task_transferegov_coletar"

    def __init__(self, configuracao):
        self.configuracao = configuracao

    @classmethod
    def from_settings(cls):
        return cls(ConfiguracaoDaColeta.from_settings())

    def entradas(self):
        if not self.configuracao.agendado:
            return {}
        intervalo = self.configuracao.intervalo
        return {
            self.NOME: {
                "task": self.TASK,
                "schedule": float(intervalo),
                # com o trabalhador parado, as chamadas não se acumulam na fila
                "options": {"expires": intervalo},
            }
        }
