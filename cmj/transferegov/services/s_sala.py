"""Sala de situação do transferegov (docs/specs/transferegov/sala-de-situacao.md,
TGV-SAL-001 a 009 e 060 a 063).

A tela em tela cheia, inspirada no painel do especialista, com as ideias dele e os cálculos
do portal: as situações normalizadas e os prazos do classificador (D3). Cada aba pede o JSON
da sala com o nome dela; o JSON traz sempre o comum do explorador (filtros, facetas, totais,
fonte e período), o cabeçalho e os alertas, e os dados da aba pedida, num número fixo de
consultas (TGV-SAL-063).
"""

import statistics
from dataclasses import dataclass

from django.contrib.postgres.aggregates import ArrayAgg
from django.db.models import Count, F, Max, Min, Q, Sum
from django.db.models.functions import TruncMonth

from cmj.transferegov.coleta.catalogo import Modulo
from cmj.transferegov.models import EmendaDaTransferencia, LancamentoDaTransferencia
from cmj.transferegov.services.s_diagnostico import (
    AchadosDoDiagnostico,
    CartaDeControleP,
    CausasDeRejeicao,
    DiagnosticoDaSala,
)
from cmj.transferegov.services.s_paineis import (
    GruposDeSituacao,
    PainelDasTransferencias,
)
from cmj.transferegov.services.s_programas_abertos import (
    FiltrosDosProgramas,
    ServicoDeProgramasAbertos,
)
from cmj.transferegov.services.s_recortes import RecortesDaSelecao
from cmj.transferegov.services.s_telas import ServicoDasTelas


class AbaDaSala:
    """Registry das abas da tabela "Abas" (D1)."""

    VISAO_GERAL = "visao-geral"
    CARTEIRA = "carteira"
    LINHA_DO_TEMPO = "linha-do-tempo"
    CONCENTRACAO = "concentracao"
    DIAGNOSTICO = "diagnostico"
    EMENDAS = "emendas"
    EXECUCAO = "execucao"
    OPORTUNIDADES = "oportunidades"
    ROTULOS = {
        VISAO_GERAL: "Visão geral",
        CARTEIRA: "Carteira",
        LINHA_DO_TEMPO: "Linha do tempo",
        CONCENTRACAO: "Concentração",
        DIAGNOSTICO: "Diagnóstico",
        EMENDAS: "Emendas",
        EXECUCAO: "Execução",
        OPORTUNIDADES: "Oportunidades",
    }

    @classmethod
    def do_get(cls, get):
        valor = str(get.get("aba") or "").strip()
        return valor if valor in cls.ROTULOS else cls.VISAO_GERAL

    @classmethod
    def opcoes(cls):
        return [
            {"valor": valor, "rotulo": rotulo} for valor, rotulo in cls.ROTULOS.items()
        ]


class Valor:
    """Converte somas do banco para o JSON: dinheiro como texto decimal, como no resto do
    explorador."""

    @classmethod
    def dinheiro(cls, valor):
        return None if valor is None else f"{valor:.2f}"

    @classmethod
    def numero(cls, valor):
        return float(valor or 0)


