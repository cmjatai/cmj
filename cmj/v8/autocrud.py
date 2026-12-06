"""O CRUD gerado (``autocrud``) nas telas do v8 (docs/specs/crud/telas-v8.md).

- ``V8CrudMixin`` (Adapter): base das views do CRUD gerado no v8. Sobre o ``RespostaV8Mixin``
  (``cmj/v8/views.py``), que troca as páginas 403 e 404 do portal pelas do v8 e responde com
  cache privado e o cookie do CSRF, dá ao template a variável ``v8`` (título, trilha e item
  ativo, do ``s_autocrud``, no contexto que o contêiner declara, que escolhe o menu da
  sidebar).
- ``V8CrudType``: o tipo de CRUD do projeto, apontado em ``settings.AUTOCRUD["CRUD_TYPE"]``,
  com essa base, os templates em ``v8/autocrud/`` e o ``contexto`` das telas, que por padrão
  é o da Administração.

Nada aqui é específico de model.
"""

from django.core.exceptions import ImproperlyConfigured

from autocrud.autocrud import CrudBaseMixin, CrudType
from cmj.v8.services import s_global
from cmj.v8.services.s_autocrud import TelasDoCrud
from cmj.v8.services.s_menu import MENUS
from cmj.v8.views import RespostaV8Mixin, dados_layout


class V8CrudMixin(RespostaV8Mixin, CrudBaseMixin):
    """Anônimo sem acesso continua indo ao login (``PermissionRequiredMixin``); quem está
    autenticado e não pode recebe a página 403 do v8, e o registro que não existe ou que o
    serviço esconde, a 404 do v8, que não repete o caminho pedido (CRUD-TEL-040).

    O contexto do menu é lido do contêiner (``self.crud``) na hora da requisição, como os
    demais atributos dele (CRUD-TEL-048)."""

    telas = TelasDoCrud()

    def dados_do_layout(self, context):
        obj = getattr(self, "object", None)
        return dados_layout(
            self.telas.titulo(self.action, self.model, obj),
            self.telas.menu_ativo(self.model),
            niveis=self.telas.niveis(self.action, self.model, obj, context["urls"]),
            rotulo_na_trilha=self.telas.rotulo_na_trilha(self.action),
            contexto=self.crud.contexto,
        )


class V8CrudType(CrudType):
    """O CRUD gerado no v8.

    ``contexto`` diz em que contexto de trabalho as telas do contêiner aparecem: é uma
    chave do registro ``MENUS`` (``cmj/v8/services/s_menu.py``) e escolhe a árvore do menu
    da sidebar. O padrão é a Administração; o CRUD de outro contexto declara o dele no
    ``customize_crud`` (CRUD-TEL-048)."""

    BaseMixin = V8CrudMixin
    template_dir = "v8/autocrud"
    contexto = s_global.CONTEXTO_ADMINISTRACAO

    @classmethod
    def check_contexto(cls):
        """O ``contexto`` do contêiner tem árvore no registro ``MENUS`` (CRUD-TEL-048).
        Roda ao montar as rotas, depois das customizações, como a conferência das funções
        de exibição."""
        if cls.contexto not in MENUS:
            registrados = ", ".join(sorted(MENUS))
            raise ImproperlyConfigured(
                f"v8: o CRUD de {cls.model._meta.label} declara o contexto "
                f"{cls.contexto!r}, que não está no registro de menus do v8 (MENUS, em "
                f"cmj/v8/services/s_menu.py). Contextos registrados: {registrados}"
            )

    @classmethod
    def get_urls(cls):
        """As rotas do contêiner, depois de conferido o contexto dele."""
        cls.check_contexto()
        return super().get_urls()
