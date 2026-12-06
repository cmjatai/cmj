"""Task periódica da coleta (docs/specs/transferegov/coleta.md, TGV-COL-080 a 082)."""

from cmj.celery import app
from cmj.transferegov.coleta.configuracao import AgendaDaColeta, ConfiguracaoDaColeta
from cmj.transferegov.models import ExecucaoDaColeta
from cmj.transferegov.services.s_coleta import PedidoDaColeta, ServicoDeColeta


class ExecucaoPelaTask:
    """Monta o pedido da task e chama o mesmo serviço do command. Não recebe nada de
    fora."""

    DESLIGADA = "desligada"

    def __init__(self, configuracao, fabrica_de_servico):
        self.configuracao = configuracao
        self.fabrica_de_servico = fabrica_de_servico

    @classmethod
    def from_settings(cls):
        return cls(ConfiguracaoDaColeta.from_settings(), ServicoDeColeta.from_settings)

    def executar(self):
        if not self.configuracao.agendado:
            # o agendamento já gravado no banco do Celery pode continuar chamando
            return self.DESLIGADA
        pedido = PedidoDaColeta(pedida_por=ExecucaoDaColeta.PedidaPor.TASK)
        return self.fabrica_de_servico().executar(pedido).situacao


@app.task(
    name=AgendaDaColeta.TASK,
    queue="cq_base",
    bind=True,
    # o resultado não vai para o banco de resultados do Celery: o registro é a execução
    ignore_result=True,
    soft_time_limit=ConfiguracaoDaColeta.LIMITE_DE_TEMPO,
    time_limit=ConfiguracaoDaColeta.LIMITE_DE_TEMPO + 60,
)
def task_transferegov_coletar(self):
    return ExecucaoPelaTask.from_settings().executar()
