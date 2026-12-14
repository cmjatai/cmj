"""Saídas para serviços de fora do servidor (docs/specs/infra/perfis.md)."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class ComandoDeSaidaExterna(BaseCommand):
    """Template Method: o command que fala com um serviço de fora recusa rodar no servidor
    sem saída externa, antes de fazer qualquer coisa (INFRA-PRF-050)."""

    def execute(self, *args, **options):
        if not settings.SAIDAS_EXTERNAS:
            raise CommandError(
                f"O perfil de implantação {settings.NOME_DO_PERFIL!r} não tem saída "
                "externa: este comando não roda neste servidor."
            )
        return super().execute(*args, **options)
