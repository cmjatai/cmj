"""Consultas das telas do transferegov (docs/specs/transferegov/telas.md, TGV-TEL-003,
010 a 016, 020 a 022, 030, 040 a 044, 050, 060, 070, 071, 077, 081 e 084).

O mesmo serviço atende a página e o JSON do v8: o Vue só desenha o que sai daqui.
"""

from dataclasses import dataclass, fields
from datetime import date
from decimal import Decimal

from django.core.exceptions import FieldDoesNotExist
from django.core.paginator import Paginator
from django.db.models import Count, Exists, F, Max, OuterRef, Sum
from django.urls import reverse
from django.utils import timezone

from cmj.core.models import Municipio
from cmj.mixins import BuscaTextual
from cmj.transferegov.coleta.alcance import TextoNormalizado
from cmj.transferegov.coleta.catalogo import Modulo
from cmj.transferegov.models import (
    EmendaDaTransferencia,
    EventoDaTransferencia,
    ExecucaoDaColeta,
    ResultadoDaColeta,
    Transferencia,
)
from cmj.transferegov.services.s_abrangencia import ServicoDeAbrangencia
from cmj.transferegov.services.s_paineis import PainelDasTransferencias
from cmj.transferegov.services.s_periodo import PeriodoDaConsulta
from cmj.transferegov.services.s_recortes import RecortesDaSelecao
from cmj.transferegov.unificado.eventos import MontadorDeEventos

Situacao = Transferencia.Situacao


@dataclass(frozen=True)
class FiltrosDaConsulta:
    """Value Object: os parâmetros do endereço, já validados. Valor desconhecido é
    ignorado; nenhum valor vira nome de campo nem SQL (TGV-TEL-012, 014 e 081)."""

    visao: str = "lista"
    uf: str = ""
    municipio: int = None
    modulo: str = ""
    tipo: str = ""
    orgao: str = ""
    situacao: str = ""
    ano: int = None
    # o período de anos (docs/specs/transferegov/paineis.md, TGV-PAI-010 e 064)
    de: int = None
    ate: int = None
    parlamentar: str = ""
    # o recorte de um indicador ou alerta da sala de situação
    # (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-004)
    recorte: str = ""
    busca: str = ""
    ordem: str = "-envio"
    pagina: int = 1

    VISOES = ("lista", "linha-do-tempo", "painel")
    TAMANHO_DE_TEXTO = 300
    TAMANHO_DA_BUSCA = 200

    @classmethod
    def do_get(cls, get):
        texto = LeitorDeParametro(get)
        de, ate = cls.periodo_do_get(texto)
        return cls(
            visao=texto.escolha("visao", cls.VISOES, "lista"),
            uf=texto.escolha("uf", ServicoDeAbrangencia.UFS, "", maiusculas=True),
            municipio=texto.inteiro("municipio", 1000000, 9999999),
            modulo=texto.escolha("modulo", Modulo.values, ""),
            tipo=texto.escolha("tipo", Transferencia.TipoDeRecebedor.values, ""),
            orgao=texto.livre("orgao", cls.TAMANHO_DE_TEXTO),
            situacao=texto.escolha("situacao", Situacao.values, ""),
            ano=texto.inteiro("ano", 1900, 2100),
            de=de,
            ate=ate,
            # a chave normalizada do nome (docs/specs/transferegov/emendas.md, TGV-EME-040)
            parlamentar=TextoNormalizado.de(
                texto.livre("parlamentar", cls.TAMANHO_DE_TEXTO)
            ),
            recorte=texto.escolha("recorte", RecortesDaSelecao.chaves(), ""),
            busca=texto.livre("busca", cls.TAMANHO_DA_BUSCA, cortar=True),
            ordem=OrdemDaConsulta.validar(get.get("ordem")),
            pagina=texto.inteiro("pagina", 1, 10**6) or 1,
        )

    @classmethod
    def periodo_do_get(cls, texto):
        """`de` e `ate` entre 1900 e 2100; `de` depois de `ate` anula os dois
        (TGV-PAI-064)."""
        de = texto.inteiro("de", 1900, 2100)
        ate = texto.inteiro("ate", 1900, 2100)
        if de is not None and ate is not None and de > ate:
            return None, None
        return de, ate

    def parametros(self, **trocas):
        """Os parâmetros que diferem do padrão, para montar endereços."""
        valores = {**{f.name: getattr(self, f.name) for f in fields(self)}, **trocas}
        padrao = type(self)()
        return {
            nome: str(valor)
            for nome, valor in valores.items()
            if valor not in (None, "") and valor != getattr(padrao, nome)
        }


class LeitorDeParametro:
    """Lê um parâmetro do endereço contra uma lista fechada, um intervalo ou um tamanho
    máximo."""

    def __init__(self, get):
        self.get = get

    def bruto(self, nome):
        return str(self.get.get(nome) or "").strip()

    def escolha(self, nome, opcoes, padrao, maiusculas=False):
        valor = self.bruto(nome)
        valor = valor.upper() if maiusculas else valor
        return valor if valor in opcoes else padrao

    def inteiro(self, nome, minimo, maximo):
        valor = self.bruto(nome)
        if not valor.isdigit():
            return None
        numero = int(valor)
        return numero if minimo <= numero <= maximo else None

    def livre(self, nome, tamanho, cortar=False):
        valor = " ".join(self.bruto(nome).split())
        if len(valor) > tamanho:
            return valor[:tamanho] if cortar else ""
        return valor


