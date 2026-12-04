"""Conversão dos valores da fonte para os campos da transferência
(docs/specs/transferegov/registro-unificado.md, TGV-UNI-003, 011 e 013)."""

from dataclasses import dataclass, fields
from datetime import date
from decimal import Decimal, InvalidOperation


class ConversorDaFonte:
    """Converte os valores de um conteúdo da fonte. O que a fonte não traz fica vazio, e
    o que não se converte também fica vazio, com o campo anotado em
    ``nao_convertidos``: a transformação não falha por isso."""

    CENTAVOS = Decimal("0.01")

    def __init__(self, conteudo):
        self.conteudo = conteudo or {}
        self.nao_convertidos = []

    def vazio(self, valor):
        return valor is None or (isinstance(valor, str) and not valor.strip())

    def anotar(self, campo):
        if campo not in self.nao_convertidos:
            self.nao_convertidos.append(campo)

    def texto(self, campo, tamanho):
        valor = self.conteudo.get(campo)
        if self.vazio(valor):
            return ""
        return " ".join(str(valor).split())[:tamanho]

    def data(self, campo):
        valor = self.conteudo.get(campo)
        if self.vazio(valor):
            return None
        try:
            return date.fromisoformat(str(valor).strip()[:10])
        except ValueError:
            self.anotar(campo)
            return None

    def decimal(self, *campos):
        """O valor do campo, ou a soma dos campos (o valor das especiais é custeio mais
        investimento, TGV-UNI-013). Vazio quando nenhum campo traz valor."""
        total = None
        for campo in campos:
            valor = self.conteudo.get(campo)
            if self.vazio(valor) or isinstance(valor, bool):
                continue
            try:
                numero = Decimal(str(valor).strip())
            except (InvalidOperation, ValueError):
                self.anotar(campo)
                continue
            if not numero.is_finite():
                self.anotar(campo)
                continue
            total = numero if total is None else total + numero
        return None if total is None else total.quantize(self.CENTAVOS)

    def ano(self, campo):
        valor = self.conteudo.get(campo)
        if self.vazio(valor):
            return None
        try:
            ano = int(str(valor).strip())
        except ValueError:
            self.anotar(campo)
            return None
        if not 1900 <= ano <= 2100:
            self.anotar(campo)
            return None
        return ano


@dataclass(frozen=True)
class CamposNormalizados:
    """Value Object: os campos da transferência tirados do conteúdo de uma captura."""

    numero: str = ""
    recebedor: str = ""
    tipo_de_recebedor: str = ""
    orgao: str = ""
    programa: str = ""
    modalidade: str = ""
    situacao_na_fonte: str = ""
    situacao: str = ""
    parlamentar: str = ""
    emenda: str = ""
    ano: int = None
    objeto: str = ""
    valor_global: Decimal = None
    valor_repasse: Decimal = None
    valor_contrapartida: Decimal = None
    data_envio: date = None
    data_resultado: date = None
    data_celebracao: date = None
    vigencia_inicio: date = None
    vigencia_fim: date = None
    vigencia_inconsistente: bool = False
    # do programa (docs/specs/transferegov/programas.md, TGV-PRO-020)
    codigo_do_programa: str = ""
    # do instrumento (docs/specs/transferegov/instrumento.md, TGV-INS-021)
    numero_do_instrumento: str = ""
    situacao_do_instrumento: str = ""
    data_assinatura: date = None
    data_publicacao: date = None
    prazo_prestacao_contas: date = None
    nao_convertidos: tuple = ()

    @classmethod
    def nomes(cls):
        return tuple(campo.name for campo in fields(cls))

    @classmethod
    def comparados(cls):
        """Os campos que entram no histórico (TGV-UNI-040): todos menos a anotação."""
        return tuple(nome for nome in cls.nomes() if nome != "nao_convertidos")
