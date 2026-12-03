"""Base dos serviços do cms (docs/specs/cms/fundacao.md, CMS-FUN-030 a 032)."""

from django.core.exceptions import ValidationError

from cmj.cms.services.s_virada import EstadoDaVirada
from cmj.core.services.s_model import CmjServicoDoModel


class ServicoDoCms(CmjServicoDoModel):
    """Template Method sobre a camada de serviço do projeto.

    Aplica o estado da virada antes da regra de cada model: com o cms em somente leitura,
    nenhuma interface cria, altera ou exclui. O serviço de cada model sobrescreve os
    ganchos ``pode_no_model`` e ``validar_no_model``, e não ``pode`` nem ``validar``.

    ``proprio_do_cms`` marca o registro que não vem do sigad, como a trilha de rota: o
    estado de somente leitura não o alcança.
    """

    ACOES_DE_GRAVACAO = frozenset({"create", "update", "delete"})
    MENSAGEM_SOMENTE_LEITURA = (
        "O CMS está em somente leitura: o conteúdo é editado no portal atual."
    )
    proprio_do_cms = False

    def __init__(self, estado=None):
        self._estado = estado

    @property
    def estado(self):
        # Sem estado injetado, lê a configuração a cada pergunta: o serviço é criado na
        # declaração do model, antes de qualquer teste ou comando mudar as settings.
        return self._estado or EstadoDaVirada.from_settings()

    def gravacao_fechada(self):
        return not self.proprio_do_cms and self.estado.somente_leitura

    def pode(self, usuario, acao, obj=None):
        if acao in self.ACOES_DE_GRAVACAO and self.gravacao_fechada():
            return False
        return self.pode_no_model(usuario, acao, obj)

    def validar(self, usuario, obj, relacoes, criando):
        self.recusar_se_fechada()
        self.validar_no_model(usuario, obj, relacoes, criando)

    def excluir(self, usuario, obj):
        self.recusar_se_fechada()
        super().excluir(usuario, obj)

    def recusar_se_fechada(self):
        if self.gravacao_fechada():
            raise ValidationError(self.MENSAGEM_SOMENTE_LEITURA)

    def pode_no_model(self, usuario, acao, obj=None):
        """Regra do model para a ação. Padrão: permite."""
        return True

    def validar_no_model(self, usuario, obj, relacoes, criando):
        """Regra do model para a gravação. Padrão: não recusa nada."""