class AlertasDaSala:
    """Builder: os alertas da tabela "Alertas" (TGV-SAL-008, D6), numa passada do
    classificador sobre a seleção, e os programas abertos que encerram em até 7 dias."""

    TIPOS = (
        (RecortesDaSelecao.VENCIDAS, False),
        (RecortesDaSelecao.A_VENCER, False),
        (RecortesDaSelecao.ANALISE_PARADA, True),
        (RecortesDaSelecao.CONTAS_ATRASADAS, True),
    )
    LIMITE = 10
    PROGRAMAS = "programas_encerrando"
    PROGRAMA_ENCERRANDO_EM_DIAS = 7
    CAMPOS = (*RecortesDaSelecao.CAMPOS_DO_PRAZO[1:], "numero", "recebedor", "objeto")

    def __init__(self, classificador):
        self.classificador = classificador

    def prazos(self, filtradas, hoje):
        return [
            (transferencia, self.classificador.classificar(transferencia, hoje))
            for transferencia in filtradas.only(*self.CAMPOS)
        ]

    def montar(self, prazos, oportunidades):
        tipos = []
        for recorte, maior_primeiro in self.TIPOS:
            achados = [(t, p) for t, p in prazos if p.nivel == recorte.nivel]
            achados.sort(key=self.ordem_maior if maior_primeiro else self.ordem_menor)
            tipos.append(
                {
                    "chave": recorte.chave,
                    "rotulo": recorte.rotulo,
                    "quantidade": len(achados),
                    "recorte": recorte.chave,
                    "itens": [self.item(t, p) for t, p in achados[: self.LIMITE]],
                }
            )
        encerrando = [
            linha
            for linha in oportunidades
            if linha["situacao"] == "aberta"
            and linha["prazo"]["dias"] <= self.PROGRAMA_ENCERRANDO_EM_DIAS
        ]
        tipos.append(
            {
                "chave": self.PROGRAMAS,
                "rotulo": "Programa aberto encerrando",
                "quantidade": len(encerrando),
                "recorte": "",
                "itens": encerrando[: self.LIMITE],
            }
        )
        return {
            "total": sum(tipo["quantidade"] for tipo in tipos),
            "tipos": tipos,
            "contas_atrasadas": next(
                tipo["quantidade"]
                for tipo in tipos
                if tipo["chave"] == RecortesDaSelecao.CONTAS_ATRASADAS.chave
            ),
        }

    @classmethod
    def ordem_menor(cls, par):
        return (par[1].dias or 0, par[0].pk)

    @classmethod
    def ordem_maior(cls, par):
        return (-(par[1].dias or 0), par[0].pk)

    @classmethod
    def item(cls, transferencia, prazo):
        return {
            "id": transferencia.pk,
            "numero": transferencia.numero,
            "recebedor": transferencia.recebedor,
            "prazo": prazo.como_dict(),
        }


class IndicadoresDaSala:
    """Builder: os indicadores da visão geral (TGV-SAL-004, D4), numa agregação condicional
    e na soma das emendas; cada um traz o recorte que abre a carteira."""

    def __init__(self, recortes, painel):
        self.recortes = recortes
        self.painel = painel

    def montar(self, filtradas, hoje, contas_atrasadas):
        aprovadas = self.recortes.aprovadas()
        somas = filtradas.aggregate(
            repasse_aprovado=Sum("valor_repasse", filter=aprovadas),
            ativas=Count("pk", filter=self.recortes.ativas()),
            em_jogo=Sum("valor_repasse", filter=self.recortes.em_jogo(hoje)),
            empenhado=Sum("valor_empenhado"),
            desembolsado=Sum("valor_desembolsado"),
        )
        emendas = EmendaDaTransferencia.objects.filter(
            transferencia__in=filtradas.values("pk")
        ).aggregate(total=Sum("valor"))["total"]
        por_situacao = dict(
            filtradas.values_list("situacao").annotate(quantidade=Count("pk"))
        )
        taxa, _ = self.painel.taxa_de_aprovacao(por_situacao)
        return [
            self.indicador(
                "repasse_aprovado",
                "Repasse aprovado",
                Valor.dinheiro(somas["repasse_aprovado"]),
                "moeda",
                recorte=RecortesDaSelecao.APROVADAS.chave,
            ),
            self.indicador(
                "taxa_de_aprovacao", "Taxa de aprovação", taxa, "percentual", True
            ),
            self.indicador(
                "ativas",
                "Propostas em análise",
                somas["ativas"],
                recorte=RecortesDaSelecao.ATIVAS.chave,
            ),
            self.indicador(
                "em_jogo",
                "Valor em jogo",
                Valor.dinheiro(somas["em_jogo"]),
                "moeda",
                True,
                RecortesDaSelecao.EM_JOGO.chave,
            ),
            self.indicador(
                "emendas",
                "Valor das emendas",
                Valor.dinheiro(emendas),
                "moeda",
                recorte=RecortesDaSelecao.COM_EMENDA.chave,
            ),
            self.indicador(
                "empenhado", "Empenhado", Valor.dinheiro(somas["empenhado"]), "moeda"
            ),
            self.indicador(
                "desembolsado",
                "Desembolsado",
                Valor.dinheiro(somas["desembolsado"]),
                "moeda",
            ),
            self.indicador(
                "contas_atrasadas",
                "Prestação de contas atrasada",
                contas_atrasadas,
                calculado=True,
                recorte=RecortesDaSelecao.CONTAS_ATRASADAS.chave,
            ),
        ]

    @classmethod
    def indicador(
        cls, chave, rotulo, valor, formato="quantidade", calculado=False, recorte=""
    ):
        return {
            "chave": chave,
            "rotulo": rotulo,
            "valor": valor,
            "formato": formato,
            "calculado": calculado,
            "recorte": recorte,
        }


