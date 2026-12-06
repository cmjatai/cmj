"""Título e trilha das telas do CRUD gerado no v8 (docs/specs/crud/telas-v8.md).

Recebe o model, o registro e os endereços que o usuário pode seguir; nunca a requisição
(V8-ARQ-014).
"""

from django.utils.text import capfirst


class TelasDoCrud:
    """Service: os textos de cada tela do CRUD gerado, para a variável ``v8``
    (CRUD-TEL-004)."""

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
        """Id do item do menu que leva à tela, na árvore do contexto do contêiner:
        ``<app_label>-<model_name>`` (V8-SHELL-006)."""
        meta = model._meta
        return f"{meta.app_label}-{meta.model_name}"

    def niveis(self, acao, model, obj, urls):
        """Os níveis que só a tela conhece: a lista e o registro, cada um com o
        endereço dele, se o usuário pode segui-lo. Onde a lista se pendura vem do
        registro de trilha, e não daqui (docs/specs/cms/trilhas.md, CMS-TRI-020)."""
        if acao == "list":
            return []
        niveis = [
            (str(capfirst(model._meta.verbose_name_plural)), urls.get("list") or None)
        ]
        if acao != "detail" and obj is not None:
            niveis.append((str(obj), urls.get("detail") or None))
        return niveis

    def rotulo_na_trilha(self, acao):
        """O último nível, quando não é o título da tela: a ação."""
        return self.ACOES.get(acao)
