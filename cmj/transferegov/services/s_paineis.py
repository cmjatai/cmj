"""Painéis do explorador (docs/specs/transferegov/paineis.md, TGV-PAI-002 a 007).

Os números saem por agregação no banco sobre a seleção filtrada, num número fixo de consultas;
o Vue só desenha. As leituras interpretativas do painel de origem ficam de fora (TGV-ROT-010).
"""

from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Count, F, Max, Sum

from cmj.transferegov.coleta.catalogo import Modulo
from cmj.transferegov.models import EmendaDaTransferencia, Transferencia

Situacao = Transferencia.Situacao


@dataclass(frozen=True)
class GrupoDeSituacao:
    """Value Object: um grupo de situações da evolução anual, com a cor do tema."""

    chave: str
    rotulo: str
    situacoes: tuple
    cor: str


class GruposDeSituacao:
    """Registry: os grupos da tabela "Grupos de situação da evolução" (TGV-PAI-005, D3 e
    D6)."""

    GRUPOS = (
        GrupoDeSituacao(
            "em_analise",
            "Em análise",
            (Situacao.CADASTRADA, Situacao.EM_ANALISE, Situacao.EM_COMPLEMENTACAO),
            "--cor-texto-suave",
        ),
        GrupoDeSituacao(
            "aprovada",
            "Aprovada",
            (Situacao.APROVADA, Situacao.ACEITA),
            "--cor-aviso",
        ),
        GrupoDeSituacao(
            "em_execucao",
            "Em execução",
            (
                Situacao.EM_EXECUCAO,
                Situacao.AGUARDANDO_CONTAS,
                Situacao.EM_PRESTACAO_CONTAS,
            ),
            "--cor-primaria",
        ),
        GrupoDeSituacao(
            "concluida", "Concluída", (Situacao.CONCLUIDA,), "--cor-sucesso"
        ),
        GrupoDeSituacao(
            "rejeitada",
            "Rejeitada ou cancelada",
            (Situacao.REJEITADA, Situacao.CANCELADA, Situacao.CONTAS_REJEITADAS),
            "--cor-perigo",
        ),
        GrupoDeSituacao("outra", "Outra", (Situacao.OUTRA,), "--cor-borda"),
    )
    APROVADOS = ("aprovada", "em_execucao", "concluida")
    DECIDIDOS = (*APROVADOS, "rejeitada")

    @classmethod
    def do(cls, situacao):
        for grupo in cls.GRUPOS:
            if situacao in grupo.situacoes:
                return grupo.chave
        return "outra"

    @classmethod
    def situacoes_de(cls, chaves):
        return [
            situacao
            for grupo in cls.GRUPOS
            if grupo.chave in chaves
            for situacao in grupo.situacoes
        ]


class Pareto:
    """Value Object: os maiores de uma lista ordenada, um "Outros" com a soma do resto e
    o percentual acumulado sobre o total (TGV-PAI-006, D4)."""

    LIMITE = 10

    def __init__(self, linhas, limite=LIMITE):
        self.linhas = [(rotulo, valor or Decimal(0)) for rotulo, valor in linhas]
        self.limite = limite

    def montar(self):
        total = sum((valor for _, valor in self.linhas), Decimal(0))
        maiores = self.linhas[: self.limite]
        resto = sum((valor for _, valor in self.linhas[self.limite :]), Decimal(0))
        if len(self.linhas) > self.limite:
            maiores = [*maiores, ("Outros", resto)]
        acumulado, percentuais = Decimal(0), []
        for _, valor in maiores:
            acumulado += valor
            percentuais.append(
                float((acumulado * 100 / total).quantize(Decimal("0.1")))
                if total
                else 0.0
            )
        return (
            [rotulo for rotulo, _ in maiores],
            [float(v) for _, v in maiores],
            percentuais,
        )