class OrdemDaConsulta:
    """Registry das chaves de ordenação (TGV-TEL-014): a chave do endereço leva a um
    campo da transferência por esta tabela, nunca diretamente."""

    PADRAO = "-envio"
    CHAVES = {
        "ano": ("ano", "Ano"),
        "numero": ("numero", "Número"),
        "repasse": ("valor_repasse", "Repasse"),
        "situacao": ("situacao", "Situação"),
        "envio": ("data_envio", "Envio"),
        "fim_vigencia": ("vigencia_fim", "Fim da vigência"),
    }

    @classmethod
    def validar(cls, valor):
        valor = str(valor or "").strip()
        return valor if valor.lstrip("-") in cls.CHAVES else cls.PADRAO

    @classmethod
    def ordenar(cls, queryset, ordem):
        chave = ordem.lstrip("-")
        campo = F(cls.CHAVES[chave][0])
        expressao = (
            campo.desc(nulls_last=True)
            if ordem.startswith("-")
            else campo.asc(nulls_last=True)
        )
        return queryset.order_by(expressao, "-id")

    @classmethod
    def opcoes(cls):
        return [
            {"valor": chave, "rotulo": rotulo}
            for chave, (_, rotulo) in cls.CHAVES.items()
        ]


@dataclass(frozen=True)
class Prazo:
    """Value Object: o prazo calculado de uma transferência (TGV-TEL-030)."""

    nivel: str
    rotulo: str
    tom: str
    dias: int = None

    def como_dict(self):
        return {"nivel": self.nivel, "rotulo": self.rotulo, "tom": self.tom}


class ClassificadorDePrazo:
    """Strategy: o prazo de uma transferência, com os limiares do painel do especialista
    (D5): 90 dias para "a vencer" e 180 dias para a análise "parada". A vigência que
    terminou há mais de um ano é "vigência encerrada", e não "vencida" (D11). Com o
    instrumento, a prestação de contas decide o prazo depois da vigência, sem o limite
    de um ano (docs/specs/transferegov/instrumento.md, TGV-INS-042, D7)."""

    A_VENCER_EM_DIAS = 90
    ANALISE_PARADA_EM_DIAS = 180
    VENCIDA_RECENTE_EM_DIAS = 365
    ENCERRADAS = (Situacao.REJEITADA, Situacao.CANCELADA)
    DA_PRESTACAO_DE_CONTAS = {
        Situacao.CONCLUIDA: Prazo("contas_concluidas", "contas concluídas", "neutra"),
        Situacao.CONTAS_REJEITADAS: Prazo(
            "contas_rejeitadas", "contas rejeitadas", "perigo"
        ),
        Situacao.EM_PRESTACAO_CONTAS: Prazo(
            "contas_em_analise", "contas em análise", "info"
        ),
    }
    DEVEM_CONTAS = (Situacao.EM_EXECUCAO, Situacao.AGUARDANDO_CONTAS)

    @classmethod
    def dias(cls, quantidade):
        return "1 dia" if quantidade == 1 else f"{quantidade} dias"

    def classificar(self, transferencia, hoje):
        if transferencia.situacao in self.ENCERRADAS:
            return Prazo("encerrada", "encerrada", "neutra")
        if transferencia.situacao in self.DA_PRESTACAO_DE_CONTAS:
            return self.DA_PRESTACAO_DE_CONTAS[transferencia.situacao]
        contas = self.prestacao_de_contas(transferencia, hoje)
        if contas:
            return contas
        if transferencia.situacao == Situacao.EM_ANALISE:
            if not transferencia.data_envio:
                return Prazo("em_analise", "em análise", "info")
            dias = (hoje - transferencia.data_envio).days
            if dias > self.ANALISE_PARADA_EM_DIAS:
                return Prazo(
                    "parada", f"análise parada há {self.dias(dias)}", "aviso", dias
                )
            return Prazo("em_analise", f"em análise há {self.dias(dias)}", "info", dias)
        if transferencia.vigencia_fim:
            dias = (transferencia.vigencia_fim - hoje).days
            if dias < -self.VENCIDA_RECENTE_EM_DIAS:
                return Prazo(
                    "vigencia_encerrada", "vigência encerrada", "neutra", -dias
                )
            if dias < 0:
                return Prazo(
                    "vencida", f"vencida há {self.dias(-dias)}", "perigo", -dias
                )
            if dias == 0:
                return Prazo("a_vencer", "vence hoje", "aviso", 0)
            if dias <= self.A_VENCER_EM_DIAS:
                return Prazo("a_vencer", f"faltam {self.dias(dias)}", "aviso", dias)
            return Prazo("em_dia", f"faltam {self.dias(dias)}", "sucesso", dias)
        return Prazo("sem_prazo", "sem prazo", "neutra")

    def prestacao_de_contas(self, transferencia, hoje):
        """Depois da vigência, quem deve as contas tem o prazo da prestação de contas:
        no prazo, ou atrasada. Até o fim da vigência, valem as regras da vigência."""
        prazo = transferencia.prazo_prestacao_contas
        if transferencia.situacao not in self.DEVEM_CONTAS or not prazo:
            return None
        if transferencia.vigencia_fim and transferencia.vigencia_fim >= hoje:
            return None
        dias = (prazo - hoje).days
        if dias < 0:
            return Prazo(
                "contas_atrasadas",
                f"prestação de contas atrasada há {self.dias(-dias)}",
                "perigo",
                -dias,
            )
        return Prazo(
            "contas_no_prazo",
            f"prestação de contas até {prazo:%d/%m/%Y}",
            "aviso",
            dias,
        )


