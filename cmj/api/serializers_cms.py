"""Serializer das rotas geradas do cms (docs/specs/cms/api-acesso.md, CMS-API-040 a
043)."""

from cmj.api.serializers import CmjSerializerMixin
from cmj.cms.services.s_campos import CAMPOS_RESERVADOS


class CmsSerializerMixin(CmjSerializerMixin):
    """Retira, na classe do serializer, os campos reservados do model: assim o
    ``expand`` não os entrega, e filtro e ordenação gerados não existem para eles."""

    campos_reservados = CAMPOS_RESERVADOS

    def get_fields(self):
        fields = super().get_fields()
        model = self.model_do_serializer()
        if model is None:
            return fields
        for campo in self.campos_reservados.retirar(
            model,
            superusuario=self.usuario_e_superusuario(),
            lista=self.usuario_lista_o_model(),
        ):
            fields.pop(campo, None)
        return fields
