"""Medição de tempo e de memória da GPU por etapa."""

import subprocess
import threading
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class MedidaDeEtapa:
    etapa: str
    segundos: float
    pico_gpu_mib: int | None
    duracao_audio_s: float | None = None

    @property
    def segundos_por_hora_de_audio(self) -> float | None:
        if not self.duracao_audio_s:
            return None
        return self.segundos / (self.duracao_audio_s / 3600)

    def para_dict(self) -> dict:
        return {
            **asdict(self),
            "segundos_por_hora_de_audio": self.segundos_por_hora_de_audio,
        }


class LeitorDeMemoriaGpu:
    """Lê a memória em uso na GPU pelo ``nvidia-smi``.

    Mede o processo do CTranslate2 (faster-whisper) e o do torch juntos, o que o
    ``torch.cuda.max_memory_allocated`` não faz.
    """

    def __init__(self, executavel: str = "nvidia-smi", indice_gpu: int = 0):
        self.comando = [
            executavel,
            f"--id={indice_gpu}",
            "--query-gpu=memory.used",
            "--format=csv,noheader,nounits",
        ]

    def ler_mib(self) -> int | None:
        try:
            saida = subprocess.run(
                self.comando, capture_output=True, check=True, text=True, timeout=5
            ).stdout
            return int(saida.strip().splitlines()[0])
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            return None


class AmostradorDePico(threading.Thread):
    """Thread que guarda o maior valor lido até ``parar()``."""

    def __init__(self, leitor: LeitorDeMemoriaGpu, intervalo_s: float):
        super().__init__(daemon=True)
        self.leitor = leitor
        self.intervalo_s = intervalo_s
        self.pico_mib = leitor.ler_mib()
        self._parar = threading.Event()

    def run(self):
        while not self._parar.wait(self.intervalo_s):
            valor = self.leitor.ler_mib()
            if valor is not None and (self.pico_mib is None or valor > self.pico_mib):
                self.pico_mib = valor

    def parar(self) -> int | None:
        self._parar.set()
        self.join()
        return self.pico_mib


class MonitorDeRecursos:
    """Mede cada etapa num ``with``, amostrando a GPU numa thread."""

    def __init__(self, leitor: LeitorDeMemoriaGpu, intervalo_s: float = 0.5):
        self.leitor = leitor
        self.intervalo_s = intervalo_s
        self.medidas: list[MedidaDeEtapa] = []

    @contextmanager
    def medir(self, etapa: str, duracao_audio_s: float | None = None):
        amostrador = AmostradorDePico(self.leitor, self.intervalo_s)
        inicio = time.perf_counter()
        amostrador.start()
        try:
            yield
        finally:
            pico = amostrador.parar()
            self.medidas.append(
                MedidaDeEtapa(
                    etapa, time.perf_counter() - inicio, pico, duracao_audio_s
                )
            )

    def para_dict(self) -> list[dict]:
        return [m.para_dict() for m in self.medidas]