class TomDaSituacao:
    """Registry: o tom de cada situação normalizada (telas.md, seção Tons)."""

    TONS = {
        Situacao.APROVADA: "sucesso",
        Situacao.ACEITA: "sucesso",
        Situacao.EM_EXECUCAO: "sucesso",
        Situacao.EM_ANALISE: "info",
        Situacao.EM_COMPLEMENTACAO: "aviso",
        Situacao.REJEITADA: "perigo",
        # do instrumento (docs/specs/transferegov/instrumento.md, TGV-INS-041)
        Situacao.AGUARDANDO_CONTAS: "aviso",
        Situacao.EM_PRESTACAO_CONTAS: "info",
        Situacao.CONCLUIDA: "neutra",
        Situacao.CONTAS_REJEITADAS: "perigo",
    }

    @classmethod
    def de(cls, situacao):
        return {
            "valor": situacao,
            "rotulo": Situacao(situacao).label if situacao in Situacao.values else "",
            "tom": cls.TONS.get(situacao, "neutra"),
        }


class EnderecosDasTelas:
    """Os endereços das telas, das rotas do conjunto da troca de portal
    (TGV-TEL-001)."""

    URLCONF = "cmj.v8.urls_raiz"
    MARCADOR = 999999999

    def __init__(
        self,
        explorador,
        dossie,
        lista,
        linha_do_tempo,
        dossie_json,
        painel="",
        programas_abertos="",
        sala="",
        sala_json="",
    ):
        self.explorador = explorador
        self.dossie_modelo = dossie
        self.lista = lista
        self.linha_do_tempo = linha_do_tempo
        self.dossie_json_modelo = dossie_json
        self.painel = painel
        # docs/specs/transferegov/programas-abertos.md, TGV-PAB-006
        self.programas_abertos = programas_abertos
        # docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-001
        self.sala = sala
        self.sala_json = sala_json

    @classmethod
    def from_rotas(cls):
        rota = cls.rota
        return cls(
            rota("transferegov_explorador"),
            rota("transferegov_dossie", pk=cls.MARCADOR),
            rota("transferegov_json_lista"),
            rota("transferegov_json_linha_do_tempo"),
            rota("transferegov_json_dossie", pk=cls.MARCADOR),
            rota("transferegov_json_painel"),
            rota("transferegov_programas_abertos"),
            rota("transferegov_sala"),
            rota("transferegov_json_sala"),
        )

    @classmethod
    def rota(cls, nome, **kwargs):
        return reverse(nome, urlconf=cls.URLCONF, kwargs=kwargs or None)

    def dossie(self, pk):
        return self.dossie_modelo.replace(str(self.MARCADOR), str(pk))

    def para_a_ilha(self):
        return {
            "lista": self.lista,
            "linha_do_tempo": self.linha_do_tempo,
            "painel": self.painel,
            "dossie": self.dossie_json_modelo.replace(str(self.MARCADOR), "{id}"),
            "explorador": self.explorador,
            "dossie_pagina": self.dossie_modelo.replace(str(self.MARCADOR), "{id}"),
            "programas_abertos": self.programas_abertos,
            "sala": self.sala,
            "sala_json": self.sala_json,
        }


class FrescorDaFonte:
    """Repository: a data da última carga de cada módulo e a da última execução
    concluída (TGV-TEL-070)."""

    LIDAS = (
        ResultadoDaColeta.Situacao.COLETADA,
        ResultadoDaColeta.Situacao.AUSENCIA_RETIDA,
        ResultadoDaColeta.Situacao.SEM_CARGA_NOVA,
    )
    CONCLUIDAS = (
        ExecucaoDaColeta.Resultado.CONCLUIDA,
        ExecucaoDaColeta.Resultado.CONCLUIDA_COM_FALHAS,
    )

    def ler(self):
        datas = dict(
            ResultadoDaColeta.objects.filter(situacao__in=self.LIDAS)
            .exclude(data_da_fonte="")
            .order_by("modulo", "-execucao_id")
            .distinct("modulo")
            .values_list("modulo", "data_da_fonte")
        )
        ultima = (
            ExecucaoDaColeta.objects.filter(resultado__in=self.CONCLUIDAS)
            .exclude(fim=None)
            .order_by("-fim")
            .values_list("fim", flat=True)
            .first()
        )
        return {
            "modulos": [
                {"modulo": valor, "rotulo": rotulo, "data_da_fonte": datas.get(valor)}
                for valor, rotulo in Modulo.choices
            ],
            "ultima_execucao": (
                timezone.localtime(ultima).isoformat() if ultima else None
            ),
        }


