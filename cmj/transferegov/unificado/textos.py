"""Textos da justificativa e análises da transferência
(docs/specs/transferegov/justificativas.md, TGV-JUS-020 a 022).

O mapeamento de cada fonte está nas tabelas "Textos da transferência" e "Análises da
transferência" da spec. Os detalhes chegam numa lista só, com os detalhes dos detalhes, em
tuplas ``(fonte, chave, conteúdo)``. Os textos chegam já mascarados pela coleta
(TGV-JUS-003); aqui só se tiram os espaços das pontas e se unificam as quebras de linha.
"""

from dataclasses import dataclass
from datetime import date

from cmj.transferegov.models import TextoDaTransferencia
from cmj.transferegov.unificado.conversao import ConversorDaFonte

Tipo = TextoDaTransferencia.Tipo


class TextoLivre:
    """Value Object: o texto da fonte com as quebras de linha dele, sem os espaços das
    pontas; vazio quando a fonte não traz texto."""

    @classmethod
    def de(cls, valor):
        if not isinstance(valor, str):
            return ""
        return valor.replace("\r\n", "\n").replace("\r", "\n").strip()


@dataclass(frozen=True)
class TextoNormalizado:
    """Value Object: um texto da justificativa, com o tipo."""

    tipo: str
    texto: str


@dataclass(frozen=True)
class AnaliseNormalizada:
    """Value Object: uma análise, com a data, o tipo, o resultado e o parecer."""

    chave: str
    data: date = None
    tipo: str = ""
    resultado: str = ""
    parecer: str = ""


class Textos:
    """Template Method: os textos de uma captura principal, na ordem da tabela da spec.
    ``fonte`` é a fonte de detalhe que traz os textos; sem ela, eles vêm do conteúdo da
    própria captura (TGV-JUS-021)."""

    fonte = None
    CAMPOS = ()  # (tipo, campo), na ordem da tabela

    def origem(self, conteudo, detalhes):
        if self.fonte is None:
            return conteudo or {}
        for fonte, _, registro in detalhes:
            if fonte == self.fonte:
                return registro or {}
        return {}

    def textos(self, conteudo, detalhes):
        origem = self.origem(conteudo, detalhes)
        textos = (
            TextoNormalizado(tipo, TextoLivre.de(origem.get(campo)))
            for tipo, campo in self.CAMPOS
        )
        return tuple(texto for texto in textos if texto.texto)


class TextosNulos(Textos):
    """Null Object: a fonte principal sem textos."""

    def textos(self, conteudo, detalhes):
        return ()


class TextosDasDiscricionarias(Textos):
    fonte = "discricionarias/justificativas-proposta"
    CAMPOS = (
        (Tipo.JUSTIFICATIVA, "justificativa"),
        (Tipo.DIAGNOSTICO, "problema_a_ser_resolvido"),
        (Tipo.OBJETIVOS, "relacao_proposta_objetivos_pro"),
        (Tipo.PUBLICO_ALVO, "publico_alvo"),
        (Tipo.RESULTADOS, "resultados_esperados"),
        (Tipo.INTERESSES, "caracterizacao_interesses_reci"),
    )


class TextosDasParcerias(Textos):
    CAMPOS = (
        (Tipo.DIAGNOSTICO, "ds_problema_proposta"),
        (Tipo.OBJETIVOS, "ds_relacao_proposta_objetivo_diretrizes"),
        (Tipo.PUBLICO_ALVO, "ds_publico_alvo_proposta"),
        (Tipo.RESULTADOS, "ds_resultado_esperado_proposta"),
    )


class TextosDoFundoAFundo(Textos):
    CAMPOS = (
        (Tipo.DIAGNOSTICO, "diagnostico_plano_acao"),
        (Tipo.OBJETIVOS, "objetivos_plano_acao"),
    )


class TextosDoTed(Textos):
    CAMPOS = ((Tipo.JUSTIFICATIVA, "tx_justificativa_plano_acao"),)


@dataclass(frozen=True)
class LeituraDeAnalise:
    """Value Object: de que campos de uma fonte saem a data, o tipo, o resultado e o
    parecer de uma análise. Campo vazio: a fonte não o tem."""

    fonte: str
    data: str = ""
    tipo: str = ""
    resultado: str = ""
    parecer: str = ""


class OrdemDasAnalises:
    """Strategy: a mais recente antes, as sem data no fim, com desempate pela chave
    (TGV-JUS-022)."""

    @classmethod
    def de(cls, analise):
        sem_data = analise.data is None
        dia = -(analise.data.toordinal() if analise.data else 0)
        return (sem_data, dia, len(analise.chave), analise.chave)

    @classmethod
    def ordenar(cls, analises):
        return tuple(item for _, item in sorted((cls.de(a), a) for a in analises))


