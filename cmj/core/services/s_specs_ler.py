"""Leitura das specs por arquivo, ID, spec, texto ou índice (docs/specs/infra/specs-ler.md).

Imprime só as regras que interessam a uma tarefa. Lê e imprime: não altera
arquivo, não usa banco, Django nem cache.
"""

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass, replace
from pathlib import Path

if __package__:
    from . import s_specs_check as specs
    from . import s_testes_alcance as alcance
else:  # execução direta, sem Django: `python cmj/core/services/s_specs_ler.py`
    import s_specs_check as specs
    import s_testes_alcance as alcance

RAIZ_DO_PROJETO = Path(__file__).resolve().parents[3]


class ErroDeLeitura(Exception):
    """Erro de uso ou caminho fora de ``docs/specs``: o comando sai com código 2."""


def em_vigor(regra):
    """A regra que não é ``[retirada]`` nem risco ``-SEG-`` (INFRA-LER-003)."""
    return not regra.seg and regra.status != "retirada"


# --- Resultado ------------------------------------------------------------------


@dataclass(frozen=True)
class Duvida:
    """Value Object: o trecho de uma dúvida, que vale para os ``numeros`` dele."""

    spec: str
    numeros: tuple
    texto: str


@dataclass(frozen=True)
class RegraImpressa:
    """Value Object: a regra como ela sai, com os títulos a imprimir antes dela."""

    id: str
    marcadores: tuple
    texto: str
    titulos: tuple = ()
    situacao: str = ""  # na folha de acordo: "nova" ou "alterada"


@dataclass(frozen=True)
class Bloco:
    """Value Object: o que uma spec entrega numa consulta."""

    arquivo: str
    regras: tuple = ()
    regras_em_vigor: int = 0
    palavras_do_arquivo: int = 0
    so_codigo_principal: bool = False
    abertura: tuple = ()
    duvidas: tuple = ()


@dataclass(frozen=True)
class EntradaDoIndice:
    """Value Object: a linha de uma spec no índice. Sem ``quando_ler`` é a do README
    de uma área."""

    arquivo: str
    titulo: str
    quando_ler: str = ""


@dataclass(frozen=True)
class Resultado:
    """Value Object: a resposta de qualquer consulta. ``contado`` diz se os blocos
    levam a contagem de regras e o rodapé (tudo, menos a consulta por ID)."""

    blocos: tuple = ()
    avisos: tuple = ()
    ausentes: tuple = ()
    contado: bool = True
    indice: tuple = ()
    folha: bool = False  # só as regras novas ou alteradas de um branch

    @property
    def regras(self):
        return sum(len(bloco.regras) for bloco in self.blocos)

    @property
    def palavras(self):
        return sum(len(r.texto.split()) for b in self.blocos for r in b.regras)

    @property
    def palavras_das_specs(self):
        return sum({b.arquivo: b.palavras_do_arquivo for b in self.blocos}.values())


# --- Leitura --------------------------------------------------------------------


class SemEvidencia:
    """Tira do texto o rótulo ``Evidência:`` e a lista de evidências que o segue
    (INFRA-LER-010)."""

    ROTULO = re.compile(r"Evidências?:")
    # um item da lista: trecho entre crases ou entre parênteses, com um separador antes
    ITEM = re.compile(
        r"\s*(?:(?:[,;]|\be\b)\s*)?(`[^`]*`|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))"
    )
    FIM = re.compile(r"\s*[.,;]")
    ITEM_VAZIO = re.compile(r"\n[ \t]*[-*]$")

    def __call__(self, texto):
        posicao = 0
        while True:
            rotulo = self.ROTULO.search(texto, posicao)
            if not rotulo:
                return texto.rstrip()
            fim = self._fim_da_lista(texto, rotulo.end())
            if fim is None:  # "a criar" ou prosa: não há lista a tirar
                posicao = rotulo.end()
                continue
            antes = texto[: rotulo.start()].rstrip()
            depois = texto[fim:].lstrip(" \t")
            if depois and not depois.startswith("\n"):
                quebra = "\n  " if "\n" in texto[len(antes) : fim] else " "
                depois = quebra + depois
            else:  # o subitem que só tinha a evidência sai com o marcador dele
                antes = self.ITEM_VAZIO.sub("", antes)
            posicao = len(antes)
            texto = antes + depois

    def _fim_da_lista(self, texto, posicao):
        tem_evidencia = False
        while True:
            item = self.ITEM.match(texto, posicao)
            if not item:
                break
            tem_evidencia = tem_evidencia or bool(
                specs.RE_EVIDENCIA.search(item.group(1))
            )
            posicao = item.end()
        if not tem_evidencia:
            return None
        final = self.FIM.match(texto, posicao)
        return final.end() if final else posicao


