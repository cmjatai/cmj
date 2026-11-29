"""Cache do cadastro da Casa Legislativa (docs/specs/v8/shell.md, V8-SHELL-063).

O ``CasaLegislativa.casa_cache()`` guarda a casa por um dia, e o portal a lê em toda
página: a faixa, a marca e o rodapé do v8 e o context processor do SAPL. Quem altera ou
exclui o cadastro limpa essa entrada, para a próxima leitura buscar a casa no banco.
"""


class CacheDaCasaLegislativa:
    """Repository em cache: a chave da casa e a sua invalidação.

    Recebe o cache, para os testes o trocarem; ``from_settings()`` usa o cache padrão
    do Django. ``invalidar`` é o Observer ligado ao ``post_save`` e ao ``post_delete`` da
    ``CasaLegislativa`` (``sapl/base/signals.py``).
    """

    CHAVE = "portalcmj_casalegislativa"

    def __init__(self, cache):
        self.cache = cache

    @classmethod
    def from_settings(cls):
        from django.core.cache import cache

        return cls(cache)

    def invalidar(self, sender=None, **kwargs):
        self.cache.delete(self.CHAVE)
