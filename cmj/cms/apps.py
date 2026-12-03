from django import apps
from django.utils.translation import gettext_lazy as _


class AppConfig(apps.AppConfig):
    """CMS do portal no v8 (docs/specs/cms/README.md)."""

    name = "cmj.cms"
    label = "cms"
    verbose_name = _("CMS")

    def ready(self):
        # o cms é a fonte de trilha do v8, que não o conhece
        # (docs/specs/cms/trilhas.md, CMS-TRI-060)
        from cmj.cms.services.s_trilhas import OrquestradorDeTrilhas
        from cmj.v8.services.s_trilha import PortaDeTrilha

        PortaDeTrilha.registrar(OrquestradorDeTrilhas.from_settings())

        # e a fonte do menu principal dele (docs/specs/cms/menu-do-site.md, CMS-MEN-002)
        from cmj.cms.services.s_menu_do_site import FonteDoMenuDoSite
        from cmj.v8.services.s_menu import PortaDeMenu

        PortaDeMenu.registrar(FonteDoMenuDoSite.from_settings())
