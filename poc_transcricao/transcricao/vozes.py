"""Base de vozes: pessoas e amostras de embedding (seção 6, padrão Repository).

LGPD: o embedding de voz é dado biométrico (dado pessoal sensível). Na prova
de conceito a base fica só na pasta de dados desta máquina, fora do
repositório. ``--sem-biometria`` na identificação não grava nada aqui.
"""

import re
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .contexto import NormalizadorDeTexto
from .persistencia import ArquivoJson

TIPO_PARLAMENTAR = "parlamentar"
TIPO_AVULSO = "avulso"


@dataclass(frozen=True)
class Pessoa:
    id: str
    nome: str
    tipo: str
    parlamentar_id: int | None = None


@dataclass(frozen=True)
class Amostra:
    id: str
    pessoa_id: str
    vid: str
    falante: str
    modelo: str
    dimensao: int


class BaseDeVozes:
    """Pessoas em ``pessoas.json``, amostras em ``amostras.json`` e ``<id>.npy``."""

    def __init__(
        self, pasta: Path, arquivo: ArquivoJson, normalizador: NormalizadorDeTexto
    ):
        self.pasta = pasta
        self.arquivo = arquivo
        self.normalizador = normalizador
        self._pessoas = self._ler("pessoas.json", "pessoas", Pessoa)
        self._amostras = self._ler("amostras.json", "amostras", Amostra)

    # Pessoas ------------------------------------------------------------

    def pessoas(self) -> list[Pessoa]:
        return sorted(self._pessoas.values(), key=lambda p: p.nome)

    def pessoa(self, pessoa_id: str) -> Pessoa | None:
        return self._pessoas.get(pessoa_id)

    def garantir_parlamentar(self, parlamentar_id: int, nome: str) -> Pessoa:
        pessoa_id = f"{TIPO_PARLAMENTAR}:{parlamentar_id}"
        pessoa = Pessoa(pessoa_id, nome, TIPO_PARLAMENTAR, parlamentar_id)
        if self._pessoas.get(pessoa_id) != pessoa:
            self._pessoas[pessoa_id] = pessoa
            self._gravar_pessoas()
        return pessoa

    def criar_avulsa(self, nome: str) -> Pessoa:
        base = re.sub(r"\s+", "-", self.normalizador.normalizar(nome)) or "pessoa"
        pessoa_id = f"{TIPO_AVULSO}:{base}"
        sufixo = 2
        while pessoa_id in self._pessoas:
            pessoa_id = f"{TIPO_AVULSO}:{base}-{sufixo}"
            sufixo += 1
        pessoa = Pessoa(pessoa_id, nome.strip(), TIPO_AVULSO)
        self._pessoas[pessoa_id] = pessoa
        self._gravar_pessoas()
        return pessoa

    def buscar(self, termo: str) -> list[Pessoa]:
        alvo = self.normalizador.normalizar(termo)
        return [
            p for p in self.pessoas() if alvo in self.normalizador.normalizar(p.nome)
        ]

    # Amostras -----------------------------------------------------------

    def gravar_amostra(
        self, pessoa_id: str, vid: str, falante: str, modelo: str, vetor: np.ndarray
    ) -> Amostra:
        """Uma amostra por (vídeo, falante): confirmar de novo substitui."""
        if pessoa_id not in self._pessoas:
            raise KeyError(f"Pessoa desconhecida: {pessoa_id}")
        self.remover_amostras(vid, falante, gravar=False)
        vetor = np.asarray(vetor, dtype=np.float32)
        amostra = Amostra(
            uuid.uuid4().hex, pessoa_id, vid, falante, modelo, int(vetor.shape[0])
        )
        self._pasta_amostras.mkdir(parents=True, exist_ok=True)
        np.save(self._pasta_amostras / f"{amostra.id}.npy", vetor)
        self._amostras[amostra.id] = amostra
        self._gravar_amostras()
        return amostra

    def remover_amostras(self, vid: str, falante: str, gravar: bool = True) -> int:
        alvo = [
            a for a in self._amostras.values() if a.vid == vid and a.falante == falante
        ]
        for amostra in alvo:
            (self._pasta_amostras / f"{amostra.id}.npy").unlink(missing_ok=True)
            del self._amostras[amostra.id]
        if alvo and gravar:
            self._gravar_amostras()
        return len(alvo)

    def amostras(
        self, modelo: str | None = None, excluir_vid: str | None = None
    ) -> list[tuple[Amostra, np.ndarray]]:
        resultado = []
        for amostra in self._amostras.values():
            if modelo and amostra.modelo != modelo:
                continue
            if excluir_vid and amostra.vid == excluir_vid:
                continue
            caminho = self._pasta_amostras / f"{amostra.id}.npy"
            if caminho.exists():
                resultado.append((amostra, np.load(caminho)))
        return resultado

    # Interno ------------------------------------------------------------

    @property
    def _pasta_amostras(self) -> Path:
        return self.pasta / "amostras"

    def _ler(self, nome: str, chave: str, classe) -> dict:
        caminho = self.pasta / nome
        if not caminho.exists():
            return {}
        return {d["id"]: classe(**d) for d in self.arquivo.ler(caminho).get(chave, [])}

    def _gravar_pessoas(self) -> None:
        self.arquivo.gravar(
            self.pasta / "pessoas.json",
            {"pessoas": [asdict(p) for p in self._pessoas.values()]},
        )

    def _gravar_amostras(self) -> None:
        self.arquivo.gravar(
            self.pasta / "amostras.json",
            {"amostras": [asdict(a) for a in self._amostras.values()]},
        )
