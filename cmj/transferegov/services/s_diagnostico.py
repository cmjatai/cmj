"""Diagnóstico da sala de situação (docs/specs/transferegov/sala-de-situacao.md,
TGV-SAL-007 e 010 a 012, D5).

Três blocos, todos sobre a seleção: os achados por regra, cada um com o número e o caminho
para a carteira; a carta de controle p da taxa de aprovação por ano, com as regras de
Western Electric; e as causas prováveis de rejeição, pelo parecer registrado, pela situação
na fonte e pelo tipo de objeto, com o trecho do parecer. PDCA e Hoshin ficam de fora (D5):
são metas de gestão da prefeitura, não dados.
"""

import math
import statistics
import unicodedata
from dataclasses import dataclass, field

from django.db.models import Count, Q

from cmj.transferegov.models import AnaliseDaTransferencia, Transferencia
from cmj.transferegov.services.s_paineis import GruposDeSituacao
from cmj.transferegov.services.s_recortes import RecortesDaSelecao

Situacao = Transferencia.Situacao


class TextoComparavel:
    """Value Object: o texto em minúsculas e sem acento, com o mesmo tamanho do original,
    para achar um termo e recortar o trecho na mesma posição."""

    @classmethod
    def de(cls, texto):
        return "".join(cls.letra(caractere) for caractere in str(texto or ""))

    @classmethod
    def letra(cls, caractere):
        decomposto = unicodedata.normalize("NFKD", caractere)
        base = "".join(c for c in decomposto if not unicodedata.combining(c))
        return base[:1].lower()[:1] or caractere


class TextoDeNumero:
    """Value Object: números no texto dos achados, como o portal os mostra."""

    @classmethod
    def inteiro(cls, valor):
        return f"{round(valor):,}".replace(",", ".")

    @classmethod
    def percentual(cls, valor):
        return f"{valor:.1f}".replace(".", ",") + "%"

    @classmethod
    def quantos(cls, quantidade, singular, plural):
        return f"{cls.inteiro(quantidade)} {singular if quantidade == 1 else plural}"


class TrechoDoTexto:
    """Value Object: o trecho do texto em volta de uma posição, sem cortar palavra, com
    as reticências e os espaços simples; texto puro (TGV-SAL-061)."""

    TAMANHO = 240
    ANTES = 60

    @classmethod
    def de(cls, texto, posicao=0):
        texto = str(texto or "")
        inicio = max(0, posicao - cls.ANTES)
        fim = min(len(texto), inicio + cls.TAMANHO)
        if inicio > 0:
            espaco = texto.find(" ", inicio, max(posicao, inicio + 1))
            inicio = espaco + 1 if espaco >= 0 else inicio
        if fim < len(texto):
            espaco = texto.rfind(" ", posicao + 1, fim)
            fim = espaco if espaco > posicao else fim
        trecho = " ".join(texto[inicio:fim].split())
        antes = "…" if inicio > 0 else ""
        depois = "…" if fim < len(texto) else ""
        return f"{antes}{trecho}{depois}"


@dataclass(frozen=True)
class Classe:
    """Value Object: uma classe de um classificador por termos, com os termos que a
    reconhecem, em minúsculas e sem acento."""

    chave: str
    rotulo: str
    termos: tuple = ()


class ClassificadorPorTermos:
    """Strategy: a primeira classe, na ordem, com um dos termos no texto, e a posição do
    termo, para o trecho."""

    def __init__(self, classes):
        self.classes = classes

    def classificar(self, texto):
        comparavel = TextoComparavel.de(texto)
        for classe in self.classes:
            for termo in classe.termos:
                posicao = comparavel.find(termo)
                if posicao >= 0:
                    return classe, posicao
        return None, -1


