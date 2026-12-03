"""Rotas geradas do cms, /api/cms/<model>/ (docs/specs/cms/api-acesso.md).

Nenhum viewset é escrito à mão: a leitura de cada registro é a do serviço do model, e
nenhum model do cms é público na API.
"""

from django.apps.registry import apps

from autoapi.autoapi import ApiViewSetConstrutor

ApiViewSetConstrutor.build_class(
    [apps.get_app_config("cms")],
    SERIALIZER_MIXIN="cmj.api.serializers_cms.CmsSerializerMixin",
)
