"""O CRUD gerado (``autocrud``) nas telas do v8 (docs/specs/crud/telas-v8.md).

- ``V8CrudMixin`` (Adapter): base das views do CRUD gerado no v8. Sobre o ``RespostaV8Mixin``
  (``cmj/v8/views.py``), que troca as páginas 403 e 404 do portal pelas do v8 e responde com
  cache privado e o cookie do CSRF, dá ao template a variável ``v8`` (título, trilha e item
  ativo, do ``s_autocrud``, no contexto da Administração, que escolhe o menu da sidebar).
- ``V8CrudType``: o tipo de CRUD do projeto, apontado em ``settings.AUTOCRUD["CRUD_TYPE"]``,
  com essa base e os templates em ``v8/autocrud/``.

Nada aqui é específico de model.
"""

from autocrud.autocrud import CrudBaseMixin, CrudType
from cmj.v8.services import s_global
from cmj.v8.services.s_autocrud import TelasDoCrud
from cmj.v8.views import RespostaV8Mixin, dados_layout


class V8CrudMixin(RespostaV8Mixin, CrudBaseMixin):
    """Anônimo sem acesso continua indo ao login (``PermissionRequiredMixin``); quem está
    autenticado e não pode recebe a página 403 do v8, e o registro que não existe ou que o
    serviço esconde, a 404 do v8, que não repete o caminho pedido (CRUD-TEL-040)."""

    telas = TelasDoCrud()

    def dados_do_layout(self, context):
        obj = getattr(self, "object", None)
        return dados_layout(
            self.telas.titulo(self.action, self.model, obj),
            self.telas.menu_ativo(self.model),
            niveis=self.telas.niveis(self.action, self.model, obj, context["urls"]),
            rotulo_na_trilha=self.telas.rotulo_na_trilha(self.action),
            contexto=s_global.CONTEXTO_ADMINISTRACAO,
        )


class V8CrudType(CrudType):
    """O CRUD gerado no v8."""

    BaseMixin = V8CrudMixin
    template_dir = "v8/autocrud"