class MotivosDeRejeicao:
    """Registry: os motivos de rejeição, na ordem em que são procurados no parecer e na
    situação na fonte (TGV-SAL-011); a primeira classe com um termo no texto vence."""

    POR_TERMOS = (
        Classe(
            "impedimento_tecnico",
            "Impedimento técnico",
            ("impedimento tecnico", "impedimento de ordem tecnica", "impedid"),
        ),
        Classe(
            "chamamento",
            "Eliminada em chamamento público",
            ("chamamento publico", "eliminad"),
        ),
        Classe(
            "duplicidade",
            "Duplicidade com outra proposta",
            ("ja possui", "duplicidade", "ja contemplad", "outro plano"),
        ),
        Classe(
            "prazo",
            "Prazo perdido",
            (
                "no prazo",
                "fora do prazo",
                "prazo estipulado",
                "prazoestipulado",
                "intempestiv",
                "decurso",
                "expirad",
            ),
        ),
        Classe(
            "capacidade",
            "Capacidade técnica ou habilitação",
            (
                "habilitac",
                "capacidade tecnica",
                "capacidade operacional",
                "estrutura fisica",
            ),
        ),
        Classe(
            "documentacao",
            "Documentação ou complementação",
            ("document", "complementac", "certid", "regularidade", "anexo", "pendenc"),
        ),
        Classe(
            "orcamento",
            "Orçamento ou valor",
            (
                "orcament",
                "dotacao",
                "disponibilidade financeira",
                "teto",
                "planilha",
                "custo",
            ),
        ),
        Classe(
            "merito",
            "Mérito ou enquadramento",
            (
                "merito",
                "enquadra",
                "nao atende",
                "incompativel",
                "finalidade",
                "inadequa",
            ),
        ),
    )
    CANCELADA = Classe("cancelada", "Cancelada")
    CONTAS_REJEITADAS = Classe("contas_rejeitadas", "Contas rejeitadas")
    OUTRO = Classe("outro", "Outro motivo, no parecer")
    SEM_MOTIVO = Classe("sem_motivo", "Sem motivo registrado")
    PELA_SITUACAO = {
        Situacao.CANCELADA: CANCELADA,
        Situacao.CONTAS_REJEITADAS: CONTAS_REJEITADAS,
    }
    # o parecer da análise que rejeitou vem antes dos outros
    RESULTADOS_DE_REJEICAO = ("rejeit", "reprov", "indefer")


class TiposDeObjeto:
    """Registry: os tipos de objeto, na ordem em que são procurados no objeto da
    transferência (TGV-SAL-012); a primeira classe com um termo no texto vence."""

    TIPOS = (
        Classe(
            "obra",
            "Obras e infraestrutura",
            (
                "obra",
                "constru",
                "pavimenta",
                "asfalt",
                "recape",
                "reforma",
                "cobertura",
                "quadra",
                "pista",
                "revitaliza",
                "restaura",
                "complexo",
                "drenagem",
                "esgot",
                "saneamento",
                "abastecimento de agua",
                "infraestrutura",
                "urbaniza",
                "ponte",
                "edifica",
                "teleferico",
            ),
        ),
        Classe(
            "equipamento",
            "Equipamentos e veículos",
            (
                "aquisic",
                "equipamento",
                "veiculo",
                "onibus",
                "ambulancia",
                "caminhao",
                "trator",
                "maquina",
                "patrulha mecanizada",
                "material permanente",
                "mobiliario",
                "bens",
            ),
        ),
        Classe(
            "evento",
            "Eventos",
            (
                "evento",
                "festival",
                "feira",
                "seminario",
                "congresso",
                "workshop",
                "exposic",
                "campeonato",
                "show",
            ),
        ),
        Classe(
            "capacitacao",
            "Capacitação",
            ("capacitac", "treinamento", "qualificac", "formacao", "curso", "oficina"),
        ),
        Classe(
            "tecnologia",
            "Sistemas e tecnologia",
            (
                "sistema",
                "software",
                "plataforma",
                "digital",
                "informatiza",
                "tecnologia",
                "videomonitoramento",
            ),
        ),
        Classe(
            "servicos",
            "Programas, projetos e serviços",
            (
                "nucleo",
                "programa",
                "projeto",
                "servico",
                "atendimento",
                "funcionamento",
                "custeio",
                "manutenc",
                "incremento",
            ),
        ),
    )
    OUTROS = Classe("outros", "Outros objetos")


@dataclass(frozen=True)
class Motivo:
    """Value Object: o motivo de uma rejeição, de onde ele saiu (``parecer``, ``fonte``
    para a situação na fonte ou ``situacao`` para a do portal) e o trecho que o mostra.
    """

    classe: Classe
    base: str = ""
    trecho: str = ""


