"""Cache do cadastro da Casa Legislativa (docs/specs/v8/shell.md, V8-SHELL-063)."""

import pytest
from model_mommy import mommy

from sapl.base.models import CasaLegislativa
from sapl.base.services.s_casa_legislativa import CacheDaCasaLegislativa

pytestmark = [pytest.mark.spec("V8-SHELL-063"), pytest.mark.django_db]

CACHE_REAL = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "casa-legislativa-test",
    }
}


@pytest.fixture
def cache_real(settings):
    """Troca o DummyCache dos testes por um cache em memória, limpo antes e depois."""
    from django.core.cache import cache

    settings.CACHES = CACHE_REAL
    cache.clear()
    yield cache
    cache.clear()


class CacheFalso:
    """Guarda as chaves apagadas."""

    def __init__(self):
        self.apagadas = []

    def delete(self, chave):
        self.apagadas.append(chave)


def test_invalidar_apaga_so_a_entrada_da_casa():
    cache = CacheFalso()
    # Aceita os argumentos que os signals mandam.
    CacheDaCasaLegislativa(cache).invalidar(
        sender=CasaLegislativa, instance=None, created=False
    )
    assert cache.apagadas == ["portalcmj_casalegislativa"]
    assert CacheDaCasaLegislativa.CHAVE == "portalcmj_casalegislativa"


def test_alterar_ou_excluir_o_cadastro_limpa_o_casa_cache(cache_real):
    casa = mommy.make(CasaLegislativa, municipio="Jataí", telefone="(64) 1111-1111")
    assert CasaLegislativa.casa_cache().telefone == "(64) 1111-1111"
    assert cache_real.get(CacheDaCasaLegislativa.CHAVE) is not None

    # O update em lote não dispara signal: a leitura segue vindo do cache, com o valor
    # antigo, o que mostra que ela não vai ao banco enquanto a entrada existe.
    CasaLegislativa.objects.filter(pk=casa.pk).update(telefone="(64) 2222-2222")
    assert CasaLegislativa.casa_cache().telefone == "(64) 1111-1111"

    # Salvar o cadastro limpa a entrada, e a próxima leitura busca a casa no banco.
    casa.refresh_from_db()
    casa.telefone = "(64) 3333-3333"
    casa.save()
    assert cache_real.get(CacheDaCasaLegislativa.CHAVE) is None
    assert CasaLegislativa.casa_cache().telefone == "(64) 3333-3333"

    # Excluir também limpa.
    casa.delete()
    assert cache_real.get(CacheDaCasaLegislativa.CHAVE) is None
    assert CasaLegislativa.casa_cache() is None
