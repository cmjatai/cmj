"""Título e trilha das telas do CRUD gerado no v8 (docs/specs/crud/telas-v8.md).

Recebe o model, o registro e os endereços que o usuário pode seguir; nunca a requisição
(V8-ARQ-014).
"""

from django.utils.text import capfirst

from cmj.v8.services import s_global


class TelasDoCrud:
    """Service: os textos de cada tela do CRUD gerado, para a variável ``v8``
    (CRUD-TEL-004)."""

    INICIO = s_global.TRILHA_INICIO
    ACOES = {"create": "Adicionar", "update": "Editar", "delete": "Excluir"}

    def titulo(self, acao, model, obj=None):
        meta = model._meta
        if acao == "list":
            return str(capfirst(meta.verbose_name_plural))
        if acao == "detail":
            return str(obj)
        if acao == "create":
            return f"{self.ACOES[acao]} {meta.verbose_name}"
        return f"{self.ACOES[acao]} {obj}"

    def menu_ativo(self, model):
        """Id do item do menu da Administração que leva à tela: ``<app_label>-<model_name>``
        (V8-SHELL-006)."""
        meta = model._meta
        return f"{meta.app_label}-{meta.model_name}"

    def trilha(self, acao, model, obj, urls):
        """Início, a lista, o registro e a ação; cada nível leva ao endereço dele, se o
        usuário pode segui-lo, e o último não leva a lugar nenhum."""
        lista = str(capfirst(model._meta.verbose_name_plural))
        if acao == "list":
            return [self.INICIO, (lista, None)]
        niveis = [self.INICIO, (lista, urls.get("list") or None)]
        if acao == "detail":
            return [*niveis, (str(obj), None)]
        if obj is not None:
            niveis.append((str(obj), urls.get("detail") or None))
        return [*niveis, (self.ACOES[acao], None)]
