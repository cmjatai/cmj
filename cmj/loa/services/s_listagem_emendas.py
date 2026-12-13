"""Listagem das emendas da LOA: totalização e agrupamento, que o PDF e o XLSX
usam, e a montagem das planilhas do XLSX.

Regras em ``docs/specs/loa/listagem-emendas.md`` (LOA-LST). O cálculo veio do
PDF da listagem, sem mudar o resultado; o HTML do PDF continua na view
(``EmendaLoaCrud.ListView``).

Peças:
- ``PoliticaDeExportacaoDaListagem`` (Strategy): quem passa pela verificação;
- ``AgrupamentoPorRegistro`` e ``AgrupamentoPorValor`` (Strategy): as vias;
- ``GrupoDaListagem`` e ``TotalizacaoDaListagem``: o resultado do cálculo;
- ``CalculoDaListagem``: monta a totalização com a via escolhida;
- ``AvisoDaEmenda``: o aviso de ajuste ou impedimento técnico;
- ``TextosDasDespesas`` (Repository): o texto das despesas, em lote;
- ``PlanilhasDaListagem`` (Builder): as planilhas do XLSX.
"""

import re
from collections import OrderedDict
from dataclasses import dataclass, field
from decimal import Decimal

from django.conf import settings
from django.db.models import Exists, OuterRef, Prefetch, prefetch_related_objects
from django.db.models.aggregates import Sum
from django.urls import reverse
from django.utils import formats

from cmj.core.services.s_exportacao import (
    Cabecalho,
    Celula,
    Planilha,
    PoliticaDeExportacao,
    Relatorio,
)
from cmj.loa.models import (
    Despesa,
    DespesaConsulta,
    EmendaLoa,
    EmendaLoaRegistroContabil,
    EmpenhoEmendaAjuste,
    RegistroAjusteLoa,
)

ZERO = Decimal("0.00")

# Rótulo da dimensão vazia no título do grupo ("Sem ...", LOA-LST-057)
ROTULO_SEM_DIMENSAO = {
    "despesa__orgao": "órgão",
    "despesa__unidade": "unidade orçamentária",
    "despesa__funcao": "função",
    "despesa__subfuncao": "subfunção",
    "despesa__programa": "programa",
    "despesa__acao": "ação",
    "despesa__natureza": "natureza da despesa",
    "despesa__fonte": "fonte de recursos",
    "entidade": "entidade",
}

# Cabeçalho das colunas de cada dimensão no XLSX (LOA-LST-093)
ROTULO_DA_DIMENSAO = {
    "despesa__orgao": "Órgão",
    "despesa__unidade": "Unidade Orçamentária",
    "despesa__funcao": "Função",
    "despesa__subfuncao": "Subfunção",
    "despesa__programa": "Programa",
    "despesa__acao": "Ação",
    "despesa__natureza": "Natureza da Despesa",
    "despesa__fonte": "Fonte de Recursos",
    "entidade": "Entidade",
}


class PoliticaDeExportacaoDaListagem(PoliticaDeExportacao):
    """Strategy: na listagem de emendas, só quem não está logado passa pela
    verificação reCAPTCHA e pelo teto do PDF (LOA-LST-085)."""

    @staticmethod
    def pode_listar(user, model):
        return user is not None and user.is_authenticated


