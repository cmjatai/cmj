"""A tela do mapa no v8 (docs/specs/zoneamento/tela.md, ZON-TEL-001 a 003 e 080 a 084).

As views só leem o parâmetro, pedem ao serviço e respondem. Só existem no conjunto da troca
de portal (``cmj/v8/urls_raiz.py``) e exigem a permissão de leitura da zona, além do cookie.
"""

from django.http import JsonResponse
from django.utils.cache import get_conditional_response, patch_cache_control
from django.utils.decorators import method_decorator
from django.utils.http import quote_etag
from django.views.decorators.gzip import gzip_page

from cmj.v8.views import JsonV8View, PaginaV8View, dados_layout, responder_pagina
from cmj.zoneamento.models import Zona
from cmj.zoneamento.services.s_telas import ServicoDoMapa


class AcessoDoMapa:
    """Mixin: a permissão de leitura da zona, na própria view. O serviço confere de novo ao
    ler (ZON-TEL-080 e 081)."""

    exige = Zona.service.permissao("list")
    http_method_names = ["get", "head"]
    fabrica_de_servico = ServicoDoMapa.from_settings

    def servico(self):
        return type(self).fabrica_de_servico()


class MapaView(AcessoDoMapa, PaginaV8View):
    """A página: a lista das zonas com os textos, legível sem JavaScript, e a ilha do
    mapa."""

    template = "v8/zoneamento/mapa.html"
    titulo = "Zoneamento de Jataí"

    def get(self, request):
        dados = self.servico().pagina(request.user, request.GET.get("zona", ""))
        return responder_pagina(
            request,
            self.template,
            dados_layout(self.titulo, niveis=()),
            {"dados": dados, "props_mapa": {"dados": dados}},
        )


@method_decorator(gzip_page, name="dispatch")
class DesenhosJsonView(AcessoDoMapa, JsonV8View):
    """As geometrias, com identificador de versão: o navegador que já as tem recebe 304."""

    def get(self, request):
        servico = self.servico()
        etag = quote_etag(servico.versao(request.user))
        resposta = get_conditional_response(request, etag=etag)
        if resposta is None:
            resposta = JsonResponse(servico.desenhos(request.user))
            resposta["ETag"] = etag
        patch_cache_control(resposta, private=True, no_cache=True)
        return resposta
