"""Ícones do Font Awesome no v8 (docs/specs/v8/fontawesome.md).

- ``NomeDoIcone`` (Value Object): a família e o nome, lidos do texto gravado.
- ``TradutorDeNomes`` (Strategy): do texto gravado, em qualquer das formas de hoje, à
  família e ao nome do Font Awesome atual, pelos apelidos e pelos nomes do Font Awesome 4.
- ``ArquivosDeIcones`` (Repository): os arquivos gerados no build do v8, uma família por
  vez, lidos uma vez por processo.
- ``IconePronto`` (Value Object): a largura, a altura e o traçado de um ícone.
- ``IconesFontAwesome`` (Facade): do texto gravado ao ícone pronto, ou nenhum.

Nada do texto gravado chega ao HTML: só o desenho do arquivo gerado do pacote
(V8-FA-040).
"""

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from django.conf import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class NomeDoIcone:
    """Os nomes candidatos, na ordem do texto, e a família, vazia quando o texto não a
    diz."""

    nomes: tuple
    familia: str = ""


class TradutorDeNomes:
    """As formas aceitas (V8-FA-004): família longa (``fa-solid``), curta (``fas``), o
    ``fa`` do Font Awesome 4 e o nome sem família, procurado no sólido e depois nas
    outras famílias. Os modificadores são ignorados. O nome tem só letras minúsculas,
    números e hífen (V8-FA-040).

    O nome de hoje e o apelido vêm primeiro, como no CSS do pacote que o v6 e o v2018
    usam; o nome do Font Awesome 4 só vale quando o texto não diz a família e nenhum
    nome dele existe hoje."""

    FAMILIAS = ("solid", "regular", "brands")
    PREFIXOS = {
        "fa-solid": "solid",
        "fas": "solid",
        "fa-regular": "regular",
        "far": "regular",
        "fa-brands": "brands",
        "fab": "brands",
        "fa": "",
        "fa-classic": "",
    }
    MODIFICADOR = re.compile(
        r"fa-(fw|2xs|xs|sm|lg|xl|2xl|[1-9]x|10x|spin|spin-pulse|spin-reverse|"
        r"spin-snap|spin-snap-4|spin-snap-8|pulse|beat|beat-fade|bounce|fade|flip|"
        r"flip-360|float|jello|swing|wag|buzz|shake|border|pull-left|pull-right|"
        r"pull-start|pull-end|inverse|li|ul|stack|stack-1x|stack-2x|rotate-90|"
        r"rotate-180|rotate-270|rotate-by|flip-horizontal|flip-vertical|flip-both|"
        r"width-auto|width-fixed|swap-opacity|canvas-roomy|canvas-square)"
    )
    NOME = re.compile(r"fa-([a-z0-9]+(?:-[a-z0-9]+)*)")

    def ler(self, texto):
        familia, nomes = "", []
        for parte in str(texto or "").lower().split():
            if parte in self.PREFIXOS:
                familia = self.PREFIXOS[parte] or familia
            elif self.MODIFICADOR.fullmatch(parte):
                continue
            else:
                achado = self.NOME.fullmatch(parte)
                if achado and achado.group(1) not in nomes:
                    nomes.append(achado.group(1))
        return NomeDoIcone(nomes=tuple(nomes), familia=familia) if nomes else None

    def familias_de(self, familia):
        """A família dita, ou, sem ela, o sólido primeiro e depois as outras."""
        if familia:
            return (familia,) if familia in self.FAMILIAS else ()
        return self.FAMILIAS

    def candidatos(self, lido, nomes):
        """Os pares (família, nome) na ordem de procura."""
        apelidos = nomes.get("apelidos", {})
        for nome in lido.nomes:
            for familia in self.familias_de(lido.familia):
                yield familia, apelidos.get(nome, nome)
        if lido.familia:
            return
        antigos = nomes.get("antigos", {})
        for nome in lido.nomes:
            antigo = antigos.get(nome)
            if antigo:
                atual = apelidos.get(antigo[0], antigo[0])
                for familia in self.familias_de(antigo[1] or ""):
                    yield familia, atual


class ArquivosDeIcones:
    """Lê os arquivos gerados no build (V8-FA-002 e 042): os nomes uma vez, e cada
    família só quando um ícone dela é pedido. O arquivo ausente vale vazio e fica no log
    uma vez."""

    ARQUIVO_DE_NOMES = "nomes.json"

    def __init__(self, pasta):
        self.pasta = Path(pasta)
        self._lidos = {}
        self._trava = Lock()

    _compartilhados = {}

    @classmethod
    def from_settings(cls):
        """Um repositório por pasta, no processo inteiro: os arquivos são lidos uma vez."""
        pasta = str(settings.V8_FONTAWESOME_DIR)
        if pasta not in cls._compartilhados:
            cls._compartilhados[pasta] = cls(pasta)
        return cls._compartilhados[pasta]

    def nomes(self):
        return self._arquivo(self.ARQUIVO_DE_NOMES)

    def familia(self, familia):
        return self._arquivo(f"{familia}.json")

    def _arquivo(self, nome):
        if nome not in self._lidos:
            with self._trava:
                if nome not in self._lidos:
                    self._lidos[nome] = self._ler(nome)
        return self._lidos[nome]

    def _ler(self, nome):
        try:
            with open(self.pasta / nome, encoding="utf-8") as arquivo:
                return json.load(arquivo)
        except (OSError, ValueError) as erro:
            logger.warning(
                "v8: arquivo de ícones do Font Awesome indisponível (%s)",
                type(erro).__name__,
            )
            return {}


@dataclass(frozen=True)
class IconePronto:
    largura: int
    altura: int
    desenho: str
    versao: str = ""

    @property
    def caixa(self):
        return f"0 0 {self.largura} {self.altura}"

    @property
    def atribuicao(self):
        """O comentário curto da licença dos ícones (V8-FA-003, D4)."""
        partes = ["Font Awesome Free"]
        if re.fullmatch(r"[0-9.]+", self.versao or ""):
            partes.append(self.versao)
        partes.append("CC BY 4.0")
        return " ".join(partes)

    def dados(self):
        """Os dados para uma ilha do Vue (V8-FA-006): o desenho, nunca HTML."""
        return {"largura": self.largura, "altura": self.altura, "desenho": self.desenho}


class IconesFontAwesome:
    """Do texto gravado ao ícone pronto. Nome desconhecido, família sem o ícone ou
    arquivo ausente: nenhum ícone, sem erro (V8-FA-005)."""

    def __init__(self, arquivos=None, tradutor=None):
        self.arquivos = arquivos or ArquivosDeIcones.from_settings()
        self.tradutor = tradutor or TradutorDeNomes()

    def icone(self, texto):
        lido = self.tradutor.ler(texto)
        if lido is None:
            return None
        nomes = self.arquivos.nomes()
        desenho = next(
            (
                achado
                for familia, nome in self.tradutor.candidatos(lido, nomes)
                if (achado := self.arquivos.familia(familia).get(nome))
            ),
            None,
        )
        if not desenho:
            logger.info("v8: ícone do Font Awesome não encontrado")
            return None
        largura, altura, traco = desenho
        return IconePronto(
            largura=int(largura),
            altura=int(altura),
            desenho=str(traco),
            versao=str(nomes.get("versao", "")),
        )