class ClassificadorDeMotivo:
    """Strategy: o motivo provável de uma rejeição. Primeiro o parecer registrado, depois a
    situação na fonte, depois a situação do portal (cancelada, contas rejeitadas); o parecer
    sem termo conhecido é "outro motivo", e sem nada, "sem motivo registrado"."""

    def __init__(self, termos=None):
        self.termos = termos or ClassificadorPorTermos(MotivosDeRejeicao.POR_TERMOS)

    def classificar(self, situacao, situacao_na_fonte, parecer):
        if parecer:
            classe, posicao = self.termos.classificar(parecer)
            if classe:
                return Motivo(classe, "parecer", TrechoDoTexto.de(parecer, posicao))
        classe, _ = self.termos.classificar(situacao_na_fonte)
        if classe:
            return Motivo(classe, "fonte", situacao_na_fonte)
        if situacao in MotivosDeRejeicao.PELA_SITUACAO:
            return Motivo(MotivosDeRejeicao.PELA_SITUACAO[situacao], "situacao")
        if parecer:
            return Motivo(MotivosDeRejeicao.OUTRO, "parecer", TrechoDoTexto.de(parecer))
        return Motivo(MotivosDeRejeicao.SEM_MOTIVO)


class PareceresDasRejeitadas:
    """Repository: o parecer que explica cada rejeição, numa consulta só: o da análise que
    rejeitou, se houver; senão, o da última análise com parecer."""

    def __init__(self, texto=TextoComparavel):
        self.texto = texto

    def de(self, rejeitadas):
        escolhidos = {}
        analises = (
            AnaliseDaTransferencia.objects.filter(transferencia__in=rejeitadas)
            .exclude(parecer="")
            .values_list("transferencia_id", "resultado", "parecer")
            .order_by("transferencia_id", "ordem")
        )
        for transferencia, resultado, parecer in analises:
            rejeitou = any(
                termo in self.texto.de(resultado)
                for termo in MotivosDeRejeicao.RESULTADOS_DE_REJEICAO
            )
            anterior = escolhidos.get(transferencia)
            if anterior is None or rejeitou or not anterior[0]:
                escolhidos[transferencia] = (rejeitou, parecer)
        return {chave: parecer for chave, (_, parecer) in escolhidos.items()}


