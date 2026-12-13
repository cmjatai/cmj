"""A área que cada zona publicada pinta (docs/specs/zoneamento/tela.md, ZON-TEL-011).

Carrega a biblioteca de geometria: só a carga e as tarefas o importam.
"""

from cmj.zoneamento.importacao.geometria import ConversorGeoJson
from cmj.zoneamento.importacao.pintura import CalculadorDePintura, Camada
from cmj.zoneamento.models import DesenhoDaZona
from cmj.zoneamento.services.s_lei import LeitorDaLei


class PintorDoMapa:
    """Refaz a pintura dos desenhos publicados e grava só as que mudaram."""

    def __init__(self, leitor, calculador):
        self.leitor = leitor
        self.calculador = calculador

    @classmethod
    def from_settings(cls):
        return cls(
            LeitorDaLei.from_settings(),
            CalculadorDePintura(ConversorGeoJson.from_settings()),
        )

    def pintar(self):
        """Devolve os endereços curtos das zonas repintadas."""
        desenhos = list(
            DesenhoDaZona.objects.filter(situacao=DesenhoDaZona.Situacao.PUBLICADO)
            .select_related("zona__dispositivo")
            .order_by("zona__ordem")
        )
        textos = self.leitor.das_zonas([desenho.zona for desenho in desenhos])
        camadas = [
            Camada(
                d.geometria,
                textos[d.zona_id].redacao_mais_recente,
                d.zona.faixa,
                d.prevalece,
                # não muda quando a volta de uma publicação o põe de novo no mapa
                d.criado_em,
            )
            for d in desenhos
        ]
        repintadas = []
        for desenho, pintura in zip(desenhos, self.calculador.calcular(camadas)):
            if desenho.pintura != pintura:
                desenho.pintura = pintura
                desenho.save(update_fields=["pintura", "modificado_em"])
                repintadas.append(desenho.zona.slug)
        return repintadas
