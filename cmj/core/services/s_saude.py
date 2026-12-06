"""Checagens de saúde que o /ready/ soma às de banco e cache (cmj/health.py).

Spec: docs/specs/infra/endpoints-operacao.md (INFRA-OPS-010).
"""

import logging
import time
from typing import Callable, Optional, Tuple

logger = logging.getLogger(__name__)

Resultado = Tuple[bool, Optional[str], float]


class VerificacaoDoBroker:
    """Health Check: o processo consegue pegar um producer do pool do Celery?

    Segue o caminho de um envio de tarefa pelas telas (``producer_or_acquire``) e
    conecta ao broker, sem publicar mensagem. Roda no worker que atende a
    requisição: pega pool fechado ou herdado de forma errada no fork, e broker fora
    do ar. Devolve a mesma tupla das checagens de ``cmj/health.py``.
    """

    ERRO_PUBLICO = "An internal error has occurred!"

    def __init__(self, celery_app, relogio: Callable[[], float] = time.monotonic):
        self.celery_app = celery_app
        self.relogio = relogio

    @classmethod
    def from_settings(cls) -> "VerificacaoDoBroker":
        from cmj.celery import app

        return cls(app)

    def __call__(self) -> Resultado:
        inicio = self.relogio()
        try:
            with self.celery_app.producer_or_acquire() as producer:
                producer.connection.ensure_connection(max_retries=1)
            return True, None, self._ms(inicio)
        except Exception:
            logger.exception("Broker do Celery indisponível para este processo")
            return False, self.ERRO_PUBLICO, self._ms(inicio)

    def _ms(self, inicio: float) -> float:
        return (self.relogio() - inicio) * 1000
