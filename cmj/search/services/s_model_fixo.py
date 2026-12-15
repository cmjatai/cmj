"""Nome do conteúdo no título da Pesquisa Geral (CORE-PSQ-001)."""

from haystack import connections


class ModelFixoDaPesquisa:
    """Com `fix_model`, o título nomeia o conteúdo pedido em `models`, desde que
    ele seja um dos indexados na busca."""

    def __init__(self, indexados):
        self.indexados = indexados

    @classmethod
    def from_settings(cls):
        return cls(
            lambda: connections["default"].get_unified_index().get_indexed_models()
        )

    def nome_plural(self, dados):
        if not dados.get("fix_model"):
            return ""
        pedido = dados.get("models")
        for model in self.indexados():
            if model._meta.label_lower == pedido:
                return model._meta.verbose_name_plural
        return ""
