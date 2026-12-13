"""A pintura do mapa refeita a pedido (docs/specs/zoneamento/atualizacao.md, ZON-ATU-068)."""

from django.db import transaction

from cmj.zoneamento.importacao.execucao import TravaOcupada
from cmj.zoneamento.services.s_pintura import PintorDoMapa
from cmj.zoneamento.services.s_trava import TravaDoMapa


class ExecutorDaPintura:
    """Espera a vez do mapa e repinta. Repetir não muda nada."""

    def __init__(self, pintor, trava):
        self.pintor = pintor
        self.trava = trava

    @classmethod
    def from_settings(cls):
        return cls(PintorDoMapa.from_settings(), TravaDoMapa())

    def executar(self):
        """Devolve os endereços curtos das zonas repintadas."""
        with transaction.atomic():
            if not self.trava.tentar():
                raise TravaOcupada
            return self.pintor.pintar()