@dataclass(frozen=True)
class EtapaDoFunil:
    """Value Object: uma etapa do funil e a condição de quem chegou a ela."""

    chave: str
    rotulo: str


class FunilDaSala:
    """Builder: as transferências que chegaram a cada etapa e o tempo mediano entre as
    etapas, pelas datas registradas (TGV-SAL-005)."""

    ETAPAS = (
        EtapaDoFunil("cadastradas", "Cadastradas"),
        EtapaDoFunil("decididas", "Decididas"),
        EtapaDoFunil("aprovadas", "Aprovadas"),
        EtapaDoFunil("celebradas", "Celebradas"),
        EtapaDoFunil("executadas", "Em execução ou concluídas"),
    )
    TEMPOS = (
        ("Envio até a decisão", "data_envio", "data_resultado"),
        ("Decisão até a assinatura", "data_resultado", "data_assinatura"),
        ("Assinatura até o início da vigência", "data_assinatura", "vigencia_inicio"),
    )

    def __init__(self, grupos=GruposDeSituacao):
        self.grupos = grupos

    def condicoes(self):
        executadas = Q(
            situacao__in=self.grupos.situacoes_de(("em_execucao", "concluida"))
        )
        return {
            "cadastradas": Q(),
            "decididas": Q(
                situacao__in=self.grupos.situacoes_de(self.grupos.DECIDIDOS)
            ),
            "aprovadas": Q(
                situacao__in=self.grupos.situacoes_de(self.grupos.APROVADOS)
            ),
            "celebradas": Q(data_assinatura__isnull=False) | executadas,
            "executadas": executadas,
        }

    def montar(self, filtradas):
        condicoes = self.condicoes()
        contagens = filtradas.aggregate(
            **{
                chave: Count("pk", filter=condicao)
                for chave, condicao in condicoes.items()
            }
        )
        total = contagens["cadastradas"] or 0
        etapas = [
            {
                "chave": etapa.chave,
                "rotulo": etapa.rotulo,
                "quantidade": contagens[etapa.chave],
                "percentual": (
                    round(contagens[etapa.chave] * 100 / total, 1) if total else None
                ),
            }
            for etapa in self.ETAPAS
        ]
        datas = list(
            filtradas.values_list(
                "data_envio", "data_resultado", "data_assinatura", "vigencia_inicio"
            )
        )
        indice = {
            "data_envio": 0,
            "data_resultado": 1,
            "data_assinatura": 2,
            "vigencia_inicio": 3,
        }
        tempos = []
        for rotulo, de, ate in self.TEMPOS:
            dias = [
                (linha[indice[ate]] - linha[indice[de]]).days
                for linha in datas
                if linha[indice[de]]
                and linha[indice[ate]]
                and linha[indice[ate]] >= linha[indice[de]]
            ]
            tempos.append(
                {
                    "rotulo": rotulo,
                    "mediana_em_dias": statistics.median(dias) if dias else None,
                    "quantidade": len(dias),
                }
            )
        return {
            "etapas": etapas,
            "tempos": tempos,
            "conversao": etapas[-1]["percentual"],
        }


