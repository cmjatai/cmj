"""Diário das execuções do migrador (docs/specs/cms/operacao-migrador.md, CMS-OPE-010
a 015, 050 a 054 e 080 a 082).

Grava em lote, sem ``save()`` por registro: os sinais globais do projeto não agem
sobre os registros do migrador.
"""

from dataclasses import dataclass
from datetime import timedelta

from django.db.models import Count, Max
from django.utils import timezone

from cmj.cms.migrador.configuracao import ConfiguracaoDoMigrador
from cmj.cms.models import Divergencia, ExecucaoDoMigrador


@dataclass(frozen=True)
class Relatorio:
    """O que o command mostra com ``--relatorio``: só tipo, id e contagem."""

    execucoes: tuple
    divergencias_por_tipo: tuple
    divergencias: tuple
    geracao: int
    versao_em_vigor: int


class DiarioDeExecucao:
    """Repository dos registros de execução e de divergência."""

    PAPEL_PAGINA = "sigad.documento"
    TIPO_DE_FALHA = "falha"
    Resultado = ExecucaoDoMigrador.Resultado

    def __init__(self, configuracao, relogio=timezone.now):
        self.configuracao = configuracao
        self.relogio = relogio

    @classmethod
    def from_settings(cls):
        return cls(ConfiguracaoDoMigrador.from_settings())

    # --- leitura -------------------------------------------------------------------

    def versao_em_vigor(self):
        """A maior versão do transformador entre as execuções registradas."""
        return (
            ExecucaoDoMigrador._base_manager.aggregate(
                maior=Max("versao_do_transformador")
            )["maior"]
            or 0
        )

    def geracao(self):
        return (
            ExecucaoDoMigrador._base_manager.order_by("-id")
            .values_list("geracao", flat=True)
            .first()
            or 0
        )

    def falharam(self):
        """Ids de origem das páginas que falharam na última vez em que foram vistas."""
        return set(
            Divergencia._base_manager.filter(
                tipo=self.TIPO_DE_FALHA, origem_papel=self.PAPEL_PAGINA
            ).values_list("origem_id", flat=True)
        )

    def relatorio(self, quantas=10):
        divergencias = Divergencia._base_manager.all()
        return Relatorio(
            execucoes=tuple(ExecucaoDoMigrador._base_manager.order_by("-id")[:quantas]),
            divergencias_por_tipo=tuple(
                divergencias.values_list("tipo")
                .annotate(quantas=Count("id"))
                .order_by("tipo")
            ),
            divergencias=tuple(
                divergencias.order_by("tipo", "origem_papel", "origem_id").values_list(
                    "tipo", "origem_papel", "origem_id", "frase"
                )
            ),
            geracao=self.geracao(),
            versao_em_vigor=self.versao_em_vigor(),
        )

    # --- gravação ------------------------------------------------------------------

    def registrar(self, inicio, pedido, versao, resultado, numeros=None):
        """Grava o registro de uma execução. ``numeros`` é o resultado da cópia; sem
        ele, as contagens ficam em zero. A geração avança só quando a execução gravou
        ou excluiu conteúdo (CMS-OPE-013)."""
        gravou = bool(numeros and numeros.gravacoes)
        execucao = ExecucaoDoMigrador(
            inicio=inicio,
            fim=self.relogio(),
            pedido_por=pedido.pedido_por,
            versao_do_transformador=versao,
            resultado=resultado,
            geracao=self.geracao() + (1 if gravou else 0),
        )
        if numeros is not None:
            execucao.lidos = numeros.lidos
            execucao.candidatos = numeros.candidatos
            execucao.gravados = numeros.gravados
            execucao.excluidos = numeros.excluidos
            execucao.falhas = numeros.falhas
            execucao.pendentes = numeros.pendentes
            execucao.exclusao_retida = numeros.exclusao_retida
        ExecucaoDoMigrador._base_manager.bulk_create([execucao])
        return execucao

    def registrar_falha(self, inicio, pedido, versao, erro):
        """A execução que falhou por inteiro: o conteúdo já foi desfeito, e do erro
        fica só o nome da classe (CMS-OPE-011)."""
        execucao = ExecucaoDoMigrador(
            inicio=inicio,
            fim=self.relogio(),
            pedido_por=pedido.pedido_por,
            versao_do_transformador=versao,
            resultado=self.Resultado.FALHOU,
            erro=type(erro).__name__[:120],
            geracao=self.geracao(),
        )
        ExecucaoDoMigrador._base_manager.bulk_create([execucao])
        return execucao

    def conciliar(self, execucao, relator, pedido, paginas_presentes):
        """Grava as divergências vistas e apaga as que deixaram de existir. A de raiz
        que a execução não examinou fica como está."""
        vistas = {
            (d.tipo, d.origem_papel, d.origem_id): d for d in relator.divergencias
        }
        gravadas = {
            (g.tipo, g.origem_papel, g.origem_id): g
            for g in Divergencia._base_manager.all()
        }
        novas, revistas = [], []
        for chave, vista in vistas.items():
            gravada = gravadas.get(chave)
            if gravada is None:
                gravada = Divergencia(
                    tipo=vista.tipo,
                    origem_papel=vista.origem_papel,
                    origem_id=vista.origem_id,
                )
                novas.append(gravada)
            else:
                revistas.append(gravada)
            gravada.frase = vista.frase[:250]
            gravada.raiz_papel = vista.raiz_papel
            gravada.raiz_id = vista.raiz_id
            gravada.execucao = execucao
        Divergencia._base_manager.bulk_create(novas)
        Divergencia._base_manager.bulk_update(
            revistas, ["frase", "raiz_papel", "raiz_id", "execucao"]
        )
        sumiram = [
            gravada.pk
            for chave, gravada in gravadas.items()
            if chave not in vistas
            and self._sumiu(gravada, relator, pedido, paginas_presentes)
        ]
        if sumiram:
            apagar = Divergencia._base_manager.filter(pk__in=sumiram)
            apagar._raw_delete(apagar.db)

    def _sumiu(self, gravada, relator, pedido, paginas_presentes):
        if (gravada.raiz_papel, gravada.raiz_id) in relator.examinadas:
            return True
        if gravada.raiz_papel and gravada.raiz_papel in relator.papeis_inteiros:
            return True
        if pedido.com_recorte:
            return False
        if gravada.raiz_id is None:
            # divergência geral: recalculada por inteiro na execução sem recorte
            return True
        return (
            gravada.raiz_papel == self.PAPEL_PAGINA
            and gravada.raiz_id not in paginas_presentes
        )

    def limpar(self):
        """Apaga a execução antiga que não fez nada. Nunca a mais recente, nem a mais
        recente da maior versão, nem a que uma divergência aponta (CMS-OPE-080 e 081).
        """
        execucoes = ExecucaoDoMigrador._base_manager
        ficam = set(execucoes.order_by("-id").values_list("pk", flat=True)[:1])
        ficam |= set(
            execucoes.order_by("-versao_do_transformador", "-id").values_list(
                "pk", flat=True
            )[:1]
        )
        ficam |= set(
            Divergencia._base_manager.values_list("execucao_id", flat=True).distinct()
        )
        antigas = list(
            execucoes.filter(
                fim__lt=self.relogio()
                - timedelta(days=self.configuracao.retencao_em_dias),
                resultado__in=(self.Resultado.CONCLUIDA, self.Resultado.VERSAO_ANTIGA),
                gravados=0,
                excluidos=0,
                falhas=0,
                exclusao_retida=False,
            )
            .exclude(pk__in=ficam)
            .values_list("pk", flat=True)
        )
        if antigas:
            apagar = execucoes.filter(pk__in=antigas)
            apagar._raw_delete(apagar.db)
        return len(antigas)
