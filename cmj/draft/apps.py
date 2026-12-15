from django import apps
from django.utils.translation import gettext_lazy as _


class AppConfig(apps.AppConfig):
    """Draft, a oficina de PDFs (docs/specs/draft/draft.md). Nenhum model daqui vai para o
    admin do Django: cada draft é só do dono (ARQ-DFT-005)."""

    name = "cmj.draft"
    label = "draft"
    verbose_name = _("Draft")
