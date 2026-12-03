"""Despachante do endereço de conteúdo (docs/specs/cms/despachante.md)."""

import logging

from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.views import View

from cmj.cms.services.s_despacho import Decisao, MedidorDeDespacho
from cmj.cms.views.v_ligados import DespachoDoCms

logger = logging.getLogger(__name__)


class DespachanteDoPortal(View):
    """Front Controller das rotas de conteúdo na troca de portal.

    Só chama o serviço e entrega a resposta de quem ele indicar. ``legado`` é a view do
    portal atual da mesma rota, informada na montagem das rotas; ``despacho`` e
    ``medidor`` podem ser trocados nos testes.
    """

    legado = None
    despacho = None
    medidor = None
    _despacho_padrao = None

    @classmethod
    def despacho_padrao(cls):
        if DespachanteDoPortal._despacho_padrao is None:
            DespachanteDoPortal._despacho_padrao = (
                DespachoDoCms.from_settings().despacho()
            )
        return DespachanteDoPortal._despacho_padrao

    def dispatch(self, request, *args, **kwargs):
        despacho = self.despacho or self.despacho_padrao()
        medidor = self.medidor or MedidorDeDespacho()
        decisao = despacho.decidir(request.method, request.path, request.user)
        if not decisao.e_do_cms:
            medidor.contar(decisao.destino, decisao.motivo)
            return self.legado(request, *args, **kwargs)
        try:
            resposta = self.pelo_cms(request, decisao)
        except (Http404, PermissionDenied):
            # Recusa da tela do cms não é falha: a requisição não volta ao portal atual.
            medidor.contar(Decisao.CMS, Decisao.ATENDIDO)
            raise
        except Exception as erro:
            # Só o caminho e o tipo do erro: nada da query, dos cabeçalhos ou do usuário.
            logger.error(
                "cms: falha ao atender %s (%s); entregue ao portal atual",
                request.path,
                type(erro).__name__,
            )
            medidor.contar(Decisao.LEGADO, Decisao.FALHA)
            return self.legado(request, *args, **kwargs)
        medidor.contar(Decisao.CMS, Decisao.ATENDIDO)
        return resposta

    def pelo_cms(self, request, decisao):
        resposta = decisao.tela(request, decisao.alvo)
        # A resposta de template é montada aqui, para a falha dela também ser vista.
        if callable(getattr(resposta, "render", None)) and not resposta.is_rendered:
            resposta.render()
        return resposta