class TextoDaRegra:
    """O texto da regra como ele sai: sem o marcador de lista ou as barras da
    tabela e, se pedido, sem a evidência (INFRA-LER-009 e 010)."""

    def __init__(self, sem_evidencia, evidencias=False):
        self.sem_evidencia = sem_evidencia
        self.evidencias = evidencias

    def __call__(self, regra):
        texto = self.formatado(regra)
        return texto if self.evidencias else self.sem_evidencia(texto)

    def formatado(self, regra):
        texto = regra.texto.rstrip()
        if texto.startswith("|"):
            celulas = (c.strip() for c in re.split(r"(?<!\\)\|", texto))
            return " ".join(c.replace("\\|", "|") for c in celulas if c)
        return re.sub(r"^- ", "", texto)


class ArquivoDeSpec:
    """Uma spec lida: as regras do ``s_specs_check`` mais o que a impressão pede do
    arquivo (abertura, títulos e dúvidas)."""

    RE_TITULO = re.compile(r"^(#{1,6})\s")
    RE_INTERVALO = re.compile(r"^\s*(?:[-*]|#+)\s*\**D(\d+)\s+a\s+D(\d+)\b")

    def __init__(self, raiz, caminho):
        self.spec = specs.ler_spec(raiz, caminho)
        self.nome = self.spec.arquivo
        texto = Path(caminho).read_text(encoding="utf-8")
        self.linhas = texto.splitlines()
        self.palavras = len(texto.split())
        self._duvidas = None

    @property
    def regras(self):
        return self.spec.regras

    @property
    def total_em_vigor(self):
        return sum(1 for r in self.regras if em_vigor(r))

    def bloco(self, **campos):
        return Bloco(
            self.nome,
            regras_em_vigor=self.total_em_vigor,
            palavras_do_arquivo=self.palavras,
            **campos,
        )

    @property
    def titulo(self):
        """A linha do título, com o ``#``."""
        return next((li for li in self.linhas if li.startswith("# ")), "")

    @property
    def abertura(self):
        """O título da spec e o parágrafo do cabeçalho."""
        inicio = min(self.spec.linha_cabecalho.values(), default=0)
        cabecalho = []
        for linha in self.linhas[inicio - 1 :] if inicio else []:
            if not linha.strip():
                break
            cabecalho.append(linha)
        return tuple(p for p in (self.titulo, "\n".join(cabecalho)) if p)

    def titulos(self):
        """(linha, nível, texto) dos títulos ``##`` e ``###``."""
        return [
            (n, len(m.group(1)), linha)
            for n, linha in self._fora_de_bloco()
            if (m := self.RE_TITULO.match(linha)) and len(m.group(1)) in (2, 3)
        ]

    def duvidas_citadas(self, texto):
        """As dúvidas da spec que o texto cita, uma vez cada."""
        citadas = []
        for numero in specs.RE_DUVIDA_REF.findall(texto):
            duvida = self.duvidas().get(int(numero))
            if duvida and duvida not in citadas:
                citadas.append(duvida)
        return tuple(citadas)

    def duvidas(self):
        """Número -> dúvida. ``- Da a Db.`` vale para o intervalo inteiro."""
        if self._duvidas is None:
            self._duvidas = {}
            aberta = []
            for _n, linha in self._fora_de_bloco(manter_blocos=True):
                inicio = specs.RE_DUVIDA.match(linha) if linha else None
                if inicio or self.RE_TITULO.match(linha or ""):
                    self._fechar(aberta)
                    aberta = []
                if inicio or aberta:
                    aberta.append(self.linhas[_n - 1])
            self._fechar(aberta)
        return self._duvidas

    def _fechar(self, linhas):
        if not linhas:
            return
        intervalo = self.RE_INTERVALO.match(linhas[0])
        if intervalo:
            numeros = range(int(intervalo.group(1)), int(intervalo.group(2)) + 1)
        else:
            numeros = [int(specs.RE_DUVIDA.match(linhas[0]).group(1))]
        texto = re.sub(r"^- ", "", "\n".join(linhas).rstrip())
        duvida = Duvida(self.nome, tuple(numeros), texto)
        for numero in numeros:
            self._duvidas.setdefault(numero, duvida)

    def _fora_de_bloco(self, manter_blocos=False):
        """(número, linha) fora dos blocos de código. Com ``manter_blocos``, a linha
        de bloco vem vazia: continua no trecho, sem valer como título ou dúvida."""
        em_bloco = False
        for n, linha in enumerate(self.linhas, 1):
            cerca = linha.lstrip().startswith("```")
            if not (cerca or em_bloco):
                yield n, linha
            elif manter_blocos:
                yield n, ""
            if cerca:
                em_bloco = not em_bloco


