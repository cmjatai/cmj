"""As telas do arquivo de zoneamento (docs/specs/zoneamento/atualizacao.md, ZON-ATU-001 a 006,
030 a 045, 080 a 084).

As views só leem o pedido, chamam o serviço e respondem. Só existem no conjunto da troca de
portal (``cmj/v8/urls_raiz.py``). A geometria não é carregada aqui: quem lê o desenho e muda o
mapa são as tarefas.
"""

import re

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import (
    ObjectDoesNotExist,
    PermissionDenied,
    ValidationError,
)
from django.core.paginator import Paginator
from django.http import (
    FileResponse,
    Http404,
    HttpResponse,
    HttpResponseRedirect,
    JsonResponse,
)
from django.utils.cache import patch_cache_control
from django.utils.dateparse import parse_date
from django.utils.decorators import method_decorator
from django.utils.http import content_disposition_header
from django.views.decorators.gzip import gzip_page

from cmj.v8.services import s_global, s_respostas
from cmj.v8.views import JsonV8View, PaginaV8View, dados_layout, responder_pagina
from cmj.zoneamento.forms import EnvioDeArquivoForm
from cmj.zoneamento.models import (
    ArquivoDeZoneamento,
    MudancaDoArquivo,
    PublicacaoDoZoneamento,
)
from cmj.zoneamento.services.s_arquivo import ArquivoRepetido
from cmj.zoneamento.services.s_revisao import ServicoDaRevisao


class AcessoAosArquivos:
    """Mixin: só quem opera o zoneamento. O serviço confere de novo cada ação
    (ZON-ATU-080)."""

    exige = ArquivoDeZoneamento.service.permissao("list")
    fabrica_de_servico = ServicoDaRevisao.from_settings

    def servico(self):
        return type(self).fabrica_de_servico()

    def achar(self, servico, pk):
        arquivo = servico.arquivo(self.request.user, pk)
        if arquivo is None:
            raise Http404
        return arquivo


class ArquivosView(AcessoAosArquivos, PaginaV8View):
    """A lista dos envios e o formulário."""

    http_method_names = ["get", "head", "post"]
    template = "v8/zoneamento/arquivos.html"
    titulo = "Arquivos do zoneamento"
    por_pagina = 20

    def get(self, request):
        servico = self.servico()
        return self.responder(servico, EnvioDeArquivoForm(primeiro=servico.primeiro()))

    def post(self, request):
        servico = self.servico()
        form = EnvioDeArquivoForm(
            request.POST, request.FILES, primeiro=servico.primeiro()
        )
        repetido = None
        if form.is_valid():
            dados = form.cleaned_data
            try:
                arquivo = ArquivoDeZoneamento.service.receber(
                    request.user,
                    dados["arquivo"],
                    dados["titulo"],
                    dados["data"],
                    dados.get("confirma", False),
                )
            except ArquivoRepetido as erro:
                form.somar(erro)
                repetido = servico.enderecos.pagina(erro.chave)
            except ValidationError as erro:
                form.somar(erro)
            else:
                return HttpResponseRedirect(servico.enderecos.pagina(arquivo.pk))
        return self.responder(servico, form, repetido, status=400)

    def responder(self, servico, form, repetido=None, status=200):
        paginador = Paginator(servico.arquivos(self.request.user), self.por_pagina)
        pagina = paginador.get_page(self.request.GET.get("page"))
        return responder_pagina(
            self.request,
            self.template,
            dados_layout(
                self.titulo,
                "zoneamento-arquivos",
                niveis=(),
                contexto=s_global.CONTEXTO_ADMINISTRACAO,
            ),
            {
                "form": form,
                "repetido": repetido,
                "primeiro": servico.primeiro(),
                "linhas": servico.linhas(pagina.object_list),
                "paginator": paginador,
                "page_obj": pagina,
                "is_paginated": pagina.has_other_pages(),
                "page_range": paginador.get_elided_page_range(pagina.number),
            },
            status=status,
        )


