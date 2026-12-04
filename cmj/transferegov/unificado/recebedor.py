"""Tipo de recebedor (docs/specs/transferegov/registro-unificado.md, TGV-UNI-023, D2)."""

from dataclasses import dataclass

from cmj.transferegov.coleta.alcance import TextoNormalizado
from cmj.transferegov.models import Transferencia

Tipo = Transferencia.TipoDeRecebedor


@dataclass(frozen=True)
class RegraDeRecebedor:
    """Value Object: o tipo, quando todos os termos aparecem no nome ou na natureza
    jurídica, comparados sem acento e sem maiúsculas."""

    tipo: str
    onde: str
    termos: tuple

    NOME = "nome"
    NATUREZA = "natureza"

    def aplica(self, nome, natureza):
        texto = TextoNormalizado.de(nome if self.onde == self.NOME else natureza)
        return all(termo in texto for termo in self.termos)


class ClassificadorPorRegras:
    """Strategy: a primeira regra que se aplica decide; nenhuma decide, "outro"."""

    def __init__(self, regras):
        self.regras = tuple(regras)

    def classificar(self, nome, natureza):
        for regra in self.regras:
            if regra.aplica(nome, natureza):
                return regra.tipo
        return Tipo.OUTRO


class ClassificadorFixo:
    """Strategy: o módulo só tem um tipo de recebedor."""

    def __init__(self, tipo):
        self.tipo = tipo

    def classificar(self, nome, natureza):
        return self.tipo


class ClassificadoresDeRecebedor:
    """Registry das estratégias de cada módulo."""

    @classmethod
    def regra(cls, tipo, onde, *termos):
        return RegraDeRecebedor(tipo, onde, termos)

    @classmethod
    def discricionarias(cls):
        # a natureza "Administração Pública Municipal" também cobre o Fundo Municipal de
        # Saúde, que o nome separa
        return ClassificadorPorRegras(
            (
                cls.regra(
                    Tipo.FUNDO_MUNICIPAL, RegraDeRecebedor.NOME, "FUNDO MUNICIPAL"
                ),
                cls.regra(
                    Tipo.MUNICIPIO,
                    RegraDeRecebedor.NATUREZA,
                    "ADMINISTRACAO PUBLICA MUNICIPAL",
                ),
                cls.regra(
                    Tipo.ENTIDADE,
                    RegraDeRecebedor.NATUREZA,
                    "ORGANIZACAO DA SOCIEDADE CIVIL",
                ),
                cls.regra(Tipo.ORGAO_FEDERAL, RegraDeRecebedor.NATUREZA, "FEDERAL"),
            )
        )

    @classmethod
    def parcerias(cls):
        return ClassificadorPorRegras(
            (
                cls.regra(
                    Tipo.FUNDO_MUNICIPAL,
                    RegraDeRecebedor.NATUREZA,
                    "FUNDO",
                    "MUNICIPAL",
                ),
                cls.regra(Tipo.ENTIDADE, RegraDeRecebedor.NATUREZA, "FUNDACAO PRIVADA"),
                cls.regra(Tipo.ENTIDADE, RegraDeRecebedor.NATUREZA, "COOPERATIVA"),
                cls.regra(Tipo.ENTIDADE, RegraDeRecebedor.NATUREZA, "ASSOCIACAO"),
                cls.regra(
                    Tipo.ENTIDADE,
                    RegraDeRecebedor.NATUREZA,
                    "ORGANIZACAO DA SOCIEDADE CIVIL",
                ),
                cls.regra(Tipo.MUNICIPIO, RegraDeRecebedor.NATUREZA, "MUNICIP"),
                cls.regra(Tipo.ORGAO_FEDERAL, RegraDeRecebedor.NATUREZA, "FEDERAL"),
            )
        )
