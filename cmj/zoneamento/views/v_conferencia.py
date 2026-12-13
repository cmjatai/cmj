"""As telas da conferência das zonas (docs/specs/zoneamento/atualizacao.md, ZON-ATU-050 a
057, 089 e 090).

As views só leem o pedido, chamam o serviço e respondem. Só existem no conjunto da troca de
portal (``cmj/v8/urls_raiz.py``).
"""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponseRedirect

from cmj.v8.services import s_global
from cmj.v8.views import PaginaV8View, dados_layout, responder_pagina
from cmj.zoneamento.forms import ConferenciaForm
from cmj.zoneamento.models import DesenhoDaZona
from cmj.zoneamento.services.s_conferencia import ServicoDaConferencia


class AcessoAConferencia:
    """Mixin: só quem pode conferir. Ver quem conferiu também é só de quem opera."""

    exige = DesenhoDaZona.service.permissao("change")
    fabrica_de_servico = ServicoDaConferencia.from_settings
    titulo_da_lista = "Conferência das zonas"

    def servico(self):
        return type(self).fabrica_de_servico()

    def layout(self, titulo, niveis=(), objeto=None):
        return dados_layout(
            titulo,
            "zoneamento-conferencias",
            niveis=niveis,
            contexto=s_global.CONTEXTO_ADMINISTRACAO,
            objeto=objeto,
        )


class ConferenciasView(AcessoAConferencia, PaginaV8View):
    """As zonas, pelo que falta conferir ou por outro filtro."""

    template = "v8/zoneamento/conferencias.html"

    def get(self, request):
        return responder_pagina(
            request,
            self.template,
            self.layout(self.titulo_da_lista),
            self.servico().lista(request.user, request.GET.get("filtro", "")),
        )


class ConferenciaView(AcessoAConferencia, PaginaV8View):
    """Uma zona: o desenho e o texto da lei lado a lado, e o que a pessoa concluiu."""

    http_method_names = ["get", "head", "post"]
    template = "v8/zoneamento/conferencia.html"

    def get(self, request, slug):
        return self.mostrar(request, slug, request.GET.get("filtro", ""))

    def post(self, request, slug):
        servico, filtro = self.servico(), request.POST.get("filtro", "")
        zona = servico.zona(request.user, slug)
        if zona is None:
            return self.responder_nao_encontrado()
        try:
            desenho = DesenhoDaZona.service.conferir(
                request.user,
                zona,
                request.POST.get("conferencia", ""),
                request.POST.get("observacao", ""),
                request.POST.get("retrato", ""),
            )
        except PermissionDenied:
            return self.responder_sem_permissao()
        except ValidationError as erro:
            return self.mostrar(request, slug, filtro, erro)
        messages.success(
            request, f"{zona}: {desenho.get_conferencia_display().lower()}."
        )
        if "seguir" not in request.POST:
            return HttpResponseRedirect(servico.enderecos.zona(slug, filtro))
        proxima = servico.proxima(request.user, slug, filtro)
        if not proxima:
            messages.info(request, servico.filtros.fim(filtro))
        return HttpResponseRedirect(proxima or servico.enderecos.lista(filtro))

    def mostrar(self, request, slug, filtro, erro=None):
        """A página, com o que há agora. Na recusa, com o que a pessoa escreveu."""
        dados = self.servico().pagina(request.user, slug, filtro)
        if dados is None:
            return self.responder_nao_encontrado()
        return responder_pagina(
            request,
            self.template,
            self.layout(
                dados["atual"].zona.nome,
                niveis=((self.titulo_da_lista, dados["lista"]),),
                objeto=dados["atual"].zona,
            ),
            {
                **dados,
                "form": self.formulario(request, dados, erro),
                # a zona pode ter saído do mapa enquanto a pessoa escrevia
                "recusa": " ".join(erro.messages) if erro else "",
                "escrito": request.POST.get("observacao", ""),
                "props_mapa": {"dados": dados["para_o_mapa"]},
            },
            status=400 if erro else 200,
        )

    @classmethod
    def formulario(cls, request, dados, erro):
        atual = dados["atual"]
        if atual.sem_desenho:
            return None
        com_texto = not atual.texto.avisos
        if erro is None:
            return ConferenciaForm(
                initial={
                    "conferencia": atual.desenho.conferencia,
                    "observacao": atual.desenho.observacao,
                    "retrato": dados["retrato"],
                },
                com_texto=com_texto,
            )
        enviado = request.POST.dict()
        if getattr(erro, "code", None) != "ocupado":
            # guardar de novo vale para o que a página passou a mostrar. Com o mapa ocupado,
            # ninguém comparou o retrato: fica o enviado, e a próxima tentativa o confere
            enviado["retrato"] = dados["retrato"]
        form = ConferenciaForm(enviado, com_texto=com_texto)
        form.is_valid()
        form.errors.clear()
        form.somar(erro)
        return form
