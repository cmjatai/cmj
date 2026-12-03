"""O CRUD gerado (``autocrud``) nas telas do v8 (docs/specs/crud/telas-v8.md).

- ``V8CrudMixin`` (Adapter): base das views do CRUD gerado no v8. Dá ao template a variável
  ``v8`` (título, trilha e item ativo, do ``s_autocrud``, no contexto da Administração, que
  escolhe o menu da sidebar), responde com cache privado e o cookie do CSRF, como as páginas
  do v8, e troca as páginas 403 e 404 do portal pelas do v8.
- ``V8CrudType``: o tipo de CRUD do projeto, apontado em ``settings.AUTOCRUD["CRUD_TYPE"]``,
  com essa base e os templates em ``v8/autocrud/``.

Nada aqui é específico de model.
"""

from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.middleware.csrf import get_token
from django.utils.cache import patch_cache_control

from autocrud.autocrud import CrudBaseMixin, CrudType
from cmj.v8.services import s_global
from cmj.v8.services.s_autocrud import TelasDoCrud
from cmj.v8.views import TrilhaDaPagina, dados_layout, responder_pagina


class V8CrudMixin(CrudBaseMixin):
    """Anônimo sem acesso continua indo ao login (``PermissionRequiredMixin``); quem está
    autenticado e não pode recebe a página 403 do v8, e o registro que não existe ou que o
    serviço esconde, a 404 do v8, que não repete o caminho pedido (CRUD-TEL-040)."""

    telas = TelasDoCrud()

    def dispatch(self, request, *args, **kwargs):
        try:
            return super().dispatch(request, *args, **kwargs)
        except PermissionDenied:
            return self.responder_erro("v8/erros/403.html", "Acesso negado", 403)
        except Http404:
            return self.responder_erro(
                "v8/erros/404.html", "Página não encontrada", 404
            )

    def responder_erro(self, template, titulo, status):
        return responder_pagina(
            self.request, template, dados_layout(titulo), status=status
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        obj = getattr(self, "object", None)
        context["v8"] = dados_layout(
            self.telas.titulo(self.action, self.model, obj),
            self.telas.menu_ativo(self.model),
            niveis=self.telas.niveis(self.action, self.model, obj, context["urls"]),
            rotulo_na_trilha=self.telas.rotulo_na_trilha(self.action),
            contexto=s_global.CONTEXTO_ADMINISTRACAO,
        )
        return context

    def render_to_response(self, context, **response_kwargs):
        get_token(self.request)
        TrilhaDaPagina().resolver(self.request, context["v8"])
        resposta = super().render_to_response(context, **response_kwargs)
        patch_cache_control(resposta, private=True)
        return resposta


class V8CrudType(CrudType):
    """O CRUD gerado no v8."""

    BaseMixin = V8CrudMixin
    template_dir = "v8/autocrud"