class RegrasDasSpecs:
    """Repository: as specs de ``docs/specs`` e as regras delas."""

    def __init__(self, raiz):
        self.raiz = Path(raiz)
        self._specs = None
        self._por_id = None

    def specs(self):
        """Caminho relativo -> ``ArquivoDeSpec``, em ordem de caminho."""
        if self._specs is None:
            lidas = (
                ArquivoDeSpec(self.raiz, p) for p in specs.arquivos_spec(self.raiz)
            )
            self._specs = {spec.nome: spec for spec in lidas}
        return self._specs

    def areas_com_readme(self):
        base = self.raiz / specs.DIR_SPECS
        return {p.parent.name for p in base.glob("*/README.md")}

    def regra(self, id_):
        """(spec, regra) do ID, ou ``None``."""
        if self._por_id is None:
            self._por_id = {}
            for spec in self.specs().values():
                for regra in spec.regras:
                    self._por_id.setdefault(regra.id, (spec, regra))
        return self._por_id.get(id_)


class SpecsNaBase:
    """Repository: as specs como estavam no commit de onde o branch saiu."""

    def __init__(self, raiz, git, diff):
        self.raiz = Path(raiz)
        self.git = git
        self.diff = diff

    def alteradas(self):
        """Os arquivos que o branch alterou, entre eles as specs."""
        return set(self.diff.arquivos())

    def regras(self, nome):
        """As regras da spec na base; nenhuma, se ela não existia."""
        base = self.diff.ponto_comum()
        if not self.git("ls-tree", "--name-only", base, "--", nome).strip():
            return []
        texto = self.git("show", f"{base}:{nome}")
        return specs.ler_spec(self.raiz, self.raiz / nome, texto=texto).regras


# --- Consultas ------------------------------------------------------------------


class Consulta:
    """Strategy: um modo de leitura. Toda consulta devolve um ``Resultado``."""

    def __init__(self, repositorio, texto_da_regra):
        self.repositorio = repositorio
        self.texto_da_regra = texto_da_regra

    def consultar(self):
        raise NotImplementedError

    def impressa(self, regra, titulos=()):
        return RegraImpressa(
            regra.id, tuple(regra.marcadores), self.texto_da_regra(regra), titulos
        )


