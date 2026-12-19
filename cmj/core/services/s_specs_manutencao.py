"""Relatório de manutenção das specs (docs/specs/infra/specs-ler.md).

Diz que specs podem estar desatualizadas, porque o código delas mudou depois da
última verificação, e que regras e specs passaram do tamanho. Nada disso é
achado do ``specs_check``: o código de saída é sempre 0. Só lê e imprime; não
usa banco, Django nem cache.
"""

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

if __package__:
    from . import s_specs_ler as leitura
    from . import s_testes_alcance as alcance
else:  # execução direta, sem Django: `python cmj/core/services/s_specs_manutencao.py`
    import s_specs_ler as leitura
    import s_testes_alcance as alcance


@dataclass(frozen=True)
class Atraso:
    """Value Object: os commits que mexeram no código de uma spec sem tocar nela."""

    arquivo: str
    commits: int
    desde: str


@dataclass(frozen=True)
class Excesso:
    """Value Object: a spec ou a regra que passou do limite de palavras."""

    nome: str
    palavras: int


class Frescor:
    """Repository: os commits no ``Código principal:`` posteriores à
    ``Última verificação:`` (INFRA-LER-040 a 042)."""

    DATA = re.compile(r"\d{4}-\d{2}-\d{2}")
    HASH = re.compile(r"`([0-9a-f]{7,40})`")

    def __init__(self, repositorio, grafo, git):
        self.repositorio = repositorio
        self.grafo = grafo
        self.git = git

    def consultar(self):
        """(atrasos, specs sem data nem hash para contar)."""
        codigo = self.grafo.codigo_principal()
        atrasos, sem_data = [], []
        for nome, spec in self.repositorio.specs().items():
            caminhos = codigo.get(nome)
            if not caminhos:  # sem caminho, o rev-list contaria o repositório todo
                continue
            campo = spec.spec.cabecalho.get("Última verificação", "")
            data = self.DATA.search(campo)
            faixa = self._faixa(campo, data)
            if not faixa:
                sem_data.append(nome)
                continue
            commits = self._commits(faixa, caminhos) - self._commits(faixa, [nome])
            if commits:
                desde = data.group(0) if data else self.HASH.search(campo).group(1)
                atrasos.append(Atraso(nome, len(commits), desde))
        atrasos.sort(key=lambda a: (-a.commits, a.arquivo))
        return tuple(atrasos), tuple(sem_data)

    def _faixa(self, campo, data):
        """Os argumentos do ``rev-list``: do hash, se ele é ancestral do ``HEAD``;
        senão, do fim do dia da data. Vale o primeiro de cada um no campo."""
        achado = self.HASH.search(campo)
        if achado and self._ancestral(achado.group(1)):
            return (f"{achado.group(1)}..HEAD",)
        if data:
            return (f"--since={data.group(0)} 23:59:59", "HEAD")
        return ()

    def _ancestral(self, commit):
        try:
            self.git("merge-base", "--is-ancestor", commit, "HEAD")
        except alcance.ErroDeAlcance:  # não é ancestral, ou o git não o conhece
            return False
        return True

    def _commits(self, faixa, caminhos):
        return set(self.git("rev-list", *faixa, "--", *caminhos).split())


class Tamanho:
    """Repository: as specs e as regras em vigor acima do limite (INFRA-LER-043)."""

    LIMITE_DA_REGRA = 80
    LIMITE_DA_SPEC = 2500

    def __init__(self, repositorio, texto_da_regra):
        self.repositorio = repositorio
        self.texto_da_regra = texto_da_regra

    def consultar(self):
        """(specs, regras), cada lista da maior para a menor. A spec conta o que
        o ``--spec`` conta no rodapé: as palavras das regras em vigor."""
        das_specs, das_regras = [], []
        for nome, spec in self.repositorio.specs().items():
            total = 0
            for regra in filter(leitura.em_vigor, spec.regras):
                palavras = len(self.texto_da_regra(regra).split())
                total += palavras
                if palavras > self.LIMITE_DA_REGRA:
                    das_regras.append(Excesso(regra.id, palavras))
            if total > self.LIMITE_DA_SPEC:
                das_specs.append(Excesso(nome, total))
        return self._ordenar(das_specs), self._ordenar(das_regras)

    @staticmethod
    def _ordenar(excessos):
        return tuple(sorted(excessos, key=lambda e: (-e.palavras, e.nome)))


class RelatorioDeManutencao:
    """Facade: junta o frescor e o tamanho no texto do relatório."""

    def __init__(self, frescor, tamanho):
        self.frescor = frescor
        self.tamanho = tamanho

    @classmethod
    def from_settings(cls, raiz=None):
        raiz = Path(raiz or leitura.RAIZ_DO_PROJETO)
        repositorio = leitura.RegrasDasSpecs(raiz)
        grafo = alcance.GrafoDasSpecs(raiz, alcance.ArquivosDoRepositorio(raiz))
        texto_da_regra = leitura.TextoDaRegra(leitura.SemEvidencia())
        return cls(
            Frescor(repositorio, grafo, alcance.Git(raiz)),
            Tamanho(repositorio, texto_da_regra),
        )

    def texto(self):
        return "\n\n".join(
            "\n".join([titulo, *linhas])
            for titulo, linhas in (
                ("Código alterado depois da última verificação", self._frescor()),
                ("Tamanho", self._tamanho()),
            )
        )

    def _frescor(self):
        try:
            atrasos, sem_data = self.frescor.consultar()
        except alcance.ErroDeAlcance as erro:
            return [f"não calculado: {erro}"]
        linhas = [
            f"{a.arquivo}: {a.commits} commit{'' if a.commits == 1 else 's'} "
            f"desde {a.desde}"
            for a in atrasos
        ]
        linhas += [f"{nome}: sem data na Última verificação" for nome in sem_data]
        return linhas or ["nenhuma spec"]

    def _tamanho(self):
        das_specs, das_regras = self.tamanho.consultar()
        linhas = [
            f"{e.nome}: {self._milhar(e.palavras)} palavras na visão de contrato "
            f"(limite {self._milhar(self.tamanho.LIMITE_DA_SPEC)})"
            for e in das_specs
        ]
        linhas += [
            f"{e.nome}: {self._milhar(e.palavras)} palavras "
            f"(limite {self.tamanho.LIMITE_DA_REGRA})"
            for e in das_regras
        ]
        return linhas or ["nenhuma spec nem regra acima do limite"]

    @staticmethod
    def _milhar(numero):
        return f"{numero:,}".replace(",", ".")


class LinhaDeComando:
    """A execução direta do relatório, sem Django."""

    DESCRICAO = (
        "Relatório de manutenção das specs: código alterado depois da última "
        "verificação e specs e regras grandes (docs/specs/infra/specs-ler.md)."
    )

    @classmethod
    def principal(cls, argumentos=None):
        parser = argparse.ArgumentParser(description=cls.DESCRICAO)
        parser.add_argument(
            "--raiz", default=None, help="Pasta do checkout (padrão: a deste arquivo)"
        )
        opcoes = parser.parse_args(argumentos)
        print(RelatorioDeManutencao.from_settings(opcoes.raiz).texto())
        return 0


if __name__ == "__main__":
    sys.exit(LinhaDeComando.principal())
