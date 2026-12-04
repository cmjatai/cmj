"""Telas do transferegov no v8 (docs/specs/transferegov/telas.md, TGV-TEL-001 a 003, 010,
043, 044, 050, 051, 060, 075 e 085).

As views só leem os parâmetros, pedem ao serviço e respondem. Só existem no conjunto da
troca de portal (``cmj/v8/urls_raiz.py``) e exigem a permissão de leitura da transferência,
que o superusuário tem e o grupo "Testadores do V8" recebe (TGV-TEL-002, D1); a página das
coletas segue só com o superusuário.
"""

from django.http import Http404, JsonResponse
from django.utils.cache import patch_cache_control

from cmj.transferegov.models import Transferencia
from cmj.transferegov.services.s_programas_abertos import ServicoDeProgramasAbertos
from cmj.transferegov.services.s_sala import AbaDaSala, ServicoDaSala
from cmj.transferegov.services.s_telas import (
    FiltrosDaConsulta,
    PainelDasColetas,
    ServicoDasTelas,
)
from cmj.v8.services import s_global
from cmj.v8.views import JsonV8View, PaginaV8View, dados_layout, responder_pagina


class AcessoDoTransferegov:
    """Mixin: a permissão de leitura da transferência, na própria view, além do cookie da
    troca de portal, que continua valendo depois do logout (TGV-TEL-002, D1). O serviço do
    model confere de novo ao ler (TGV-TEL-003)."""

    exige = Transferencia.service.permissao("list")
    http_method_names = ["get", "head"]
    fabrica_de_servico = ServicoDasTelas.from_settings

    def servico(self):
        return type(self).fabrica_de_servico()


class ExploradorView(AcessoDoTransferegov, PaginaV8View):
    """A página do explorador: a primeira tela legível sem JavaScript e os dados
    iniciais da ilha (TGV-TEL-010)."""

    template = "v8/transferegov/explorador.html"
    titulo = "Transferências federais"

    def get(self, request):
        servico = self.servico()
        filtros = FiltrosDaConsulta.do_get(request.GET)
        if filtros.visao == "linha-do-tempo":
            dados = servico.linha_do_tempo(request.user, filtros)
        elif filtros.visao == "painel":
            dados = servico.painel(request.user, filtros)
        else:
            dados = servico.lista(request.user, filtros)
        return responder_pagina(
            request,
            self.template,
            dados_layout(self.titulo, niveis=()),
            {
                "filtros": filtros,
                "dados": dados,
                "props_explorador": {
                    "inicial": dados,
                    "visao": filtros.visao,
                    "enderecos": servico.enderecos.para_a_ilha(),
                },
            },
        )


class DossieView(AcessoDoTransferegov, PaginaV8View):
    """A página própria do dossiê de uma transferência (TGV-TEL-043 e 044)."""

    template = "v8/transferegov/dossie.html"

    def get(self, request, pk):
        servico = self.servico()
        dossie = servico.dossie(request.user, int(pk))
        if dossie is None:
            raise Http404
        return responder_pagina(
            request,
            self.template,
            dados_layout(
                dossie["titulo"],
                niveis=(("Transferências federais", servico.enderecos.explorador),),
            ),
            {"dossie": dossie, "props_dossie": {"dossie": dossie}},
        )


class JsonDoTransferegov(AcessoDoTransferegov, JsonV8View):
    """Base do JSON do v8 do transferegov: só leitura e resposta privada
    (TGV-TEL-050, 051 e 085)."""

    def responder(self, dados):
        resposta = JsonResponse(dados)
        patch_cache_control(resposta, private=True)
        return resposta


class ListaJsonView(JsonDoTransferegov):
    def get(self, request):
        filtros = FiltrosDaConsulta.do_get(request.GET)
        return self.responder(self.servico().lista(request.user, filtros))


