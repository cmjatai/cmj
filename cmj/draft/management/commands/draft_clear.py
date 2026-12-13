from django.core.management.base import BaseCommand, CommandError

from cmj.draft.services.s_conversao_pdfa import ConversoesParadas
from cmj.draft.services.s_limpeza_draft import LimpezaDeDrafts, PrazoDeGuarda


class Command(BaseCommand):
    help = (
        "Apaga os drafts criados há mais de 30 dias, com as mídias e os arquivos "
        "(docs/specs/draft/draft.md, ARQ-DFT-120)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dias",
            type=int,
            default=PrazoDeGuarda.DIAS,
            help="Prazo de guarda, em dias (padrão: %(default)s).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Só lista os drafts que seriam apagados.",
        )

    def handle(self, *args, **options):
        try:
            limpeza = LimpezaDeDrafts(PrazoDeGuarda(options["dias"]))
        except ValueError as erro:
            raise CommandError(str(erro)) from erro

        if options["dry_run"]:
            vencidos = list(limpeza.vencidos())
            for draft in vencidos:
                self.stdout.write(f"draft {draft.pk}: {draft.created:%d/%m/%Y}")
            self.stdout.write(f"{len(vencidos)} drafts seriam apagados.")
            return

        liberadas = ConversoesParadas().liberar()
        if liberadas:
            self.stdout.write(f"{liberadas} conversões paradas liberadas.")
        resultado = limpeza.executar()
        self.stdout.write(f"{len(resultado.apagados)} drafts apagados.")
        if resultado.com_erro:
            ids = ", ".join(map(str, resultado.com_erro))
            raise CommandError(f"Drafts que não foram apagados: {ids}.")
