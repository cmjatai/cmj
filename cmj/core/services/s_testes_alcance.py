"""Alcance dos testes de uma tarefa (docs/specs/infra/testes.md).

Lê o diff do branch e o grafo das specs (arquivo de código -> regra -> teste) e
monta, por degrau, os comandos de teste que a tarefa precisa rodar. Só imprime:
não executa teste nem altera arquivo. Não usa banco nem Django.
"""

import argparse
import ast
import fnmatch
import json
import re
import shlex
import subprocess
import sys
import tomllib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar

if __package__:
    from . import s_specs_check as specs
else:  # execução direta, sem Django: `python cmj/core/services/s_testes_alcance.py`
    import s_specs_check as specs

ARQUIVO_DE_CONFIGURACAO = Path(__file__).with_name("testes_alcance.toml")
RAIZ_DO_PROJETO = Path(__file__).resolve().parents[3]


class ErroDeAlcance(Exception):
    """O alcance não pôde ser calculado: base inexistente ou pasta sem git."""


# --- Configuração ------------------------------------------------------------


@dataclass(frozen=True)
class Ambiente:
    """Value Object: as variáveis que vão à frente do comando e, se o ambiente só roda parte
    da suíte de referência, os padrões dessa parte (INFRA-TST-015 e 019)."""

    variaveis: str = ""
    suite: tuple = ()

    # o valor não aceita nada que o shell interprete
    FORMATO: ClassVar = re.compile(
        r"[A-Z_][A-Z0-9_]*=[\w.:/-]+(?: [A-Z_][A-Z0-9_]*=[\w.:/-]+)*", re.ASCII
    )

    @classmethod
    def from_dados(cls, dados):
        variaveis = dados["variaveis"]
        if not cls.FORMATO.fullmatch(variaveis):
            raise ErroDeAlcance(f"ambiente inválido na configuração: {variaveis!r}")
        return cls(variaveis, tuple(dados.get("suite", ())))

    def parte_da(self, suite):
        if not self.suite:
            return suite
        return [
            caminho
            for caminho in suite
            if any(fnmatch.fnmatchcase(caminho, padrao) for padrao in self.suite)
        ]


@dataclass(frozen=True)
class Gatilho:
    """Value Object: alteração que dispara o degrau largo (INFRA-TST-017)."""

    motivo: str
    caminhos: tuple
    ambientes: tuple = ()

    def dispara(self, arquivo):
        return any(fnmatch.fnmatchcase(arquivo, padrao) for padrao in self.caminhos)


@dataclass(frozen=True)
class Sentinela:
    """Value Object: testes que varrem o código e rodam no degrau 2 quando o diff
    tem arquivo dos caminhos vigiados, mesmo sem ligação pelas specs (INFRA-TST-022)."""

    motivo: str
    quando: tuple
    testes: tuple

    def vigia(self, arquivo):
        return any(fnmatch.fnmatchcase(arquivo, padrao) for padrao in self.quando)


@dataclass(frozen=True)
class ConfiguracaoDoAlcance:
    """Value Object: o que não vem do grafo das specs."""

    gatilhos: tuple = ()
    sentinelas: tuple = ()
    ignorados: tuple = ()
    documentos: tuple = ()
    ambiente_do_teste: dict = field(default_factory=dict)
    paralelo_a_partir_de: int = 8

    @classmethod
    def from_arquivo(cls, caminho=ARQUIVO_DE_CONFIGURACAO):
        dados = tomllib.loads(Path(caminho).read_text(encoding="utf-8"))
        ambientes = {
            nome: Ambiente.from_dados(ambiente)
            for nome, ambiente in dados.get("ambientes", {}).items()
        }
        return cls(
            gatilhos=tuple(
                Gatilho(
                    motivo=g["motivo"],
                    caminhos=tuple(g["caminhos"]),
                    ambientes=tuple(
                        cls._ambiente(ambientes, nome)
                        for nome in g.get("ambientes", ())
                    ),
                )
                for g in dados.get("gatilhos", ())
            ),
            sentinelas=tuple(
                Sentinela(
                    motivo=s["motivo"],
                    quando=tuple(s["quando"]),
                    testes=tuple(s["testes"]),
                )
                for s in dados.get("sentinelas", ())
            ),
            ignorados=tuple(dados.get("ignorados", ())),
            documentos=tuple(dados.get("documentos", ())),
            ambiente_do_teste={
                teste: cls._ambiente(ambientes, nome)
                for teste, nome in dados.get("ambiente_do_teste", {}).items()
            },
            paralelo_a_partir_de=int(dados.get("paralelo_a_partir_de", 8)),
        )

    @classmethod
    def _ambiente(cls, ambientes, nome):
        if nome not in ambientes:
            raise ErroDeAlcance(f"ambiente que a configuração não define: {nome!r}")
        return ambientes[nome]

    def ignorado(self, arquivo):
        return self._casa(arquivo, self.ignorados)

    def documento(self, arquivo):
        return self._casa(arquivo, self.documentos)

    @staticmethod
    def _casa(arquivo, padroes):
        return any(fnmatch.fnmatchcase(arquivo, padrao) for padrao in padroes)


