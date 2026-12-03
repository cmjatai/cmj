"""Configuração e pedido de uma execução do migrador
(docs/specs/cms/operacao-migrador.md, CMS-OPE-030, 040, 071, 080 e 095).

Este módulo não importa model: o agendamento do Celery o lê antes de os apps
carregarem.
"""

from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class ConfiguracaoDoMigrador:
    """Value Object: os números da operação, já validados. É a única peça que lê
    essas settings. Valor ausente, que não é número ou que é negativo vale o padrão."""

    INTERVALO = 60
    TETO = 200
    PERCENTUAL_DE_EXCLUSAO = 5
    PISO_DE_EXCLUSAO = 10
    RETENCAO_EM_DIAS = 7
    LIMITE_DE_TEMPO = 300

    intervalo: int = INTERVALO
    teto: int = TETO
    percentual_de_exclusao: int = PERCENTUAL_DE_EXCLUSAO
    retencao_em_dias: int = RETENCAO_EM_DIAS

    @classmethod
    def from_settings(cls):
        return cls(
            intervalo=cls.inteiro("CMS_MIGRADOR_INTERVALO", cls.INTERVALO),
            teto=cls.inteiro("CMS_MIGRADOR_TETO", cls.TETO, minimo=1),
            percentual_de_exclusao=cls.inteiro(
                "CMS_MIGRADOR_LIMITE_DE_EXCLUSAO",
                cls.PERCENTUAL_DE_EXCLUSAO,
                maximo=100,
            ),
            retencao_em_dias=cls.inteiro(
                "CMS_MIGRADOR_RETENCAO_EM_DIAS", cls.RETENCAO_EM_DIAS
            ),
        )

    @classmethod
    def inteiro(cls, nome, padrao, minimo=0, maximo=None):
        try:
            valor = int(str(getattr(settings, nome, padrao)).strip())
        except (TypeError, ValueError):
            return padrao
        if valor < 0:
            return padrao
        if valor < minimo:
            return minimo
        if maximo is not None and valor > maximo:
            return maximo
        return valor

    @property
    def agendado(self):
        return self.intervalo > 0


@dataclass(frozen=True)
class PedidoDeExecucao:
    """Value Object: o que o command ou a task pediram."""

    TASK = "task"
    COMMAND = "command"
    SECAO = "secao"
    PAGINA = "pagina"
    TIPOS = (SECAO, PAGINA)

    pedido_por: str = COMMAND
    completa: bool = False
    teto: int = None
    tipo: str = None
    pagina: int = None
    simular: bool = False
    excluir_acima_do_limite: bool = False

    @property
    def com_recorte(self):
        """Limitado a um tipo ou a uma página: não exclui por ausência nem recalcula
        as divergências gerais (CMS-OPE-063)."""
        return self.tipo is not None or self.pagina is not None

    @property
    def copia_secoes(self):
        return self.pagina is None and self.tipo in (None, self.SECAO)

    @property
    def copia_paginas(self):
        return self.tipo in (None, self.PAGINA)


class LimiteDeExclusao:
    """Specification: uma execução exclui até o maior entre o percentual configurado
    dos registros do destino e o piso (CMS-OPE-040)."""

    def __init__(self, percentual, piso):
        self.percentual = percentual
        self.piso = piso

    @classmethod
    def from_settings(cls):
        configuracao = ConfiguracaoDoMigrador.from_settings()
        return cls(configuracao.percentual_de_exclusao, configuracao.PISO_DE_EXCLUSAO)

    def maximo(self, no_destino):
        return max(no_destino * self.percentual // 100, self.piso)

    def cabe(self, a_excluir, no_destino):
        return a_excluir <= self.maximo(no_destino)


class AgendaDoMigrador:
    """Monta a entrada do agendamento do Celery (CMS-OPE-071 e 072)."""

    NOME = "task-cms-migrar"
    TASK = "cmj.cms.tasks.t_migrador.task_cms_migrar"

    def __init__(self, configuracao):
        self.configuracao = configuracao

    @classmethod
    def from_settings(cls):
        return cls(ConfiguracaoDoMigrador.from_settings())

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
