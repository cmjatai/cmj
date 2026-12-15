"""A raiz do servidor isolado (docs/specs/infra/perfis.md, INFRA-PRF-040)."""

from django.conf import settings
from django.urls import reverse
from django.views.generic.base import RedirectView


class EntradaView(RedirectView):
    """Encaminha cada um para onde ele trabalha: entrar, sair e o "Ver o site" do admin do
    Django levam à raiz. A permissão aqui só escolhe o destino; cada tela confere a dela.
    """

    LOGIN = "cmj.core:login"
    DRAFT = ("cmj.core:app_vue_view_v6_url", {"slug": "draft"})

    def get_redirect_url(self, *args, **kwargs):
        usuario = self.request.user
        if not usuario.is_authenticated:
            return reverse(self.LOGIN)
        for modulo in settings.MODULOS_ATIVOS:
            if usuario.has_perm(modulo.permissao_da_tela):
                return reverse(modulo.tela_inicial)
        rota, argumentos = self.DRAFT
        return reverse(rota, kwargs=argumentos)