class CausasDeRejeicao:
    """Builder: as causas prováveis das rejeições da seleção (TGV-SAL-011 e 012): o motivo
    registrado, com o trecho do parecer, e a taxa de rejeição por tipo de objeto, contra a
    do conjunto. Rejeição aqui é o grupo "rejeitada ou cancelada" do portal (D3)."""

    EXEMPLOS = 5
    BASES = ("parecer", "fonte", "situacao")
    # um tipo de objeto só é comparado com o conjunto a partir destas decididas
    MINIMO_DE_DECIDIDAS = 5
    # e se destaca quando a taxa dele passa a do conjunto em tantos pontos
    PONTOS_ACIMA = 15

    def __init__(
        self,
        motivos=None,
        objetos=None,
        pareceres=None,
        grupos=GruposDeSituacao,
    ):
        self.motivos = motivos or ClassificadorDeMotivo()
        self.objetos = objetos or ClassificadorPorTermos(TiposDeObjeto.TIPOS)
        self.pareceres = pareceres or PareceresDasRejeitadas()
        self.grupos = grupos

    def montar(self, filtradas):
        rejeitadas_q = Q(situacao__in=self.grupos.situacoes_de(("rejeitada",)))
        decididas = list(
            filtradas.filter(
                situacao__in=self.grupos.situacoes_de(self.grupos.DECIDIDOS)
            )
            .values(
                "pk",
                "numero",
                "ano",
                "orgao",
                "objeto",
                "situacao",
                "situacao_na_fonte",
            )
            .order_by("-ano", "-pk")
        )
        rejeitadas_do_grupo = set(self.grupos.situacoes_de(("rejeitada",)))
        rejeitadas = [d for d in decididas if d["situacao"] in rejeitadas_do_grupo]
        pareceres = self.pareceres.de(filtradas.filter(rejeitadas_q).values("pk"))
        motivos = self.por_motivo(rejeitadas, pareceres)
        objetos = self.por_objeto(decididas, len(rejeitadas))
        return {
            "rejeitadas": len(rejeitadas),
            "decididas": len(decididas),
            "com_parecer": sum(1 for r in rejeitadas if r["pk"] in pareceres),
            "motivos": motivos,
            **objetos,
        }

    def por_motivo(self, rejeitadas, pareceres):
        grupos = {}
        for linha in rejeitadas:
            motivo = self.motivos.classificar(
                linha["situacao"],
                linha["situacao_na_fonte"],
                pareceres.get(linha["pk"]),
            )
            grupo = grupos.setdefault(
                motivo.classe.chave,
                {
                    "chave": motivo.classe.chave,
                    "rotulo": motivo.classe.rotulo,
                    "quantidade": 0,
                    "por_base": {base: 0 for base in self.BASES},
                    "exemplos": [],
                },
            )
            grupo["quantidade"] += 1
            if motivo.base:
                grupo["por_base"][motivo.base] += 1
                grupo["exemplos"].append(self.exemplo(linha, motivo))
        total = len(rejeitadas)
        linhas = sorted(grupos.values(), key=self.ordem_do_motivo)
        for grupo in linhas:
            grupo["percentual"] = round(grupo["quantidade"] * 100 / total, 1)
            # o parecer primeiro, depois os mais recentes
            grupo["exemplos"].sort(key=self.ordem_do_exemplo)
            grupo["exemplos"] = grupo["exemplos"][: self.EXEMPLOS]
        return linhas

    @classmethod
    def ordem_do_motivo(cls, grupo):
        sem_motivo = grupo["chave"] == MotivosDeRejeicao.SEM_MOTIVO.chave
        return (sem_motivo, -grupo["quantidade"], grupo["rotulo"])

    @classmethod
    def ordem_do_exemplo(cls, exemplo):
        return exemplo["base"] != "parecer"

    @classmethod
    def ordem_do_objeto(cls, linha):
        return (-linha["rejeitadas"], linha["rotulo"])

    @classmethod
    def exemplo(cls, linha, motivo):
        return {
            "id": linha["pk"],
            "numero": linha["numero"],
            "ano": linha["ano"],
            "orgao": linha["orgao"],
            "base": motivo.base,
            "trecho": motivo.trecho,
        }

    def tipo_do_objeto(self, objeto):
        classe, _ = self.objetos.classificar(objeto)
        return classe or TiposDeObjeto.OUTROS

    def por_objeto(self, decididas, rejeitadas):
        rejeitadas_do_grupo = set(self.grupos.situacoes_de(("rejeitada",)))
        contagens = {}
        for linha in decididas:
            tipo = self.tipo_do_objeto(linha["objeto"])
            par = contagens.setdefault(tipo.chave, [tipo, 0, 0])
            par[1] += 1
            par[2] += linha["situacao"] in rejeitadas_do_grupo
        geral = round(rejeitadas * 100 / len(decididas), 1) if decididas else None
        ordem = [*TiposDeObjeto.TIPOS, TiposDeObjeto.OUTROS]
        linhas = []
        for tipo in ordem:
            if tipo.chave not in contagens:
                continue
            _, quantidade, rejeitadas_do_tipo = contagens[tipo.chave]
            taxa = round(rejeitadas_do_tipo * 100 / quantidade, 1)
            linhas.append(
                {
                    "chave": tipo.chave,
                    "rotulo": tipo.rotulo,
                    "decididas": quantidade,
                    "rejeitadas": rejeitadas_do_tipo,
                    "taxa": taxa,
                    "acima": quantidade >= self.MINIMO_DE_DECIDIDAS
                    and taxa >= geral + self.PONTOS_ACIMA,
                }
            )
        linhas.sort(key=self.ordem_do_objeto)
        return {
            "taxa_geral": geral,
            "objetos": linhas,
            "grafico_objetos": {
                "chave": "rejeicao_por_objeto",
                "titulo": "Taxa de rejeição por tipo de objeto",
                "tipo": "barras",
                "horizontal": True,
                "formato": "percentual",
                "maximo": 100,
                "categorias": [linha["rotulo"] for linha in linhas],
                "series": [
                    {
                        "nome": "Taxa de rejeição",
                        "valores": [linha["taxa"] for linha in linhas],
                        "cor": "--cor-perigo",
                    }
                ],
            },
        }