class ModulosDaSala:
    """Builder: os cinco eixos de cada módulo, como o radar de modalidades do painel de
    origem (volume, valor, aprovação, execução e regularidade), na tabela e no radar
    (TGV-SAL-013). No radar, cada eixo vai de 0 a 100: volume e valor em relação ao maior
    módulo; aprovação, execução e regularidade em percentual, esta sobre os anos do
    período da seleção."""

    EIXOS = ("Volume", "Valor", "Aprovação", "Execução", "Regularidade")

    def __init__(self, grupos=GruposDeSituacao):
        self.grupos = grupos

    def montar(self, filtradas):
        aprovadas = Q(situacao__in=self.grupos.situacoes_de(self.grupos.APROVADOS))
        decididas = Q(situacao__in=self.grupos.situacoes_de(self.grupos.DECIDIDOS))
        executadas = Q(
            situacao__in=self.grupos.situacoes_de(("em_execucao", "concluida"))
        )
        linhas = (
            filtradas.values("modulo")
            .annotate(
                quantidade=Count("pk"),
                valor=Sum("valor_repasse"),
                aprovadas=Count("pk", filter=aprovadas),
                decididas=Count("pk", filter=decididas),
                executadas=Count("pk", filter=executadas),
                anos=Count("ano", distinct=True),
            )
            .order_by("modulo")
        )
        rotulos = dict(Modulo.choices)
        return [
            {
                "modulo": linha["modulo"],
                "rotulo": str(rotulos.get(linha["modulo"], linha["modulo"])),
                "quantidade": linha["quantidade"],
                "valor": Valor.dinheiro(linha["valor"]),
                "aprovacao": (
                    round(linha["aprovadas"] * 100 / linha["decididas"], 1)
                    if linha["decididas"]
                    else None
                ),
                "execucao": round(linha["executadas"] * 100 / linha["quantidade"], 1),
                "regularidade": linha["anos"],
            }
            for linha in linhas
        ]

    @classmethod
    def relativo(cls, valor, maior):
        return round(valor * 100 / maior, 1) if maior else 0

    def radar(self, filtradas, modulos):
        periodo = filtradas.aggregate(de=Min("ano"), ate=Max("ano"))
        anos = periodo["ate"] - periodo["de"] + 1 if periodo["de"] else 0
        maior_volume = max((m["quantidade"] for m in modulos), default=0)
        maior_valor = max((Valor.numero(m["valor"]) for m in modulos), default=0)
        nota = (
            "De 0 a 100: volume e valor em relação ao maior módulo; aprovação sobre as "
            "decididas; execução sobre as transferências do módulo"
        )
        if anos:
            nota += (
                f"; regularidade sobre os {anos} anos de {periodo['de']} a "
                f"{periodo['ate']}"
            )
        return {
            "chave": "radar_dos_modulos",
            "titulo": "Módulos em cinco eixos",
            "tipo": "radar",
            "formato": "percentual",
            "maximo": 100,
            "nota": f"{nota}.",
            "categorias": list(self.EIXOS),
            "series": [
                {
                    "nome": modulo["rotulo"],
                    "valores": [
                        self.relativo(modulo["quantidade"], maior_volume),
                        self.relativo(Valor.numero(modulo["valor"]), maior_valor),
                        modulo["aprovacao"] or 0,
                        modulo["execucao"],
                        self.relativo(modulo["regularidade"], anos),
                    ],
                }
                for modulo in modulos
            ],
        }


