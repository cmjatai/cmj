"""Leitura de áudio pelo ffmpeg."""

import json
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np


class CarregadorDeAudio(ABC):
    """Strategy: entrega o áudio de um arquivo como mono float32 numa taxa dada."""

    @abstractmethod
    def carregar(self, caminho: Path, taxa: int) -> np.ndarray: ...

    @abstractmethod
    def duracao(self, caminho: Path) -> float: ...


class CarregadorFfmpeg(CarregadorDeAudio):
    """Decodifica qualquer formato que o ffmpeg leia, sem arquivo intermediário."""

    def __init__(self, executavel: str = "ffmpeg", executavel_probe: str = "ffprobe"):
        self.executavel = executavel
        self.executavel_probe = executavel_probe

    def carregar(self, caminho: Path, taxa: int) -> np.ndarray:
        comando = [
            self.executavel,
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(caminho),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(taxa),
            "-f",
            "s16le",
            "-",
        ]
        saida = subprocess.run(comando, capture_output=True, check=True).stdout
        return np.frombuffer(saida, dtype=np.int16).astype(np.float32) / 32768.0

    def duracao(self, caminho: Path) -> float:
        comando = [
            self.executavel_probe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(caminho),
        ]
        saida = subprocess.run(comando, capture_output=True, check=True).stdout
        return float(json.loads(saida)["format"]["duration"])


class FonteDeAudio:
    """Áudio de um arquivo, decodificado só quando alguém pede as amostras.

    Assim uma etapa já gravada em disco não paga a decodificação.
    """

    def __init__(self, carregador: CarregadorDeAudio, caminho: Path, taxa: int):
        self.carregador = carregador
        self.caminho = caminho
        self.taxa = taxa
        self._amostras: np.ndarray | None = None

    @property
    def amostras(self) -> np.ndarray:
        if self._amostras is None:
            self._amostras = self.carregador.carregar(self.caminho, self.taxa)
        return self._amostras

    @property
    def duracao(self) -> float:
        if self._amostras is not None:
            return len(self._amostras) / self.taxa
        return self.carregador.duracao(self.caminho)

    def descartar(self) -> None:
        self._amostras = None
