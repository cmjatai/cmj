"""Serviço dos registros do migrador e geração do conteúdo
(docs/specs/cms/operacao-migrador.md, CMS-OPE-005 e 014)."""

from django.core.exceptions import ValidationError

from cmj.cms.services.s_acesso import RepositorioDeAcesso
from cmj.cms.services.s_base import ServicoDoCms


class ServicoDoRegistroDoMigrador(ServicoDoCms):
    """Os registros de execução e de divergência são do sistema: só o migrador os
    grava, em lote, sem passar por aqui. Nenhum usuário cria, altera ou exclui, com o
    cms em somente leitura ou não. A leitura é da estrutura."""

    MENSAGEM = "Os registros do migrador só são gravados pelo migrador."

    def __init__(self, estado=None, acesso=None):
        super().__init__(estado)
        self.acesso = acesso or RepositorioDeAcesso()

    def le(self, usuario):
        return self.acesso.le_estrutura(usuario, self.model)

    def visiveis(self, usuario, queryset):
        return queryset if self.le(usuario) else queryset.none()

    def pode(self, usuario, acao, obj=None):
        if acao in self.ACOES_DE_GRAVACAO:
            return False
        return self.le(usuario)

    def validar(self, usuario, obj, relacoes, criando):
        raise ValidationError(self.MENSAGEM)

    def excluir(self, usuario, obj):
        raise ValidationError(self.MENSAGEM)


class GeracaoDoConteudo:
    """Query Object: a geração atual do conteúdo, que entra na chave dos caches do cms.
    É a da execução mais recente do migrador; sem execução, zero."""

    def __init__(self, execucoes):
        self.execucoes = execucoes

    @classmethod
    def from_settings(cls):
        from cmj.cms.models import ExecucaoDoMigrador

        return cls(ExecucaoDoMigrador._base_manager)

    def atual(self):
        return (
            self.execucoes.order_by("-id").values_list("geracao", flat=True).first()
            or 0
        )