class FacetasDaConsulta:
    """As opções de cada filtro no resultado dos outros filtros, com a quantidade: uma
    consulta agrupada por filtro (TGV-TEL-013). O parlamentar é lido nas emendas, pela
    chave normalizada: a transferência aparece em cada parlamentar das emendas dela,
    contada uma vez (docs/specs/transferegov/emendas.md, TGV-EME-040 e 063)."""

    CAMPOS = {
        "uf": "uf",
        "municipio": "municipio_id",
        "modulo": "modulo",
        "tipo": "tipo_de_recebedor",
        "orgao": "orgao",
        "situacao": "situacao",
        "ano": "ano",
    }
    PARLAMENTAR = "parlamentar"
    PERIODO = "periodo"
    LIMITE_DE_OPCOES = 100
    ROTULOS = {
        "modulo": dict(Modulo.choices),
        "tipo": dict(Transferencia.TipoDeRecebedor.choices),
        "situacao": dict(Situacao.choices),
    }

    def __init__(self, busca):
        self.busca = busca

    def filtrar(self, queryset, filtros, exceto=None):
        for nome, campo in self.CAMPOS.items():
            valor = getattr(filtros, nome)
            if nome != exceto and valor not in (None, ""):
                queryset = queryset.filter(**{campo: valor})
        # o período pelo ano da transferência: a sem ano fica de fora (TGV-PAI-011)
        if exceto != self.PERIODO and filtros.de is not None:
            queryset = queryset.filter(ano__gte=filtros.de)
        if exceto != self.PERIODO and filtros.ate is not None:
            queryset = queryset.filter(ano__lte=filtros.ate)
        if exceto != self.PARLAMENTAR and filtros.parlamentar:
            queryset = queryset.filter(
                Exists(
                    EmendaDaTransferencia.objects.filter(
                        transferencia=OuterRef("pk"),
                        chave_do_parlamentar=TextoNormalizado.de(filtros.parlamentar),
                    )
                )
            )
        return self.busca.filtrar(queryset, filtros.busca)

    def faceta_do_parlamentar(self, base, filtros):
        linhas = (
            EmendaDaTransferencia.objects.filter(
                transferencia__in=self.filtrar(
                    base, filtros, exceto=self.PARLAMENTAR
                ).values("pk")
            )
            .exclude(chave_do_parlamentar="")
            .values("chave_do_parlamentar")
            .annotate(
                quantidade=Count("transferencia", distinct=True),
                rotulo=Max("parlamentar"),
            )
            .order_by("-quantidade", "chave_do_parlamentar")[: self.LIMITE_DE_OPCOES]
        )
        return [
            {
                "valor": linha["chave_do_parlamentar"],
                "quantidade": linha["quantidade"],
                "rotulo": linha["rotulo"],
            }
            for linha in linhas
        ]

    def calcular(self, base, filtros):
        facetas = {}
        for nome, campo in self.CAMPOS.items():
            linhas = (
                self.filtrar(base, filtros, exceto=nome)
                .exclude(**{f"{campo}__isnull": True})
                .exclude(**{campo: ""} if nome not in ("municipio", "ano") else {})
                .values(campo)
                .annotate(quantidade=Count("pk"))
                .order_by("-quantidade", campo)[: self.LIMITE_DE_OPCOES]
            )
            facetas[nome] = [
                {"valor": str(linha[campo]), "quantidade": linha["quantidade"]}
                for linha in linhas
            ]
        self.rotular(facetas)
        facetas[self.PARLAMENTAR] = self.faceta_do_parlamentar(base, filtros)
        return facetas

    def rotular(self, facetas):
        municipios = Municipio.objects.in_bulk(
            [int(opcao["valor"]) for opcao in facetas["municipio"]]
        )
        for nome, opcoes in facetas.items():
            for opcao in opcoes:
                if nome == "municipio":
                    municipio = municipios.get(int(opcao["valor"]))
                    opcao["rotulo"] = (
                        f"{municipio.nome}-{municipio.uf}"
                        if municipio
                        else opcao["valor"]
                    )
                else:
                    opcao["rotulo"] = str(
                        self.ROTULOS.get(nome, {}).get(opcao["valor"], opcao["valor"])
                    )


