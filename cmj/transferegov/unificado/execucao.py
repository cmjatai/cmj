"""Execução financeira de uma transferência
(docs/specs/transferegov/execucao-financeira.md, TGV-FIN-020 a 023).

O mapeamento de cada fonte está nas tabelas "Valores da execução" e "Lançamentos" da spec.
Os detalhes chegam numa lista só, com os detalhes dos detalhes, em tuplas ``(fonte, chave,
conteúdo)``. As somas são simples, sem deduzir anulação (D2).
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from cmj.transferegov.models import LancamentoDaTransferencia
from cmj.transferegov.unificado.conversao import ConversorDaFonte

Tipo = LancamentoDaTransferencia.Tipo


@dataclass(frozen=True)
class LancamentoNormalizado:
    """Value Object: um documento financeiro, sem dado do favorecido (TGV-FIN-022)."""

    chave: str
    tipo: str
    data: date = None
    numero: str = ""
    situacao: str = ""
    valor: Decimal = None


@dataclass(frozen=True)
class ExecucaoLida:
    """Value Object: os valores da execução e os lançamentos de uma transferência."""

    empenhado: Decimal = None
    desembolsado: Decimal = None
    executado: Decimal = None
    saldo: Decimal = None
    lancamentos: tuple = ()


@dataclass(frozen=True)
class LeituraDeLancamento:
    """Value Object: de que campos de uma fonte saem a data, o número, a situação e o
    valor de um lançamento do tipo dado."""

    fonte: str
    tipo: str
    data: str
    numero: str
    situacao: str
    valor: str


class OrdemDosLancamentos:
    """Strategy: o mais recente antes, os sem data no fim, com desempate pela chave."""

    @classmethod
    def de(cls, lancamento):
        sem_data = lancamento.data is None
        dia = -(lancamento.data.toordinal() if lancamento.data else 0)
        return (sem_data, dia, len(lancamento.chave), lancamento.chave)

    @classmethod
    def ordenar(cls, lancamentos):
        return tuple(item for _, item in sorted((cls.de(x), x) for x in lancamentos))


class Execucao:
    """Template Method: os lançamentos das fontes lidas e os valores da execução, que
    cada módulo tira deles (``valores``)."""

    LEITURAS = ()
    ordem = OrdemDosLancamentos

    def ler(self, conteudo, detalhes):
        lancamentos = self.ordem.ordenar(self.lancamentos(detalhes))
        return ExecucaoLida(
            lancamentos=lancamentos, **self.valores(conteudo, detalhes, lancamentos)
        )

    def lancamentos(self, detalhes):
        leituras = {leitura.fonte: leitura for leitura in self.LEITURAS}
        for fonte, chave, registro in detalhes:
            leitura = leituras.get(fonte)
            if leitura is None:
                continue
            c = ConversorDaFonte(registro or {})
            yield LancamentoNormalizado(
                chave=f"{fonte}:{chave}",
                tipo=leitura.tipo,
                data=c.data(leitura.data),
                numero=c.texto(leitura.numero, 60),
                situacao=c.texto(leitura.situacao, 200),
                valor=c.decimal(leitura.valor),
            )

    def valores(self, conteudo, detalhes, lancamentos):
        return {}

    @classmethod
    def soma(cls, lancamentos, tipo):
        """A soma simples dos valores do tipo; vazia quando nenhum lançamento traz
        valor."""
        valores = [
            x.valor for x in lancamentos if x.tipo == tipo and x.valor is not None
        ]
        if not valores:
            return None
        return sum(valores, Decimal(0)).quantize(ConversorDaFonte.CENTAVOS)

    @classmethod
    def mais_recente(cls, lancamentos, tipo):
        """O valor do lançamento mais recente do tipo: a data mais recente, com
        desempate pela maior chave (TGV-FIN-023)."""
        do_tipo = [x for x in lancamentos if x.tipo == tipo]
        if not do_tipo:
            return None
        candidatos = sorted(
            ((x.data or date.min), len(x.chave), x.chave, x.valor) for x in do_tipo
        )
        return candidatos[-1][3]


class ExecucaoNula(Execucao):
    """Null Object: a fonte principal sem execução, como o TED (D1)."""

    def ler(self, conteudo, detalhes):
        return ExecucaoLida()


class ExecucaoDasDiscricionarias(Execucao):
    """Os valores do instrumento, o de maior chave; sem lançamentos: a fonte não tem
    empenho nem pagamento por proposta."""

    FONTE_DO_INSTRUMENTO = "discricionarias/instrumento"

    def valores(self, conteudo, detalhes, lancamentos):
        melhor = None
        for fonte, chave, registro in detalhes:
            if fonte != self.FONTE_DO_INSTRUMENTO:
                continue
            ordem = (len(str(chave)), str(chave))
            if melhor is None or ordem > melhor[0]:
                melhor = (ordem, registro or {})
        if melhor is None:
            return {}
        c = ConversorDaFonte(melhor[1])
        return {
            "empenhado": c.decimal("vl_empenhado_conv"),
            "desembolsado": c.decimal("vl_desembolsado_conv"),
            "saldo": c.decimal("vl_saldo_conta"),
        }


class ExecucaoDasParcerias(Execucao):
    LEITURAS = (
        LeituraDeLancamento(
            "parcerias/empenho-parceria",
            Tipo.EMPENHO,
            "data_emissao",
            "numero_empenho",
            "nome_tipo_empenho",
            "valor_empenho",
        ),
        LeituraDeLancamento(
            "parcerias/documento-habil",
            Tipo.DESEMBOLSO,
            "dt_emissao",
            "nr_documento_habil",
            "in_situacao_dh",
            "vl_documento_habil",
        ),
    )

    def valores(self, conteudo, detalhes, lancamentos):
        return {
            "empenhado": self.soma(lancamentos, Tipo.EMPENHO),
            "desembolsado": self.soma(lancamentos, Tipo.DESEMBOLSO),
        }


class ExecucaoComRelatorio(Execucao):
    """Fundo a fundo e especiais: a soma dos empenhos e o valor executado declarado no
    relatório de gestão mais recente."""

    def valores(self, conteudo, detalhes, lancamentos):
        return {
            "empenhado": self.soma(lancamentos, Tipo.EMPENHO),
            "executado": self.mais_recente(lancamentos, Tipo.RELATORIO),
        }


class ExecucaoDoFundoAFundo(ExecucaoComRelatorio):
    LEITURAS = (
        LeituraDeLancamento(
            "fundoafundo/empenhos",
            Tipo.EMPENHO,
            "data_emissao_empenho",
            "numero_empenho",
            "descricao_situacao_empenho",
            "valor_empenho",
        ),
        LeituraDeLancamento(
            "fundoafundo/relatorios-gestao",
            Tipo.RELATORIO,
            "data_relatorio_gestao",
            "tipo_relatorio_gestao",
            "situacao_relatorio_gestao",
            "valor_executado_relatorio_gestao",
        ),
    )


class ExecucaoDasEspeciais(ExecucaoComRelatorio):
    LEITURAS = (
        LeituraDeLancamento(
            "especiais/empenhos-especiais",
            Tipo.EMPENHO,
            "data_emissao_empenho",
            "numero_empenho",
            "descricao_situacao_empenho",
            "valor_empenho",
        ),
        LeituraDeLancamento(
            "especiais/relatorios-gestao-novos-especiais",
            Tipo.RELATORIO,
            "data_relatorio_gestao_novo",
            "tipo_relatorio_gestao_novo",
            "situacao_relatorio_gestao_novo",
            "valor_executado_relatorio_gestao_novo",
        ),
    )


class RegistroDeExecucoes:
    """Registry: a execução de cada fonte principal; a que não tem, a nula."""

    def __init__(self, execucoes, nula=None):
        self.execucoes = dict(execucoes)
        self.nula = nula or ExecucaoNula()

    @classmethod
    def padrao(cls):
        return cls(
            {
                "discricionarias/propostas": ExecucaoDasDiscricionarias(),
                "parcerias/proposta": ExecucaoDasParcerias(),
                "fundoafundo/planos-acao": ExecucaoDoFundoAFundo(),
                "especiais/planos-acao-especiais": ExecucaoDasEspeciais(),
            }
        )

    def do(self, fonte):
        return self.execucoes.get(fonte, self.nula)
