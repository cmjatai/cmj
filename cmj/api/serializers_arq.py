"""Serializers do arq, à parte porque o app é opcional (docs/specs/infra/perfis.md)."""

from django.urls.base import reverse
from rest_framework import serializers

from cmj.api.serializers import CmjSerializerMixin
from cmj.arq.models import ArqClasse, ArqDoc


class ArqClasseSerializer(CmjSerializerMixin):

    parents = serializers.SerializerMethodField()
    conta = serializers.SerializerMethodField()

    count_childs = serializers.SerializerMethodField()

    def get_parents(self, obj):
        return map(lambda x: {"id": x.id, "titulo": x.titulo}, obj.parents)

    def get_conta(self, obj):
        return obj.conta

    def get_count_childs(self, obj):
        return obj.childs.count()

    class Meta(CmjSerializerMixin.Meta):
        model = ArqClasse


class ArqDocSerializer(CmjSerializerMixin):

    def get_link_detail_backend(self, obj) -> str:
        try:
            return reverse(
                f"{self.Meta.model._meta.app_config.name}:{self.Meta.model._meta.model_name}_detail",
                kwargs={"classe_id": obj.classe_estrutural_id, "pk": obj.pk},
            )
        except:
            return ""

    class Meta(CmjSerializerMixin.Meta):
        model = ArqDoc
