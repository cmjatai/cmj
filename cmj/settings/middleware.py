from .perfil import PERFIL

#'reversion.middleware.RevisionMiddleware',
MIDDLEWARE = (
    # INFRA-ERR-005: primeiro da lista, para contar a resposta como ela sai do Django
    "cmj.middleware.contagem_de_respostas.ContagemDeRespostasMiddleware",
    "cmj.middleware.disabled.DisabledMiddleware",
    "cmj.middleware.request_id.RequestIdMiddleware",
    "django_prometheus.middleware.PrometheusBeforeMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "cmj.middleware.endpoint_restriction.EndpointRestrictionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "cmj.v8.middleware.PortalV8Middleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "social_django.middleware.SocialAuthExceptionMiddleware",
    "cmj.middleware.breadcrumb.BreadCrumbMiddleware",
    "django_prometheus.middleware.PrometheusAfterMiddleware",
)

# O que vale neste servidor (docs/specs/infra/perfis.md)
MIDDLEWARE = PERFIL.middlewares.aplicar(MIDDLEWARE)
