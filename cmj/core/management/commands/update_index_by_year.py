import logging
from time import sleep

from django.apps import apps
from django.conf import settings
from django.core import management
from django.core.management.base import BaseCommand
from haystack import connections

from cmj.diarios.models import DiarioOficial
from sapl.materia.models import DocumentoAcessorio, MateriaLegislativa
from sapl.norma.models import NormaJuridica
from sapl.protocoloadm.models import DocumentoAdministrativo
from sapl.sessao.models import SessaoPlenaria


class Command(BaseCommand):
    models = [
        {
            "model": DocumentoAdministrativo,
            "last_updated": "data_ultima_atualizacao",
            "using": "default",
        },
        {
            "model": MateriaLegislativa,
            "last_updated": "data_ultima_atualizacao",
            "using": "default",
        },
        {
            "model": NormaJuridica,
            "last_updated": "data_ultima_atualizacao",
            "using": "default",
        },
        {
            "model": DocumentoAcessorio,
            "last_updated": "data_ultima_atualizacao",
            "using": "default",
        },
        {
            "model": SessaoPlenaria,
            "last_updated": "data_ultima_atualizacao",
            "using": "default",
        },
        {
            "model": DiarioOficial,
            "last_updated": "data_ultima_atualizacao",
            "using": "default",
        },
    ]

    @staticmethod
    def models_dos_modulos():
        """Os dos módulos opcionais deste servidor (docs/specs/infra/perfis.md)."""
        for modulo in settings.MODULOS_ATIVOS:
            conexao = modulo.conexao_do_solr
            for nome in modulo.models_no_solr:
                model = apps.get_model(nome)
                indice = connections[conexao].get_unified_index().get_index(model)
                yield {
                    "model": model,
                    "last_updated": indice.get_updated_field(),
                    "using": conexao,
                }

    def handle(self, *args, **options):

        self.logger = logging.getLogger(__name__)

        years_updated = set()

        for model in (*self.models, *self.models_dos_modulos()):
            m = model["model"]
            years_updated = (
                model["model"]
                .objects.values_list(f'{model["last_updated"]}__year', flat=True)
                .order_by(f'{model["last_updated"]}__year')
                .distinct()
            )
            for y in years_updated:
                try:
                    self.logger.info(f"Ano Executado: {y} chamando update_index...")
                    params = [
                        "update_index",
                        f"{m._meta.app_label}.{m._meta.object_name}",
                        f"--start={y}-01-01T00:00:00'",
                        f"--end='{y}-12-31T23:59:59'",
                        "--verbosity=3",
                        "--batch-size=100",
                        f"--using={model['using']}",
                    ]
                    print(*params)
                    management.call_command(*params)
                    sleep(5)
                except Exception as e:
                    self.logger.error(e)
