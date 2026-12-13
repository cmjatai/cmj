"""Command da carga (docs/specs/zoneamento/dados.md, ZON-DAD-061 a 064)."""

from django.core.management.base import BaseCommand

from cmj.zoneamento.services.s_carga import ServicoDeCarga


class Command(BaseCommand):
    help = (
        "Grava no banco os tipos, as zonas e os desenhos versionados do zoneamento. Repetir "
        "não muda nada (docs/specs/zoneamento/dados.md)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--simular", action="store_true", help="Mostra o que mudaria e desfaz."
        )

    def handle(self, *args, **opcoes):
        resultado = ServicoDeCarga.from_settings().carregar(simular=opcoes["simular"])
        for titulo, itens in (
            ("Criados", resultado.criados),
            ("Alterados", resultado.alterados),
            ("Desenhos publicados", resultado.publicados),
            ("Áreas pintadas refeitas", resultado.pintados),
            ("Trilhas criadas", resultado.trilhas),
        ):
            self.stdout.write(f"{titulo}: {len(itens)}")
            for item in itens:
                self.stdout.write(f"  {item}")
        for aviso in resultado.avisos:
            self.stderr.write(f"Aviso: {aviso}")
        if not resultado.mudou:
            self.stdout.write("Nada a mudar.")
        if opcoes["simular"]:
            self.stdout.write("Simulação: nada foi gravado.")
