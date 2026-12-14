from django.apps.registry import apps
from rest_framework.decorators import action

from autoapi.autoapi import ApiViewSetConstrutor, customize
from cmj.api.serializers_arq import ArqClasseSerializer, ArqDocSerializer
from cmj.arq.models import ArqClasse, ArqDoc
from sapl.api.mixins import ResponseFileMixin

ApiViewSetConstrutor.build_class([apps.get_app_config("arq")])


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