class ServicoDasTelas:
    """Facade das telas: lista, linha do tempo e dossiê, para a página e para o JSON."""

    TAMANHO_DA_PAGINA = 50
    TETO_DA_LINHA_DO_TEMPO = 1000
    RISCOS = 10
    TAMANHO_DO_RESUMO = 160

    def __init__(
        self,
        classificador,
        enderecos,
        facetas,
        frescor,
        montador_de_eventos,
        hoje=timezone.localdate,
        paineis=None,
        periodo=None,
        recortes=None,
    ):
        self.classificador = classificador
        self.enderecos = enderecos
        self.facetas = facetas
        self.frescor = frescor
        self.montador_de_eventos = montador_de_eventos
        self.hoje = hoje
        self.paineis = paineis or PainelDasTransferencias(classificador)
        self.periodo = periodo or PeriodoDaConsulta()
        self.recortes = recortes or RecortesDaSelecao(classificador)

    @classmethod
    def from_settings(cls):
        return cls(
            ClassificadorDePrazo(),
            EnderecosDasTelas.from_rotas(),
            FacetasDaConsulta(BuscaTextual()),
            FrescorDaFonte(),
            MontadorDeEventos(),
        )

    def base(self, usuario):
        """A leitura passa pelo serviço do model (TGV-TEL-003)."""
        return Transferencia.service.visiveis(usuario, Transferencia.objects.all())

    def comum(self, usuario, filtros):
        # o recorte restringe a base antes dos filtros, das facetas e dos totais (TGV-SAL-004)
        base = self.recortes.aplicar(self.base(usuario), filtros.recorte, self.hoje())
        filtradas = self.facetas.filtrar(base, filtros)
        totais = filtradas.aggregate(
            quantidade=Count("pk"),
            repasse=Sum("valor_repasse"),
            contrapartida=Sum("valor_contrapartida"),
        )
        return filtradas, {
            "filtros": filtros.parametros(),
            "facetas": self.facetas.calcular(base, filtros),
            "totais": {
                "quantidade": totais["quantidade"],
                "repasse": self.dinheiro(totais["repasse"]),
                "contrapartida": self.dinheiro(totais["contrapartida"]),
            },
            "fonte": self.frescor.ler(),
            "recorte": self.rotulo_do_recorte(filtros.recorte),
            "periodo": self.periodo.montar(
                self.facetas.filtrar(base, filtros, exceto=FacetasDaConsulta.PERIODO),
                self.hoje(),
                filtros.de,
                filtros.ate,
            ),
        }

    @classmethod
    def rotulo_do_recorte(cls, chave):
        recorte = RecortesDaSelecao.do(chave)
        return {"chave": recorte.chave, "rotulo": recorte.rotulo} if recorte else None

    def lista(self, usuario, filtros):
        filtradas, resposta = self.comum(usuario, filtros)
        resposta.update(self.pagina_da_lista(filtradas, filtros))
        return resposta

    def pagina_da_lista(self, filtradas, filtros):
        """A página da lista sobre a seleção já filtrada; a sala de situação a usa na
        carteira (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-001)."""
        paginador = Paginator(
            OrdemDaConsulta.ordenar(filtradas, filtros.ordem), self.TAMANHO_DA_PAGINA
        )
        pagina = paginador.get_page(filtros.pagina)
        hoje = self.hoje()
        return {
            "ordem": filtros.ordem,
            "ordens": OrdemDaConsulta.opcoes(),
            "pagina": {
                "numero": pagina.number,
                "paginas": paginador.num_pages,
                "tamanho": self.TAMANHO_DA_PAGINA,
                "total": paginador.count,
            },
            "linhas": [self.linha_da_lista(t, hoje) for t in pagina.object_list],
        }

    def painel(self, usuario, filtros):
        """A visão de painéis: o comum do explorador e os indicadores e gráficos da
        seleção (docs/specs/transferegov/paineis.md, TGV-PAI-001 e 002)."""
        filtradas, resposta = self.comum(usuario, filtros)
        resposta["painel"] = self.paineis.montar(filtradas, self.hoje())
        return resposta

    def linha_do_tempo(self, usuario, filtros):
        filtradas, resposta = self.comum(usuario, filtros)
        resposta.update(
            self.dados_da_linha_do_tempo(filtradas, resposta["totais"]["quantidade"])
        )
        return resposta

    def dados_da_linha_do_tempo(self, filtradas, quantidade):
        """O Gantt e os riscos sobre a seleção já filtrada; a sala de situação os usa
        (TGV-SAL-001)."""
        acima = quantidade > self.TETO_DA_LINHA_DO_TEMPO
        hoje = self.hoje()
        linhas, riscos = [], []
        if not acima:
            transferencias = list(filtradas.order_by("ano", "data_envio", "id"))
            prazos = {
                t.pk: self.classificador.classificar(t, hoje) for t in transferencias
            }
            linhas = [
                linha
                for linha in (
                    self.linha_do_gantt(t, prazos[t.pk]) for t in transferencias
                )
                if linha is not None
            ]
            riscos = [
                self.linha_da_lista(t, hoje, prazos[t.pk])
                for t in self.maiores_riscos(transferencias, prazos)
            ]
        return {
            "hoje": hoje.isoformat(),
            "teto": self.TETO_DA_LINHA_DO_TEMPO,
            "acima_do_teto": acima,
            "riscos": riscos,
            "linhas": linhas,
        }

    # nível do prazo: a ordem na lista e se o maior número de dias vem antes
    ORDEM_DOS_RISCOS = {
        "contas_atrasadas": (0, True),
        "vencida": (1, False),
        "a_vencer": (2, False),
        "contas_no_prazo": (3, False),
        "parada": (4, True),
    }

    def maiores_riscos(self, transferencias, prazos):
        """Prestação de contas atrasada (o maior atraso antes), vencidas (as mais
        recentes antes), a vencer (as mais próximas antes), prestação de contas no
        prazo (as mais próximas antes) e análises paradas (as mais antigas antes), até
        10 (TGV-TEL-021, D11; TGV-INS-043)."""
        ordem = self.ORDEM_DOS_RISCOS
        em_risco = sorted(
            (
                ordem[prazos[t.pk].nivel][0],
                (
                    -prazos[t.pk].dias
                    if ordem[prazos[t.pk].nivel][1]
                    else prazos[t.pk].dias
                ),
                t.pk,
                t,
            )
            for t in transferencias
            if prazos[t.pk].nivel in ordem
        )
        return [t for *_, t in em_risco[: self.RISCOS]]

    def dossie(self, usuario, pk):
        transferencia = (
            self.base(usuario)
            .select_related("municipio")
            .prefetch_related(
                "eventos",
                "mudancas",
                "metas__etapas",
                "emendas",
                "textos",
                "analises",
                "lancamentos",
            )
            .filter(pk=pk)
            .first()
        )
        if transferencia is None or not Transferencia.service.pode(
            usuario, "detail", transferencia
        ):
            return None
        hoje = self.hoje()
        prazo = self.classificador.classificar(transferencia, hoje)
        cronograma = CronogramaDoDossie(transferencia.metas.all())
        return {
            "id": transferencia.pk,
            "endereco": self.enderecos.dossie(transferencia.pk),
            "titulo": self.titulo(transferencia),
            "hoje": hoje.isoformat(),
            "situacao": TomDaSituacao.de(transferencia.situacao),
            "prazo": prazo.como_dict(),
            "ausente_desde": self.iso(transferencia.ausente_desde),
            "campos": CamposDoDossie().campos(transferencia),
            "linha": self.linha_do_gantt(transferencia, prazo),
            "metas": cronograma.metas(),
            "emendas": EmendasDoDossie(transferencia.emendas.all()).linhas(),
            "textos": JustificativaDoDossie.textos(transferencia.textos.all()),
            "analises": JustificativaDoDossie.analises(transferencia.analises.all()),
            "execucao": ExecucaoDoDossie(transferencia).montar(),
            "cronograma": cronograma.linhas(),
            "eventos": [
                {
                    "tipo": evento.tipo,
                    "rotulo": str(EventoDaTransferencia.Tipo(evento.tipo).label),
                    "inicio": self.iso(evento.inicio),
                    "fim": self.iso(evento.fim),
                    "origem": evento.origem,
                    "inconsistente": evento.inconsistente,
                }
                for *_, evento in sorted(
                    (e.inicio or date.max, e.pk, e) for e in transferencia.eventos.all()
                )
            ],
            "mudancas": [
                {
                    "campo": mudanca.campo,
                    "rotulo": CamposDoDossie.rotulo(mudanca.campo),
                    "antes": mudanca.antes,
                    "depois": mudanca.depois,
                    "em": self.iso(mudanca.em),
                }
                for mudanca in transferencia.mudancas.all()
            ],
            "fonte": self.frescor.ler(),
        }

    def titulo(self, transferencia):
        modulo = str(Modulo(transferencia.modulo).label)
        if transferencia.numero:
            return f"{modulo} {transferencia.numero}"
        return f"{modulo}: {self.resumo(transferencia.objeto, 80)}"

    def linha_da_lista(self, transferencia, hoje, prazo=None):
        prazo = prazo or self.classificador.classificar(transferencia, hoje)
        return {
            "id": transferencia.pk,
            "endereco": self.enderecos.dossie(transferencia.pk),
            "ano": transferencia.ano,
            "numero": transferencia.numero,
            "modulo": transferencia.modulo,
            "modulo_rotulo": str(Modulo(transferencia.modulo).label),
            "recebedor": transferencia.recebedor,
            "orgao_ou_parlamentar": transferencia.orgao or transferencia.parlamentar,
            "objeto": self.resumo(transferencia.objeto, self.TAMANHO_DO_RESUMO),
            "repasse": self.dinheiro(transferencia.valor_repasse),
            "situacao": TomDaSituacao.de(transferencia.situacao),
            "prazo": prazo.como_dict(),
            "envio": self.iso(transferencia.data_envio),
            "fim_vigencia": self.iso(transferencia.vigencia_fim),
            "ausente_desde": self.iso(transferencia.ausente_desde),
        }

    def linha_do_gantt(self, transferencia, prazo):
        """A linha do Gantt, ou ``None`` quando a transferência não tem data alguma
        para desenhar (TGV-TEL-020)."""
        inicio = (
            transferencia.data_envio
            or transferencia.vigencia_inicio
            or transferencia.data_celebracao
        )
        if inicio is None:
            return None
        projetado = self.montador_de_eventos.fim_projetado(transferencia)
        fim = transferencia.vigencia_fim or projetado
        analise_ate = next(
            (
                data
                for data in (
                    transferencia.vigencia_inicio,
                    transferencia.data_resultado,
                    transferencia.data_celebracao,
                )
                if data and data > inicio
            ),
            None,
        )
        marcos = [
            {"tipo": tipo, "data": self.iso(data), "rotulo": rotulo}
            for tipo, data, rotulo in (
                ("envio", transferencia.data_envio, "envio"),
                ("resultado", transferencia.data_resultado, "resultado da análise"),
                ("celebracao", transferencia.data_celebracao, "celebração ou aceite"),
                ("assinatura", transferencia.data_assinatura, "assinatura"),
                (
                    "fim",
                    fim,
                    "fim da vigência" if transferencia.vigencia_fim else "fim estimado",
                ),
                (
                    "prazo_contas",
                    transferencia.prazo_prestacao_contas,
                    "prazo da prestação de contas",
                ),
            )
            if data
        ]
        return {
            "id": transferencia.pk,
            "endereco": self.enderecos.dossie(transferencia.pk),
            "grupo": transferencia.ano or inicio.year,
            "rotulo": transferencia.numero or self.resumo(transferencia.objeto, 40),
            "subrotulo": transferencia.orgao
            or transferencia.parlamentar
            or str(Modulo(transferencia.modulo).label),
            "inicio": self.iso(inicio),
            "fim": self.iso(fim),
            "fim_estimado": transferencia.vigencia_fim is None and fim is not None,
            "analise_ate": self.iso(analise_ate),
            "marcos": marcos,
            "prazo": prazo.como_dict(),
            "situacao": TomDaSituacao.de(transferencia.situacao),
            "repasse": self.dinheiro(transferencia.valor_repasse),
        }

    @classmethod
    def resumo(cls, texto, tamanho):
        texto = " ".join(str(texto or "").split())
        return texto if len(texto) <= tamanho else texto[: tamanho - 1].rstrip() + "…"

    @classmethod
    def dinheiro(cls, valor):
        return None if valor is None else f"{valor:.2f}"

    @classmethod
    def iso(cls, valor):
        return valor.isoformat() if valor else None