class ArquivoView(AcessoAosArquivos, PaginaV8View):
    """Um arquivo: a leitura, as mudanças e as publicações. A decisão é feita na ilha."""

    template = "v8/zoneamento/arquivo.html"

    def get(self, request, pk):
        servico = self.servico()
        arquivo = self.achar(servico, pk)
        return responder_pagina(
            request,
            self.template,
            dados_layout(
                arquivo.titulo,
                "zoneamento-arquivos",
                niveis=((ArquivosView.titulo, servico.enderecos.lista),),
                contexto=s_global.CONTEXTO_ADMINISTRACAO,
                objeto=arquivo,
            ),
            {
                **servico.pagina(request.user, arquivo),
                "props_revisao": {"dados": servico.para_a_ilha(request.user, arquivo)},
            },
        )


class AcaoNoArquivoView(AcessoAosArquivos, PaginaV8View):
    """As ações que não pedem o mapa, por formulário comum: ler de novo, descartar e
    desfazer. Terminam na página do arquivo."""

    http_method_names = ["post"]
    acao = ""
    feito = ""

    def post(self, request, pk):
        servico = self.servico()
        arquivo = self.achar(servico, pk)
        try:
            getattr(self, self.acao)(request, arquivo)
        except PermissionDenied:
            return self.responder_sem_permissao()
        except ValidationError as erro:
            messages.error(request, " ".join(erro.messages))
        else:
            messages.success(request, self.feito)
        return HttpResponseRedirect(servico.enderecos.pagina(arquivo.pk))

    def ler_de_novo(self, request, arquivo):
        arquivo.service.ler_de_novo(request.user, arquivo)
        if arquivo.situacao == arquivo.Situacao.EM_REVISAO:
            # era uma publicação interrompida
            self.feito = "O arquivo voltou à revisão, com as decisões que tinha."

    def corrigir(self, request, arquivo):
        try:
            data = parse_date(request.POST.get("data", ""))
        except ValueError:
            data = None
        if data is None:
            raise ValidationError("Informe a data do desenho.")
        arquivo.service.corrigir(
            request.user, arquivo, request.POST.get("titulo", ""), data
        )

    def descartar(self, request, arquivo):
        arquivo.service.descartar(request.user, arquivo)

    def desfazer(self, request, arquivo):
        """A publicação é a que a página mostrava, e tem de ser deste arquivo."""
        chaves = {str(p): p for p in arquivo.publicacoes.values_list("pk", flat=True)}
        chave = chaves.get(request.POST.get("publicacao", ""))
        if chave is None:
            raise ValidationError("Diga qual publicação desfazer.")
        PublicacaoDoZoneamento.service.pedir_volta(request.user, chave)


class OriginalView(AcessoAosArquivos, PaginaV8View):
    """O arquivo como a Prefeitura mandou, sempre para baixar (ZON-ATU-003 e 084)."""

    LOCAL_INTERNO = "/midiaprotegida/"

    def get(self, request, pk):
        arquivo = self.achar(self.servico(), pk)
        resposta = self.corpo(arquivo)
        resposta["Content-Type"] = "application/octet-stream"
        resposta["Content-Disposition"] = content_disposition_header(
            as_attachment=True, filename=arquivo.nome
        )
        resposta["X-Content-Type-Options"] = "nosniff"
        patch_cache_control(resposta, private=True, no_store=True)
        return resposta

    def corpo(self, arquivo):
        if not settings.DEBUG:
            resposta = HttpResponse()
            resposta["X-Accel-Redirect"] = f"{self.LOCAL_INTERNO}{arquivo.caminho}"
            return resposta
        try:
            return FileResponse(
                open(arquivo.service.cofre.local(arquivo.caminho), "rb")
            )
        except OSError as erro:
            raise Http404 from erro


@method_decorator(gzip_page, name="dispatch")
class RevisaoJsonView(AcessoAosArquivos, JsonV8View):
    http_method_names = ["get", "head"]

    def get(self, request, pk):
        servico = self.servico()
        return self.responder(servico.revisao(self.achar(servico, pk)))

    @classmethod
    def responder(cls, dados, status=200):
        resposta = JsonResponse(dados, status=status)
        patch_cache_control(resposta, private=True, no_store=True)
        return resposta


