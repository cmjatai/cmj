# Gerada por makemigrations --empty em 2026-12-12

from django.db import migrations

# As zonas do manifesto (dados/zonas.json) desenhadas por cima das outras: as demais repartem a
# cidade. A carga também grava o campo, mas é manual, e a migration roda ao subir
# (docs/specs/zoneamento/atualizacao.md, ZON-ATU-040).
POR_CIMA = (
    "ze-parte-2",
    "ze-parte-3",
    "ze-veriano",
    "zeia",
    "zia",
    "zipq",
    "zit-1",
    "ziup-1",
    "zr1-parte-6",
    "zr1-parte-7",
    "zr2-parte-1",
    "zr2-parte-2",
    "zr2-parte-3",
)


def marcar(apps, schema_editor):
    zonas = apps.get_model("zoneamento", "Zona")
    zonas.objects.filter(slug__in=POR_CIMA).update(recortavel=False)


class Migration(migrations.Migration):

    dependencies = [
        ("zoneamento", "0003_arquivos_mudancas_e_publicacoes"),
    ]

    operations = [migrations.RunPython(marcar, migrations.RunPython.noop)]
