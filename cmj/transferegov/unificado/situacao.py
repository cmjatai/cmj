"""Situação normalizada (docs/specs/transferegov/registro-unificado.md, TGV-UNI-020 a
022, D1)."""

from cmj.transferegov.coleta.alcance import TextoNormalizado
from cmj.transferegov.coleta.catalogo import Modulo
from cmj.transferegov.models import Transferencia

Situacao = Transferencia.Situacao


class MapaDeSituacao:
    """Registry: leva o texto da fonte de cada módulo à situação normalizada. O texto é
    comparado sem acento, sem maiúsculas e sem a diferença entre espaço e sublinhado.
    Nas discricionárias, o texto é o grupo que a própria fonte dá à situação."""

    PADRAO = {
        Modulo.DISCRICIONARIAS: {
            "Aprovadas": Situacao.APROVADA,
            "Rejeitadas": Situacao.REJEITADA,
            "Em Análise pelo Órgão Concedente": Situacao.EM_ANALISE,
            "Cadastradas": Situacao.CADASTRADA,
            "Em Complementação pelo Estado/Município": Situacao.EM_COMPLEMENTACAO,
        },
        Modulo.PARCERIAS: {
            "Aprovada": Situacao.APROVADA,
            "Rejeitada": Situacao.REJEITADA,
            "Em Análise": Situacao.EM_ANALISE,
        },
        Modulo.FUNDO_A_FUNDO: {
            "AUTORIZADO": Situacao.APROVADA,
            "EM COMPLEMENTACAO": Situacao.EM_COMPLEMENTACAO,
            "REJEITADO": Situacao.REJEITADA,
        },
        Modulo.ESPECIAIS: {
            "CIENTE": Situacao.ACEITA,
            "IMPEDIDO": Situacao.REJEITADA,
        },
        Modulo.TED: {
            "APROVADO": Situacao.APROVADA,
            "REJEITADO": Situacao.REJEITADA,
            "EM ELABORACAO": Situacao.CADASTRADA,
        },
    }

    def __init__(self, mapas):
        self.mapas = {
            modulo: {self.chave(texto): situacao for texto, situacao in mapa.items()}
            for modulo, mapa in mapas.items()
        }

    @classmethod
    def padrao(cls):
        return cls(cls.PADRAO)

    @classmethod
    def chave(cls, texto):
        return TextoNormalizado.de(str(texto or "").replace("_", " "))

    def normalizar(self, modulo, texto):
        """A situação normalizada, ou "outra" quando o texto não está no mapa
        (TGV-UNI-021)."""
        return self.mapas.get(modulo, {}).get(self.chave(texto), Situacao.OUTRA)


class MapaDeSituacaoDoInstrumento:
    """Registry: leva o texto da situação do instrumento à situação normalizada, nos
    módulos em que o instrumento diz se a transferência está em execução
    (docs/specs/transferegov/instrumento.md, TGV-INS-022, D4 e D5). Texto fora do mapa,
    ou conhecido e sem decisão (``None``), não decide: vale a situação da proposta ou do
    plano."""

    PADRAO = {
        Modulo.DISCRICIONARIAS: {
            "Em execução": Situacao.EM_EXECUCAO,
            "Aguardando Prestação de Contas": Situacao.AGUARDANDO_CONTAS,
            "Prestação de Contas enviada para Análise": Situacao.EM_PRESTACAO_CONTAS,
            "Prestação de Contas em Análise": Situacao.EM_PRESTACAO_CONTAS,
            "Prestação de Contas Comprovada em Análise": Situacao.EM_PRESTACAO_CONTAS,
            "Prestação de Contas em Complementação": Situacao.EM_PRESTACAO_CONTAS,
            "Prestação de Contas Concluída": Situacao.CONCLUIDA,
            "Prestação de Contas Aprovada": Situacao.CONCLUIDA,
            "Prestação de Contas Aprovada com Ressalvas": Situacao.CONCLUIDA,
            "Prestação de Contas Rejeitada": Situacao.CONTAS_REJEITADAS,
            "Convênio Anulado": Situacao.CANCELADA,
            "Convênio Rescindido": Situacao.CANCELADA,
            "Cancelado": Situacao.CANCELADA,
            # o convênio ainda não assinado (D5)
            "Proposta/Plano de Trabalho Aprovado": None,
        },
        Modulo.TED: {
            "CUMPRIMENTO_OBJETO_INICIADO": Situacao.EM_EXECUCAO,
        },
    }

    def __init__(self, mapas):
        self.mapas = {
            modulo: {
                MapaDeSituacao.chave(texto): situacao
                for texto, situacao in mapa.items()
            }
            for modulo, mapa in mapas.items()
        }

    @classmethod
    def padrao(cls):
        return cls(cls.PADRAO)

    @classmethod
    def vazio(cls):
        """Null Object: nenhum módulo tem o instrumento no mapa."""
        return cls({})

    def tem_mapa(self, modulo):
        return modulo in self.mapas

    def conhece(self, modulo, texto):
        """Se o texto está no mapa, decida ou não."""
        return MapaDeSituacao.chave(texto) in self.mapas.get(modulo, {})

    def normalizar(self, modulo, texto):
        """A situação normalizada, ou ``None`` quando o texto não decide."""
        if not texto:
            return None
        return self.mapas.get(modulo, {}).get(MapaDeSituacao.chave(texto))
