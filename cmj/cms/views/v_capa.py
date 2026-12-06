"""Capa do portal no v8 (docs/specs/cms/capa-destaques.md, CMS-CAP-030 a 037 e 042 a 046).

- ``DisponibilidadeDaCapa``: diz se o tipo da capa está ligado no despachante.
- ``CapaDoCmsView``: responde a capa do cms na raiz, com a troca de portal ligada; com o
  tipo desligado, ou se a capa falhar, responde a view de reserva, a página "Início" do
  v8, recebida na montagem da rota.
"""

import logging

from django.views import View

from cmj.cms.services.s_capa import MontadorDaCapa
from cmj.cms.services.s_metadados import MontadorDeMetadados
from cmj.v8.views import dados_layout, responder_pagina

logger = logging.getLogger(__name__)


class DisponibilidadeDaCapa:
    TIPO = "capa"

    def ligada(self):
        from cmj.cms.views.v_ligados import DespachoDoCms

        return DespachoDoCms.from_settings().liga(self.TIPO)


class CapaDoCmsView(View):
    """Não lê parâmetro nenhum da requisição (CMS-CAP-043). A resposta é privada, como
    toda página do v8, e não leva nada de outro usuário (CMS-CAP-045)."""

    http_method_names = ["get", "head"]
    TEMPLATE = "v8/cms/capa.html"
    reserva = None
    disponibilidade = None
    montador = None
    metadados = None

    def get(self, request, *args, **kwargs):
        if not (self.disponibilidade or DisponibilidadeDaCapa()).ligada():
            return self.reserva(request, *args, **kwargs)
        try:
            capa = (self.montador or MontadorDaCapa()).montar(request.user)
            return responder_pagina(
                request,
                self.TEMPLATE,
                dados_layout("Início", "inicio"),
                {
                    "capa": capa,
                    "metadados": (self.metadados or MontadorDeMetadados()).da_capa(),
                },
            )
        except Exception as erro:
            # do erro sai só o nome da classe: a mensagem pode trazer conteúdo
            logger.error("cms: a capa falhou (%s)", type(erro).__name__)
            return self.reserva(request, *args, **kwargs)