class PorArquivo(Consulta):
    """As regras em vigor com evidência nos arquivos (INFRA-LER-002 a 004)."""

    def __init__(self, repositorio, texto_da_regra, grafo, arquivos):
        super().__init__(repositorio, texto_da_regra)
        self.grafo = grafo
        self.arquivos = list(dict.fromkeys(a.removeprefix("./") for a in arquivos))

    def consultar(self):
        ids, do_codigo, avisos = set(), set(), []
        for arquivo in self.arquivos:
            citam = self.grafo.regras_que_citam(arquivo)
            principais = self.grafo.specs_do_codigo(arquivo)
            if not citam and not principais:
                avisos.append(f"nenhuma spec cita `{arquivo}`")
            ids |= citam
            do_codigo.update(principais)
        com_regra, so_codigo = [], []
        for nome, spec in self.repositorio.specs().items():
            regras = tuple(
                self.impressa(r) for r in spec.regras if r.id in ids and em_vigor(r)
            )
            if regras:
                com_regra.append(spec.bloco(regras=regras))
            elif nome in do_codigo:
                so_codigo.append(spec.bloco(so_codigo_principal=True))
        return Resultado(tuple(com_regra + so_codigo), tuple(avisos))


class PorId(Consulta):
    """A regra do ID, com qualquer marcador, e as dúvidas que ela cita
    (INFRA-LER-005)."""

    def __init__(self, repositorio, texto_da_regra, ids):
        super().__init__(repositorio, texto_da_regra)
        self.ids = list(dict.fromkeys(ids))

    def consultar(self):
        blocos, ausentes = [], []
        for id_ in self.ids:
            achada = self.repositorio.regra(id_)
            if not achada:
                ausentes.append(id_)
                continue
            spec, regra = achada
            blocos.append(
                spec.bloco(
                    regras=(self.impressa(regra),),
                    duvidas=spec.duvidas_citadas(regra.texto),
                )
            )
        return Resultado(tuple(blocos), ausentes=tuple(ausentes), contado=False)


class PorSpec(Consulta):
    """As regras em vigor de uma spec, com os títulos (INFRA-LER-006)."""

    def __init__(self, repositorio, texto_da_regra, caminho):
        super().__init__(repositorio, texto_da_regra)
        self.caminho = caminho

    def consultar(self):
        spec = self._spec()
        titulos = spec.titulos()
        abertos, pendentes, regras = {}, [], []
        for regra in spec.regras:
            while titulos and titulos[0][0] < regra.linha:
                _linha, nivel, texto = titulos.pop(0)
                abertos[nivel] = texto
                if nivel == 2:
                    abertos.pop(3, None)
                pendentes = [abertos[n] for n in sorted(abertos)]
            if not em_vigor(regra):
                continue
            regras.append(self.impressa(regra, self._novos(pendentes, regras)))
        bloco = spec.bloco(regras=tuple(regras), abertura=spec.abertura)
        return Resultado((bloco,))

    @staticmethod
    def _novos(pendentes, regras):
        ja_impressos = {t for r in regras for t in r.titulos}
        return tuple(
            t for t in pendentes if t.startswith("###") or t not in ja_impressos
        )

    def _spec(self):
        base = (self.repositorio.raiz / specs.DIR_SPECS).resolve()
        relativo = self.caminho.removeprefix("./")
        if relativo.startswith(specs.DIR_SPECS + "/"):
            alvo = self.repositorio.raiz / relativo
        else:
            alvo = self.repositorio.raiz / specs.DIR_SPECS / relativo
        alvo = alvo.resolve()
        if not alvo.is_relative_to(base):
            raise ErroDeLeitura(f"caminho fora de {specs.DIR_SPECS}: {self.caminho!r}")
        for nome, spec in self.repositorio.specs().items():
            if (self.repositorio.raiz / nome).resolve() == alvo:
                return spec
        raise ErroDeLeitura(f"não é uma spec de {specs.DIR_SPECS}: {self.caminho!r}")