@dataclass(frozen=True)
class Sinal:
    """Value Object: uma regra de Western Electric que disparou, o lado da linha central e
    os pontos dela."""

    chave: str
    rotulo: str
    lado: str
    indices: tuple = field(default_factory=tuple)

    @property
    def grave(self):
        return self.chave == RegrasDeWesternElectric.ALEM_DE_3S


class RegrasDeWesternElectric:
    """Strategy: as regras de Western Electric decididas (D5), sobre o desvio padronizado
    de cada ponto (z): um ponto além de 3σ; dois de três seguidos além de 2σ, do mesmo
    lado; oito seguidos do mesmo lado da linha central."""

    ALEM_DE_3S = "alem_de_3s"
    DOIS_DE_TRES = "dois_de_tres"
    OITO_SEGUIDOS = "oito_seguidos"
    ROTULOS = {
        ALEM_DE_3S: "um ponto além de 3σ",
        DOIS_DE_TRES: "dois de três seguidos além de 2σ",
        OITO_SEGUIDOS: "oito seguidos do mesmo lado da média",
    }
    SEGUIDOS = 8

    def avaliar(self, desvios):
        achados = {}
        for lado, sinal in (("abaixo", -1), ("acima", 1)):
            lados = [None if z is None else sinal * z for z in desvios]
            achados[(self.ALEM_DE_3S, lado)] = [
                i for i, z in enumerate(lados) if z is not None and z > 3
            ]
            achados[(self.DOIS_DE_TRES, lado)] = self.dois_de_tres(lados)
            achados[(self.OITO_SEGUIDOS, lado)] = self.seguidos(lados)
        return [
            Sinal(chave, self.ROTULOS[chave], lado, tuple(indices))
            for (chave, lado), indices in achados.items()
            if indices
        ]

    @classmethod
    def dois_de_tres(cls, lados):
        marcados = set()
        for inicio in range(len(lados) - 2):
            janela = [
                i
                for i in range(inicio, inicio + 3)
                if lados[i] is not None and lados[i] > 2
            ]
            if len(janela) >= 2:
                marcados.update(janela)
        return sorted(marcados)

    @classmethod
    def seguidos(cls, lados):
        marcados = []
        corrida = []
        for indice, z in enumerate([*lados, None]):
            if z is not None and z > 0:
                corrida.append(indice)
                continue
            if len(corrida) >= cls.SEGUIDOS:
                marcados.extend(corrida)
            corrida = []
        return marcados


