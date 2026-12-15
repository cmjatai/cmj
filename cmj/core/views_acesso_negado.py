"""Os ``handler403`` de ``cmj.urls`` e de ``cmj.urls_isolado`` (docs/specs/api/login.md;
docs/specs/infra/perfis.md, INFRA-PRF-045)."""

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponse, HttpResponseForbidden
from django.views.defaults import permission_denied
from django_ratelimit.exceptions import Ratelimited


# Make the rate limiter return 429 (Too Many Requests) instead of 403 (Forbidden Access)
def custom_permission_denied_view(request, exception=None):
    if isinstance(exception, Ratelimited):
        resp = HttpResponse("Too many requests", status=429)
        resp["Retry-After"] = settings.RATELIMIT_RETRY_AFTER
        return resp
    return HttpResponseForbidden("Forbidden")


class PaginaDeAcessoNegado:
    """Decorator do handler do portal: a falta de permissão vira a página ``403.html``, com o
    motivo, e quem não entrou vai para o login, sem saber o que há no endereço. O excesso de
    tentativas segue com a resposta do portal, assim como a recusa de um middleware anterior
    à autenticação, quando ainda não há usuário."""

    def __init__(self, resposta_do_portal=custom_permission_denied_view):
        self.resposta_do_portal = resposta_do_portal

    def __call__(self, request, exception=None):
        usuario = getattr(request, "user", None)
        if isinstance(exception, Ratelimited) or usuario is None:
            return self.resposta_do_portal(request, exception)
        if not usuario.is_authenticated:
            return redirect_to_login(request.get_full_path())
        return permission_denied(request, exception)
