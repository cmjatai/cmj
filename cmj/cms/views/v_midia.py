"""Entrega da mídia do cms (docs/specs/cms/midia.md)."""

from django.http import Http404, HttpResponseRedirect
from django.views import View

from cmj.cms.services.s_midia import (
    MidiaInexistente,
    PoliticaDeCache,
    Redirecionamento,
    RespostaDeMidia,
)


class MidiaDoCmsView(View):
    """Atende o endereço de uma mídia e o da miniatura dela. É chamada pelo despachante
    com o alvo já resolvido e a largura já convertida. Da requisição lê só o validador
    de cache; nenhum parâmetro escolhe versão, arquivo, tipo ou nome. Só leitura."""

    http_method_names = ["get", "head"]
    resposta = None

    def get(self, request, alvo):
        montador = self.resposta or RespostaDeMidia()
        try:
            resultado = montador.montar(
                alvo.registro,
                request.user,
                largura=alvo.largura,
                validador_do_cliente=request.headers.get("If-None-Match", ""),
            )
        except MidiaInexistente as erro:
            raise Http404 from erro
        if isinstance(resultado, Redirecionamento):
            resposta = HttpResponseRedirect(resultado.destino)
            resposta["Cache-Control"] = PoliticaDeCache.SEM_CACHE
            return resposta
        return resultado