class ConcentracaoDaSala:
    """Builder: a parte do órgão líder, o índice de Herfindahl-Hirschman do repasse
    aprovado por órgão e as rejeições por ano (TGV-SAL-006)."""

    MODERADO = 1500
    CONCENTRADO = 2500

    def __init__(self, recortes, grupos=GruposDeSituacao):
        self.recortes = recortes
        self.grupos = grupos

    def montar(self, filtradas):
        return {**self.indice(filtradas), "rejeicoes": self.rejeicoes(filtradas)}

    def indice(self, filtradas):
        por_orgao = [
            (linha["orgao"] or "Sem órgão", Valor.numero(linha["valor"]))
            for linha in filtradas.values("orgao")
            .annotate(valor=Sum("valor_repasse", filter=self.recortes.aprovadas()))
            .order_by(F("valor").desc(nulls_last=True), "orgao")
            if linha["valor"]
        ]
        total = sum(valor for _, valor in por_orgao)
        indice = (
            round(sum((valor * 100 / total) ** 2 for _, valor in por_orgao))
            if total
            else None
        )
        lider = por_orgao[0] if por_orgao else None
        return {
            "indice": indice,
            "faixa": self.faixa(indice),
            "orgaos": len(por_orgao),
            "lider": (
                {"orgao": lider[0], "percentual": round(lider[1] * 100 / total, 1)}
                if lider
                else None
            ),
        }

    @classmethod
    def faixa(cls, indice):
        if indice is None:
            return ""
        if indice < cls.MODERADO:
            return "desconcentrado"
        if indice <= cls.CONCENTRADO:
            return "moderado"
        return "concentrado"

    def rejeicoes(self, filtradas):
        rejeitadas = Q(situacao__in=self.grupos.situacoes_de(("rejeitada",)))
        decididas = Q(situacao__in=self.grupos.situacoes_de(self.grupos.DECIDIDOS))
        linhas = list(
            filtradas.exclude(ano__isnull=True)
            .values("ano")
            .annotate(
                rejeitadas=Count("pk", filter=rejeitadas),
                decididas=Count("pk", filter=decididas),
            )
            .order_by("ano")
        )
        return {
            "categorias": [str(linha["ano"]) for linha in linhas],
            "rejeitadas": [linha["rejeitadas"] for linha in linhas],
            "taxa": [
                (
                    round(linha["rejeitadas"] * 100 / linha["decididas"], 1)
                    if linha["decididas"]
                    else None
                )
                for linha in linhas
            ],
        }


class EmendasDaSala:
    """Builder: as emendas da seleção por autor, pela chave normalizada
    (docs/specs/transferegov/emendas.md, TGV-EME-040)."""

    LIMITE = 24

    def montar(self, filtradas):
        linhas = (
            EmendaDaTransferencia.objects.filter(
                transferencia__in=filtradas.values("pk")
            )
            .exclude(chave_do_parlamentar="")
            .values("chave_do_parlamentar")
            .annotate(
                rotulo=Max("parlamentar"),
                total=Sum("valor"),
                quantidade=Count("pk"),
                transferencias=Count("transferencia", distinct=True),
                tipos=ArrayAgg("tipo", distinct=True),
            )
            .order_by(F("total").desc(nulls_last=True), "chave_do_parlamentar")
        )
        rotulos = dict(EmendaDaTransferencia.Tipo.choices)
        autores = [
            {
                "chave": linha["chave_do_parlamentar"],
                "rotulo": linha["rotulo"],
                "total": Valor.dinheiro(linha["total"]),
                "quantidade": linha["quantidade"],
                "transferencias": linha["transferencias"],
                "tipos": [
                    str(rotulos.get(tipo, tipo)) for tipo in linha["tipos"] if tipo
                ],
            }
            for linha in linhas[: self.LIMITE]
        ]
        return {"autores": autores}


