import sys
from pathlib import Path

from django.core.management.base import BaseCommand

from cmj.core.services.s_testes_alcance import ErroDeAlcance, LinhaDeComando

RAIZ = Path(__file__).resolve().parents[4]


class Command(BaseCommand):
    help = LinhaDeComando.DESCRICAO
    requires_system_checks = []

    def add_arguments(self, parser):
        LinhaDeComando.argumentos(parser)

    def handle(self, *args, **options):
        try:
            self.stdout.write(LinhaDeComando.saida(options, raiz=RAIZ))
        except ErroDeAlcance as erro:
            self.stderr.write(f"testes_alcance: {erro}")
            sys.exit(2)
