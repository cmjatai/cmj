"""As linhas do ``--relatorio`` (docs/specs/transferegov/coleta.md, TGV-COL-070, D6).

Nenhum conteúdo da fonte entra no relatório: só contagens, situações e mensagens da
execução (TGV-COL-102).
"""

from django.db.models import Count, Q

from cmj.transferegov.models import (
    Captura,
    ExecucaoDaColeta,
    Transferencia,
    VersaoDaCaptura,
)
from cmj.transferegov.unificado.situacao import MapaDeSituacaoDoInstrumento


class RelatorioDaColeta:
    """Builder: as últimas execuções, com o resultado de cada unidade, e as capturas
    presentes, ausentes e as versões por fonte e município."""

    EXECUCOES = 10

    def __init__(self, execucoes=EXECUCOES, mapa_do_instrumento=None):
        self.execucoes = execucoes
        self.mapa_do_instrumento = (
            mapa_do_instrumento or MapaDeSituacaoDoInstrumento.padrao()
        )

    def linhas(self):
        return [
            *self.linhas_das_execucoes(),
            "",
            *self.linhas_das_capturas(),
            "",
            *self.linhas_das_transferencias(),
            "",
            *self.linhas_das_situacoes_sem_mapa(),
            "",
            *self.linhas_das_situacoes_do_instrumento_sem_mapa(),
        ]

    def linhas_das_execucoes(self):
        linhas = [f"Últimas {self.execucoes} execuções:"]
        execucoes = ExecucaoDaColeta.objects.prefetch_related("resultados")[
            : self.execucoes
        ]
        if not execucoes:
            linhas.append("  nenhuma")
        for execucao in execucoes:
            fim = f"{execucao.fim:%d/%m/%Y %H:%M:%S}" if execucao.fim else "-"
            linhas.append(
                f"  #{execucao.pk} {execucao.inicio:%d/%m/%Y %H:%M:%S} a {fim} "
                f"({execucao.pedida_por}) {execucao.resultado}, "
                f"{execucao.chamadas} chamadas"
                + (f": {execucao.mensagem}" if execucao.mensagem else "")
            )
            for resultado in execucao.resultados.all():
                linhas.append(
                    f"    {resultado.modulo} {resultado.municipio_id}: "
                    f"{resultado.situacao}, fonte de {resultado.data_da_fonte or '-'}, "
                    f"{resultado.lidos} lidos, {resultado.novos} novos, "
                    f"{resultado.alterados} alterados, {resultado.ausentes} ausentes, "
                    f"{resultado.descartados} descartados, "
                    f"{resultado.repetidos} repetidos, "
                    f"{resultado.transferencias_criadas} transferências criadas, "
                    f"{resultado.transferencias_alteradas} refeitas, "
                    f"{resultado.chamadas} chamadas"
                    + (f": {resultado.mensagem}" if resultado.mensagem else "")
                )
        return linhas

    def linhas_das_capturas(self):
        linhas = ["Capturas por fonte e município:"]
        contagens = (
            Captura.objects.values("fonte", "municipio_id")
            .annotate(
                presentes=Count("pk", filter=Q(ausente_desde__isnull=True)),
                ausentes=Count("pk", filter=Q(ausente_desde__isnull=False)),
            )
            .order_by("fonte", "municipio_id")
        )
        versoes = {
            (linha["captura__fonte"], linha["captura__municipio_id"]): linha["total"]
            for linha in VersaoDaCaptura.objects.values(
                "captura__fonte", "captura__municipio_id"
            ).annotate(total=Count("pk"))
        }
        if not contagens:
            linhas.append("  nenhuma")
        for linha in contagens:
            chave = (linha["fonte"], linha["municipio_id"])
            linhas.append(
                f"  {linha['fonte']} {linha['municipio_id']}: "
                f"{linha['presentes']} presentes, {linha['ausentes']} ausentes, "
                f"{versoes.get(chave, 0)} versões"
            )
        return linhas

    def linhas_das_transferencias(self):
        linhas = ["Transferências por módulo e município:"]
        contagens = (
            Transferencia.objects.values("modulo", "municipio_id")
            .annotate(
                total=Count("pk"),
                ausentes=Count("pk", filter=Q(ausente_desde__isnull=False)),
            )
            .order_by("modulo", "municipio_id")
        )
        if not contagens:
            linhas.append("  nenhuma")
        for linha in contagens:
            linhas.append(
                f"  {linha['modulo']} {linha['municipio_id']}: {linha['total']} "
                f"transferências, {linha['ausentes']} ausentes"
            )
        return linhas

    def linhas_das_situacoes_sem_mapa(self):
        """Os textos de situação que o mapa não conhece
        (docs/specs/transferegov/registro-unificado.md, TGV-UNI-021)."""
        linhas = ["Situações sem mapa:"]
        textos = (
            Transferencia.objects.filter(situacao=Transferencia.Situacao.OUTRA)
            .values("modulo", "situacao_na_fonte")
            .annotate(total=Count("pk"))
            .order_by("modulo", "situacao_na_fonte")
        )
        if not textos:
            linhas.append("  nenhuma")
        for linha in textos:
            linhas.append(
                f"  {linha['modulo']}: \"{linha['situacao_na_fonte']}\" "
                f"({linha['total']})"
            )
        return linhas

    def linhas_das_situacoes_do_instrumento_sem_mapa(self):
        """Os textos de situação do instrumento que o mapa não conhece, nos módulos que
        têm o instrumento no mapa (docs/specs/transferegov/instrumento.md,
        TGV-INS-022)."""
        linhas = ["Situações do instrumento sem mapa:"]
        textos = (
            Transferencia.objects.exclude(situacao_do_instrumento="")
            .values("modulo", "situacao_do_instrumento")
            .annotate(total=Count("pk"))
            .order_by("modulo", "situacao_do_instrumento")
        )
        sem_mapa = [
            linha
            for linha in textos
            if self.mapa_do_instrumento.tem_mapa(linha["modulo"])
            and not self.mapa_do_instrumento.conhece(
                linha["modulo"], linha["situacao_do_instrumento"]
            )
        ]
        if not sem_mapa:
            linhas.append("  nenhuma")
        for linha in sem_mapa:
            linhas.append(
                f"  {linha['modulo']}: \"{linha['situacao_do_instrumento']}\" "
                f"({linha['total']})"
            )
        return linhas
