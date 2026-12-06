"""Task periódica do migrador (docs/specs/cms/operacao-migrador.md, CMS-OPE-070 a
074)."""

import logging

from cmj.celery import app
from cmj.cms.migrador.configuracao import (
    AgendaDoMigrador,
    ConfiguracaoDoMigrador,
    PedidoDeExecucao,
)
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.services.s_virada import EstadoDaVirada

logger = logging.getLogger(__name__)


class ExecucaoPelaTask:
    """Monta o pedido da task, incremental e com o teto, e chama a mesma condução do
    command. Não recebe nada de fora."""

    DESLIGADA = "desligada"
    RECUSADA = "recusada"

    def __init__(self, configuracao, estado, fabrica=MigradorDoSigad.from_settings):
        self.configuracao = configuracao
        self.estado = estado
        self.fabrica = fabrica

    @classmethod
    def from_settings(cls):
        return cls(
            ConfiguracaoDoMigrador.from_settings(), EstadoDaVirada.from_settings()
        )

    def executar(self):
        if not self.configuracao.agendado:
            # o agendamento já gravado no banco do Celery pode continuar chamando
            return self.DESLIGADA
        if not self.estado.somente_leitura:
            logger.warning("cms_migrar: o cms não está em somente leitura; nada feito")
            return self.RECUSADA
        pedido = PedidoDeExecucao(
            pedido_por=PedidoDeExecucao.TASK, teto=self.configuracao.teto
        )
        return self.fabrica(pedido=pedido).executar().situacao


@app.task(
    name=AgendaDoMigrador.TASK,
    queue="cq_cms",
    bind=True,
    # o resultado não vai para o banco de resultados do Celery: a execução de um
    # minuto não grava fora das tabelas do cms
    ignore_result=True,
    soft_time_limit=ConfiguracaoDoMigrador.LIMITE_DE_TEMPO,
    time_limit=ConfiguracaoDoMigrador.LIMITE_DE_TEMPO + 60,
)
def task_cms_migrar(self):
    return ExecucaoPelaTask.from_settings().executar()