class NovasDoBranch(Consulta):
    """Folha de acordo: as regras que o branch criou ou alterou (INFRA-LER-046 a
    048)."""

    def __init__(self, repositorio, texto_da_regra, na_base):
        super().__init__(repositorio, texto_da_regra)
        self.na_base = na_base
        self.comparavel = TextoDaRegra(SemEvidencia())

    def consultar(self):
        alteradas = self.na_base.alteradas()
        blocos = []
        for nome, spec in self.repositorio.specs().items():
            if nome not in alteradas:
                continue
            antes = {r.id: self._conteudo(r) for r in self.na_base.regras(nome)}
            regras = tuple(
                replace(
                    self.impressa(r), situacao="alterada" if r.id in antes else "nova"
                )
                for r in spec.regras
                if antes.get(r.id) != self._conteudo(r)
            )
            if regras:
                blocos.append(spec.bloco(regras=regras))
        avisos = () if blocos else ("nenhuma regra nova nem alterada no branch",)
        return Resultado(tuple(blocos), avisos, folha=True)

    def _conteudo(self, regra):
        """O que conta como alteração: o marcador e o texto sem a evidência."""
        return tuple(regra.marcadores), " ".join(self.comparavel(regra).split())


class PorTexto(Consulta):
    """As regras em vigor que têm todas as palavras (INFRA-LER-007 e 008)."""

    LIMITE_POR_INTEIRO = 20
    CORTE_DA_FRASE = 160
    # o primeiro ponto final fora de crases e de parênteses
    FRASE = re.compile(
        r"(?:`[^`]*`|\((?:[^()]|\([^()]*\))*\)|[^.`(]|\.(?!\s|$)|[`(])*\.?"
    )

    def __init__(self, repositorio, texto_da_regra, busca, area=None):
        super().__init__(repositorio, texto_da_regra)
        self.palavras = self._normalizar(busca).split()
        self.area = area
        if not self.palavras:
            raise ErroDeLeitura("--busca pede ao menos uma palavra")

    def consultar(self):
        achadas = []
        for nome, spec in self.repositorio.specs().items():
            if self.area and Path(nome).parent.name != self.area:
                continue
            regras = [r for r in spec.regras if em_vigor(r) and self._casa(r)]
            if regras:
                achadas.append((spec, regras))
        resumir = sum(len(r) for _s, r in achadas) > self.LIMITE_POR_INTEIRO
        blocos = []
        for spec, regras in achadas:
            impressas = tuple(self.impressa(r) for r in regras)
            if resumir:
                impressas = tuple(
                    replace(i, texto=self._linha(r)) for i, r in zip(impressas, regras)
                )
            blocos.append(spec.bloco(regras=impressas))
        avisos = () if blocos else ("nenhuma regra em vigor tem essas palavras",)
        return Resultado(tuple(blocos), avisos)

    def _casa(self, regra):
        texto = self._normalizar(
            self.texto_da_regra.sem_evidencia(self.texto_da_regra.formatado(regra))
        )
        return all(palavra in texto for palavra in self.palavras)

    def _linha(self, regra):
        texto = self.texto_da_regra.sem_evidencia(self.texto_da_regra.formatado(regra))
        texto = " ".join(texto.split())
        cabeca = re.match(r"\**[\w-]+\**(?:\s*\[[^\]]+\])*\s*", texto).group(0)
        frase = self.FRASE.match(texto, len(cabeca)).group(0)
        marcadores = "".join(f"[{m}] " for m in regra.marcadores[:1])
        return f"{regra.id} {marcadores}{frase[: self.CORTE_DA_FRASE].rstrip()}"

    @staticmethod
    def _normalizar(texto):
        decomposto = unicodedata.normalize("NFD", texto.casefold())
        return "".join(c for c in decomposto if not unicodedata.combining(c))


class Indice(Consulta):
    """Uma linha por spec, com o título e o ``Quando ler:`` (INFRA-LER-030)."""

    def __init__(self, repositorio, texto_da_regra, area=""):
        super().__init__(repositorio, texto_da_regra)
        self.area = area.rstrip("/")

    def consultar(self):
        com_readme = self.repositorio.areas_com_readme()
        entradas, abertas = [], set()
        for nome, spec in self.repositorio.specs().items():
            relativo = nome.removeprefix(specs.DIR_SPECS + "/")
            area = relativo.split("/")[0]
            if self.area and area != self.area:
                continue
            if area in com_readme and area not in abertas:
                abertas.add(area)
                entradas.append(
                    EntradaDoIndice(f"{area}/README.md", "índice e roteiro da área")
                )
            entradas.append(
                EntradaDoIndice(
                    relativo,
                    spec.titulo.removeprefix("# ").strip(),
                    spec.spec.cabecalho.get("Quando ler", "").strip(),
                )
            )
        avisos = () if entradas else (f"nenhuma spec na área `{self.area}`",)
        return Resultado(avisos=avisos, contado=False, indice=tuple(entradas))


