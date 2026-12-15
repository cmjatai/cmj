from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError

from sapl.materia.services.s_homologacao_lote import (
    HomologadorEmLote,
    SelecaoDeMaterias,
)


class Command(BaseCommand):
    help = (
        "Homologa em lote as matérias de um tipo e ano (e número, se informado), "
        "com a permissão do usuário: superusuário refaz tudo a partir do original; "
        "os demais só completam o que falta. Sem --executar só lista."
    )

    def add_arguments(self, parser):
        parser.add_argument("--usuario", required=True, help="username de quem executa")
        parser.add_argument("--tipo-id", type=int, required=True)
        parser.add_argument("--ano", type=int, required=True)
        parser.add_argument("--numero", type=int, default=None)
        parser.add_argument(
            "--executar", action="store_true", help="aplica; sem ele só lista"
        )

    def handle(self, *args, **options):
        User = get_user_model()
        try:
            usuario = User.objects.get(**{User.USERNAME_FIELD: options["usuario"]})
        except User.DoesNotExist:
            raise CommandError(f"Usuário não encontrado: {options['usuario']}")
        if not usuario.is_active:
            raise CommandError(f"Usuário inativo: {usuario}")

        homologador = HomologadorEmLote(
            usuario,
            SelecaoDeMaterias(options["tipo_id"], options["ano"], options["numero"]),
        )
        aplicar = options["executar"]
        modo = "refaz tudo (superusuário)" if homologador.refazer else "só o que falta"
        self.stdout.write(
            f"Usuário {usuario}: {modo}. {'Executando' if aplicar else 'Simulação (use --executar)'}."
        )

        try:
            resultados = homologador.executar(aplicar=aplicar)
        except PermissionDenied as e:
            raise CommandError(str(e))

        com_problema = 0
        for r in resultados:
            if not aplicar:
                estado = "listada"
            elif r.ok:
                estado = "ok"
            else:
                com_problema += 1
                estado = "FALHA: " + "; ".join(r.falhas + ([r.erro] if r.erro else []))
            self.stdout.write(f"{r.materia.pk}\t{r.materia}\t{estado}")
        self.stdout.write(f"{len(resultados)} matéria(s); {com_problema} com problema.")
        if com_problema:
            raise CommandError(f"{com_problema} matéria(s) com problema.")
