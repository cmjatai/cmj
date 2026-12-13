from django import apps
from django.utils.translation import gettext_lazy as _


class AppConfig(apps.AppConfig):
    """Zonas urbanas do Art. 5º da Lei 3.068/2010, com o texto vigente e o desenho de cada
    uma (docs/specs/zoneamento/README.md)."""

    name = "cmj.zoneamento"
    label = "zoneamento"
    verbose_name = _("Zoneamento")
