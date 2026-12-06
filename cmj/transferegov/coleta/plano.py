"""Plano e orçamento: o ponto de controle do volume baixado
(docs/specs/transferegov/coleta.md, TGV-COL-023, 025, 026 e 028)."""

import math
from dataclasses import dataclass

from cmj.transferegov.coleta.cliente import FalhaDaFonte


@dataclass(frozen=True)
class PlanoDaConsulta:
    """Value Object: o total de uma consulta, sabido pela sonda, e as páginas de que a
    leitura vai precisar."""

    consulta: object
    total: int
    tamanho_da_pagina: int

    @classmethod
    def sondar(cls, cliente, consulta):
        """Uma página de um registro só para saber o total (TGV-COL-025)."""
        envelope = cliente.pagina(consulta, 1, tamanho=1)
        return cls(consulta, envelope.total_items, cliente.TAMANHO_DA_PAGINA)

    @property
    def paginas(self):
        return math.ceil(self.total / self.tamanho_da_pagina) if self.total else 0

    def excede(self, teto):
        return self.total > teto


class OrcamentoDaExecucao:
    """Specification: se as chamadas previstas cabem no teto de chamadas da execução,
    contado o que o cliente já gastou (TGV-COL-026)."""

    def __init__(self, cliente):
        self.cliente = cliente

    def cabe(self, previstas):
        return self.cliente.chamadas + previstas <= self.cliente.teto_de_chamadas


class Paginador:
    """Iterator: os registros de uma consulta, página a página. Se durante a leitura o
    total passa do teto, a leitura falha: a fonte mudou desde a sonda."""

    def __init__(self, cliente, plano, teto):
        self.cliente = cliente
        self.plano = plano
        self.teto = teto

    def __iter__(self):
        for numero in range(1, self.plano.paginas + 1):
            envelope = self.cliente.pagina(self.plano.consulta, numero)
            if envelope.total_items > self.teto:
                raise FalhaDaFonte(
                    f"o total passou do teto de {self.teto} durante a leitura",
                    self.plano.consulta.fonte.identificador,
                    numero,
                )
            if not envelope.registros:
                return
            yield from envelope.registros