class PainelDasTransferencias:
    """Builder: os indicadores e os gráficos da tabela "Painéis" para uma seleção
    filtrada (TGV-PAI-003)."""

    def __init__(self, classificador, grupos=GruposDeSituacao):
        self.classificador = classificador
        self.grupos = grupos

    @classmethod
    def numero(cls, valor):
        return None if valor is None else float(valor)

    @classmethod
    def dinheiro(cls, valor):
        return None if valor is None else str(valor)

    def montar(self, filtradas, hoje):
        por_situacao = dict(
            filtradas.values_list("situacao").annotate(quantidade=Count("pk"))
        )
        return {
            "indicadores": self.indicadores(filtradas, por_situacao, hoje),
            "graficos": [
                self.evolucao(filtradas),
                self.por_modulo(filtradas),
                self.pareto_de_orgaos(filtradas),
                self.pareto_de_parlamentares(filtradas),
                self.execucao_por_ano(filtradas),
            ],
        }

    # Indicadores

    def taxa_de_aprovacao(self, por_situacao):
        """As aprovadas sobre as decididas (TGV-PAI-004, D7)."""
        por_grupo = {}
        for situacao, quantidade in por_situacao.items():
            grupo = self.grupos.do(situacao)
            por_grupo[grupo] = por_grupo.get(grupo, 0) + quantidade
        aprovadas = sum(por_grupo.get(g, 0) for g in self.grupos.APROVADOS)
        decididas = sum(por_grupo.get(g, 0) for g in self.grupos.DECIDIDOS)
        if not decididas:
            return None, por_grupo
        taxa = (Decimal(aprovadas) * 100 / Decimal(decididas)).quantize(Decimal("0.1"))
        return str(taxa), por_grupo

    def contas_atrasadas(self, filtradas, hoje):
        """As da seleção com a prestação de contas atrasada (TGV-PAI-007)."""
        candidatas = filtradas.filter(
            situacao__in=self.classificador.DEVEM_CONTAS,
            prazo_prestacao_contas__isnull=False,
        ).only("situacao", "vigencia_fim", "prazo_prestacao_contas", "data_envio")
        return sum(
            1
            for transferencia in candidatas
            if self.classificador.classificar(transferencia, hoje).nivel
            == "contas_atrasadas"
        )

    def indicadores(self, filtradas, por_situacao, hoje):
        """Quantidade e repasse ficam nos totais do explorador, acima das visões, e não
        se repetem aqui (D13)."""
        somas = filtradas.aggregate(
            empenhado=Sum("valor_empenhado"),
            desembolsado=Sum("valor_desembolsado"),
        )
        taxa, por_grupo = self.taxa_de_aprovacao(por_situacao)
        return [
            self.indicador(
                "taxa_de_aprovacao", "Taxa de aprovação", taxa, "percentual", True
            ),
            self.indicador(
                "em_execucao", "Em execução", por_grupo.get("em_execucao", 0)
            ),
            self.indicador(
                "empenhado", "Empenhado", self.dinheiro(somas["empenhado"]), "moeda"
            ),
            self.indicador(
                "desembolsado",
                "Desembolsado",
                self.dinheiro(somas["desembolsado"]),
                "moeda",
            ),
            self.indicador(
                "contas_atrasadas",
                "Prestação de contas atrasada",
                self.contas_atrasadas(filtradas, hoje),
                "quantidade",
                True,
            ),
        ]

    @classmethod
    def indicador(cls, chave, rotulo, valor, formato="quantidade", calculado=False):
        return {
            "chave": chave,
            "rotulo": rotulo,
            "valor": valor,
            "formato": formato,
            "calculado": calculado,
        }

    # Gráficos

    @classmethod
    def grafico(cls, chave, titulo, tipo, categorias, series, formato, **extra):
        secundario = extra.get("formato_secundario", "")
        return {
            "chave": chave,
            "titulo": titulo,
            "tipo": tipo,
            "categorias": categorias,
            "series": series,
            "formato": formato,
            "formato_secundario": secundario,
            "empilhado": extra.get("empilhado", False),
            "tabela": cls.tabela(categorias, series, formato, secundario),
        }

    @classmethod
    def tabela(cls, categorias, series, formato, secundario):
        """Os mesmos números em tabela, para a página sem JavaScript e como alternativa
        acessível ao gráfico (TGV-PAI-008, D5)."""
        formatos = [
            secundario if serie.get("eixo") == 1 and secundario else formato
            for serie in series
        ]
        return {
            "colunas": [serie["nome"] for serie in series],
            "linhas": [
                {
                    "categoria": categoria,
                    "valores": [
                        {
                            "valor": serie["valores"][indice],
                            "formato": formatos[posicao],
                        }
                        for posicao, serie in enumerate(series)
                    ],
                }
                for indice, categoria in enumerate(categorias)
            ],
        }

    def evolucao(self, filtradas):
        linhas = (
            filtradas.exclude(ano__isnull=True)
            .values_list("ano", "situacao")
            .annotate(quantidade=Count("pk"), repasse=Sum("valor_repasse"))
            .order_by("ano")
        )
        anos, contagem, repasse = [], {}, {}
        for ano, situacao, quantidade, valor in linhas:
            if ano not in anos:
                anos.append(ano)
            grupo = self.grupos.do(situacao)
            contagem[(ano, grupo)] = contagem.get((ano, grupo), 0) + quantidade
            repasse[ano] = repasse.get(ano, Decimal(0)) + (valor or Decimal(0))
        series = [
            {
                "nome": grupo.rotulo,
                "valores": [contagem.get((ano, grupo.chave), 0) for ano in anos],
                "cor": grupo.cor,
            }
            for grupo in self.grupos.GRUPOS
            if any(contagem.get((ano, grupo.chave)) for ano in anos)
        ]
        series.append(
            {
                "nome": "Repasse",
                "valores": [float(repasse[ano]) for ano in anos],
                "tipo": "linha",
                "eixo": 1,
                "cor": "--cor-texto",
            }
        )
        return self.grafico(
            "evolucao",
            "Evolução anual por situação e repasse",
            "barras",
            [str(ano) for ano in anos],
            series,
            "quantidade",
            formato_secundario="moeda",
            empilhado=True,
        )

    def por_modulo(self, filtradas):
        linhas = dict(
            filtradas.values_list("modulo").annotate(repasse=Sum("valor_repasse"))
        )
        modulos = [valor for valor in Modulo.values if valor in linhas]
        return self.grafico(
            "por_modulo",
            "Repasse por módulo",
            "rosca",
            [str(Modulo(valor).label) for valor in modulos],
            [
                {
                    "nome": "Repasse",
                    "valores": [float(linhas[valor] or 0) for valor in modulos],
                }
            ],
            "moeda",
        )

    def pareto(self, chave, titulo, linhas, nome):
        categorias, valores, acumulado = Pareto(linhas).montar()
        return self.grafico(
            chave,
            titulo,
            "barras",
            categorias,
            [
                {"nome": nome, "valores": valores},
                {
                    "nome": "Acumulado",
                    "valores": acumulado,
                    "tipo": "linha",
                    "eixo": 1,
                    "cor": "--cor-perigo",
                },
            ],
            "moeda",
            formato_secundario="percentual",
        )

    def pareto_de_orgaos(self, filtradas):
        linhas = (
            filtradas.exclude(orgao="")
            .values_list("orgao")
            .annotate(repasse=Sum("valor_repasse"))
            .order_by(F("repasse").desc(nulls_last=True), "orgao")
        )
        return self.pareto(
            "pareto_orgaos", "Pareto do repasse por órgão", list(linhas), "Repasse"
        )

    def pareto_de_parlamentares(self, filtradas):
        linhas = (
            EmendaDaTransferencia.objects.filter(
                transferencia__in=filtradas.values("pk")
            )
            .exclude(chave_do_parlamentar="")
            .values("chave_do_parlamentar")
            .annotate(rotulo=Max("parlamentar"), valor=Sum("valor"))
            .order_by(F("valor").desc(nulls_last=True), "chave_do_parlamentar")
        )
        return self.pareto(
            "pareto_parlamentares",
            "Pareto das emendas por autor",
            [(linha["rotulo"], linha["valor"]) for linha in linhas],
            "Emendas",
        )

    def execucao_por_ano(self, filtradas):
        linhas = list(
            filtradas.exclude(ano__isnull=True)
            .values_list("ano")
            .annotate(
                empenhado=Sum("valor_empenhado"),
                desembolsado=Sum("valor_desembolsado"),
                executado=Sum("valor_executado"),
            )
            .order_by("ano")
        )
        linhas = [linha for linha in linhas if any(v is not None for v in linha[1:])]
        series = [
            {
                "nome": nome,
                "valores": [float(linha[indice] or 0) for linha in linhas],
                "cor": cor,
            }
            for indice, nome, cor in (
                (1, "Empenhado", "--cor-primaria"),
                (2, "Desembolsado", "--cor-sucesso"),
                (3, "Executado declarado", "--cor-aviso"),
            )
        ]
        return self.grafico(
            "execucao_por_ano",
            "Execução financeira por ano",
            "barras",
            [str(linha[0]) for linha in linhas],
            series,
            "moeda",
        )
