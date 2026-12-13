import tempfile
from contextlib import contextmanager

from django.apps.registry import apps
from django.conf import settings
from django.db import transaction
from django.http.response import FileResponse
from django.utils.text import slugify
from rest_framework.decorators import action
from rest_framework.exceptions import (
    APIException,
    MethodNotAllowed,
    ValidationError,
)
from rest_framework.response import Response

from autoapi.autoapi import ApiViewSetConstrutor, customize
from cmj.api.serializers import (
    ArqClasseSerializer,
    ArqDocSerializer,
    DraftMidiaSerializer,
    DraftSerializer,
)
from cmj.arq import tasks
from cmj.arq.models import ArqClasse, ArqDoc, Draft, DraftMidia
from cmj.arq.services.s_conversao_pdfa import PedidosDeConversao
from cmj.arq.services.s_draft import DraftService
from cmj.arq.services.s_edicao_draft import EdicaoDoDraft, EdicaoRecusada
from cmj.arq.services.s_envio_draft import EnvioAoDraft
from cmj.arq.services.s_paginas_draft import (
    ExcluirPagina,
    GirarPagina,
    PadronizarEmA4,
    PaginasDoDraft,
    PedidoInvalido,
    ZipDoDraft,
)
from cmj.globalrules import GROUP_ARQ_OPERADOR
from cmj.settings.project import DEBUG
from sapl.api.mixins import ResponseFileMixin

ApiViewSetConstrutor.build_class(
    [apps.get_app_config("draft"), apps.get_app_config("arq")]
)


class Recusa(APIException):
    """A recusa de uma edição, com a mensagem. ``confirmar`` diz se o pedido pode ser
    repetido com ``confirma=1`` para prosseguir mesmo assim."""

    def __init__(self, recusa):
        self.status_code = recusa.codigo
        self.detail = {"message": str(recusa), "confirmar": recusa.confirmavel}


class EdicaoDeDraftMixin:
    """O que as actions do draft e da mídia têm em comum."""

    @contextmanager
    def recusa_na_resposta(self):
        try:
            yield
        except EdicaoRecusada as recusa:
            raise Recusa(recusa)

    @contextmanager
    def midias_para_editar(self, draft, *ids):
        with self.recusa_na_resposta():
            with EdicaoDoDraft(draft).abrir(*ids, confirma=self.confirma) as midias:
                yield midias

    @property
    def confirma(self):
        return self.request.query_params.get("confirma") == "1"

    def pedidos_de_conversao(self, draft, jobs):
        def enfileirar(ids, modo):
            argumentos = (
                DraftMidia._meta.app_label,
                DraftMidia._meta.model_name,
                "arquivo",
                ids,
                jobs,
                modo,
            )
            if not DEBUG or settings.FOLDER_DEBUG_CONTAINER == settings.PROJECT_DIR:
                tasks.task_ocrmypdf.apply_async(argumentos, countdown=5)
            else:
                # no host em dev não há fila: converte aqui, depois de agendar
                transaction.on_commit(lambda: tasks.task_ocrmypdf_function(*argumentos))

        return PedidosDeConversao(draft, enfileirar)


@customize(Draft)
class _Draft(EdicaoDeDraftMixin):
    serializer_class = DraftSerializer

    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self, *args, **kwargs):
        qs = super().get_queryset(*args, **kwargs)
        return DraftService.drafts_do_usuario(self.request.user, qs)

    @action(detail=True, methods=["POST"])
    def uploadfiles(self, request, *args, **kwargs):
        """O que falhou vem em ``falhas``; se nada entrou no draft, a resposta é 400. Em
        ``grandes``, as mídias com página bem maior que A4."""

        draft = self.get_object()
        resultado = EnvioAoDraft.from_settings().enviar(
            draft, request.FILES.getlist("arquivos")
        )
        if resultado.falhas and not resultado.midias:
            raise ValidationError(resultado.mensagens())

        serializer = self.get_serializer(draft)
        return Response(
            {
                **serializer.data,
                "falhas": resultado.mensagens(),
                "grandes": resultado.grandes,
            }
        )

    @action(detail=True, methods=["GET"])
    def zipfile(self, request, *args, **kwargs):

        draft = self.get_object()
        # o temporário é apagado quando a resposta termina de ser enviada
        tmp = tempfile.TemporaryFile()
        ZipDoDraft().gravar(draft, tmp)
        tmp.seek(0)

        response = FileResponse(
            tmp, filename=f"{slugify(draft.descricao or '') or draft.pk}.zip"
        )
        response["Content-Type"] = "application/zip"
        response["Cache-Control"] = "no-cache"
        ResponseFileMixin.log(self, request, response, _type=f"draft-{draft.pk}-zip")
        return response

    @action(detail=True, methods=["PATCH"])
    def unirmidias(self, request, *args, **kwargs):

        draft = self.get_object()

        if draft.draftmidia_set.count() > 1:
            with self.midias_para_editar(draft) as midias:
                PaginasDoDraft().unir(draft, midias, self.confirma)

        serializer = self.get_serializer(draft)
        return Response(serializer.data)

    @action(detail=True, methods=["PATCH"])
    def cancela_pdf2pdfa(self, request, *args, **kwargs):

        draft = self.get_object()

        self.pedidos_de_conversao(draft, jobs=0).cancelar()

        serializer = self.get_serializer(draft)
        return Response(serializer.data)

    @action(detail=True, methods=["PATCH"])
    def pdf2pdfa(self, request, *args, **kwargs):

        draft = self.get_object()

        operador = request.user.groups.filter(name=GROUP_ARQ_OPERADOR).exists()
        pedidos = self.pedidos_de_conversao(draft, jobs=8 if operador else 4)
        with self.recusa_na_resposta():
            pedidos.agendar_todas("pdf2pdfa_basica", self.confirma)

        serializer = self.get_serializer(draft)
        return Response(serializer.data)


