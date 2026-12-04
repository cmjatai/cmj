"""Diário da coleta: o registro das execuções e dos resultados
(docs/specs/transferegov/coleta.md, TGV-COL-054, 060 a 062 e 064).

A execução nasce por ``bulk_create`` e é fechada por atualização de queryset; a limpeza
apaga sem os sinais globais.
"""

from datetime import timedelta

from django.utils import timezone

from cmj.transferegov.models import ExecucaoDaColeta, ResultadoDaColeta


class DiarioDaExecucao:
    """Repository das execuções e dos resultados."""

    Situacao = ResultadoDaColeta.Situacao
    Resultado = ExecucaoDaColeta.Resultado
    APLICADAS = (Situacao.COLETADA, Situacao.AUSENCIA_RETIDA)
    TAMANHO_DA_MENSAGEM = 250

    def __init__(self, retencao_em_dias, agora=timezone.now):
        self.retencao_em_dias = retencao_em_dias
        self.agora = agora

    def abrir(self, pedida_por):
        (execucao,) = ExecucaoDaColeta.objects.bulk_create(
            [ExecucaoDaColeta(inicio=self.agora(), pedida_por=pedida_por)]
        )
        return execucao

    def registrar(self, execucao, resultado):
        ResultadoDaColeta.objects.bulk_create(
            [
                ResultadoDaColeta(
                    execucao=execucao,
                    modulo=resultado.modulo,
                    municipio_id=resultado.municipio.ibge,
                    situacao=resultado.situacao,
                    data_da_fonte=resultado.data_da_fonte[:40],
                    consultas=resultado.consultas,
                    paginas=resultado.paginas,
                    chamadas=resultado.chamadas,
                    lidos=resultado.lidos,
                    novos=resultado.novos,
                    alterados=resultado.alterados,
                    ausentes=resultado.ausentes,
                    descartados=resultado.descartados,
                    repetidos=resultado.repetidos,
                    transferencias_criadas=resultado.transferencias_criadas,
                    transferencias_alteradas=resultado.transferencias_alteradas,
                    mensagem=resultado.mensagem[: self.TAMANHO_DA_MENSAGEM],
                )
            ]
        )

    def fechar(self, execucao, situacao, chamadas, mensagem=""):
        execucao.fim = self.agora()
        execucao.resultado = situacao
        execucao.chamadas = chamadas
        execucao.mensagem = mensagem[: self.TAMANHO_DA_MENSAGEM]
        ExecucaoDaColeta.objects.filter(pk=execucao.pk).update(
            fim=execucao.fim,
            resultado=situacao,
            chamadas=chamadas,
            mensagem=execucao.mensagem,
        )
        return execucao

    def ultima_data_aplicada(self, modulo, ibge):
        """A data da fonte da última aplicação da unidade (TGV-COL-062)."""
        return (
            ResultadoDaColeta.objects.filter(
                modulo=modulo, municipio_id=ibge, situacao__in=self.APLICADAS
            )
            .order_by("-execucao_id")
            .values_list("data_da_fonte", flat=True)
            .first()
        )

    def limpar(self):
        """Apaga a execução concluída em que nenhuma unidade foi lida, depois do prazo de
        retenção, com os resultados dela. Nunca a mais recente (TGV-COL-064)."""
        execucoes = ExecucaoDaColeta._base_manager
        mais_recente = execucoes.order_by("-id").values_list("pk", flat=True).first()
        lidas = ResultadoDaColeta._base_manager.exclude(
            situacao=self.Situacao.SEM_CARGA_NOVA
        ).values("execucao_id")
        antigas = list(
            execucoes.filter(
                resultado=self.Resultado.CONCLUIDA,
                fim__lt=self.agora() - timedelta(days=self.retencao_em_dias),
            )
            .exclude(pk=mais_recente)
            .exclude(pk__in=lidas)
            .values_list("pk", flat=True)
        )
        if antigas:
            resultados = ResultadoDaColeta._base_manager.filter(execucao_id__in=antigas)
            resultados._raw_delete(resultados.db)
            apagar = execucoes.filter(pk__in=antigas)
            apagar._raw_delete(apagar.db)
        return len(antigas)
