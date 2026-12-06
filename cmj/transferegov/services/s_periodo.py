"""Período de anos do explorador (docs/specs/transferegov/paineis.md, TGV-PAI-010 a 014
e 064): o domínio da seleção, o período em vigor e os atalhos, com a mesma regra do
`IntervaloDeAnos` do v8 (docs/specs/v8/componentes.md, V8-CMP-053)."""

from dataclasses import dataclass

from django.db.models import Max, Min


@dataclass(frozen=True)
class AtalhoDoPeriodo:
    """Value Object: um atalho do período, com os anos que terminam no de hoje; sem
    anos, é o domínio inteiro ("Tudo")."""

    chave: str
    rotulo: str
    anos: int = None


@dataclass(frozen=True)
class DominioDoPeriodo:
    """Value Object: o menor e o maior ano da seleção sem o período, estendidos até o
    ano de hoje, e o ano de hoje."""

    menor: int
    maior: int
    hoje: int

    def limitar(self, ano):
        return min(max(ano, self.menor), self.maior)

    def anos_do(self, atalho):
        """Os anos do atalho dentro do domínio; "Tudo" é o domínio inteiro."""
        if atalho.anos is None:
            return (self.menor, self.maior)
        return (self.limitar(self.hoje - atalho.anos + 1), self.limitar(self.hoje))

    def intervalo(self, atalho):
        """O período que o atalho leva ao endereço; `None` quando é o domínio inteiro."""
        anos = self.anos_do(atalho)
        return None if anos == (self.menor, self.maior) else anos


class PeriodoDaConsulta:
    """Builder do período que acompanha a resposta das três visões do explorador."""

    ATALHOS = (
        AtalhoDoPeriodo("tudo", "Tudo"),
        AtalhoDoPeriodo("10", "10 anos", 10),
        AtalhoDoPeriodo("5", "5 anos", 5),
        AtalhoDoPeriodo("2", "2 anos", 2),
        AtalhoDoPeriodo("ano", "Ano corrente", 1),
    )

    def dominio(self, sem_periodo, hoje):
        """Uma consulta agregada sobre a seleção sem o período (TGV-PAI-064)."""
        extremos = sem_periodo.aggregate(menor=Min("ano"), maior=Max("ano"))
        ano = hoje.year
        return DominioDoPeriodo(
            menor=min(extremos["menor"] or ano, ano),
            maior=max(extremos["maior"] or ano, ano),
            hoje=ano,
        )

    @classmethod
    def rotulo(cls, de, ate):
        if de is not None and ate is not None:
            return str(de) if de == ate else f"{de} a {ate}"
        if de is not None:
            return f"desde {de}"
        if ate is not None:
            return f"até {ate}"
        return ""

    def ativo(self, dominio, de, ate):
        """O atalho do período em vigor: primeiro o de anos que o dá, como no
        componente; sem período, "Tudo"."""
        if de is None and ate is None:
            return "tudo"
        for atalho in self.ATALHOS:
            if atalho.anos is not None and dominio.anos_do(atalho) == (de, ate):
                return atalho.chave
        return "tudo" if (de, ate) == (dominio.menor, dominio.maior) else ""

    def montar(self, sem_periodo, hoje, de, ate):
        dominio = self.dominio(sem_periodo, hoje)
        ativo = self.ativo(dominio, de, ate)
        atalhos = []
        for atalho in self.ATALHOS:
            intervalo = dominio.intervalo(atalho)
            atalhos.append(
                {
                    "chave": atalho.chave,
                    "rotulo": atalho.rotulo,
                    "de": intervalo[0] if intervalo else None,
                    "ate": intervalo[1] if intervalo else None,
                    "ativo": atalho.chave == ativo,
                }
            )
        return {
            "de": de,
            "ate": ate,
            "rotulo": self.rotulo(de, ate),
            "min": dominio.menor,
            "max": dominio.maior,
            "hoje": dominio.hoje,
            "atalhos": atalhos,
        }