class SituacaoJsonView(AcessoAosArquivos, JsonV8View):
    """Só a situação, para a página acompanhar a tarefa (ZON-ATU-010)."""

    http_method_names = ["get", "head"]

    def get(self, request, pk):
        servico = self.servico()
        return RevisaoJsonView.responder(servico.situacao(self.achar(servico, pk)))


class AcaoJsonView(AcessoAosArquivos, JsonV8View):
    """Template Method das ações da ilha: lê o corpo, chama o serviço e devolve o andamento.
    A recusa do serviço sai em 400, com a mensagem."""

    http_method_names = ["post"]

    def post(self, request, pk):
        corpo = self.ler_corpo()
        if corpo is None:
            return JsonResponse(s_respostas.erro_corpo_invalido(), status=400)
        servico = self.servico()
        arquivo = self.achar(servico, pk)
        try:
            extra = self.agir(request.user, arquivo, corpo) or {}
        except PermissionDenied:
            return self.responder_sem_permissao()
        except ObjectDoesNotExist as erro:
            raise Http404 from erro
        except ValidationError as erro:
            return JsonResponse(s_respostas.erro_do_servico(erro), status=400)
        arquivo = self.achar(servico, pk)
        return RevisaoJsonView.responder(
            {**servico.situacao(arquivo), **servico.andamento(arquivo), **extra}
        )

    def agir(self, usuario, arquivo, corpo):
        raise NotImplementedError

    # o banco não guarda o caractere nulo nem metade de um par substituto
    FORA_DO_TEXTO = re.compile("[\x00\ud800-\udfff]")

    @classmethod
    def texto(cls, corpo, campo):
        valor = corpo.get(campo)
        if not isinstance(valor, str):
            return ""
        if cls.FORA_DO_TEXTO.search(valor):
            raise ValidationError("Há caracteres que não são aceitos no texto.")
        return valor

    @classmethod
    def chave(cls, corpo, campo):
        valor = corpo.get(campo)
        inteira = isinstance(valor, int) and not isinstance(valor, bool)
        return valor if inteira else None


class EscolhasJsonView(AcaoJsonView):
    """As camadas e os tipos que faltavam (ZON-ATU-011 a 013)."""

    def agir(self, usuario, arquivo, corpo):
        camadas, tipos = corpo.get("camadas", []), corpo.get("tipos", {})
        if not (
            isinstance(camadas, list)
            and all(isinstance(camada, str) for camada in camadas)
            and isinstance(tipos, dict)
            and all(tipo is None or isinstance(tipo, str) for tipo in tipos.values())
        ):
            raise ValidationError("As escolhas estão fora do formato.")
        arquivo.service.escolher(
            usuario, arquivo, camadas, tipos, corpo.get("confirma") is True
        )


class DecisaoJsonView(AcaoJsonView):
    def agir(self, usuario, arquivo, corpo):
        MudancaDoArquivo.service.decidir(
            usuario,
            arquivo.pk,
            self.chave(corpo, "mudanca"),
            self.texto(corpo, "decisao"),
            self.chave(corpo, "destino"),
            self.texto(corpo, "lei"),
        )


class GrupoJsonView(AcaoJsonView):
    def agir(self, usuario, arquivo, corpo):
        quantas = MudancaDoArquivo.service.decidir_grupo(
            usuario,
            arquivo.pk,
            self.texto(corpo, "de"),
            self.texto(corpo, "para"),
            self.texto(corpo, "decisao"),
            self.chave(corpo, "destino"),
            self.texto(corpo, "lei"),
        )
        return {"quantas": quantas}


class ZonaJsonView(AcaoJsonView):
    """Cria a zona que vai receber uma área (ZON-ATU-033)."""

    def agir(self, usuario, arquivo, corpo):
        zona = MudancaDoArquivo.service.criar_zona(
            usuario,
            arquivo.pk,
            self.texto(corpo, "tipo"),
            self.texto(corpo, "nome"),
            self.chave(corpo, "dispositivo"),
            self.texto(corpo, "citacao"),
        )
        return {"criada": zona.pk}


class PublicarJsonView(AcaoJsonView):
    def agir(self, usuario, arquivo, corpo):
        PublicacaoDoZoneamento.service.pedir(
            usuario, arquivo.pk, self.texto(corpo, "retrato")
        )