# --- Leitura do repositório ----------------------------------------------------


class Git:
    """A peça que chama o git: lista de argumentos, sem shell (INFRA-TST-040)."""

    def __init__(self, raiz):
        self.raiz = Path(raiz)

    def __call__(self, *argumentos):
        try:
            return subprocess.run(
                ["git", *argumentos],
                cwd=self.raiz,
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        except (OSError, subprocess.CalledProcessError) as erro:
            raise ErroDeAlcance(f"git {argumentos[0]} falhou: {erro}") from erro


class DiffDoBranch:
    """Os arquivos que o branch alterou: os commits desde a base, o que está sem
    commit e os arquivos novos (INFRA-TST-001)."""

    def __init__(self, base="master", git=None):
        self.base = base
        self.git = git

    @property
    def descricao(self):
        return f"base {self.base}"

    def arquivos(self):
        referencia = self.ponto_comum()
        nomes = set(
            self.git("diff", "--name-only", "--no-renames", "-z", referencia).split(
                "\0"
            )
        )
        nomes |= set(
            self.git("ls-files", "--others", "--exclude-standard", "-z").split("\0")
        )
        return sorted(nome for nome in nomes if nome)

    def ponto_comum(self):
        """O commit de onde o branch saiu."""
        if not self.base or self.base.startswith("-"):
            raise ErroDeAlcance(f"base inválida: {self.base!r}")
        for referencia in (self.base, f"origin/{self.base}"):
            try:
                return self.git("merge-base", "HEAD", referencia).strip()
            except ErroDeAlcance:
                continue
        raise ErroDeAlcance(f"base {self.base!r} não encontrada no repositório")


class ArquivosInformados:
    """Lista de arquivos dada na linha de comando, no lugar do diff."""

    descricao = "arquivos informados"

    def __init__(self, arquivos):
        self._arquivos = sorted(
            {a.strip().removeprefix("./") for a in arquivos if a.strip()}
        )

    def arquivos(self):
        return list(self._arquivos)


class ArquivosDoRepositorio:
    """Repository: os arquivos do checkout e quais deles são testes Python."""

    RE_TESTE = re.compile(r"(^|/)(test_[^/]*\.py|tests\.py)$")
    FORA_DOS_TESTES = ("_frontend/", "node_modules/", "cmj/legacy_cep/")

    def __init__(self, raiz, extras=()):
        self.raiz = Path(raiz)
        self._extras = tuple(extras)
        self._todos = None
        self._textos = {}

    @property
    def todos(self):
        if self._todos is None:
            versionados = {
                str(p.relative_to(self.raiz))
                for p in specs.arquivos_versionados(self.raiz)
            }
            self._todos = versionados | {e for e in self._extras if self.existe(e)}
        return self._todos

    def existe(self, arquivo):
        return (self.raiz / arquivo).is_file()

    def e_teste(self, arquivo):
        return bool(self.RE_TESTE.search(arquivo)) and not arquivo.startswith(
            self.FORA_DOS_TESTES
        )

    def testes_em(self, pasta=""):
        prefixo = pasta.rstrip("/") + "/" if pasta else ""
        return sorted(
            a
            for a in self.todos
            if a.startswith(prefixo) and self.e_teste(a) and self.existe(a)
        )

    def texto(self, arquivo):
        if arquivo not in self._textos:
            try:
                self._textos[arquivo] = (self.raiz / arquivo).read_text(
                    encoding="utf-8"
                )
            except (OSError, UnicodeDecodeError):
                self._textos[arquivo] = None
        return self._textos[arquivo]


class GrafoDasSpecs:
    """Repository: as ligações arquivo de código -> regra -> teste que as specs
    guardam e o ``specs_check`` confere."""

    def __init__(self, raiz, arquivos):
        self.raiz = Path(raiz)
        self.arquivos = arquivos
        self._specs_carregadas = False
        self._testes_carregados = False
        self._regras_do_arquivo = defaultdict(set)
        self._testes_do_id = defaultdict(set)
        self._codigo_da_spec = {}
        self._testes_da_spec = {}

    def regras_que_citam(self, arquivo):
        """IDs das regras em vigor com evidência no arquivo."""
        self._carregar_specs()
        return set(self._regras_do_arquivo.get(arquivo, ()))

    def codigo_principal(self):
        """Spec -> os caminhos do ``Código principal:`` dela."""
        self._carregar_specs()
        return dict(self._codigo_da_spec)

    def testes_das_regras(self, ids):
        """Arquivo de teste Python -> IDs, entre os dados, que ele liga."""
        self._carregar_testes()
        testes = defaultdict(set)
        for id_ in ids:
            for teste in self._testes_do_id.get(id_, ()):
                testes[teste].add(id_)
        return dict(testes)

    def specs_do_codigo(self, arquivo):
        """Specs com o arquivo no ``Código principal:`` (arquivo, pasta ou padrão)."""
        self._carregar_specs()
        return sorted(
            spec
            for spec, caminhos in self._codigo_da_spec.items()
            if any(self._cobre(caminho, arquivo) for caminho in caminhos)
        )

    def testes_da_spec(self, spec):
        self._carregar_specs()
        return list(self._testes_da_spec.get(spec, ()))

    def suite_de_referencia(self):
        """Os testes Python dos cabeçalhos de todas as specs (INFRA-TST-018)."""
        self._carregar_specs()
        return sorted({t for testes in self._testes_da_spec.values() for t in testes})

    def citado(self, arquivo):
        self._carregar_specs()
        return (
            arquivo in self._regras_do_arquivo
            or bool(self.specs_do_codigo(arquivo))
            or any(
                self._cobre(teste, arquivo)
                for testes in self._testes_da_spec.values()
                for teste in testes
            )
        )

    @staticmethod
    def _cobre(caminho, arquivo):
        if "*" in caminho:
            return fnmatch.fnmatchcase(arquivo, caminho)
        caminho = caminho.rstrip("/")
        return arquivo == caminho or arquivo.startswith(caminho + "/")

    @staticmethod
    def _caminhos(valor):
        caminhos = []
        for caminho in specs.RE_CAMINHO.findall(valor):
            caminho = caminho.split(":", 1)[0].rstrip(",")
            if "/" in caminho and "<" not in caminho:
                caminhos.append(caminho)
        return caminhos

    def _carregar_specs(self):
        if self._specs_carregadas:
            return
        self._specs_carregadas = True
        for caminho in specs.arquivos_spec(self.raiz):
            spec = specs.ler_spec(self.raiz, caminho)
            cabecalho = spec.cabecalho
            self._codigo_da_spec[spec.arquivo] = self._caminhos(
                cabecalho.get("Código principal", "")
            )
            self._testes_da_spec[spec.arquivo] = [
                teste.rstrip("/")
                for teste in self._caminhos(cabecalho.get("Testes", ""))
                if "*" not in teste
                and not teste.startswith("_frontend/")
                and (self.raiz / teste).exists()
            ]
            for regra in spec.regras:
                if regra.seg or regra.status == "retirada":
                    continue
                for evidencia in specs.RE_EVIDENCIA.finditer(regra.texto):
                    self._regras_do_arquivo[evidencia.group(1)].add(regra.id)

    def _carregar_testes(self):
        """À parte das specs: só ``testes_das_regras`` lê os testes."""
        if self._testes_carregados:
            return
        self._testes_carregados = True
        for teste in self.arquivos.testes_em():
            texto = self.arquivos.texto(teste)
            if not texto or "mark.spec" not in texto:
                continue
            marcas, _erros = specs.marcas_python(self.raiz, self.raiz / teste)
            for id_, arquivo, _linha in marcas:
                self._testes_do_id[id_].add(arquivo)


class ImportadoresDoModulo:
    """Os arquivos de teste do mesmo app que importam um módulo (INFRA-TST-009)."""

    PACOTES_DE_APPS = ("cmj", "sapl")

    def __init__(self, arquivos):
        self.arquivos = arquivos

    def do_arquivo(self, arquivo):
        modulo = self._modulo(arquivo)
        ultimo_nome = modulo.rsplit(".", 1)[-1]
        achados = []
        for teste in self.arquivos.testes_em(self._pasta_do_app(arquivo)):
            texto = self.arquivos.texto(teste)
            if texto and ultimo_nome in texto and self._importa(texto, teste, modulo):
                achados.append(teste)
        return achados

    @staticmethod
    def _modulo(arquivo):
        partes = arquivo[: -len(".py")].split("/")
        if partes[-1] == "__init__":
            partes.pop()
        return ".".join(partes)

    def _pasta_do_app(self, arquivo):
        partes = arquivo.split("/")
        if partes[0] in self.PACOTES_DE_APPS and len(partes) > 2:
            return "/".join(partes[:2])
        return partes[0] if len(partes) > 1 else ""

    def _importa(self, texto, teste, modulo):
        try:
            arvore = ast.parse(texto)
        except SyntaxError:
            return False
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes = [alias.name for alias in no.names]
            elif isinstance(no, ast.ImportFrom):
                origem = self._origem(no, teste)
                nomes = [origem] + [f"{origem}.{alias.name}" for alias in no.names]
            else:
                continue
            if any(n == modulo or n.startswith(modulo + ".") for n in nomes):
                return True
        return False

    @staticmethod
    def _origem(no, teste):
        if not no.level:
            return no.module or ""
        pacote = teste.split("/")[:-1]
        pacote = pacote[: len(pacote) - (no.level - 1)]
        return ".".join(pacote + ([no.module] if no.module else []))


# --- Alvos e classificação -----------------------------------------------------


@dataclass(frozen=True)
class Alvo:
    """Value Object: um teste a rodar e a aresta que o trouxe."""

    PYTEST = "pytest"
    VITEST_V8 = "vitest-v8"
    TESTE_V2018 = "teste-v2018"

    tipo: str
    origem: str
    via: str
    caminho: str = ""
    ids: frozenset = frozenset()

    @staticmethod
    def arquivo_de(caminho):
        """O arquivo ou a pasta de um alvo do pytest, sem o ``::teste``."""
        return caminho.split("::", 1)[0]


class Classificador:
    """Strategy: o que um tipo de arquivo do diff pede de teste. O classificador
    que ``encerra`` é o último consultado para o arquivo; ``sem_teste`` é o que o
    relatório diz quando o arquivo devia ter teste e não tem, e ``dispensa_teste``
    tira o arquivo dessa lista."""

    encerra = True
    sem_teste = ""
    dispensa_teste = False

    def aceita(self, arquivo):
        raise NotImplementedError

    def alvos(self, arquivo):
        return []


class SaidaDeBuild(Classificador):
    """Saída de build e arquivo gerado não pedem teste (INFRA-TST-013)."""

    def __init__(self, configuracao):
        self.configuracao = configuracao

    def aceita(self, arquivo):
        return self.configuracao.ignorado(arquivo)


class ArquivoDeTeste(Classificador):
    """O arquivo de teste alterado roda inteiro (INFRA-TST-005)."""

    def __init__(self, arquivos):
        self.arquivos = arquivos

    def aceita(self, arquivo):
        return self.arquivos.e_teste(arquivo)

    def alvos(self, arquivo):
        if not self.arquivos.existe(arquivo):
            return []
        return [Alvo(Alvo.PYTEST, arquivo, "o próprio arquivo", caminho=arquivo)]


class ApoioDeTeste(Classificador):
    """Arquivo de uma pasta de testes que não é teste: fixture, dado, módulo de
    apoio (INFRA-TST-006)."""

    sem_teste = "nenhum teste da pasta cita o arquivo"

    def __init__(self, arquivos):
        self.arquivos = arquivos

    def aceita(self, arquivo):
        return "/tests/" in "/" + arquivo and not arquivo.startswith(
            self.arquivos.FORA_DOS_TESTES
        )

    def alvos(self, arquivo):
        pasta, nome = arquivo.rsplit("/", 1)
        if nome == "conftest.py":
            return [Alvo(Alvo.PYTEST, arquivo, "conftest da pasta", caminho=pasta)]
        radical = nome.rsplit(".", 1)[0]
        return [
            Alvo(Alvo.PYTEST, arquivo, f"cita {nome}", caminho=teste)
            for teste in self.arquivos.testes_em(pasta)
            if radical in (self.arquivos.texto(teste) or "")
        ]


class Documento(Classificador):
    """Documento só pede o degrau 0 (INFRA-TST-013)."""

    def __init__(self, configuracao):
        self.configuracao = configuracao

    def aceita(self, arquivo):
        return self.configuracao.documento(arquivo)


class FrontendV8(Classificador):
    """Fonte do v8 ou template do v8 pede o Vitest inteiro do v8 (INFRA-TST-011)."""

    encerra = False
    PASTAS = ("_frontend/v8/", "_templates/v8/")

    def aceita(self, arquivo):
        return arquivo.startswith(self.PASTAS)

    def alvos(self, arquivo):
        return [Alvo(Alvo.VITEST_V8, arquivo, "frontend v8")]


class FrontendV2018(Classificador):
    """Fonte do v2018 pede os testes do v2018 (INFRA-TST-012)."""

    encerra = False

    def aceita(self, arquivo):
        return arquivo.startswith("_frontend/v2018/")

    def alvos(self, arquivo):
        return [Alvo(Alvo.TESTE_V2018, arquivo, "frontend v2018")]


class FrontendV6(Classificador):
    """O v6 não tem testes de frontend: o arquivo dele só roda teste Python quando
    uma regra o cita, e não conta como arquivo sem teste (INFRA-TST-012)."""

    encerra = False
    dispensa_teste = True

    def aceita(self, arquivo):
        return arquivo.startswith("_frontend/v6/")


class CodigoPelasSpecs(Classificador):
    """Desce a escada até achar teste: regras que citam o arquivo, specs que o
    têm no cabeçalho, testes do app que o importam (INFRA-TST-007 a 010)."""

    sem_teste = "nenhuma regra, spec ou teste do app alcança o arquivo"

    def __init__(self, grafo, importadores):
        self.grafo = grafo
        self.importadores = importadores

    def aceita(self, arquivo):
        return True

    def alvos(self, arquivo):
        return (
            self._pelas_regras(arquivo)
            or self._pelo_cabecalho(arquivo)
            or self._pelos_importadores(arquivo)
        )

    def _pelas_regras(self, arquivo):
        testes = self.grafo.testes_das_regras(self.grafo.regras_que_citam(arquivo))
        return [
            Alvo(Alvo.PYTEST, arquivo, "regra", caminho=teste, ids=frozenset(ids))
            for teste, ids in sorted(testes.items())
        ]

    def _pelo_cabecalho(self, arquivo):
        if arquivo.startswith("_frontend/"):
            # fonte de frontend tem os testes do próprio frontend
            return []
        return [
            Alvo(Alvo.PYTEST, arquivo, f"Testes de {spec}", caminho=teste)
            for spec in self.grafo.specs_do_codigo(arquivo)
            for teste in self.grafo.testes_da_spec(spec)
        ]

    def _pelos_importadores(self, arquivo):
        if not arquivo.endswith(".py"):
            return []
        return [
            Alvo(Alvo.PYTEST, arquivo, "importa o módulo", caminho=teste)
            for teste in self.importadores.do_arquivo(arquivo)
        ]


class Classificacao:
    """Consulta os classificadores, em ordem, para cada arquivo do diff."""

    def __init__(self, classificadores):
        self.classificadores = tuple(classificadores)

    def de(self, arquivo):
        """Devolve (alvos, motivo de não haver teste)."""
        alvos = []
        motivo = ""
        dispensado = False
        for classificador in self.classificadores:
            if not classificador.aceita(arquivo):
                continue
            alvos += classificador.alvos(arquivo)
            dispensado = dispensado or classificador.dispensa_teste
            if classificador.encerra:
                motivo = classificador.sem_teste
                break
        return alvos, ("" if alvos or dispensado else motivo)


class SentinelasDoDiff:
    """Os testes sentinela que o diff dispara (INFRA-TST-022). Documento e saída
    de build não disparam; teste cujo arquivo não existe no checkout fica fora."""

    def __init__(self, configuracao, arquivos):
        self.configuracao = configuracao
        self.arquivos = arquivos

    def alvos(self, arquivos_do_diff):
        cfg = self.configuracao
        codigo = [
            a for a in arquivos_do_diff if not cfg.documento(a) and not cfg.ignorado(a)
        ]
        alvos = []
        for sentinela in cfg.sentinelas:
            vigiados = [a for a in codigo if sentinela.vigia(a)]
            if not vigiados:
                continue
            origem = vigiados[0]
            if len(vigiados) > 1:
                origem += f" e mais {len(vigiados) - 1}"
            alvos += [
                Alvo(
                    Alvo.PYTEST,
                    origem,
                    f"sentinela ({sentinela.motivo})",
                    caminho=teste,
                )
                for teste in sentinela.testes
                if self.arquivos.existe(Alvo.arquivo_de(teste))
            ]
        return alvos


class GatilhosDoLargo:
    """Quais arquivos do diff disparam o degrau largo. Arquivo de teste nunca
    dispara (INFRA-TST-017 e 020)."""

    def __init__(self, configuracao, arquivos):
        self.configuracao = configuracao
        self.arquivos = arquivos

    def disparados(self, arquivos_do_diff):
        return [
            (arquivo, gatilho)
            for arquivo in arquivos_do_diff
            if not self.arquivos.e_teste(arquivo) and "/tests/" not in "/" + arquivo
            for gatilho in self.configuracao.gatilhos
            if gatilho.dispara(arquivo)
        ]


# --- Plano -----------------------------------------------------------------------


@dataclass(frozen=True)
class Passo:
    """Value Object: um comando de um degrau e as arestas que o justificam."""

    degrau: int
    comando: str
    porque: tuple = ()


@dataclass(frozen=True)
class PlanoDeTestes:
    """Value Object: o alcance calculado."""

    origem: str
    arquivos: tuple
    passos: tuple
    gatilhos: tuple
    sem_teste: tuple
    largo_pedido: bool = False

    def do_degrau(self, degrau):
        return [p for p in self.passos if p.degrau == degrau]

    @property
    def comandos(self):
        return [p.comando for p in self.passos]


class MontadorDoPlano:
    """Builder: junta os alvos e monta os comandos de cada degrau."""

    RE_MODEL = re.compile(r"(^|/)(models\.py|models/[^/]+\.py|migrations/[^/]+\.py)$")
    MAXIMO_DE_IDS_NO_MOTIVO = 4

    def __init__(self, configuracao, grafo, arquivos):
        self.configuracao = configuracao
        self.grafo = grafo
        self.arquivos = arquivos

    # degrau 0

    def estaticos(self, arquivos_do_diff):
        """Checagens sem banco de teste (INFRA-TST-003)."""
        cfg = self.configuracao
        codigo = [
            a for a in arquivos_do_diff if not cfg.documento(a) and not cfg.ignorado(a)
        ]
        passos = []
        if codigo:
            passos.append(Passo(0, "python manage.py check"))
        if any(self.RE_MODEL.search(a) for a in codigo):
            passos.append(Passo(0, "python manage.py makemigrations --check --dry-run"))
        if any(self._pede_specs_check(a) for a in arquivos_do_diff):
            passos.append(Passo(0, "python manage.py specs_check"))
        python = [a for a in codigo if a.endswith(".py") and self.arquivos.existe(a)]
        if python:
            lista = " ".join(shlex.quote(a) for a in python)
            passos.append(Passo(0, f"python -m black {lista}"))
            passos.append(Passo(0, f"python -m isort --profile black {lista}"))
        return passos

    def _pede_specs_check(self, arquivo):
        return (
            arquivo.startswith(specs.DIR_SPECS + "/")
            or self.arquivos.e_teste(arquivo)
            or arquivo.endswith(".spec.js")
            or self.grafo.citado(arquivo)
        )

    # degrau 2

    def regras_tocadas(self, alvos):
        """Os comandos do degrau 2 (INFRA-TST-014 a 016)."""
        inteiros = {a.caminho for a in alvos if a.tipo == Alvo.PYTEST and not a.ids}
        # o que tem ambiente próprio sai à parte, ainda que a pasta dele rode inteira
        inteiros = {
            c
            for c in inteiros
            if self._ambiente(c) or not self._coberto(c, inteiros - {c})
        }
        cortados = defaultdict(set)
        for alvo in alvos:
            if alvo.tipo == Alvo.PYTEST and alvo.ids:
                if alvo.caminho in inteiros or (
                    not self._ambiente(alvo.caminho)
                    and self._dentro_de(alvo.caminho, inteiros)
                ):
                    continue
                cortados[alvo.caminho] |= alvo.ids

        passos = []
        for ambiente in sorted({self._ambiente(c) for c in [*inteiros, *cortados]}):
            caminhos = sorted(c for c in inteiros if self._ambiente(c) == ambiente)
            if caminhos:
                passos.append(self._passo_pytest(2, caminhos, alvos, ambiente=ambiente))
            caminhos = sorted(c for c in cortados if self._ambiente(c) == ambiente)
            if caminhos:
                ids = set().union(*(cortados[c] for c in caminhos))
                passos.append(
                    self._passo_pytest(2, caminhos, alvos, ids=ids, ambiente=ambiente)
                )
        for tipo, comando in (
            (Alvo.VITEST_V8, "(cd _frontend/v8 && npx vitest run)"),
            (Alvo.TESTE_V2018, "(cd _frontend/v2018 && npm test)"),
        ):
            origens = sorted({(a.via, a.origem) for a in alvos if a.tipo == tipo})
            if origens:
                porque = tuple(
                    f"testes do {via} <- {origem}" for via, origem in origens
                )
                passos.append(Passo(2, comando, porque))
        return passos

    def _ambiente(self, caminho):
        ambiente = self.configuracao.ambiente_do_teste.get(Alvo.arquivo_de(caminho))
        return ambiente.variaveis if ambiente else ""

    @staticmethod
    def _dentro_de(caminho, pastas):
        return any(caminho.startswith(pasta.rstrip("/") + "/") for pasta in pastas)

    @classmethod
    def _coberto(cls, caminho, outros):
        """O alvo já roda por outro: o arquivo inteiro do teste ou a pasta dele."""
        arquivo = Alvo.arquivo_de(caminho)
        return (arquivo != caminho and arquivo in outros) or cls._dentro_de(
            arquivo, outros
        )

    def _passo_pytest(self, degrau, caminhos, alvos, ids=(), ambiente=""):
        paralelo = len(caminhos) >= self.configuracao.paralelo_a_partir_de or any(
            not Alvo.arquivo_de(c).endswith(".py") for c in caminhos
        )
        comando = self._pytest(caminhos, ids=ids, ambiente=ambiente, paralelo=paralelo)
        return Passo(degrau, comando, tuple(self._porque(caminhos, alvos)))

    @staticmethod
    def _pytest(caminhos, ids=(), ambiente="", paralelo=False):
        """Chamada com ``-rfE`` e sem ``-q`` a mais (INFRA-TST-016); os caminhos
        saem com aspas quando precisam (INFRA-TST-042)."""
        partes = [ambiente] if ambiente else []
        partes += ["python", "-m", "pytest", *(shlex.quote(c) for c in caminhos)]
        if ids:
            partes += ["--spec-id", shlex.quote(",".join(sorted(ids)))]
        if paralelo:
            partes += ["-n", "auto"]
        partes.append("-rfE")
        return " ".join(partes)

    def _porque(self, caminhos, alvos):
        linhas = []
        for caminho in caminhos:
            por_origem = defaultdict(lambda: (set(), set()))
            for alvo in alvos:
                if alvo.tipo == Alvo.PYTEST and alvo.caminho == caminho:
                    vias, ids = por_origem[alvo.origem]
                    vias.add(alvo.via)
                    ids.update(alvo.ids)
            for origem, (vias, ids) in sorted(por_origem.items()):
                via = self._resumo_dos_ids(ids) if ids else ", ".join(sorted(vias))
                if origem == caminho:
                    linhas.append(f"{caminho} <- alterado")
                else:
                    linhas.append(f"{caminho} <- {via} <- {origem}")
        return linhas

    def _resumo_dos_ids(self, ids):
        ids = sorted(ids)
        mostrados = ids[: self.MAXIMO_DE_IDS_NO_MOTIVO]
        resto = len(ids) - len(mostrados)
        return ", ".join(mostrados) + (f" e mais {resto}" if resto else "")

    # degrau 3

    def largo(self, disparados, pedido):
        """A suíte de referência, uma vez no ambiente corrente e uma em cada
        ambiente que o gatilho declara, com a parte dela que vale nele
        (INFRA-TST-017 a 019)."""
        if not disparados and not pedido:
            return []
        suite = self.grafo.suite_de_referencia()
        porque = tuple(f"{a} ({g.motivo})" for a, g in disparados)
        if pedido:
            porque += ("pedido na linha de comando (--largo)",)
        ambientes = sorted(
            {a for _arq, g in disparados for a in g.ambientes},
            key=lambda ambiente: ambiente.variaveis,
        )
        passos = []
        for ambiente in [Ambiente(), *ambientes]:
            caminhos = self._compactada(ambiente.parte_da(suite))
            if caminhos:
                comando = self._pytest(
                    caminhos, ambiente=ambiente.variaveis, paralelo=True
                )
                passos.append(Passo(3, comando, porque))
        return passos

    def _compactada(self, caminhos):
        """Troca os arquivos de uma pasta pela pasta quando todos os testes dela
        estão na suíte."""
        caminhos = set(caminhos)
        pastas = {c for c in caminhos if not c.endswith(".py")}
        for pasta in {c.rsplit("/", 1)[0] for c in caminhos if c.endswith(".py")}:
            testes = self.arquivos.testes_em(pasta)
            if testes and all(
                t in caminhos or self._dentro_de(t, pastas) for t in testes
            ):
                pastas.add(pasta)
        soltos = {
            c for c in caminhos if c.endswith(".py") and not self._dentro_de(c, pastas)
        }
        pastas = {p for p in pastas if not self._dentro_de(p, pastas - {p})}
        return sorted(pastas | soltos)


class RelatorioDoPlano:
    """A saída do comando: texto para a sessão ler ou JSON (INFRA-TST-002)."""

    TITULOS = {
        0: "Degrau 0, estático (livre, sem banco de teste)",
        1: "Degrau 1, foco (durante a edição; o único que se repete)",
        2: "Degrau 2, regras tocadas (uma vez por parte, antes do commit)",
        3: "Degrau 3, largo (uma vez por branch, antes do squash, em segundo plano)",
    }
    FOCO = "python -m pytest <arquivo>::<teste> -rfE   # o teste da regra em mãos"

    def __init__(self, plano):
        self.plano = plano

    def texto(self):
        plano = self.plano
        linhas = [
            f"Alcance dos testes ({plano.origem}, {len(plano.arquivos)} arquivo(s))",
            "",
        ]
        for degrau in (0, 1, 2, 3):
            linhas.append(self.TITULOS[degrau] + ":")
            linhas += self._degrau(degrau)
            linhas.append("")
        if plano.sem_teste:
            linhas.append("Sem teste ligado:")
            linhas += [f"  {arquivo}: {motivo}" for arquivo, motivo in plano.sem_teste]
            linhas.append("")
        linhas.append(
            "O que não está nesta lista não roda (docs/specs/infra/testes.md)."
        )
        return "\n".join(linhas)

    def _degrau(self, degrau):
        if degrau == 1:
            return [f"  {self.FOCO}"]
        passos = self.plano.do_degrau(degrau)
        if not passos:
            if degrau == 3:
                return ["  sem gatilho: não roda."]
            return ["  nada a rodar."]
        linhas = []
        for passo in passos:
            linhas.append(f"  {passo.comando}")
        porque = sorted({linha for passo in passos for linha in passo.porque})
        if porque:
            linhas.append("  " + ("Gatilho:" if degrau == 3 else "Por quê:"))
            linhas += [f"    {linha}" for linha in porque]
        return linhas

    def dados(self):
        plano = self.plano
        return {
            "origem": plano.origem,
            "arquivos": list(plano.arquivos),
            "degraus": {
                str(degrau): [
                    {"comando": p.comando, "porque": list(p.porque)}
                    for p in plano.do_degrau(degrau)
                ]
                for degrau in (0, 2, 3)
            },
            "gatilhos": [
                {"arquivo": arquivo, "motivo": motivo}
                for arquivo, motivo in plano.gatilhos
            ],
            "sem_teste": [
                {"arquivo": arquivo, "motivo": motivo}
                for arquivo, motivo in plano.sem_teste
            ],
        }

    def json(self):
        return json.dumps(self.dados(), ensure_ascii=False, indent=2)


# --- Fachada e linha de comando ---------------------------------------------------


class ServicoDeAlcance:
    """Fachada: do diff ao plano de testes."""

    def __init__(self, diff, classificacao, sentinelas, gatilhos, montador):
        self.diff = diff
        self.classificacao = classificacao
        self.sentinelas = sentinelas
        self.gatilhos = gatilhos
        self.montador = montador

    @classmethod
    def from_settings(cls, raiz=None, base="master", arquivos=None, configuracao=None):
        """Monta o serviço com as peças padrão. ``arquivos`` troca o diff do
        branch por uma lista dada."""
        raiz = Path(raiz or RAIZ_DO_PROJETO)
        configuracao = configuracao or ConfiguracaoDoAlcance.from_arquivo()
        if arquivos is None:
            diff = DiffDoBranch(base=base, git=Git(raiz))
        else:
            diff = ArquivosInformados(arquivos)
        repositorio = ArquivosDoRepositorio(raiz, extras=diff.arquivos())
        grafo = GrafoDasSpecs(raiz, repositorio)
        classificacao = Classificacao(
            [
                SaidaDeBuild(configuracao),
                ArquivoDeTeste(repositorio),
                ApoioDeTeste(repositorio),
                Documento(configuracao),
                FrontendV8(),
                FrontendV2018(),
                FrontendV6(),
                CodigoPelasSpecs(grafo, ImportadoresDoModulo(repositorio)),
            ]
        )
        return cls(
            diff,
            classificacao,
            SentinelasDoDiff(configuracao, repositorio),
            GatilhosDoLargo(configuracao, repositorio),
            MontadorDoPlano(configuracao, grafo, repositorio),
        )

    def plano(self, largo=False):
        arquivos = self.diff.arquivos()
        alvos, sem_teste = [], []
        for arquivo in arquivos:
            do_arquivo, motivo = self.classificacao.de(arquivo)
            alvos += do_arquivo
            if motivo:
                sem_teste.append((arquivo, motivo))
        alvos += self.sentinelas.alvos(arquivos)
        disparados = self.gatilhos.disparados(arquivos)
        passos = [
            *self.montador.estaticos(arquivos),
            *self.montador.regras_tocadas(alvos),
            *self.montador.largo(disparados, largo),
        ]
        return PlanoDeTestes(
            origem=self.diff.descricao,
            arquivos=tuple(arquivos),
            passos=tuple(passos),
            gatilhos=tuple((a, g.motivo) for a, g in disparados),
            sem_teste=tuple(sem_teste),
            largo_pedido=largo,
        )


class LinhaDeComando:
    """As opções do comando, as mesmas no ``manage.py`` e na execução direta."""

    DESCRICAO = (
        "Calcula até onde testar: lê o diff do branch e as specs e imprime, por "
        "degrau, os comandos de teste da tarefa (docs/specs/infra/testes.md)."
    )

    @staticmethod
    def argumentos(parser):
        parser.add_argument(
            "--base",
            default="master",
            help="Branch de onde a tarefa saiu (padrão: master)",
        )
        parser.add_argument(
            "--arquivos",
            nargs="+",
            metavar="ARQUIVO",
            help="Calcula para estes arquivos, no lugar do diff do branch",
        )
        parser.add_argument(
            "--largo",
            action="store_true",
            help="Inclui o degrau 3 a pedido, mesmo sem gatilho no diff",
        )
        parser.add_argument("--json", action="store_true", help="Saída em JSON")

    @staticmethod
    def saida(opcoes, raiz=None):
        """O texto a imprimir. Levanta ``ErroDeAlcance`` se o diff não puder ser lido."""
        servico = ServicoDeAlcance.from_settings(
            raiz=raiz, base=opcoes["base"], arquivos=opcoes.get("arquivos")
        )
        relatorio = RelatorioDoPlano(servico.plano(largo=opcoes.get("largo", False)))
        return relatorio.json() if opcoes.get("json") else relatorio.texto()

    @classmethod
    def principal(cls, argumentos=None):
        parser = argparse.ArgumentParser(description=cls.DESCRICAO)
        parser.add_argument(
            "--raiz", default=None, help="Pasta do checkout (padrão: a deste arquivo)"
        )
        cls.argumentos(parser)
        opcoes = vars(parser.parse_args(argumentos))
        try:
            print(cls.saida(opcoes, raiz=opcoes["raiz"]))
        except ErroDeAlcance as erro:
            print(f"testes_alcance: {erro}", file=sys.stderr)
            return 2
        return 0


if __name__ == "__main__":
    sys.exit(LinhaDeComando.principal())