class ExecucaoDoDossie:
    """Builder: os valores da execução, o percentual desembolsado do repasse, que o
    portal calcula, e os lançamentos; vazio quando não há nada
    (docs/specs/transferegov/execucao-financeira.md, TGV-FIN-040, D5)."""

    VALORES = (
        ("valor_empenhado", "Empenhado"),
        ("valor_desembolsado", "Desembolsado"),
        ("valor_executado", "Executado declarado"),
        ("saldo_em_conta", "Saldo em conta"),
    )

    def __init__(self, transferencia):
        self.transferencia = transferencia

    def percentual(self):
        desembolsado = self.transferencia.valor_desembolsado
        repasse = self.transferencia.valor_repasse
        if desembolsado is None or not repasse:
            return None
        return str((desembolsado * 100 / repasse).quantize(Decimal("0.1")))

    def montar(self):
        valores = [
            {
                "chave": campo,
                "rotulo": rotulo,
                "valor": ServicoDasTelas.dinheiro(getattr(self.transferencia, campo)),
            }
            for campo, rotulo in self.VALORES
            if getattr(self.transferencia, campo) is not None
        ]
        lancamentos = [
            {
                "tipo": str(lancamento.get_tipo_display()),
                "data": ServicoDasTelas.iso(lancamento.data),
                "numero": lancamento.numero,
                "situacao": lancamento.situacao,
                "valor": ServicoDasTelas.dinheiro(lancamento.valor),
            }
            for lancamento in self.transferencia.lancamentos.all()
        ]
        if not valores and not lancamentos:
            return None
        return {
            "valores": valores,
            "percentual_desembolsado": self.percentual(),
            "lancamentos": lancamentos,
        }