# --- Saída ----------------------------------------------------------------------


class Formato:
    """Strategy: como o resultado é escrito."""

    def formatar(self, resultado):
        raise NotImplementedError


class FormatoDeTexto(Formato):
    def formatar(self, resultado):
        if resultado.folha:
            partes = [self._bloco_da_folha(b) for b in resultado.blocos]
        else:
            partes = [self._bloco(b, resultado.contado) for b in resultado.blocos]
        if resultado.indice:
            partes.append("\n".join(map(self._entrada, resultado.indice)))
        partes += list(resultado.avisos)
        if resultado.contado and resultado.blocos:
            partes.append(self._rodape(resultado))
        return "\n\n".join(partes)

    @staticmethod
    def _entrada(entrada):
        linha = f"{entrada.arquivo}: {entrada.titulo}"
        if entrada.quando_ler:
            linha += f". Quando ler: {entrada.quando_ler}"
        return linha

    def _bloco(self, bloco, contado):
        if bloco.so_codigo_principal:
            return (
                f"{bloco.arquivo}: nenhuma regra cita o arquivo; "
                "ele está no Código principal"
            )
        cabeca = bloco.arquivo
        if contado:
            total = bloco.regras_em_vigor
            cabeca += f": {len(bloco.regras)} de {self._contar(total, 'regra')}"
        linhas = [cabeca]
        linhas += ["\n\n".join(bloco.abertura)] if bloco.abertura else []
        for regra in bloco.regras:
            if regra.titulos:
                linhas.append("\n" + "\n\n".join(regra.titulos))
            linhas.append(regra.texto)
        linhas += [duvida.texto for duvida in bloco.duvidas]
        outras = bloco.regras_em_vigor - len(bloco.regras)
        if contado and outras > 0:
            rotulo = "Outra" if outras == 1 else "Outras"
            linhas.append(
                f"{rotulo} {self._contar(outras, 'regra')}: --spec {bloco.arquivo}"
            )
        return "\n".join(linhas)

    def _bloco_da_folha(self, bloco):
        situacoes = [regra.situacao for regra in bloco.regras]
        contagem = ", ".join(
            f"{self._milhar(total)} {situacao}{'' if total == 1 else 's'}"
            for situacao in ("nova", "alterada")
            if (total := situacoes.count(situacao))
        )
        regras = [f"{regra.situacao:<10}{regra.texto}" for regra in bloco.regras]
        return "\n".join([f"{bloco.arquivo}: {contagem}", *regras])

    def _rodape(self, resultado):
        specs_listadas = len({b.arquivo for b in resultado.blocos})
        rodape = (
            f"{self._contar(specs_listadas, 'spec')}, "
            f"{self._contar(resultado.regras, 'regra')}, "
            f"{self._contar(resultado.palavras, 'palavra')}"
        )
        if resultado.folha:
            return rodape
        return (
            f"{rodape} (specs inteiras: {self._milhar(resultado.palavras_das_specs)})"
        )

    def _contar(self, numero, nome):
        return f"{self._milhar(numero)} {nome}{'' if numero == 1 else 's'}"

    @staticmethod
    def _milhar(numero):
        return f"{numero:,}".replace(",", ".")


