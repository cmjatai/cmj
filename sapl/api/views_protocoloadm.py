from django.apps.registry import apps
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied

from autoapi.autoapi import (
    ApiViewSetConstrutor,
    BusinessRulesNotImplementedMixin,
    customize,
    wrapper_queryset_response_for_drf_action,
)
from cmj.core.models import AreaTrabalho
from sapl.api.mixins import (
    ControlAccessFileForContainerMixin,
    RegistrosDaAreaDoOperadorMixin,
)
from sapl.api.permissions import ContainerPermission, SaplModelPermissions
from sapl.base.models import AppConfig
from sapl.protocoloadm.models import (
    Anexado,
    DocumentoAcessorioAdministrativo,
    DocumentoAdministrativo,
    GrupoTipoDocumentoAdministrativo,
    StatusTramitacaoAdministrativo,
    TipoDocumentoAdministrativo,
    TramitacaoAdministrativo,
)

ApiViewSetConstrutor.build_class([apps.get_app_config("protocoloadm")])


@customize(TipoDocumentoAdministrativo)
class _TipoDocumentoAdministrativoViewSet(
    BusinessRulesNotImplementedMixin, ControlAccessFileForContainerMixin
):
    container_field = "workspace__operadores"
    permission_classes = (ContainerPermission,)


@customize(GrupoTipoDocumentoAdministrativo)
class _GrupoTipoDocumentoAdministrativoViewSet(
    BusinessRulesNotImplementedMixin, ControlAccessFileForContainerMixin
):
    # PADM-GRP-010: só leitura, com a regra das áreas do tipo de documento
    container_field = "workspace__operadores"
    permission_classes = (ContainerPermission,)


@customize(DocumentoAdministrativo)
class _DocumentoAdministrativoViewSet(
    BusinessRulesNotImplementedMixin, ControlAccessFileForContainerMixin
):
    container_field = "workspace__operadores"
    permission_classes = (ContainerPermission,)

    def get_queryset(self):
        # PADM-ACS-042: o recorte é o ``visiveis`` do serviço do model, que o viewset
        # gerado já aplica; a regra por contêiner do mixin de arquivos não entra
        qs = super(ControlAccessFileForContainerMixin, self).get_queryset()
        if self.action == "texto_integral":

            pk = self.kwargs["pk"]
            if not self.link_share:
                d = qs.filter(pk=pk).first()
            else:

                qs = DocumentoAdministrativo.objects.filter(pk=pk)

                item = qs.first()

                if item and item.visibilidade != item.STATUS_DOC_ADM_PUBLICO:
                    raise PermissionDenied("Arquivo de Acesso restrito!")

                codigo = DocumentoAdministrativo.service.codigo_do_link()

                def check_hash_parent(d, hash):
                    if codigo.confere(hash, d.link_share):
                        return True
                    while d.documento_anexado_set.exists():
                        parents = d.documento_anexado_set.all()
                        for p in parents:
                            return check_hash_parent(p.documento_principal, hash)
                    return False

                if check_hash_parent(item, self.link_share):
                    return qs
                else:
                    raise PermissionDenied("HashCode de compartilhamento não confere!")

            if not d:
                qs_new = DocumentoAdministrativo.objects.filter(pk=pk)
                d = qs_new.first()

                if d and (d.materia or d.vinculodocadminmateria_set.exists()):
                    if d.workspace.tipo == AreaTrabalho.TIPO_PUBLICO:
                        return qs_new
                    elif d.workspace.tipo == AreaTrabalho.TIPO_PROCURADORIA:
                        # API-ARQ-024: o parecer da Procuradoria vinculado a
                        # matéria é público, como na página da matéria
                        # (docs/specs/api/arquivos.md)
                        return qs_new
        return qs

    @action(detail=True)
    def texto_integral(self, request, *args, **kwargs):
        self.link_share = request.GET.get("hash", "")
        return self.response_file(request, *args, **kwargs)


class RegistrosDoDocumentoAlcancadoMixin:
    """Viewset de model ligado ao documento administrativo: os registros são os dos
    documentos que o usuário alcança, pela regra única do serviço (PADM-ACS-042)."""

    caminho_do_documento = "documento"

    def get_queryset(self):
        qs = super(ControlAccessFileForContainerMixin, self).get_queryset()
        return DocumentoAdministrativo.service.visiveis_pelo_documento(
            self.request.user, qs, self.caminho_do_documento
        )


@customize(DocumentoAcessorioAdministrativo)
class _DocumentoAcessorioAdministrativoViewSet(
    BusinessRulesNotImplementedMixin,
    RegistrosDoDocumentoAlcancadoMixin,
    ControlAccessFileForContainerMixin,
):
    container_field = "documento__workspace__operadores"
    permission_classes = (ContainerPermission,)

    @action(detail=True)
    def arquivo(self, request, *args, **kwargs):
        return self.response_file(request, *args, **kwargs)


@customize(TramitacaoAdministrativo)
class _TramitacaoAdministrativoViewSet(
    BusinessRulesNotImplementedMixin,
    RegistrosDoDocumentoAlcancadoMixin,
    ControlAccessFileForContainerMixin,
):
    container_field = "documento__workspace__operadores"
    permission_classes = (ContainerPermission,)


@customize(Anexado)
class _AnexadoViewSet(
    BusinessRulesNotImplementedMixin,
    RegistrosDoDocumentoAlcancadoMixin,
    ControlAccessFileForContainerMixin,
):
    caminho_do_documento = "documento_principal"
    container_field = "documento_principal__workspace__operadores"
    permission_classes = (ContainerPermission,)


@customize(StatusTramitacaoAdministrativo)
class _StatusTramitacaoAdministrativoViewSet(RegistrosDaAreaDoOperadorMixin):
    pass