class CartaDeControleP:
    """Builder: a carta de controle p da taxa de aprovação por ano (TGV-SAL-010): a média
    p̄ do período (aprovadas sobre as decididas), os limites de 2σ e 3σ de cada ano pelo
    número de decididas dele, e os sinais das regras de Western Electric. Ano com menos de
    ``MINIMO`` decididas fica fora."""

    MINIMO = 3
    LIMITES = (3, 2)

    def __init__(self, regras=None, grupos=GruposDeSituacao):
        self.regras = regras or RegrasDeWesternElectric()
        self.grupos = grupos

    def contagens(self, filtradas):
        aprovadas = Q(situacao__in=self.grupos.situacoes_de(self.grupos.APROVADOS))
        decididas = Q(situacao__in=self.grupos.situacoes_de(self.grupos.DECIDIDOS))
        return list(
            filtradas.exclude(ano__isnull=True)
            .values("ano")
            .annotate(
                aprovadas=Count("pk", filter=aprovadas),
                decididas=Count("pk", filter=decididas),
            )
            .order_by("ano")
        )

    def montar(self, filtradas):
        linhas = self.contagens(filtradas)
        pontos = [linha for linha in linhas if linha["decididas"] >= self.MINIMO]
        fora = [
            str(linha["ano"])
            for linha in linhas
            if 0 < linha["decididas"] < self.MINIMO
        ]
        decididas = sum(ponto["decididas"] for ponto in pontos)
        if not decididas:
            return {
                "media": None,
                "minimo": self.MINIMO,
                "fora": fora,
                "pontos": [],
                "sinais": [],
                "grafico": None,
            }
        media = sum(ponto["aprovadas"] for ponto in pontos) / decididas
        tabela = [self.ponto(linha, media) for linha in pontos]
        sinais = self.regras.avaliar([ponto["z"] for ponto in tabela])
        for sinal in sinais:
            for indice in sinal.indices:
                tabela[indice]["sinais"].append(sinal.chave)
        return {
            "media": round(media * 100, 1),
            "minimo": self.MINIMO,
            "fora": fora,
            "pontos": tabela,
            "sinais": [
                {
                    "chave": sinal.chave,
                    "rotulo": sinal.rotulo,
                    "lado": sinal.lado,
                    "grave": sinal.grave,
                    "anos": [tabela[i]["ano"] for i in sinal.indices],
                }
                for sinal in sinais
            ],
            "grafico": self.grafico(tabela, media, sinais),
        }

    def ponto(self, linha, media):
        quantidade = linha["decididas"]
        taxa = linha["aprovadas"] / quantidade
        sigma = math.sqrt(media * (1 - media) / quantidade)
        ponto = {
            "ano": str(linha["ano"]),
            "decididas": quantidade,
            "aprovadas": linha["aprovadas"],
            "taxa": round(taxa * 100, 1),
            "z": round((taxa - media) / sigma, 3) if sigma else None,
            "sinais": [],
        }
        for vezes in self.LIMITES:
            ponto[f"inferior_{vezes}s"] = round(max(0, media - vezes * sigma) * 100, 1)
            ponto[f"superior_{vezes}s"] = round(min(1, media + vezes * sigma) * 100, 1)
        return ponto

    def grafico(self, tabela, media, sinais):
        destaques = {}
        for sinal in sinais:
            cor = "--cor-perigo" if sinal.lado == "abaixo" else "--cor-sucesso"
            for indice in sinal.indices:
                destaques[indice] = cor
        return {
            "chave": "carta_de_controle",
            "titulo": "Carta de controle p: taxa de aprovação por ano",
            "tipo": "linhas",
            "formato": "percentual",
            "minimo": 0,
            "maximo": 100,
            "categorias": [ponto["ano"] for ponto in tabela],
            "series": [
                {
                    "nome": "Taxa de aprovação",
                    "valores": [ponto["taxa"] for ponto in tabela],
                    "cor": "--cor-primaria",
                    "destaques": [
                        {"indice": indice, "cor": cor}
                        for indice, cor in sorted(destaques.items())
                    ],
                },
                {
                    "nome": "Média do período",
                    "valores": [round(media * 100, 1)] * len(tabela),
                    "cor": "--cor-texto-suave",
                    "tracejado": True,
                },
            ],
            "faixas": [
                {
                    "nome": f"Limites de {vezes}σ",
                    "inferior": [ponto[f"inferior_{vezes}s"] for ponto in tabela],
                    "superior": [ponto[f"superior_{vezes}s"] for ponto in tabela],
                    "cor": "--cor-aviso",
                    "degraus": True,
                }
                for vezes in self.LIMITES
            ],
        }


@dataclass(frozen=True)
class Achado:
    """Value Object: um achado por regra, com o nível (perigo, aviso ou info), o texto e
    o destino na sala: a aba, com o recorte ou os filtros que mostram o que ele conta.
    """

    chave: str
    nivel: str
    titulo: str
    detalhe: str
    destino: dict = None

    def como_dict(self):
        return {
            "chave": self.chave,
            "nivel": self.nivel,
            "titulo": self.titulo,
            "detalhe": self.detalhe,
            "destino": self.destino,
        }