@customize(DraftMidia)
class _DraftMidia(EdicaoDeDraftMixin, ResponseFileMixin):
    serializer_class = DraftMidiaSerializer

    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self, *args, **kwargs):
        qs = super().get_queryset(*args, **kwargs)
        return DraftService.midias_do_usuario(self.request.user, qs)

    # a mídia só é criada pelo envio e só muda pelas actions, que conferem o arquivo
    def create(self, request, *args, **kwargs):
        raise MethodNotAllowed(request.method)

    def update(self, request, *args, **kwargs):
        raise MethodNotAllowed(request.method)

    partial_update = update

    def perform_destroy(self, instance):
        # na mesma fila das edições: uma em andamento não traz a mídia de volta
        with self.recusa_na_resposta(), EdicaoDoDraft(instance.draft).travar():
            super().perform_destroy(instance)

    @action(detail=True)
    def arquivo(self, request, *args, **kwargs):
        return self.response_file(request, *args, **kwargs)

    @action(detail=True, methods=["PATCH"])
    def decompor(self, request, *args, **kwargs):
        """Devolve a última página criada."""
        midia = self.get_object()
        with self.midias_para_editar(midia.draft, midia.pk) as (midia,):
            *_, midia = PaginasDoDraft().decompor(midia)
        return Response(self.get_serializer(midia).data)

    def _editar(self, monta_comando):
        midia = self.get_object()
        with self.midias_para_editar(midia.draft, midia.pk) as (midia,):
            PaginasDoDraft().editar(midia, monta_comando())
        return Response(self.get_serializer(midia).data)

    def _inteiro(self, nome, padrao):
        try:
            return int(self.request.query_params.get(nome, padrao))
        except ValueError:
            raise PedidoInvalido(f"O parâmetro {nome} deve ser um número inteiro.")

    @action(detail=True, methods=["PATCH"])
    def rotate(self, request, *args, **kwargs):
        return self._editar(
            lambda: GirarPagina(self._inteiro("page", 1), self._inteiro("angulo", 90))
        )

    @action(detail=True, methods=["PATCH"])
    def delete_page(self, request, *args, **kwargs):
        return self._editar(lambda: ExcluirPagina(self._inteiro("page", "")))

    @action(detail=True, methods=["PATCH"])
    def padronizar_a4(self, request, *args, **kwargs):
        return self._editar(PadronizarEmA4)

    @action(detail=True, methods=["PATCH"])
    def pdf2pdfa_rapida(self, request, *args, **kwargs):
        return self.pdf2pdfa(request, task_name="pdf2pdfa_rapida", *args, **kwargs)

    @action(detail=True, methods=["PATCH"])
    def pdf2pdfa_basica(self, request, *args, **kwargs):
        return self.pdf2pdfa(request, task_name="pdf2pdfa_basica", *args, **kwargs)

    @action(detail=True, methods=["PATCH"])
    def pdf2pdfa_forcada(self, request, *args, **kwargs):
        return self.pdf2pdfa(request, task_name="pdf2pdfa_forcada", *args, **kwargs)

    @action(detail=True, methods=["PATCH"])
    def pdf2pdfa_compacta(self, request, *args, **kwargs):
        return self.pdf2pdfa(request, task_name="pdf2pdfa_compacta", *args, **kwargs)

    @action(detail=True, methods=["PATCH"])
    def pdf2pdfa(self, request, task_name="pdf2pdfa_basica", *args, **kwargs):
        dm = self.get_object()
        pedidos = self.pedidos_de_conversao(dm.draft, 16 if settings.DEBUG else 4)
        with self.recusa_na_resposta():
            pedidos.agendar(dm, task_name, self.confirma)

        dm.refresh_from_db()
        serializer = self.get_serializer(dm)
        return Response(serializer.data)


@customize(ArqClasse)
class _ArqClasse:
    serializer_class = ArqClasseSerializer

    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)


@customize(ArqDoc)
class _ArqDoc(ResponseFileMixin):
    serializer_class = ArqDocSerializer

    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)

    @action(detail=True)
    def arquivo(self, request, *args, **kwargs):
        return self.response_file(request, *args, **kwargs)