class Analises:
    """Template Method: as análises dos detalhes de uma captura principal, uma por
    registro das fontes lidas, em ordem; ``tipo`` pode ser trocado pelo módulo."""

    LEITURAS = ()
    ordem = OrdemDasAnalises

    def analises(self, conteudo, detalhes):
        leituras = {leitura.fonte: leitura for leitura in self.LEITURAS}
        analises = []
        for fonte, chave, registro in detalhes:
            leitura = leituras.get(fonte)
            if leitura is None:
                continue
            c = ConversorDaFonte(registro or {})
            analises.append(
                AnaliseNormalizada(
                    chave=f"{fonte}:{chave}",
                    data=c.data(leitura.data) if leitura.data else None,
                    tipo=self.tipo(c, leitura),
                    resultado=(
                        c.texto(leitura.resultado, 200) if leitura.resultado else ""
                    ),
                    parecer=(
                        TextoLivre.de(c.conteudo.get(leitura.parecer))
                        if leitura.parecer
                        else ""
                    ),
                )
            )
        return self.ordem.ordenar(analises)

    def tipo(self, c, leitura):
        return c.texto(leitura.tipo, 300) if leitura.tipo else ""


class AnalisesNulas(Analises):
    """Null Object: a fonte principal sem análises."""

    def analises(self, conteudo, detalhes):
        return ()


class AnalisesDasParcerias(Analises):
    """O tipo é a fase e, entre parênteses, os tipos de análise da lista."""

    LEITURAS = (
        LeituraDeAnalise(
            "parcerias/analise-proposta",
            "dh_analise_proposta",
            "in_fase_analise",
            "in_resultado_analise",
            "ds_parecer",
        ),
    )

    def tipo(self, c, leitura):
        fase = c.texto(leitura.tipo, 200)
        lista = c.conteudo.get("tipos_analise")
        tipos = []
        if isinstance(lista, list):
            for item in lista:
                if isinstance(item, dict):
                    nome = ConversorDaFonte(item).texto("tp_analise", 60)
                    if nome and nome not in tipos:
                        tipos.append(nome)
        if tipos:
            return f"{fase} ({', '.join(sorted(tipos))})".strip()[:300]
        return fase


class AnalisesDoFundoAFundo(Analises):
    LEITURAS = (
        LeituraDeAnalise(
            "fundoafundo/planos-acao-analises",
            "data_analise_plano_acao",
            "tipo_analise_plano_acao",
            "tipo_resultado_analise_plano_acao",
            "parecer_analise_plano_acao",
        ),
    )


class AnalisesDasEspeciais(Analises):
    LEITURAS = (
        LeituraDeAnalise(
            "especiais/planos-trabalho-analises-especiais",
            "data_analise_pt",
            "nome_orgao_analise_pt",
            "situacao_parecer_analise_pt",
            "texto_parecer_analise_pt",
        ),
    )


class AnalisesDoTed(Analises):
    LEITURAS = (
        LeituraDeAnalise(
            "ted/planos-acao-analises",
            resultado="resultado_analise",
            parecer="tx_justificativa_analise",
        ),
        LeituraDeAnalise(
            "ted/planos-acao-pareceres",
            "dt_data_parecer",
            "tp_analise_parecer",
            "resultado_parecer",
            "tx_parecer",
        ),
    )


class RegistroDeTextos:
    """Registry: os textos e as análises de cada fonte principal; a que não tem, os
    nulos."""

    def __init__(self, textos, analises):
        self.textos = dict(textos)
        self.analises = dict(analises)

    @classmethod
    def padrao(cls):
        return cls(
            {
                "discricionarias/propostas": TextosDasDiscricionarias(),
                "parcerias/proposta": TextosDasParcerias(),
                "fundoafundo/planos-acao": TextosDoFundoAFundo(),
                "ted/planos-acao": TextosDoTed(),
            },
            {
                "parcerias/proposta": AnalisesDasParcerias(),
                "fundoafundo/planos-acao": AnalisesDoFundoAFundo(),
                "especiais/planos-acao-especiais": AnalisesDasEspeciais(),
                "ted/planos-acao": AnalisesDoTed(),
            },
        )

    def textos_de(self, fonte):
        return self.textos.get(fonte, TextosNulos())

    def analises_de(self, fonte):
        return self.analises.get(fonte, AnalisesNulas())