class ExecucaoDaSala:
    """Builder: empenhado, desembolsado e executado declarado por mês, dos lançamentos
    dos cinco módulos, e os últimos lançamentos."""

    MESES = 24
    ULTIMOS = 20
    SERIES = (
        (LancamentoDaTransferencia.Tipo.EMPENHO, "Empenhado", "--cor-primaria"),
        (LancamentoDaTransferencia.Tipo.DESEMBOLSO, "Desembolsado", "--cor-sucesso"),
        (
            LancamentoDaTransferencia.Tipo.RELATORIO,
            "Executado declarado",
            "--cor-aviso",
        ),
    )

    def montar(self, filtradas):
        lancamentos = LancamentoDaTransferencia.objects.filter(
            transferencia__in=filtradas.values("pk"), data__isnull=False
        )
        por_mes = list(
            lancamentos.annotate(mes=TruncMonth("data"))
            .values("mes", "tipo")
            .annotate(valor=Sum("valor"))
            .order_by("mes")
        )
        meses = sorted({linha["mes"] for linha in por_mes})[-self.MESES :]
        valores = {(linha["mes"], linha["tipo"]): linha["valor"] for linha in por_mes}
        ultimos = list(
            lancamentos.select_related("transferencia").order_by("-data", "-pk")[
                : self.ULTIMOS
            ]
        )
        rotulos = dict(LancamentoDaTransferencia.Tipo.choices)
        return {
            "meses": [f"{mes:%m/%Y}" for mes in meses],
            "series": [
                {
                    "nome": nome,
                    "valores": [
                        Valor.numero(valores.get((mes, tipo))) for mes in meses
                    ],
                    "cor": cor,
                }
                for tipo, nome, cor in self.SERIES
            ],
            "ultimos": [
                {
                    "transferencia": lancamento.transferencia_id,
                    "numero": lancamento.transferencia.numero,
                    "tipo": str(rotulos.get(lancamento.tipo, lancamento.tipo)),
                    "data": lancamento.data.isoformat(),
                    "valor": Valor.dinheiro(lancamento.valor),
                }
                for lancamento in ultimos
            ],
        }


class OportunidadesDaSala:
    """Adapter: os programas abertos dos municípios da seleção
    (docs/specs/transferegov/programas-abertos.md), como dados para o JSON."""

    def __init__(self, programas):
        self.programas = programas

    def municipios(self, filtros):
        ativos = self.programas.municipios()
        if filtros.municipio:
            return [m for m in ativos if m.ibge == filtros.municipio]
        return list(ativos)

    def linhas(self, usuario, filtros):
        linhas = []
        for municipio in self.municipios(filtros):
            dados = self.programas.listar(usuario, FiltrosDosProgramas(municipio))
            for linha in dados["linhas"]:
                programa = linha["programa"]
                linhas.append(
                    {
                        "municipio": f"{municipio.nome}-{municipio.uf}",
                        "modulo": programa.modulo,
                        "id_programa": programa.id_programa,
                        "codigo": programa.codigo,
                        "nome": programa.nome,
                        "orgao": programa.orgao,
                        "modalidade": programa.modalidade,
                        "chamamento": programa.chamamento == "SIM",
                        "janela": linha["janela"],
                        "rotulo_da_janela": linha["rotulo_da_janela"],
                        "situacao": linha["situacao"],
                        "inicio": (
                            linha["inicio"].isoformat() if linha["inicio"] else None
                        ),
                        "fim": linha["fim"].isoformat() if linha["fim"] else None,
                        "prazo": linha["prazo"],
                        "transferencias": linha["transferencias"],
                        "explorador": linha["explorador"],
                    }
                )
        linhas.sort(key=self.ordem)
        return linhas

    @classmethod
    def ordem(cls, linha):
        aberta = linha["situacao"] == "aberta"
        return (not aberta, linha["prazo"]["dias"], linha["nome"])


