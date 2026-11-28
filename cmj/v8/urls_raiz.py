"""Rotas do portal com o v8 ligado na raiz (docs/specs/v8/portal.md).

Escolhidas pelo ``PortalV8Middleware`` quando o cookie ``v8_portal`` é válido.
As rotas migradas para o v8 vêm primeiro; todo o resto é o ``cmj.urls``
inteiro, com os mesmos caminhos e nomes.
"""

from django.urls.conf import include, re_path

import cmj.urls
from autocrud.autocrud import AutoCrudConstructor
from cmj.urls import handler403  # noqa: F401  (o Django lê do urlconf da requisição)
from cmj.v8 import views

# Telas do CRUD gerado (docs/specs/crud/telas-v8.md): o prefixo de cada app, ou de cada
# model, é escolhido aqui; com o cookie, o caminho igual ao de uma página do legado leva à
# tela do v8. Os nomes ficam em ``autocrud:<app_label>``, fora dos namespaces do legado.
# ``/admin/<app_label>/`` é o lugar das telas de um CRUD do legado que continua no ar: o
# admin do Django responde em ``/django-admin/`` (``cmj/urls.py``).
# O registro já está cheio: o ``import cmj.urls`` acima carrega as views dos apps.
autocrud = [
    # core: Trecho (docs/specs/core/trecho.md)
    re_path(
        r"^admin/core/",
        include((AutoCrudConstructor.get_urls("core"), "core")),
    ),
]

urlpatterns = [
    re_path(r"^$", views.InicioView.as_view(), name="portal_inicio"),
    # Administração do menu do usuário (docs/specs/v8/portal.md, V8-PORTAL-013)
    re_path(r"^admin$", views.AdminV8View.as_view(), name="portal_admin"),
    re_path(r"", include((autocrud, "autocrud"))),
    re_path(r"", include(cmj.urls)),
]