class JustificativaDoDossie:
    """Builder: os textos da justificativa, com o rótulo do tipo, e as análises, da mais
    recente para a mais antiga (docs/specs/transferegov/justificativas.md, TGV-JUS-040).
    """

    @classmethod
    def textos(cls, textos):
        return [
            {
                "tipo": texto.tipo,
                "rotulo": str(texto.get_tipo_display()),
                "texto": texto.texto,
            }
            for texto in textos
        ]

    @classmethod
    def analises(cls, analises):
        return [
            {
                "data": ServicoDasTelas.iso(analise.data),
                "tipo": analise.tipo,
                "resultado": analise.resultado,
                "parecer": analise.parecer,
            }
            for analise in analises
        ]


class EmendasDoDossie:
    """Builder: as emendas do dossiê, na ordem da maior para a menor
    (docs/specs/transferegov/emendas.md, TGV-EME-041)."""

    def __init__(self, emendas):
        self.lista = list(emendas)

    def linhas(self):
        return [
            {
                "numero": emenda.numero,
                "ano": emenda.ano,
                "parlamentar": emenda.parlamentar,
                "tipo": (
                    str(emenda.get_tipo_display())
                    if emenda.tipo
                    else emenda.tipo_na_fonte
                ),
                "impositiva": emenda.impositiva,
                "valor": ServicoDasTelas.dinheiro(emenda.valor),
                "apoiadores": emenda.apoiadores,
            }
            for emenda in self.lista
        ]


