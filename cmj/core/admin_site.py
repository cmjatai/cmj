"""O admin do Django do portal, em ``/django-admin/``."""

from django.contrib.admin import AdminSite
from django.contrib.auth.decorators import login_not_required
from django.utils.decorators import method_decorator

from cmj.core.services.s_limite_de_login import (
    LIMITE_DA_SENHA_ATUAL,
    LIMITE_DAS_TELAS,
)


class AdminDoPortal(AdminSite):
    """O login e a troca de senha daqui contam nos mesmos limites das telas do portal
    (docs/specs/api/login.md)."""

    @method_decorator(LIMITE_DAS_TELAS)
    @login_not_required
    def login(self, request, extra_context=None):
        return super().login(request, extra_context)

    @method_decorator(LIMITE_DA_SENHA_ATUAL)
    def password_change(self, request, extra_context=None):
        return super().password_change(request, extra_context)
