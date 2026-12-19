"""Quem consulta e quem altera uma proposição fora das telas (docs/specs/api/acesso.md).

- ``VisibilidadeDaProposicao`` (Policy): as proposições que um usuário consulta.
- ``ServicoDaProposicao`` (serviço do model, contrato de docs/specs/servico/contrato.md):
  a API gerada o aplica em toda gravação.

Este módulo é importado pelo ``models.py`` do app: os models são alcançados por
``self.model`` e pelas relações, nunca por import direto.
"""

from django.core.exceptions import ValidationError
from django.db.models import Q

from cmj.core.services.s_model import CmjServicoDoModel


class VisibilidadeDaProposicao:
    """O operador consulta as proposições dos autores que opera; o protocolo, também as
    que já saíram do autor; o superusuário, todas; os demais, só as incorporadas
    (API-ACS-059).

    Fica fora do ``visiveis`` do serviço porque vale para a rota da proposição. A rota
    que lista as proposições públicas de um parlamentar tem regra própria (API-GER-042).
    """

    PROTOCOLO = "protocoloadm.list_protocolo"
    INCORPORADA = Q(data_recebimento__isnull=False, object_id__isnull=False)
    SAIU_DO_AUTOR = Q(data_envio__isnull=False) | Q(data_devolucao__isnull=False)

    def visiveis(self, usuario, queryset):
        if usuario is None or not usuario.is_authenticated:
            return queryset.filter(self.INCORPORADA)
        if usuario.is_superuser:
            return queryset

        filtro = self._do_operador(usuario) or self.INCORPORADA
        if usuario.has_perm(self.PROTOCOLO):
            filtro |= self.INCORPORADA | self.SAIU_DO_AUTOR
        return queryset.filter(filtro)

    @staticmethod
    def _do_operador(usuario):
        """``Q`` das proposições dos autores que o usuário opera, ou ``None`` se ele não
        opera nenhum. Com visibilidade restrita, as ainda não recebidas são só as que
        ele criou, como na lista das telas."""
        filtro = None
        for autor, restrita in usuario.operadorautor_set.values_list(
            "autor_id", "visibilidade_restrita"
        ):
            do_autor = Q(autor_id=autor)
            if restrita:
                do_autor &= Q(data_recebimento__isnull=False) | Q(user=usuario)
            filtro = do_autor if filtro is None else filtro | do_autor
        return filtro


class ServicoDaProposicao(CmjServicoDoModel):
    """Fora das telas, a proposição só é alterada: por operador do autor, antes do envio,
    e nos campos que o autor preenche (API-ACS-060 a 062)."""

    # criar numera a proposição e gera o código do documento, e isso está nas telas
    ACOES_SO_DAS_TELAS = ("create", "delete")
    # os campos do formulário da proposição; os demais são do sistema
    CAMPOS_DO_AUTOR = (
        "tipo",
        "descricao",
        "observacao",
        "texto_original",
        "materia_de_vinculo",
        "proposicao_vinculada",
        "numero_materia_futuro",
    )
    CAMPO_DO_SISTEMA = "Este campo é preenchido pelo sistema e não pode ser alterado."

    def pode(self, usuario, acao, obj=None):
        if acao in self.ACOES_SO_DAS_TELAS:
            return False
        if acao != "update" or obj is None:
            return True
        return self._em_elaboracao(obj) and self._opera_o_autor(usuario, obj)

    def validar(self, usuario, obj, relacoes, criando):
        if criando:
            raise ValidationError("A proposição é criada só pelas telas.")
        gravada = self.model._base_manager.get(pk=obj.pk)
        erros = {
            campo.name: self.CAMPO_DO_SISTEMA
            for campo in self.model._meta.concrete_fields
            if campo.name not in self.CAMPOS_DO_AUTOR
            and getattr(obj, campo.attname) != getattr(gravada, campo.attname)
        }
        if erros:
            raise ValidationError(erros)

    @staticmethod
    def _em_elaboracao(proposicao):
        return proposicao.data_envio is None and proposicao.data_recebimento is None

    @staticmethod
    def _opera_o_autor(usuario, proposicao):
        return (
            usuario.is_superuser
            or usuario.operadorautor_set.filter(autor_id=proposicao.autor_id).exists()
        )
