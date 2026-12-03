from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from cmj.cms.conferencia.conferencia import Conferencia, ConferenciaRecusada


class Command(BaseCommand):
    help = (
        "Confere, no ambiente de desenvolvimento, as páginas copiadas para o cms contra "
        "o portal atual (docs/specs/cms/conferencia.md). Não grava nada."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--base",
            default="http://localhost:9098",
            help="Endereço do servidor local de desenvolvimento.",
        )
        parser.add_argument(
            "--camada",
            action="append",
            choices=Conferencia.CAMADAS,
            help=(
                "Roda só a camada pedida; pode repetir. As de dados e de navegação "
                "não precisam do servidor local."
            ),
        )

    def handle(self, *args, **options):
        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET TRANSACTION READ ONLY")
                resultado = Conferencia.from_settings(options["base"]).executar(
                    options["camada"]
                )
        except ConferenciaRecusada as recusa:
            raise CommandError(str(recusa)) from recusa
        self.stdout.write("cms_conferir")
        for chave, valor in sorted(resultado.contagens.items()):
            self.stdout.write(f"  {chave}: {valor}")
        self.stdout.write(f"  diferencas_esperadas: {len(resultado.esperadas)}")
        for d, esperada in resultado.esperadas:
            self.stdout.write(
                f"    {d.camada} /{d.endereco} {d.campo} {d.detalhe} "
                f"[{esperada.regra}: {esperada.motivo}]"
            )
        self.stdout.write(f"  diferencas: {len(resultado.diferencas)}")
        for d in resultado.diferencas:
            self.stdout.write(f"    {d.camada} /{d.endereco} {d.campo} {d.detalhe}")
        if resultado.diferencas:
            raise SystemExit(1)
