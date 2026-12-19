import sys
from pathlib import Path

from django.core.management.base import BaseCommand

from cmj.core.services.s_specs_ler import LinhaDeComando

RAIZ = Path(__file__).resolve().parents[4]


class Command(BaseCommand):
    help = LinhaDeComando.DESCRICAO
    requires_system_checks = []

    def add_arguments(self, parser):
        LinhaDeComando.argumentos(parser)

    def handle(self, *args, **options):
        saida = LinhaDeComando.saida(options, raiz=RAIZ)
        if saida.texto:
            self.stdout.write(saida.texto)
        if saida.erro:
            self.stderr.write(f"specs_ler: {saida.erro}")
        if saida.codigo:
            sys.exit(saida.codigo)