class FormatoJson(Formato):
    def formatar(self, resultado):
        if resultado.indice:
            return self._json({"indice": [asdict(e) for e in resultado.indice]})
        duvidas = dict.fromkeys(d for b in resultado.blocos for d in b.duvidas)
        dados = {
            "specs": [
                {
                    "arquivo": b.arquivo,
                    "regras_em_vigor": b.regras_em_vigor,
                    "so_codigo_principal": b.so_codigo_principal,
                    "regras": [
                        {
                            "id": r.id,
                            "marcadores": list(r.marcadores),
                            "texto": r.texto,
                            **({"situacao": r.situacao} if r.situacao else {}),
                        }
                        for r in b.regras
                    ],
                }
                for b in resultado.blocos
            ],
            "duvidas": [
                {"spec": d.spec, "numero": d.numeros[0], "texto": d.texto}
                for d in duvidas
            ],
            "palavras": resultado.palavras,
            "palavras_das_specs": resultado.palavras_das_specs,
        }
        return self._json(dados)

    @staticmethod
    def _json(dados):
        return json.dumps(dados, ensure_ascii=False, indent=2)


# --- Linha de comando -----------------------------------------------------------


@dataclass(frozen=True)
class Saida:
    """Value Object: o que o comando escreve e o código com que sai."""

    texto: str = ""
    erro: str = ""
    codigo: int = 0


class ServicoDeLeitura:
    """Facade: escolhe as consultas das opções e formata o que elas devolvem."""

    def __init__(self, repositorio, grafo, diff, na_base):
        self.repositorio = repositorio
        self.grafo = grafo
        self.diff = diff  # base -> objeto com ``arquivos()``
        self.na_base = na_base  # base -> ``SpecsNaBase``

    @classmethod
    def from_settings(cls, raiz=None):
        raiz = Path(raiz or RAIZ_DO_PROJETO)
        git = alcance.Git(raiz)

        def diff(base):
            return alcance.DiffDoBranch(base, git)

        return cls(
            repositorio=RegrasDasSpecs(raiz),
            grafo=alcance.GrafoDasSpecs(raiz, alcance.ArquivosDoRepositorio(raiz)),
            diff=diff,
            na_base=lambda base: SpecsNaBase(raiz, git, diff(base)),
        )

    def ler(self, opcoes):
        self._conferir(opcoes)
        texto_da_regra = TextoDaRegra(SemEvidencia(), opcoes.get("evidencias"))
        formato = FormatoJson() if opcoes.get("json") else FormatoDeTexto()
        resultados = [
            consulta.consultar() for consulta in self._consultas(opcoes, texto_da_regra)
        ]
        ausentes = [id_ for r in resultados for id_ in r.ausentes]
        if opcoes.get("json") and len(resultados) > 1:
            resultados = [self._juntar(resultados)]
        partes = [formato.formatar(r) for r in resultados]
        return Saida(
            texto="\n\n".join(p for p in partes if p),
            erro=f"ID que não existe: {', '.join(ausentes)}" if ausentes else "",
            codigo=1 if ausentes else 0,
        )

    @staticmethod
    def _conferir(opcoes):
        modos = [
            bool(opcoes.get("alvos")),
            bool(opcoes.get("diff")),
            opcoes.get("spec") is not None,
            opcoes.get("busca") is not None,
            opcoes.get("indice") is not None,
        ]
        if sum(modos) != 1:
            raise ErroDeLeitura(
                "informe um modo só: ALVO..., --diff, --spec, --busca ou --indice"
            )
        if opcoes.get("base") and not opcoes.get("diff"):
            raise ErroDeLeitura("--base só vale com --diff")
        if opcoes.get("novas") and not opcoes.get("diff"):
            raise ErroDeLeitura("--novas só vale com --diff")
        if opcoes.get("area") and opcoes.get("busca") is None:
            raise ErroDeLeitura("--area só vale com --busca")

    def _consultas(self, opcoes, texto_da_regra):
        comum = (self.repositorio, texto_da_regra)
        if opcoes.get("indice") is not None:
            return [Indice(*comum, opcoes["indice"])]
        if opcoes.get("spec") is not None:
            return [PorSpec(*comum, opcoes["spec"])]
        if opcoes.get("busca") is not None:
            return [PorTexto(*comum, opcoes["busca"], opcoes.get("area"))]
        if opcoes.get("novas"):
            na_base = self.na_base(opcoes.get("base") or "master")
            return [NovasDoBranch(*comum, na_base)]
        if opcoes.get("diff"):
            arquivos = self.diff(opcoes.get("base") or "master").arquivos()
            if not arquivos:
                return [SemArquivos(*comum, "nenhum arquivo alterado no branch")]
            return [PorArquivo(*comum, self.grafo, arquivos)]
        ids = [a for a in opcoes["alvos"] if specs.RE_ID.fullmatch(a)]
        arquivos = [a for a in opcoes["alvos"] if not specs.RE_ID.fullmatch(a)]
        consultas = []
        if arquivos:
            consultas.append(PorArquivo(*comum, self.grafo, arquivos))
        if ids:
            consultas.append(PorId(*comum, ids))
        return consultas

    @staticmethod
    def _juntar(resultados):
        return Resultado(
            blocos=tuple(b for r in resultados for b in r.blocos),
            avisos=tuple(a for r in resultados for a in r.avisos),
        )


