from django.contrib.auth import get_user_model

from autobase.services import ServicoDoModel


class CmjServicoDoModel(ServicoDoModel):
    """Camada do projeto sobre o contrato do serviço do model
    (docs/specs/servico/contrato.md, SRV-CTR-014 e 015).

    É o serviço nulo dos geradores (``settings.AUTOBASE["GLOBAL_SERVICE"]``) e a base dos
    serviços dos models do projeto. Acrescenta a auditoria: ``owner`` e ``modifier`` são
    do servidor, e o valor que vier do cliente não vale.
    """

    CAMPOS_DE_AUDITORIA = ("owner", "modifier")

    def salvar(self, usuario, obj, relacoes, criando):
        self.preencher_auditoria(usuario, obj, criando)
        return super().salvar(usuario, obj, relacoes, criando)

    def preencher_auditoria(self, usuario, obj, criando):
        campos = self.campos_de_auditoria(obj)
        if "owner" in campos and not criando:
            # na alteração, o dono é o que está gravado
            obj.owner_id = (
                type(obj)
                ._base_manager.filter(pk=obj.pk)
                .values_list("owner_id", flat=True)
                .first()
            )
        if usuario is None or not usuario.is_authenticated:
            return
        if "owner" in campos and criando:
            obj.owner = usuario
        if "modifier" in campos:
            obj.modifier = usuario

    @classmethod
    def campos_de_auditoria(cls, obj):
        """``owner`` e ``modifier`` do model, quando apontam para o usuário."""
        modelo_de_usuario = get_user_model()
        return [
            campo.name
            for campo in obj._meta.concrete_fields
            if campo.name in cls.CAMPOS_DE_AUDITORIA
            and campo.related_model is modelo_de_usuario
        ]
