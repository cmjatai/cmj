"""Redirecionamentos do cms no v8 (docs/specs/cms/apelidos-erros.md, CMS-APE-001 a 004)."""

from django.http import Http404, HttpResponsePermanentRedirect, HttpResponseRedirect
from django.utils.cache import patch_cache_control
from django.views import View

from cmj.cms.services.s_apelidos import DestinoDoCaminho


class RespostaDeRedirecionamento:
    """Builder da resposta de um ``Redirecionamento``: 301 ou 302, e cache privado quando
    o alvo não é público (CMS-APE-052)."""

    def de(self, redirecionamento):
        classe = (
            HttpResponsePermanentRedirect
            if redirecionamento.permanente
            else HttpResponseRedirect
        )
        resposta = classe(redirecionamento.destino)
        if redirecionamento.privado:
            patch_cache_control(resposta, private=True)
        return resposta


class CabecalhoDeRobots:
    """A tela cujo registro não é público pede aos buscadores que não a indexem, também
    pelo cabeçalho (CMS-APE-023)."""

    CABECALHO = "X-Robots-Tag"

    def aplicar(self, resposta, metadados):
        if metadados is not None and metadados.robots:
            resposta[self.CABECALHO] = metadados.robots
        return resposta


class RedirecionamentoDoCmsView(View):
    """Atende o caminho de redirecionamento deixado pela classe de redirecionamento por
    endereço: leva ao destino guardado (CMS-APE-004). O destino que não passa na
    conferência responde como endereço inexistente."""

    http_method_names = ["get", "head"]
    destino = None

    def get(self, request, alvo):
        redirecionamento = (
            self.destino or DestinoDoCaminho()
        ).do_caminho_de_redirecionamento(alvo.registro)
        if redirecionamento is None:
            raise Http404
        return RespostaDeRedirecionamento().de(redirecionamento)