class SemArquivos(Consulta):
    """Null Object: o diff sem arquivo responde só com o aviso."""

    def __init__(self, repositorio, texto_da_regra, aviso):
        super().__init__(repositorio, texto_da_regra)
        self.aviso = aviso

    def consultar(self):
        return Resultado(avisos=(self.aviso,))


class LinhaDeComando:
    """As opções do comando, as mesmas no ``manage.py`` e na execução direta."""

    DESCRICAO = (
        "Imprime só as regras das specs que interessam: por arquivo, ID, spec ou "
        "texto, e o índice delas (docs/specs/infra/specs-ler.md)."
    )

    @staticmethod
    def argumentos(parser):
        parser.add_argument(
            "alvos",
            nargs="*",
            metavar="ALVO",
            help="ID de regra, ou arquivo relativo à raiz do repositório",
        )
        parser.add_argument(
            "--diff", action="store_true", help="Os arquivos alterados no branch"
        )
        parser.add_argument(
            "--base", help="Com --diff, o branch de onde a tarefa saiu (padrão: master)"
        )
        parser.add_argument(
            "--novas",
            action="store_true",
            help="Com --diff, só as regras novas ou alteradas",
        )
        parser.add_argument(
            "--spec", metavar="CAMINHO", help="As regras em vigor de uma spec"
        )
        parser.add_argument(
            "--busca", metavar="TEXTO", help="Regras em vigor com todas as palavras"
        )
        parser.add_argument(
            "--area", help="Com --busca, a pasta de docs/specs onde procurar"
        )
        parser.add_argument(
            "--indice",
            nargs="?",
            const="",
            metavar="ÁREA",
            help="Uma linha por spec, com o título e o Quando ler",
        )
        parser.add_argument(
            "--evidencias", action="store_true", help="Mantém a evidência no texto"
        )
        parser.add_argument("--json", action="store_true", help="Saída em JSON")

    @staticmethod
    def saida(opcoes, raiz=None):
        """A ``Saida`` das opções. Erro de uso e diff ilegível saem com código 2."""
        try:
            return ServicoDeLeitura.from_settings(raiz).ler(opcoes)
        except (ErroDeLeitura, alcance.ErroDeAlcance) as erro:
            return Saida(erro=str(erro), codigo=2)

    @classmethod
    def principal(cls, argumentos=None):
        parser = argparse.ArgumentParser(description=cls.DESCRICAO)
        parser.add_argument(
            "--raiz", default=None, help="Pasta do checkout (padrão: a deste arquivo)"
        )
        cls.argumentos(parser)
        opcoes = vars(parser.parse_args(argumentos))
        saida = cls.saida(opcoes, raiz=opcoes["raiz"])
        if saida.texto:
            print(saida.texto)
        if saida.erro:
            print(f"specs_ler: {saida.erro}", file=sys.stderr)
        return saida.codigo


if __name__ == "__main__":
    sys.exit(LinhaDeComando.principal())