class ServicoDaSala:
    """Facade da sala de situação. Recebe as colaboradoras no construtor;
    ``from_settings()`` monta a configuração padrão."""

    def __init__(
        self,
        telas,
        alertas,
        indicadores,
        funil,
        modulos,
        concentracao,
        emendas,
        execucao,
        oportunidades,
        diagnostico,
    ):
        self.telas = telas
        self.alertas = alertas
        self.indicadores = indicadores
        self.funil = funil
        self.modulos = modulos
        self.concentracao = concentracao
        self.emendas = emendas
        self.execucao = execucao
        self.oportunidades = oportunidades
        self.diagnostico = diagnostico

    @classmethod
    def from_settings(cls, telas=None, programas=None):
        telas = telas or ServicoDasTelas.from_settings()
        programas = programas or ServicoDeProgramasAbertos.from_settings()
        recortes = RecortesDaSelecao(telas.classificador)
        concentracao = ConcentracaoDaSala(recortes)
        return cls(
            telas,
            AlertasDaSala(telas.classificador),
            IndicadoresDaSala(recortes, telas.paineis),
            FunilDaSala(),
            ModulosDaSala(),
            concentracao,
            EmendasDaSala(),
            ExecucaoDaSala(),
            OportunidadesDaSala(programas),
            DiagnosticoDaSala(
                CartaDeControleP(),
                CausasDeRejeicao(),
                AchadosDoDiagnostico(),
                concentracao,
            ),
        )

    @property
    def enderecos(self):
        return self.telas.enderecos

    def montar(self, usuario, filtros, aba):
        filtradas, resposta = self.telas.comum(usuario, filtros)
        hoje = self.telas.hoje()
        oportunidades = self.oportunidades.linhas(usuario, filtros)
        prazos = self.alertas.prazos(filtradas, hoje)
        alertas = self.alertas.montar(prazos, oportunidades)
        sala = {
            "aba": aba,
            "abas": AbaDaSala.opcoes(),
            "hoje": hoje.isoformat(),
            "cabecalho": self.cabecalho(resposta, filtros),
            "alertas": alertas,
        }
        if aba == AbaDaSala.CARTEIRA:
            resposta.update(self.telas.pagina_da_lista(filtradas, filtros))
        elif aba == AbaDaSala.LINHA_DO_TEMPO:
            resposta.update(
                self.telas.dados_da_linha_do_tempo(
                    filtradas, resposta["totais"]["quantidade"]
                )
            )
        elif aba == AbaDaSala.VISAO_GERAL:
            painel = self.telas.paineis
            modulos = self.modulos.montar(filtradas)
            sala["visao_geral"] = {
                "indicadores": self.indicadores.montar(
                    filtradas, hoje, alertas["contas_atrasadas"]
                ),
                "evolucao": painel.evolucao(filtradas),
                "por_modulo": painel.por_modulo(filtradas),
                "funil": self.funil.montar(filtradas),
                "modulos": modulos,
                "radar_dos_modulos": self.modulos.radar(filtradas, modulos),
            }
        elif aba == AbaDaSala.CONCENTRACAO:
            painel = self.telas.paineis
            sala["concentracao"] = {
                **self.concentracao.montar(filtradas),
                "pareto_orgaos": painel.pareto_de_orgaos(filtradas),
                "pareto_autores": painel.pareto_de_parlamentares(filtradas),
            }
        elif aba == AbaDaSala.DIAGNOSTICO:
            sala["diagnostico"] = self.diagnostico.montar(filtradas, prazos, alertas)
        elif aba == AbaDaSala.EMENDAS:
            sala["emendas"] = self.emendas.montar(filtradas)
        elif aba == AbaDaSala.EXECUCAO:
            sala["execucao"] = self.execucao.montar(filtradas)
        elif aba == AbaDaSala.OPORTUNIDADES:
            sala["oportunidades"] = oportunidades
        resposta["sala"] = sala
        return resposta

    @classmethod
    def cabecalho(cls, resposta, filtros):
        municipios = resposta["facetas"].get("municipio", [])
        escolhido = next(
            (m for m in municipios if str(m["valor"]) == str(filtros.municipio)), None
        )
        return {
            "municipio": escolhido["rotulo"] if escolhido else "",
            "municipios": len(municipios),
        }
