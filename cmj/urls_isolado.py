"""Rotas do perfil ``isolado`` (docs/specs/infra/perfis.md, INFRA-PRF-036).

A lista é explícita: o que não está aqui responde 404 neste servidor. O ``cmj/urls.py``, do
portal, não é importado.
"""

from django.conf import settings
from django.contrib import admin
from django.urls.conf import include, re_path

import cmj.core.urls
import sapl.api.urls
from cmj.api.views_health import AppzVersionView, HealthzView, ReadyzView
from cmj.core.views_acesso_negado import PaginaDeAcessoNegado
from cmj.core.views_entrada import EntradaView
from cmj.core.views_erro_interno import PaginaDeErroInterno
from cmj.settings.perfil import Somente
from sapl.api.views import SaplApiViewSetConstrutor


class RotasDoPortal:
    """Adapter: escolhe rotas de um ``urls.py`` do portal pelo texto do padrão, com o recorte
    dos perfis. Vêm com a view e o nome de lá, e o padrão que não existe mais impede a subida
    (INFRA-PRF-042)."""

    def __init__(self, modulo):
        self.modulo = modulo

    def somente(self, *padroes):
        rotas = {str(rota.pattern): rota for rota in self.modulo.urlpatterns}
        return list(Somente(*padroes).aplicar(rotas).values())


telas = RotasDoPortal(cmj.core.urls).somente(
    r"^v6/(?P<slug>[^.]*)$",
    r"^user/edit/$",
    r"^login/$",
    r"^logout/$",
    r"^sistema/auditlog/$",
    r"^sistema/usuario",
)

# Só os viewsets do Draft e dos módulos opcionais, sem o esquema e as páginas dele, que
# carregam arquivos de fora do servidor (INFRA-PRF-041)
router = SaplApiViewSetConstrutor.router(
    app_names=("cmj.draft", *(modulo.app for modulo in settings.MODULOS_ATIVOS))
)
api = [
    re_path(r"^api/", include(router.urls)),
    *RotasDoPortal(sapl.api.urls).somente(
        r"^api/version",
        r"^api/auth/token",
        r"^api/auth/session",
        # chamada pelas telas de criar e editar usuário
        r"^api/recriar-token/(?P<pk>\d*)$",
    ),
]

urlpatterns = [
    re_path(r"^$", EntradaView.as_view(), name="entrada"),
    re_path(r"^django-admin/", admin.site.urls),
    re_path(r"", include((telas, cmj.core.urls.app_name))),
    *(re_path(r"", include(modulo.urls)) for modulo in settings.MODULOS_ATIVOS),
    re_path(r"", include((api, sapl.api.urls.app_name))),
    re_path(r"^version/$", AppzVersionView.as_view(), name="version"),
    re_path(r"^health/$", HealthzView.as_view(), name="health"),
    re_path(r"^ready/$", ReadyzView.as_view(), name="ready"),
    re_path(r"", include("django_prometheus.urls")),
]

admin.site.site_header = "PortalCMJ"

handler403 = PaginaDeAcessoNegado()
handler500 = PaginaDeErroInterno()
