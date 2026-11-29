"""Diarização: quem fala quando, e o embedding de voz de cada falante (seção 3)."""

from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np

from .asr import LiberadorDeGpu
from .audio import FonteDeAudio
from .modelos import Diarizacao, Turno
from .persistencia import ArquivoJson


class NumeradorDeFalantes:
    """Troca os rótulos do modelo (``SPEAKER_03``) por ``Pessoa N``.

    A numeração segue a ordem da primeira fala, para que "Pessoa 1" seja quem
    abriu a sessão.
    """

    prefixo = "Pessoa"

    def numerar(self, diarizacao: Diarizacao) -> Diarizacao:
        ordem: dict[str, str] = {}
        for turno in sorted(diarizacao.turnos, key=lambda t: t.inicio):
            if turno.falante not in ordem:
                ordem[turno.falante] = f"{self.prefixo} {len(ordem) + 1}"
        return Diarizacao(
            turnos=tuple(
                Turno(t.inicio, t.fim, ordem[t.falante])
                for t in sorted(diarizacao.turnos, key=lambda t: t.inicio)
            ),
            embeddings={
                ordem[k]: v for k, v in diarizacao.embeddings.items() if k in ordem
            },
            modelo=diarizacao.modelo,
        )


class Diarizador(ABC):
    """Strategy: áudio mono de 16 kHz em ``Diarizacao``."""

    @abstractmethod
    def diarizar(
        self,
        fonte: FonteDeAudio,
        min_falantes: int | None = None,
        max_falantes: int | None = None,
    ) -> Diarizacao: ...


class DiarizadorPyannote(Diarizador):
    """pyannote.audio 3.x (``speaker-diarization-3.1``) ou 4.x (``community-1``).

    No 4.x usa a diarização exclusiva (um falante por vez), que é a adequada
    para atribuir palavras.
    """

    def __init__(
        self,
        liberador: LiberadorDeGpu,
        numerador: NumeradorDeFalantes,
        modelo: str = "pyannote/speaker-diarization-community-1",
        token: str | None = None,
        dispositivo: str = "cuda",
    ):
        self.liberador = liberador
        self.numerador = numerador
        self.modelo = modelo
        self.token = token
        self.dispositivo = dispositivo

    def diarizar(
        self,
        fonte: FonteDeAudio,
        min_falantes: int | None = None,
        max_falantes: int | None = None,
    ) -> Diarizacao:
        import torch

        pipeline = self._carregar()
        pipeline.to(torch.device(self.dispositivo))
        entrada = {
            "waveform": torch.from_numpy(fonte.amostras).unsqueeze(0),
            "sample_rate": fonte.taxa,
        }
        limites = {}
        if min_falantes:
            limites["min_speakers"] = min_falantes
        if max_falantes:
            limites["max_speakers"] = max_falantes

        saida = pipeline(entrada, **limites, **self._pedido_de_embeddings())
        anotacao, embeddings = self._separar(saida)
        turnos = tuple(
            Turno(float(segmento.start), float(segmento.end), str(rotulo))
            for segmento, _faixa, rotulo in anotacao.itertracks(yield_label=True)
        )
        vetores = {}
        if embeddings is not None:
            for rotulo, vetor in zip(anotacao.labels(), np.asarray(embeddings)):
                if np.all(np.isfinite(vetor)):
                    vetores[str(rotulo)] = tuple(float(x) for x in vetor)

        del pipeline
        self.liberador.liberar()
        return self.numerador.numerar(
            Diarizacao(turnos=turnos, embeddings=vetores, modelo=self.modelo)
        )

    def _carregar(self):
        from pyannote.audio import Pipeline

        try:
            return Pipeline.from_pretrained(self.modelo, token=self.token)
        except TypeError:
            return Pipeline.from_pretrained(self.modelo, use_auth_token=self.token)

    def _versao_principal(self) -> int:
        from importlib.metadata import version

        return int(version("pyannote.audio").split(".")[0])

    def _pedido_de_embeddings(self) -> dict:
        # O 3.x só devolve embeddings quando pedido; o 4.x sempre devolve.
        return {"return_embeddings": True} if self._versao_principal() < 4 else {}

    def _separar(self, saida):
        if hasattr(saida, "speaker_diarization"):
            anotacao = getattr(saida, "exclusive_speaker_diarization", None)
            completa = saida.speaker_diarization
            # Os embeddings seguem a ordem dos rótulos da diarização completa.
            embeddings = saida.speaker_embeddings
            if anotacao is None:
                return completa, embeddings
            ordem = list(completa.labels())
            por_rotulo = dict(zip(ordem, np.asarray(embeddings)))
            reordenados = [por_rotulo[r] for r in anotacao.labels() if r in por_rotulo]
            if len(reordenados) != len(anotacao.labels()):
                return completa, embeddings
            return anotacao, np.asarray(reordenados)
        if isinstance(saida, tuple):
            return saida[0], saida[1]
        return saida, None


class DiarizadorEmCache(Diarizador):
    """Decorator: reaproveita a diarização gravada em disco."""

    def __init__(self, interno: Diarizador, caminho: Path, arquivo: ArquivoJson):
        self.interno = interno
        self.caminho = caminho
        self.arquivo = arquivo

    def diarizar(
        self,
        fonte: FonteDeAudio,
        min_falantes: int | None = None,
        max_falantes: int | None = None,
    ) -> Diarizacao:
        if self.caminho.exists():
            return Diarizacao.de_dict(self.arquivo.ler(self.caminho))
        diarizacao = self.interno.diarizar(fonte, min_falantes, max_falantes)
        self.arquivo.gravar(self.caminho, diarizacao.para_dict())
        return diarizacao