class AchadosDoDiagnostico:
    """Builder: os achados por regra (TGV-SAL-007, D5), os gatilhos do painel de origem
    aprimorados: a análise parada pela mediana do tempo em análise, a concentração pelo
    índice de Herfindahl-Hirschman e a rejeição anual pela carta de controle."""

    NIVEIS = ("perigo", "aviso", "info")
    FAIXAS = {"concentrado": "perigo", "moderado": "aviso", "desconcentrado": "info"}
    ANALISE_PARADA_EM_DIAS = 180
    # parte das rejeições sem motivo a partir da qual o achado aparece
    SEM_MOTIVO = 50

    @classmethod
    def carteira(cls, rotulo="Ver na carteira", recorte="", filtros=None):
        return {
            "aba": "carteira",
            "rotulo": rotulo,
            "recorte": recorte,
            "filtros": filtros or {},
        }

    def montar(self, alertas, tempo_em_analise, concentracao, carta, causas):
        # no mesmo nível, os prazos primeiro, depois a concentração, a carta e as causas
        achados = [
            *self.de_prazos(alertas, tempo_em_analise),
            *self.de_concentracao(concentracao),
            *self.de_carta(carta),
            *self.de_causas(causas),
        ]
        achados.sort(key=self.ordem_do_achado)
        return [achado.como_dict() for achado in achados]

    @classmethod
    def ordem_do_achado(cls, achado):
        return cls.NIVEIS.index(achado.nivel)

    def de_concentracao(self, concentracao):
        if concentracao["indice"] is None:
            return []
        lider = concentracao["lider"]
        return [
            Achado(
                "concentracao",
                self.FAIXAS[concentracao["faixa"]],
                f"Repasse aprovado {concentracao['faixa']} "
                f"(índice {TextoDeNumero.inteiro(concentracao['indice'])})",
                f"O órgão líder, {lider['orgao']}, tem "
                f"{TextoDeNumero.percentual(lider['percentual'])} do repasse aprovado, "
                f"entre {TextoDeNumero.quantos(concentracao['orgaos'], 'órgão', 'órgãos')}.",
                {"aba": "concentracao", "rotulo": "Ver a concentração"},
            )
        ]

    def de_prazos(self, alertas, tempo_em_analise):
        quantidades = {tipo["chave"]: tipo["quantidade"] for tipo in alertas["tipos"]}
        achados = []
        vencidas = quantidades[RecortesDaSelecao.VENCIDAS.chave]
        if vencidas:
            achados.append(
                Achado(
                    "vencidas",
                    "perigo",
                    f"{TextoDeNumero.quantos(vencidas, 'transferência', 'transferências')} "
                    "com a vigência vencida",
                    "O fim da vigência passou há até um ano, e a situação ainda não "
                    "registra a prestação de contas.",
                    self.carteira(recorte=RecortesDaSelecao.VENCIDAS.chave),
                )
            )
        atrasadas = quantidades[RecortesDaSelecao.CONTAS_ATRASADAS.chave]
        if atrasadas:
            achados.append(
                Achado(
                    "contas_atrasadas",
                    "perigo",
                    f"{TextoDeNumero.quantos(atrasadas, 'prestação', 'prestações')} "
                    "de contas atrasada" + ("" if atrasadas == 1 else "s"),
                    "O prazo da prestação de contas passou, e a fonte ainda não "
                    "registra a entrega.",
                    self.carteira(recorte=RecortesDaSelecao.CONTAS_ATRASADAS.chave),
                )
            )
        achados.extend(self.de_analise(quantidades, tempo_em_analise))
        a_vencer = quantidades[RecortesDaSelecao.A_VENCER.chave]
        if a_vencer:
            achados.append(
                Achado(
                    "a_vencer",
                    "aviso",
                    f"{TextoDeNumero.quantos(a_vencer, 'vigência', 'vigências')} "
                    "terminando em até 90 dias",
                    "Prorrogar ou concluir antes do fim evita a vigência vencida.",
                    self.carteira(recorte=RecortesDaSelecao.A_VENCER.chave),
                )
            )
        return achados

    def de_analise(self, quantidades, tempo_em_analise):
        if not tempo_em_analise:
            return []
        mediana = round(statistics.median(tempo_em_analise))
        detalhe = (
            f"A mediana do tempo em análise é de {TextoDeNumero.quantos(mediana, 'dia', 'dias')}, "
            f"entre {TextoDeNumero.quantos(len(tempo_em_analise), 'proposta', 'propostas')} "
            "com a data de envio."
        )
        paradas = quantidades[RecortesDaSelecao.ANALISE_PARADA.chave]
        if not paradas:
            return [
                Achado(
                    "analise",
                    "info",
                    "Nenhuma proposta em análise há mais de 180 dias",
                    detalhe,
                    self.carteira(recorte=RecortesDaSelecao.ATIVAS.chave),
                )
            ]
        return [
            Achado(
                "analise",
                "perigo" if mediana > self.ANALISE_PARADA_EM_DIAS else "aviso",
                f"{TextoDeNumero.quantos(paradas, 'proposta', 'propostas')} em análise "
                "há mais de 180 dias",
                detalhe,
                self.carteira(recorte=RecortesDaSelecao.ANALISE_PARADA.chave),
            )
        ]

    def de_carta(self, carta):
        if carta["media"] is None:
            return []
        media = TextoDeNumero.percentual(carta["media"])
        achados = []
        for lado, titulo in (("abaixo", "abaixo"), ("acima", "acima")):
            sinais = [s for s in carta["sinais"] if s["lado"] == lado]
            if not sinais:
                continue
            anos = sorted({ano for sinal in sinais for ano in sinal["anos"]})
            if lado == "abaixo":
                nivel = "perigo" if any(s["grave"] for s in sinais) else "aviso"
                filtros = {"situacao": Situacao.REJEITADA.value, "ano": anos[-1]}
                rotulo = f"Ver as rejeitadas de {anos[-1]}"
            else:
                nivel = "info"
                filtros = {"ano": anos[-1]}
                rotulo = f"Ver {anos[-1]} na carteira"
            regras = "; ".join(dict.fromkeys(s["rotulo"] for s in sinais))
            achados.append(
                Achado(
                    f"controle_{lado}",
                    nivel,
                    f"Taxa de aprovação {titulo} do padrão em {', '.join(anos)}",
                    f"Na carta de controle p: {regras}. A média do período é de {media}.",
                    self.carteira(rotulo, filtros=filtros),
                )
            )
        if not carta["sinais"]:
            achados.append(
                Achado(
                    "controle",
                    "info",
                    "Taxa de aprovação sob controle estatístico",
                    f"Nenhum ano dispara as regras da carta de controle p; a média do "
                    f"período é de {media}.",
                )
            )
        return achados

    def de_causas(self, causas):
        if not causas["rejeitadas"]:
            return []
        achados = []
        sem_motivo = next(
            (
                m
                for m in causas["motivos"]
                if m["chave"] == MotivosDeRejeicao.SEM_MOTIVO.chave
            ),
            None,
        )
        if sem_motivo and sem_motivo["percentual"] >= self.SEM_MOTIVO:
            achados.append(
                Achado(
                    "sem_motivo",
                    "info",
                    f"{TextoDeNumero.percentual(sem_motivo['percentual'])} das rejeições "
                    "sem motivo registrado",
                    "A fonte não traz parecer nem motivo na situação delas; as causas por "
                    "tipo de objeto são prováveis.",
                    self.carteira(
                        "Ver as rejeitadas",
                        filtros={"situacao": Situacao.REJEITADA.value},
                    ),
                )
            )
        for objeto in causas["objetos"]:
            if objeto["acima"]:
                achados.append(
                    Achado(
                        f"objeto_{objeto['chave']}",
                        "aviso",
                        f"Rejeição alta em {objeto['rotulo'].lower()}: "
                        f"{TextoDeNumero.percentual(objeto['taxa'])}",
                        f"{TextoDeNumero.inteiro(objeto['rejeitadas'])} de "
                        f"{TextoDeNumero.quantos(objeto['decididas'], 'decidida', 'decididas')}"
                        f", contra {TextoDeNumero.percentual(causas['taxa_geral'])} "
                        "no conjunto.",
                    )
                )
        return achados


class DiagnosticoDaSala:
    """Facade da aba Diagnóstico: a carta, as causas e os achados sobre a seleção, num
    número fixo de consultas (TGV-SAL-063)."""

    def __init__(self, carta, causas, achados, concentracao):
        self.carta = carta
        self.causas = causas
        self.achados = achados
        self.concentracao = concentracao

    @classmethod
    def tempo_em_analise(cls, prazos):
        """Os dias desde o envio das propostas em análise, pelo classificador."""
        return [
            prazo.dias
            for _, prazo in prazos
            if prazo.nivel in ("em_analise", "parada") and prazo.dias is not None
        ]

    def montar(self, filtradas, prazos, alertas):
        carta = self.carta.montar(filtradas)
        causas = self.causas.montar(filtradas)
        achados = self.achados.montar(
            alertas,
            self.tempo_em_analise(prazos),
            self.concentracao.indice(filtradas),
            carta,
            causas,
        )
        return {"achados": achados, "carta": carta, "causas": causas}
