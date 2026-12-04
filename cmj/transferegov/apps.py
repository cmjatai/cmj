from django import apps
from django.utils.translation import gettext_lazy as _


class AppConfig(apps.AppConfig):
    """Réplica local dos dados abertos do Transferegov sobre os municípios monitorados
    (docs/specs/transferegov/README.md)."""

    name = "cmj.transferegov"
    label = "transferegov"
    verbose_name = _("Transferegov")