class CronogramaDoDossie:
    """Builder: as metas e as etapas do dossiê e as linhas delas no Gantt, abaixo da
    linha da transferência, com o nível de cada uma
    (docs/specs/transferegov/metas.md, TGV-MET-040 a 042)."""

    TAMANHO_DO_SUBROTULO = 60

    def __init__(self, metas):
        self.lista = list(metas)

    @classmethod
    def item(cls, registro):
        return {
            "numero": registro.numero,
            "descricao": registro.descricao,
            "inicio": ServicoDasTelas.iso(registro.inicio),
            "fim": ServicoDasTelas.iso(registro.fim),
            "valor": ServicoDasTelas.dinheiro(registro.valor),
        }

    def metas(self):
        return [
            {
                **self.item(meta),
                "etapas": [self.item(etapa) for etapa in meta.etapas.all()],
            }
            for meta in self.lista
        ]

    @classmethod
    def linha(cls, identificador, rotulo, registro, nivel):
        return {
            "id": identificador,
            "grupo": "",
            "rotulo": rotulo,
            "subrotulo": ServicoDasTelas.resumo(
                registro.descricao, cls.TAMANHO_DO_SUBROTULO
            ),
            "inicio": ServicoDasTelas.iso(registro.inicio),
            "fim": ServicoDasTelas.iso(registro.fim),
            "fim_estimado": False,
            "analise_ate": None,
            "marcos": [],
            "nivel": nivel,
        }

    def linhas(self):
        """Só as metas e as etapas com período; a etapa vem logo abaixo da meta."""
        linhas = []
        for meta in self.lista:
            if meta.inicio and meta.fim:
                linhas.append(
                    self.linha(
                        f"meta-{meta.pk}", f"Meta {meta.numero}".strip(), meta, 1
                    )
                )
            for etapa in meta.etapas.all():
                if etapa.inicio and etapa.fim:
                    linhas.append(
                        self.linha(
                            f"etapa-{etapa.pk}",
                            f"Etapa {etapa.numero}".strip(),
                            etapa,
                            2,
                        )
                    )
        return linhas


class CamposDoDossie:
    """Builder: os campos do dossiê, com rótulo, tipo e a marca do que o portal calcula
    (TGV-TEL-040 e 071). O que está vazio não entra."""

    CAMPOS = (
        ("numero", "texto", False),
        ("numero_do_instrumento", "texto", False),
        ("modulo", "texto", False),
        ("recebedor", "texto", False),
        ("tipo_de_recebedor", "texto", True),
        ("municipio", "texto", False),
        ("orgao", "texto", False),
        ("programa", "texto", False),
        ("codigo_do_programa", "texto", False),
        ("modalidade", "texto", False),
        ("parlamentar", "texto", False),
        ("emenda", "texto", False),
        ("ano", "ano", False),
        ("objeto", "texto", False),
        ("situacao_na_fonte", "texto", False),
        ("situacao", "texto", True),
        ("situacao_do_instrumento", "texto", False),
        ("valor_global", "moeda", False),
        ("valor_repasse", "moeda", False),
        ("valor_contrapartida", "moeda", False),
        ("data_envio", "data", False),
        ("data_resultado", "data", False),
        ("data_celebracao", "data", False),
        ("data_assinatura", "data", False),
        ("data_publicacao", "data", False),
        ("vigencia_inicio", "data", False),
        ("vigencia_fim", "data", False),
        ("prazo_prestacao_contas", "data", False),
    )

    @classmethod
    def rotulo(cls, campo):
        try:
            nome = Transferencia._meta.get_field(campo).verbose_name
        except FieldDoesNotExist:
            return campo
        nome = str(nome)
        return nome[:1].upper() + nome[1:]

    def valor(self, transferencia, campo, tipo):
        if campo == "municipio":
            municipio = transferencia.municipio
            return f"{municipio.nome}-{municipio.uf}"
        bruto = getattr(transferencia, campo)
        if campo in ("modulo", "tipo_de_recebedor", "situacao"):
            return (
                str(getattr(transferencia, f"get_{campo}_display")()) if bruto else ""
            )
        if tipo == "moeda":
            return ServicoDasTelas.dinheiro(bruto)
        if tipo == "data":
            return ServicoDasTelas.iso(bruto)
        return bruto

    def campos(self, transferencia):
        campos = []
        for campo, tipo, calculado in self.CAMPOS:
            valor = self.valor(transferencia, campo, tipo)
            if valor in (None, ""):
                continue
            campos.append(
                {
                    "chave": campo,
                    "rotulo": self.rotulo(campo),
                    "valor": valor,
                    "tipo": tipo,
                    "calculado": calculado,
                }
            )
        return campos


class PainelDasColetas:
    """Builder: o que a página de operador mostra (TGV-TEL-060)."""

    EXECUCOES_POR_PAGINA = 20

    def __init__(self, abrangencia, frescor):
        self.abrangencia = abrangencia
        self.frescor = frescor

    @classmethod
    def from_settings(cls):
        return cls(ServicoDeAbrangencia.from_settings(), FrescorDaFonte())

    def montar(self, pagina):
        paginador = Paginator(
            ExecucaoDaColeta.objects.prefetch_related("resultados"),
            self.EXECUCOES_POR_PAGINA,
        )
        return {
            "abrangencia": [
                (registro, self.abrangencia.valor(registro))
                for registro in self.abrangencia.registros()
            ],
            "teto_de_municipios": self.abrangencia.configuracao.teto_de_municipios,
            "fonte": self.frescor.ler(),
            "pagina": paginador.get_page(pagina),
            "paginador": paginador,
            "sem_mapa": list(
                Transferencia.objects.filter(situacao=Situacao.OUTRA)
                .values("modulo", "situacao_na_fonte")
                .annotate(quantidade=Count("pk"))
                .order_by("modulo", "situacao_na_fonte")
            ),
        }
