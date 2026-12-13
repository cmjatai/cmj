"""Command da conferência (docs/specs/zoneamento/dados.md, ZON-DAD-065)."""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from cmj.zoneamento.importacao.conferencia import (
    ConferenteDoDesenho,
    RelatorioDaConferencia,
    ViasCitadas,
)
from cmj.zoneamento.importacao.importador import Importador
from cmj.zoneamento.importacao.malha import MalhaViaria
from cmj.zoneamento.models import DesenhoDaZona
from cmj.zoneamento.services.s_lei import LeitorDaLei


class Command(BaseCommand):
    help = (
        "Compara os desenhos publicados com o texto vigente, com as vias e com o mapa da "
        "Prefeitura, e escreve o relatório em Markdown. Só lê."
    )

    def add_arguments(self, parser):
        parser.add_argument("--mapa", required=True, help="O mapa em PDF.")
        parser.add_argument(
            "--vias",
            required=True,
            help="As vias do OpenStreetMap, em JSON do Overpass.",
        )

    def handle(self, *args, **opcoes):
        importador = Importador.from_settings()
        try:
            elementos = json.loads(Path(opcoes["vias"]).read_text("utf-8"))["elements"]
            mapa = importador.mapa(opcoes["mapa"], importador.dados.fontes["mapa"])
        except (OSError, ValueError, KeyError) as erro:
            raise CommandError("Não foi possível ler os arquivos de origem.") from erro
        conferente = ConferenteDoDesenho(
            malha=MalhaViaria.do_osm(elementos, importador.utm),
            areas=mapa.areas(),
            geojson=importador.geojson,
            leitor=LeitorDaLei.from_settings(),
            vias=ViasCitadas(),
        )
        desenhos = (
            DesenhoDaZona.objects.filter(situacao=DesenhoDaZona.Situacao.PUBLICADO)
            .select_related("zona__tipo", "zona__dispositivo")
            .order_by("zona__ordem")
        )
        self.stdout.write(RelatorioDaConferencia(conferente.conferir(desenhos)).texto())