@dataclass
class GrupoDaListagem:
    """Um grupo da totalização: a chave (código e especificação de cada
    dimensão), as emendas e as somas (LOA-LST-055, 057 e 061)."""

    chave: tuple
    dimensoes: tuple
    emendas: dict = field(default_factory=OrderedDict)
    soma_valor: Decimal = ZERO
    soma_agrupado: Decimal = ZERO
    orcamento: Decimal = ZERO
    movimentacao: Decimal = ZERO

    @property
    def soma_das_emendas(self):
        return self.soma_valor.quantize(Decimal("0.01"))

    @property
    def soma_agrupada(self):
        return self.soma_agrupado.quantize(Decimal("0.01"))

    @property
    def saldo(self):
        return self.orcamento + self.movimentacao

    @property
    def tem_dimensao_vazia(self):
        """LOA-LST-058: grupo com alguma dimensão vazia vai para o fim."""
        chave = self.chave
        return any(not chave[i] and not chave[i + 1] for i in range(0, len(chave), 2))

    def partes(self):
        """(código, especificação) de cada dimensão; a vazia é ("", "Sem
        <dimensão>") (LOA-LST-057)."""
        partes = []
        chave = self.chave
        for i in range(0, len(chave), 2):
            if chave[i] or chave[i + 1]:
                partes.append((chave[i], chave[i + 1]))
            else:
                rotulo = ROTULO_SEM_DIMENSAO.get(self.dimensoes[i // 2], "")
                partes.append(("", f"Sem {rotulo}".strip()))
        return partes

    def ordenar_emendas(self):
        """As emendas do grupo pelo número da matéria."""
        self.emendas = dict(
            sorted(
                self.emendas.items(),
                key=lambda x: (
                    x[1].materia.numero if x[1].materia and x[1].materia.numero else 0
                ),
            )
        )


@dataclass
class TotalizacaoDaListagem:
    """O resultado do cálculo. Sem agrupamento, ``grupos`` fica vazio e
    ``soma`` é a soma das emendas listadas; ``vazia`` diz que não há emenda.
    Com agrupamento, ``sem_grupo`` são as emendas filtradas que não entraram
    em nenhum grupo (nas vias de inserção e de dedução, as sem registro
    daquele sinal), que só o XLSX mostra (LOA-LST-094)."""

    ROTULOS_SEM_GRUPO = {
        "insercao": "Sem registro de inserção",
        "deducao": "Sem registro de dedução",
        "sem_registro": "Sem agrupamento",
    }

    via: str
    dimensoes: tuple
    emendas: object
    grupos: list = field(default_factory=list)
    total: Decimal = ZERO
    soma: Decimal = None
    vazia: bool = False
    sem_grupo: list = field(default_factory=list)

    @property
    def soma_sem_grupo(self):
        return sum((e.valor for e in self.sem_grupo), ZERO)

    @property
    def total_de_todas(self):
        """O Total do XLSX: todas as emendas filtradas, cada uma uma vez."""
        return self.total + self.soma_sem_grupo

    @property
    def rotulo_sem_grupo(self):
        return self.ROTULOS_SEM_GRUPO.get(self.via, self.ROTULOS_SEM_GRUPO["deducao"])

    @property
    def agrupada(self):
        return bool(self.dimensoes)

    @property
    def com_registro(self):
        """LOA-LST-061: orçamento, movimentação e saldo só nas vias de
        inserção e de dedução."""
        return self.agrupada and self.via != "sem_registro"


class AgrupamentoPorRegistro:
    """Strategy das vias de inserção e de dedução: os grupos vêm das dotações
    dos registros contábeis positivos ou negativos (LOA-LST-055 e 061)."""

    def __init__(self, lookup, registros=None, despesas=None):
        self.lookup = lookup
        self.registros = registros or EmendaLoaRegistroContabil.objects
        self.despesas = despesas or Despesa.objects

    def dimensoes(self, pedidas):
        return tuple(pedidas)

    def agrupar(self, emendas, pedidas, campos):
        # agrupamento terá itens como 'despesa__programa__codigo'; desmembre
        # todos: 'despesa', 'despesa__programa', 'despesa__programa__codigo'
        agrup = set()
        for ag in campos:
            parts = ag.split("__")
            for i in range(1, len(parts) + 1):
                agrup.add("__".join(parts[:i]))
        agrup = list(agrup)
        agrup.extend(["emendaloa", "valor"])

        ids = emendas.values_list("id", flat=True)
        emendas_dict = {e.id: e for e in emendas}
        dimensoes = self.dimensoes(pedidas)

        registros = (
            self.registros.filter(
                emendaloa__in=ids,
                **{f"valor__{self.lookup}": ZERO},
            )
            .order_by(*campos, "emendaloa")
            .values(*agrup)
            .distinct()
        )

        grupos = OrderedDict()
        for rc in registros:
            chave = tuple(rc[ag] or "" for ag in campos)
            if chave not in grupos:
                grupos[chave] = GrupoDaListagem(chave, dimensoes)

            emenda = emendas_dict.get(rc["emendaloa"])
            if not emenda:
                continue

            grupo = grupos[chave]
            # LOA-LST-055: a emenda entra uma vez na soma das emendas do
            # grupo, mesmo com mais de um registro nele
            if rc["emendaloa"] not in grupo.emendas:
                grupo.emendas[rc["emendaloa"]] = emenda
                grupo.soma_valor += emenda.valor
            grupo.soma_agrupado += rc["valor"]
        return grupos

    def completar(self, grupo, loa, campos):
        """Orçamento e movimentação de toda a base do grupo, sem os filtros
        da tela (LOA-LST-061)."""
        agrupamento_soma = [
            c for c in ("__".join(x.split("__")[1:]) for x in campos) if c
        ]
        grupo.orcamento = (
            self.despesas.filter(loa=loa, **dict(zip(agrupamento_soma, grupo.chave)))
            .order_by(*agrupamento_soma)
            .distinct()
            .aggregate(Sum("valor_materia"))
            .get("valor_materia__sum")
        ) or ZERO

        params = dict(zip(campos, grupo.chave))
        params.pop("entidade", None)
        agrupset = list(set(campos) - {"entidade"})
        # LOA-LST-061: a emenda transformada em coletiva (fase -10) mantém os
        # registros, que a coletiva repete
        grupo.movimentacao = (
            self.registros.filter(emendaloa__loa=loa, emendaloa__fase__gt=0, **params)
            .order_by(*agrupset)
            .aggregate(Sum("valor"))
            .get("valor__sum")
        ) or ZERO


class AgrupamentoPorValor:
    """Strategy da via do valor da emenda: os grupos são a unidade e a
    entidade da própria emenda (LOA-LST-057)."""

    DIMENSOES = ("despesa__unidade", "entidade")

    def dimensoes(self, pedidas):
        return tuple(d for d in self.DIMENSOES if d in pedidas)

    def agrupar(self, emendas, pedidas, campos):
        dimensoes = self.dimensoes(pedidas)
        grupos = OrderedDict()
        for emenda in emendas:
            chave = []
            if "despesa__unidade" in pedidas:
                if emenda.unidade:
                    chave = [emenda.unidade.codigo, emenda.unidade.especificacao]
                else:
                    chave = ["", ""]
            if "entidade" in pedidas:
                if emenda.entidade:
                    cpfcnpj = re.sub(r"[0\s]", "", emenda.entidade.cpfcnpj or "")
                    if cpfcnpj:
                        cpfcnpj = emenda.entidade.cpfcnpj
                    chave += [
                        f"{cpfcnpj or emenda.entidade.cnes}",
                        emenda.entidade.nome_fantasia,
                    ]
                else:
                    chave += ["", ""]

            chave = tuple(chave)
            if not chave:
                continue
            if chave not in grupos:
                grupos[chave] = GrupoDaListagem(chave, dimensoes)
            grupos[chave].emendas[emenda.id] = emenda
            grupos[chave].soma_valor += emenda.valor
        return grupos

    def completar(self, grupo, loa, campos):
        """LOA-LST-061: sem orçamento nem movimentação nesta via."""


class CalculoDaListagem:
    """Monta a totalização da listagem: as emendas filtradas pelo número da
    matéria e, com agrupamento, os grupos da via escolhida, na ordem do PDF, e
    o Total, que conta cada emenda uma vez (LOA-LST-055 a 062)."""

    def __init__(self, vias=None, ajustes=None):
        self.vias = vias or {
            "insercao": AgrupamentoPorRegistro("gt"),
            "deducao": AgrupamentoPorRegistro("lt"),
            "sem_registro": AgrupamentoPorValor(),
        }
        self.ajustes = ajustes or RegistroAjusteLoa.objects

    def emendas(self, object_list):
        """As emendas pelo número da matéria, marcadas com o ajuste técnico
        (LOA-LST-089)."""
        return object_list.order_by("materia__numero").annotate(
            pdf_tem_ajuste=Exists(self.ajustes.filter(emendaloa=OuterRef("pk")))
        )

    @staticmethod
    def campos(pedidas):
        """Código e especificação de cada dimensão, nessa ordem."""
        campos = []
        for dimensao in pedidas:
            if dimensao == "entidade":
                campos.extend([dimensao, dimensao])
            else:
                campos.extend([f"{dimensao}__codigo", f"{dimensao}__especificacao"])
        return campos

    def calcular(self, loa, object_list, pedidas, via):
        emendas = self.emendas(object_list)
        if not pedidas:
            return self._sem_agrupamento(emendas, via)

        campos = self.campos(pedidas)
        # como no PDF de antes: fora da via do valor e da de inserção, a de
        # dedução (o formulário recusa a via vazia com agrupamento, LOA-LST-088)
        estrategia = self.vias.get(via) or self.vias["deducao"]
        grupos = estrategia.agrupar(emendas, pedidas, campos)

        totalizacao = TotalizacaoDaListagem(
            via=via, dimensoes=estrategia.dimensoes(pedidas), emendas=emendas
        )
        # LOA-LST-058: grupos com alguma dimensão vazia vão para o fim
        chaves = sorted(
            grupos.keys(), key=lambda x: (grupos[x].tem_dimensao_vazia, x[::-1])
        )
        no_total = set()
        for chave in chaves:
            grupo = grupos[chave]
            grupo.ordenar_emendas()
            # LOA-LST-062: o Total soma cada emenda listada uma única vez, mesmo
            # que ela apareça em mais de um grupo
            for emenda in grupo.emendas.values():
                if emenda.id not in no_total:
                    no_total.add(emenda.id)
                    totalizacao.total += emenda.valor
            estrategia.completar(grupo, loa, campos)
            totalizacao.grupos.append(grupo)

        # LOA-LST-094: as emendas filtradas fora dos grupos, para o XLSX; a
        # lista já foi lida pela estratégia, sem nova consulta
        totalizacao.sem_grupo = [e for e in emendas if e.id not in no_total]
        return totalizacao

    @staticmethod
    def _sem_agrupamento(emendas, via):
        if not emendas.exists():
            return TotalizacaoDaListagem(
                via=via, dimensoes=(), emendas=emendas, vazia=True
            )
        soma = emendas.aggregate(Sum("valor"))["valor__sum"]
        return TotalizacaoDaListagem(
            via=via, dimensoes=(), emendas=emendas, total=ZERO + soma, soma=soma
        )


class AvisoDaEmenda:
    """O aviso da emenda cujo valor final é zero: o PDF e o XLSX mostram o
    valor original (LOA-LST-089)."""

    AJUSTE = "Possui ajuste técnico, não contemplado neste relatório."
    IMPEDIMENTO = "Em impedimento técnico."

    def texto(self, emenda):
        if emenda.pdf_tem_ajuste:
            return self.AJUSTE
        if emenda.fase == EmendaLoa.IMPEDIMENTO_TECNICO:
            return self.IMPEDIMENTO
        return ""


class TextosDasDespesas:
    """Repository: o texto de cada despesa (``str`` da consulta de despesas,
    o mesmo do registro contábil), lido numa consulta só."""

    def __init__(self, consultas):
        self.consultas = consultas

    @classmethod
    def from_settings(cls):
        return cls(DespesaConsulta.objects)

    def textos(self, ids):
        return {dc.pk: str(dc) for dc in self.consultas.filter(pk__in=list(ids))}


class PlanilhasDaListagem:
    """Builder: as planilhas do XLSX da listagem (LOA-LST-092 a 095). Sem
    agrupamento, a planilha "Emendas" tem uma linha por emenda e a linha do
    Total. Com agrupamento, a primeira aba, "Emendas", tem uma linha por
    emenda em cada grupo, com as colunas do grupo repetidas no fim, e a segunda,
    "Agrupamentos", uma linha por grupo e a do Total."""

    FORMATO_VALOR = "#,##0.00"

    # LOA-LST-093: a ordem das colunas da emenda no XLSX
    COLUNAS_DA_EMENDA = (
        ("materia__tipo__sigla", "Matéria - Sigla"),
        ("materia__numero", "Matéria - Número"),
        ("materia__ano", "Matéria - Ano"),
        ("valor", "Valor da Emenda (R$)"),
        ("empenhos", "Empenhos (Número - Valor Empenhado)"),
        ("tipo", "Área de Aplicação"),
        ("fase", "Fase"),
        ("autoria", "Autoria"),
        ("entidade", "Entidade"),
        ("unidade", "Unidade Orçamentária"),
        ("finalidade", "Finalidade"),
        ("aviso", "Aviso"),
        ("dotacoes", "Dotações Orçamentárias de Origem (-) e Destino (+)"),
        ("endereco", "Endereço da Emenda"),
    )

    def __init__(self, endereco_do_portal, despesas, aviso=None):
        self.endereco_do_portal = endereco_do_portal.rstrip("/")
        self.despesas = despesas
        self.aviso = aviso or AvisoDaEmenda()
        self.textos_das_despesas = {}

    @classmethod
    def from_settings(cls):
        return cls(settings.BASE_URL, TextosDasDespesas.from_settings())

    def montar(self, totalizacao):
        emendas = self._emendas_listadas(totalizacao)
        self._carregar(emendas)
        self.textos_das_despesas = self.despesas.textos(
            {rc.despesa_id for e in emendas for rc in e.xlsx_registros}
        )
        if not totalizacao.agrupada:
            return [self._planilha_sem_agrupamento(totalizacao, emendas)]
        # LOA-LST-094: "Emendas" primeiro, "Agrupamentos" depois
        return [
            self._planilha_das_emendas_agrupadas(totalizacao),
            self._planilha_dos_agrupamentos(totalizacao),
        ]

    # ------------------------------------------------------------ planilhas

    def _planilha_sem_agrupamento(self, totalizacao, emendas):
        cabecalhos = self._cabecalhos_da_emenda()
        linhas = [self._celulas_da_emenda(e) for e in emendas]
        if not totalizacao.vazia:
            linhas.append(self._linha_do_total(cabecalhos, "valor", totalizacao.total))
        return Planilha(
            "Emendas",
            Relatorio(tuple(cabecalhos), tuple(linhas)),
            {"valor": self.FORMATO_VALOR},
        )

    def _planilha_dos_agrupamentos(self, totalizacao):
        cabecalhos = self._cabecalhos_do_grupo(totalizacao)
        cabecalhos.append(Cabecalho("soma_emendas", "Soma das Emendas do Agrupamento"))
        valores = ["soma_emendas"]
        if totalizacao.com_registro:
            cabecalhos.extend(
                [
                    Cabecalho("soma_agrupada", "Soma do Agrupamento"),
                    Cabecalho("orcamento", "Orçamento Original"),
                    Cabecalho("movimentacao", "Movimentação Geral"),
                    Cabecalho("saldo", "Saldo"),
                ]
            )
            valores += ["soma_agrupada", "orcamento", "movimentacao", "saldo"]

        linhas = []
        for grupo in totalizacao.grupos:
            linha = self._celulas_do_grupo(grupo)
            linha.append(Celula(grupo.soma_das_emendas))
            if totalizacao.com_registro:
                linha += [
                    Celula(grupo.soma_agrupada),
                    Celula(grupo.orcamento),
                    Celula(grupo.movimentacao),
                    Celula(grupo.saldo),
                ]
            linhas.append(tuple(linha))
        if totalizacao.sem_grupo:
            linha = self._celulas_sem_grupo(totalizacao)
            linha.append(Celula(totalizacao.soma_sem_grupo))
            linha += [Celula() for _ in valores[1:]]
            linhas.append(tuple(linha))
        linhas.append(
            self._linha_do_total(cabecalhos, "soma_emendas", totalizacao.total_de_todas)
        )
        return Planilha(
            "Agrupamentos",
            Relatorio(tuple(cabecalhos), tuple(linhas)),
            {campo: self.FORMATO_VALOR for campo in valores},
        )

    def _planilha_das_emendas_agrupadas(self, totalizacao):
        # LOA-LST-094: as colunas da emenda primeiro; as do grupo, no fim
        cabecalhos = self._cabecalhos_da_emenda()
        cabecalhos += self._cabecalhos_do_grupo(totalizacao)
        linhas = []
        for grupo in totalizacao.grupos:
            do_grupo = tuple(self._celulas_do_grupo(grupo))
            for emenda in grupo.emendas.values():
                linhas.append(self._celulas_da_emenda(emenda) + do_grupo)
        sem_grupo = tuple(self._celulas_sem_grupo(totalizacao))
        for emenda in totalizacao.sem_grupo:
            linhas.append(self._celulas_da_emenda(emenda) + sem_grupo)
        return Planilha(
            "Emendas",
            Relatorio(tuple(cabecalhos), tuple(linhas)),
            {"valor": self.FORMATO_VALOR},
        )

    # -------------------------------------------------------------- colunas

    @staticmethod
    def _cabecalhos_do_grupo(totalizacao):
        cabecalhos = []
        for dimensao in totalizacao.dimensoes:
            rotulo = ROTULO_DA_DIMENSAO.get(dimensao, dimensao)
            codigo = "CNPJ/CNES" if dimensao == "entidade" else "Código"
            cabecalhos += [
                Cabecalho(f"{dimensao}__codigo", f"{rotulo} - {codigo}"),
                Cabecalho(f"{dimensao}__especificacao", rotulo),
            ]
        return cabecalhos

    @staticmethod
    def _celulas_do_grupo(grupo):
        celulas = []
        for codigo, especificacao in grupo.partes():
            celulas += [Celula(codigo), Celula(especificacao)]
        return celulas

    @staticmethod
    def _celulas_sem_grupo(totalizacao):
        """As colunas do grupo das emendas fora dos grupos: código vazio e o
        rótulo da via na especificação de cada dimensão (LOA-LST-094)."""
        celulas = []
        for _ in totalizacao.dimensoes:
            celulas += [Celula(""), Celula(totalizacao.rotulo_sem_grupo)]
        return celulas

    def _cabecalhos_da_emenda(self):
        return [Cabecalho(campo, rotulo) for campo, rotulo in self.COLUNAS_DA_EMENDA]

    def _celulas_da_emenda(self, emenda):
        endereco = self.endereco_do_portal + reverse(
            "cmj.loa:emendaloa_detail", kwargs={"pk": emenda.id}
        )
        valores = {
            **self._materia(emenda.materia),
            "endereco": endereco,
            "tipo": emenda.get_tipo_display(),
            "fase": emenda.get_fase_display(),
            "autoria": " - ".join(str(p) for p in emenda.parlamentares.all()),
            "entidade": emenda.entidade.nome_fantasia if emenda.entidade else "",
            "unidade": str(emenda.unidade) if emenda.unidade else "",
            "finalidade": emenda.finalidade_format,
            "valor": emenda.valor,
            "aviso": self.aviso.texto(emenda),
            "dotacoes": [self._dotacao(rc) for rc in emenda.xlsx_registros],
            "empenhos": self._empenhos(emenda),
        }
        return tuple(
            Celula.do_gancho(valores[campo]) for campo, _ in self.COLUNAS_DA_EMENDA
        )

    @staticmethod
    def _materia(materia):
        """A matéria em três colunas (LOA-LST-093): a sigla do tipo, o número e
        o ano, estes como números; sem matéria, "Emenda em Elaboração" na
        coluna da sigla e as outras duas vazias."""
        if materia is None:
            return {
                "materia__tipo__sigla": "Emenda em Elaboração",
                "materia__numero": None,
                "materia__ano": None,
            }
        return {
            "materia__tipo__sigla": materia.tipo.sigla,
            "materia__numero": materia.numero,
            "materia__ano": materia.ano,
        }

    @staticmethod
    def _empenhos(emenda):
        """Os empenhos ligados à emenda, um por linha na célula, pelo número
        (LOA-LST-093): "<número> - R$ <valor empenhado>"."""
        vistos = {}
        for vinculo in emenda.xlsx_empenhos:
            vistos.setdefault(vinculo.empenho_id, vinculo.empenho)
        return [
            f"{e.codigo} - R$ {e.str_valor_empenhado}"
            for e in sorted(vistos.values(), key=lambda e: e.codigo)
        ]

    def _dotacao(self, registro):
        valor = formats.number_format(registro.valor, force_grouping=True)
        despesa = self.textos_das_despesas.get(registro.despesa_id, "")
        return f"R$ {valor} - {despesa}"

    @staticmethod
    def _linha_do_total(cabecalhos, campo_do_valor, total):
        """LOA-LST-062: o Total conta cada emenda uma vez."""
        linha = [Celula() for _ in cabecalhos]
        linha[0] = Celula("Total")
        posicao = [c.campo for c in cabecalhos].index(campo_do_valor)
        linha[posicao] = Celula(total)
        return tuple(linha)

    # ------------------------------------------------------------- consultas

    @staticmethod
    def _emendas_listadas(totalizacao):
        if not totalizacao.agrupada:
            return list(totalizacao.emendas)
        vistas = {}
        for grupo in totalizacao.grupos:
            vistas.update(grupo.emendas)
        vistas.update((e.id, e) for e in totalizacao.sem_grupo)
        return list(vistas.values())

    @staticmethod
    def _carregar(emendas):
        """As relações das colunas, numa consulta por relação."""
        prefetch_related_objects(
            emendas,
            "loa",
            "materia__tipo",
            "entidade",
            "unidade__loa",
            "parlamentares",
            Prefetch(
                "registrocontabil_set",
                queryset=EmendaLoaRegistroContabil.objects.order_by("valor"),
                to_attr="xlsx_registros",
            ),
            Prefetch(
                "empenhoemendaajuste_set",
                queryset=EmpenhoEmendaAjuste.objects.select_related("empenho"),
                to_attr="xlsx_empenhos",
            ),
        )