class LinhaDoTempoJsonView(JsonDoTransferegov):
    def get(self, request):
        filtros = FiltrosDaConsulta.do_get(request.GET)
        return self.responder(self.servico().linha_do_tempo(request.user, filtros))


class PainelJsonView(JsonDoTransferegov):
    """O JSON da visão de painéis (docs/specs/transferegov/paineis.md, TGV-PAI-001)."""

    def get(self, request):
        filtros = FiltrosDaConsulta.do_get(request.GET)
        return self.responder(self.servico().painel(request.user, filtros))


class DossieJsonView(JsonDoTransferegov):
    def get(self, request, pk):
        dossie = self.servico().dossie(request.user, int(pk))
        if dossie is None:
            raise Http404
        return self.responder(dossie)


class ColetasView(AcessoDoTransferegov, PaginaV8View):
    """A página de operador das coletas: só leitura, sem Vue (TGV-TEL-060 e 061), e só para
    o superusuário: é a operação da coleta, não os dados (TGV-TEL-002, D1)."""

    exige = s_global.SUPERUSUARIO
    template = "v8/transferegov/coletas.html"
    fabrica_de_painel = PainelDasColetas.from_settings

    def get(self, request):
        painel = type(self).fabrica_de_painel().montar(request.GET.get("pagina"))
        pagina = painel["pagina"]
        return responder_pagina(
            request,
            self.template,
            dados_layout(
                "Coletas do Transferegov",
                niveis=(),
                contexto=s_global.CONTEXTO_ADMINISTRACAO,
            ),
            {
                **painel,
                "page_obj": pagina,
                "paginator": painel["paginador"],
                "is_paginated": pagina.has_other_pages(),
                "page_range": painel["paginador"].get_elided_page_range(pagina.number),
            },
        )


class ProgramasAbertosView(AcessoDoTransferegov, PaginaV8View):
    """Os programas abertos a que o município poderia concorrer: página de operador,
    sem Vue, com filtros por GET (docs/specs/transferegov/programas-abertos.md,
    TGV-PAB-006 e 060)."""

    template = "v8/transferegov/programas_abertos.html"
    titulo = "Programas federais abertos"
    fabrica_de_programas = ServicoDeProgramasAbertos.from_settings

    def get(self, request):
        servico = type(self).fabrica_de_programas()
        filtros = servico.filtros(request.GET)
        dados = servico.listar(request.user, filtros)
        return responder_pagina(
            request,
            self.template,
            dados_layout(self.titulo, niveis=()),
            {
                "dados": dados,
                "explorador": servico.enderecos.explorador,
                "programas_abertos": servico.enderecos.programas_abertos,
            },
        )


class AcessoDaSala(AcessoDoTransferegov):
    """A sala de situação sobre o serviço das telas da view, para os testes trocarem a
    data num lugar só (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-060)."""

    def sala(self):
        return ServicoDaSala.from_settings(telas=self.servico())


class SalaView(AcessoDaSala, PaginaV8View):
    """A sala de situação em tela cheia, no layout minimal, com a ilha Vue
    (TGV-SAL-001)."""

    template = "v8/transferegov/sala.html"
    titulo = "Sala de situação"

    def get(self, request):
        sala = self.sala()
        filtros = FiltrosDaConsulta.do_get(request.GET)
        dados = sala.montar(request.user, filtros, AbaDaSala.do_get(request.GET))
        return responder_pagina(
            request,
            self.template,
            dados_layout(self.titulo, niveis=()),
            {
                "dados": dados,
                "props_sala": {
                    "inicial": dados,
                    "enderecos": sala.enderecos.para_a_ilha(),
                },
            },
        )


class SalaJsonView(AcessoDaSala, JsonDoTransferegov):
    """O JSON da sala, com o comum do explorador e a aba pedida (TGV-SAL-003)."""

    def get(self, request):
        filtros = FiltrosDaConsulta.do_get(request.GET)
        return self.responder(
            self.sala().montar(request.user, filtros, AbaDaSala.do_get(request.GET))
        )
