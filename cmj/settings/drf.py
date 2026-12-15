from .perfil import PERFIL
from .zenv import config

REST_FRAMEWORK = {
    "DEFAULT_PARSER_CLASSES": (
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
        "rest_framework.parsers.FileUploadParser",
    ),
    "DEFAULT_RENDERER_CLASSES": (
        "rest_framework.renderers.JSONRenderer",
        "autoapi.PDFRenderer",
        "autoapi.PngRenderer",
        "autoapi.JpgRenderer",
        "autoapi.JpegRenderer",
    ),
    "DEFAULT_CONTENT_NEGOTIATION_CLASS": "autoapi.AutoapiNegotiation",
    "DEFAULT_PERMISSION_CLASSES": ("sapl.api.permissions.SaplModelPermissions",),
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ),
    "DEFAULT_SCHEMA_CLASS": "sapl.api.schema.Schema",
    "DEFAULT_PAGINATION_CLASS": "sapl.api.pagination.StandardPagination",
    "DEFAULT_FILTER_BACKENDS": (
        "rest_framework.filters.SearchFilter",
        "django_filters.rest_framework.DjangoFilterBackend",
    ),
}

# TODO:
# rate limiting for API requests
# https://www.django-rest-framework.org/api-guide/throttling/


# "rest_framework.permissions.IsAuthenticated",

# Teto de itens de uma lista pedida com get_all=true por quem não tem a permissão
# list_ do model (docs/specs/api/paginacao-custo.md)
API_GET_ALL_MAX_ITEMS = config("API_GET_ALL_MAX_ITEMS", cast=int, default=2000)

AUTOAPI = {
    "DEFAULT_SERIALIZER_MODULE": ",".join(
        (
            "cmj.api.serializers",
            # o que vale neste servidor (docs/specs/infra/perfis.md)
            *(modulo.serializers for modulo in PERFIL.modulos_ativos),
            "sapl.api.serializers",
        )
    ),
    "DEFAULT_FILTER_MODULE": "cmj.api.forms,sapl.api.forms",
    "GLOBAL_SERIALIZER_MIXIN": "cmj.api.serializers.CmjSerializerMixin",
    "GLOBAL_FILTERSET_MIXIN": "cmj.api.forms.CmjFilterSetMixin",
}

# Contrato do serviço do model (docs/specs/servico/contrato.md): serviço nulo dos
# geradores (autoapi e autocrud) para model sem serviço próprio
AUTOBASE = {
    "GLOBAL_SERVICE": "cmj.core.services.s_model.CmjServicoDoModel",
}

# CRUD gerado (autocrud), só no v8 (docs/specs/crud/layout.md e telas-v8.md): o layout
# version 3 de cada model fica no arquivo dele, _templates/v8/yamls/<app>/<model>_layout.yaml.
# SERVER_FIELDS: campos que o servidor preenche (o ip de quem registrou e o search do
# CmjSearchMixin); nunca entram no detalhe, nos forms nem na tabela, só na busca.
# CRUD_TYPE: as telas do v8.
AUTOCRUD = {
    "LAYOUT_TEMPLATE": "yamls/{app_label}/{model_name}_layout.yaml",
    "SERVER_FIELDS": ("ip", "search"),
    "CRUD_TYPE": "cmj.v8.autocrud.V8CrudType",
    # busca textual padrão no search do CmjSearchMixin (cmj.mixins.BuscaTextual)
    "GLOBAL_FILTERSET_MIXIN": "cmj.core.forms.CmjAutoCrudFilterSet",
    # classe de entrada do design system do v8 nos campos dos forms e da busca
    "INPUT_CLASS": "v8-entrada",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "PortalCMJ API - docs",
    "DESCRIPTION": "API de dados abertos do PortalCMJ. Documentação dos modelos, seus atributos, filtros de busca e endpoint's de comunicação RestFULL.",
    "VERSION": "1.0.0",
}
