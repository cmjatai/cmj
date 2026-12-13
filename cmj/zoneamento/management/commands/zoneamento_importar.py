"""Command da importação (docs/specs/zoneamento/dados.md, ZON-DAD-030 a 060)."""

from django.core.management.base import BaseCommand, CommandError

from cmj.zoneamento.importacao.cad import FalhaDoCad
from cmj.zoneamento.importacao.geometria import GeometriaRecusada
from cmj.zoneamento.importacao.importador import Importador
from cmj.zoneamento.importacao.malha import ViaNaoEncontrada
from cmj.zoneamento.importacao.montagem import MontagemInterrompida


class Command(BaseCommand):
    help = (
        "Gera cmj/zoneamento/dados/zonas.geojson a partir dos arquivos de origem, que não "
        "ficam no repositório (docs/specs/zoneamento/dados.md). Só lê o banco."
    )

    def add_arguments(self, parser):
        parser.add_argument("--base", required=True, help="O desenho em DWG ou DXF.")
        parser.add_argument("--mapa", required=True, help="O mapa em PDF.")
        parser.add_argument(
            "--vias",
            required=True,
            help="As vias do OpenStreetMap, em JSON do Overpass.",
        )
        parser.add_argument(
            "--simular",
            action="store_true",
            help="Monta e relata, sem gravar o arquivo.",
        )

    def handle(self, *args, **opcoes):
        importador = Importador.from_settings()
        self.avisar_fontes(importador, opcoes)
        try:
            zonas, _, _ = importador.montar(
                opcoes["base"], opcoes["mapa"], opcoes["vias"]
            )
            colecao = importador.colecao(zonas)
        except (
            FalhaDoCad,
            GeometriaRecusada,
            MontagemInterrompida,
            OSError,
            ViaNaoEncontrada,
        ) as erro:
            raise CommandError(str(erro)) from erro
        for zona in zonas:
            self.stdout.write(f"{zona.slug}: {zona.geometria.area / 10000:.1f} ha")
            for outra, hectares in zona.cortes:
                self.stdout.write(f"  perde {hectares} ha para {outra}")
            for diferenca in zona.diferencas:
                self.stdout.write(f"  {diferenca}")
        if opcoes["simular"]:
            self.stdout.write("Simulação: nada foi gravado.")
            return
        importador.dados.gravar_desenhos(colecao)
        self.stdout.write(f"{len(zonas)} zonas gravadas em zonas.geojson.")

    def avisar_fontes(self, importador, opcoes):
        for nome in ("base", "mapa"):
            esperado = importador.dados.fontes[nome]["sha256"]
            try:
                achado = importador.sha256(opcoes[nome])
            except OSError as erro:
                raise CommandError(f"Não foi possível ler --{nome}.") from erro
            if achado != esperado:
                self.stderr.write(
                    f"Aviso: --{nome} não é o arquivo registrado em fontes.json."
                )
