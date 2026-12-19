from django.apps.registry import apps
from django.db import transaction
from django.db.models import Max
from django.utils.text import slugify
from rest_framework.decorators import action
from rest_framework.exceptions import NotAuthenticated
from rest_framework.response import Response
from rest_framework.status import HTTP_201_CREATED, HTTP_409_CONFLICT

from autoapi.autoapi import (
    ApiViewSetConstrutor,
    customize,
    wrapper_queryset_response_for_drf_action,
)
from sapl.api.mixins import ResponseFileMixin
from sapl.api.permissions import SaplModelPermissions
from sapl.materia.models import (
    DocumentoAcessorio,
    MateriaLegislativa,
    Proposicao,
    TipoMateriaLegislativa,
    TipoProposicao,
    Tramitacao,
)
from sapl.materia.services.s_proposicao import VisibilidadeDaProposicao

ApiViewSetConstrutor.build_class([apps.get_app_config("materia")])


@customize(TipoProposicao)
class _TipoProposicaoViewset:

    @action(detail=False, methods=["GET"])
    def tipos_do_autor_contectado(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            raise NotAuthenticated()

        # quem não opera nenhum autor não tem tipo de proposição
        autor = request.user.autor_set.first()
        qs = self.get_queryset()
        qs = qs.filter(tipo_autores=autor.tipo) if autor else qs.none()

        if (
            qs.exists()
            and qs[0].tipo_conteudo_related._meta.model == TipoMateriaLegislativa
        ):
            qs = qs.order_by("tipomaterialegislativa_set__sequencia_regimental")
        self.queryset = qs
        return self.list(request, *args, **kwargs)


@customize(Proposicao)
class _ProposicaoViewSet(ResponseFileMixin):
    """
    list:
        Retorna as proposições que o usuário consulta

        * Operador de autor: as dos autores que opera
        * Protocolo: também as enviadas, as devolvidas e as incorporadas
        * Superusuário: todas
        * Anônimo e demais contas: só as incorporadas

    retrieve:
        Retorna uma proposição passada pelo 'id', com a mesma regra da lista

    partial_update:
        Altera os campos do formulário da proposição, por operador do autor e antes do
        envio. Criar e excluir é só pelas telas.

    """

    class ProposicaoPermission(SaplModelPermissions):
        def has_permission(self, request, view):
            if request.method == "GET":
                # o get_queryset decide o que cada um consulta
                return True
            return super().has_permission(request, view)

    permission_classes = (ProposicaoPermission,)

    def get_queryset(self):
        return VisibilidadeDaProposicao().visiveis(
            self.request.user, super().get_queryset()
        )

    def custom_filename(self, item):
        arcname = "{}-{}-{:03d}-proposicao-{}.{}".format(
            item.ano,
            slugify(item.autor),
            item.numero_proposicao,
            slugify(item.tipo),
            item.texto_original.path.split(".")[-1],
        )
        return arcname

    @action(detail=True)
    def texto_original(self, request, *args, **kwargs):
        return self.response_file(request, *args, **kwargs)

    def perform_update(self, serializer):
        inst = serializer.save()
        inst.save()


@customize(MateriaLegislativa)
class _MateriaLegislativaViewSet(ResponseFileMixin):

    def custom_filename(self, item):
        arcname = "{}-{:03d}-{}-{}.{}".format(
            item.ano,
            item.numero,
            slugify(item.tipo.sigla),
            slugify(item.tipo.descricao),
            item.texto_original.path.split(".")[-1],
        )
        return arcname

    @action(detail=True)
    def texto_original(self, request, *args, **kwargs):
        return self.response_file(request, *args, **kwargs)

    @staticmethod
    def _existe_materia(tipo, numero, ano):
        """Verifica unicidade (tipo, numero, ano) via código."""
        return MateriaLegislativa.objects.filter(
            tipo_id=tipo, numero=numero, ano=ano
        ).exists()

    def create(self, request, *args, **kwargs):
        data = dict(request.data)
        tipo = data.get("tipo", None)
        numero = data.get("numero", None)
        ano = data.get("ano", None)

        if tipo and not numero:
            # Número não fornecido pelo cliente: auto-gerar próximo disponível.
            # select_for_update() em get_proximo_numero previne race conditions.
            with transaction.atomic():
                numero_gerado, ano_gerado = MateriaLegislativa.get_proximo_numero(
                    tipo=tipo, ano=ano
                )
                data["numero"] = numero_gerado
                data["ano"] = ano_gerado

                serializer = self.get_serializer(data=data)
                serializer.is_valid(raise_exception=True)
                self.perform_create(serializer)
                headers = self.get_success_headers(serializer.data)
                return Response(
                    serializer.data, status=HTTP_201_CREATED, headers=headers
                )

        # Número fornecido pelo cliente (ou tipo ausente):
        # validar unicidade (tipo, numero, ano) via código antes de criar.
        if tipo and numero and ano:
            if self._existe_materia(tipo, numero, ano):
                return Response(
                    {
                        "numero": [
                            "O número %s já está em uso para este tipo/ano. "
                            'Remova o campo "numero" para auto-gerar o próximo disponível.'
                            % numero
                        ]
                    },
                    status=HTTP_409_CONFLICT,
                )

        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=HTTP_201_CREATED, headers=headers)

    @action(detail=True, methods=["GET"])
    def ultima_tramitacao(self, request, *args, **kwargs):

        materia = self.get_object()
        if not materia.tramitacao_set.exists():
            return Response({})

        ultima_tramitacao = materia.tramitacao_set.first()

        serializer_class = ApiViewSetConstrutor.get_viewset_for_model(
            Tramitacao
        ).serializer_class(ultima_tramitacao)

        return Response(serializer_class.data)

    @action(detail=True, methods=["GET"])
    def anexadas(self, request, *args, **kwargs):
        self.queryset = self.get_object().anexadas.materias_anexadas()
        return self.list(request, *args, **kwargs)

    @action(detail=True, methods=["GET"])
    def desanexadas(self, request, *args, **kwargs):
        self.queryset = self.get_object().anexadas.materias_desanexadas()
        return self.list(request, *args, **kwargs)

    def last_modified_func(self, request, *args, **kwargs):
        # além da auditoria, vale a data que a própria matéria guarda
        da_auditoria = super().last_modified_func(request, *args, **kwargs)

        materias = self.queryset
        if self.action == "retrieve":
            materias = materias.filter(pk=self.kwargs["pk"])
        da_materia = materias.aggregate(data=Max("data_ultima_atualizacao"))["data"]

        return max(filter(None, (da_auditoria, da_materia)), default=None)


@customize(TipoMateriaLegislativa)
class _TipoMateriaLegislativaViewSet:

    @action(detail=True, methods=["POST"])
    def change_position(self, request, *args, **kwargs):
        result = {"status": 200, "message": "OK"}
        d = request.data
        if "pos_ini" in d and "pos_fim" in d:
            if d["pos_ini"] != d["pos_fim"]:
                pk = kwargs["pk"]
                # valide d["pos_fim"]
                try:
                    d["pos_fim"] = int(d["pos_fim"])
                except (ValueError, TypeError):
                    return Response(
                        {"status": 400, "message": "Invalid pos_fim"}, status=400
                    )
                if d["pos_fim"] < 0:
                    return Response(
                        {"status": 400, "message": "Invalid pos_fim"}, status=400
                    )
                TipoMateriaLegislativa.objects.reposicione(pk, d["pos_fim"])

        return Response(result)


@customize(DocumentoAcessorio)
class _DocumentoAcessorioViewSet(ResponseFileMixin):

    @action(detail=True)
    def arquivo(self, request, *args, **kwargs):
        return self.response_file(request, *args, **kwargs)
