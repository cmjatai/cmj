"""Refazer o registro unificado sob pedido (docs/specs/transferegov/registro-unificado.md,
TGV-UNI-052 e 063)."""

from django.db import transaction

from cmj.transferegov.coleta.trava import TravaDaColeta
from cmj.transferegov.unificado.transformador import TransformadorDeCapturas


class ServicoDoRegistroUnificado:
    """Facade: refaz todas as transferências, com os eventos e o histórico, a partir das
    capturas e das versões. Não chama a API e disputa a trava da coleta."""

    def __init__(self, transformador, fabrica_de_trava=TravaDaColeta):
        self.transformador = transformador
        self.fabrica_de_trava = fabrica_de_trava

    @classmethod
    def from_settings(cls):
        return cls(TransformadorDeCapturas.padrao())

    def refazer(self):
        """Devolve (criadas, refeitas), ou ``None`` quando a coleta está em andamento."""
        with self.fabrica_de_trava() as obtida:
            if not obtida:
                return None
            with transaction.atomic():
                return self.transformador.transformar(self.transformador.capturas())
