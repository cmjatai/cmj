import sys
import types

import numpy as np
import pytest

from transcricao.asr import (
    CacheDeSegmentos,
    LiberadorDeGpu,
    TranscritorWhisperX,
    VocabularioDaSessao,
)
from transcricao.persistencia import ArquivoJson


class WhisperXFalso:
    """Módulo ``whisperx`` de mentira: conta as transcrições e falha no alinhamento."""

    def __init__(self):
        self.transcricoes = 0
        self.alinhamento_falha = True
        self.modulo = types.SimpleNamespace(
            load_model=self.load_model,
            load_align_model=self.load_align_model,
            align=self.align,
        )

    def load_model(self, *args, **kwargs):
        return self

    def transcribe(self, audio, **kwargs):
        self.transcricoes += 1
        return {
            "segments": [{"start": np.float64(1.0), "end": 2.5, "text": " Bom dia"}]
        }

    def load_align_model(self, **kwargs):
        return object(), {}

    def align(self, segmentos, *args, **kwargs):
        if self.alinhamento_falha:
            raise LookupError("punkt_tab")
        palavras = [
            {"word": "Bom", "start": 1.0, "end": 1.4, "score": 0.9},
            {"word": "dia", "start": 1.5, "end": 2.5, "score": 0.9},
        ]
        return {"segments": [dict(segmentos[0], words=palavras)]}


class FonteFalsa:
    amostras = np.zeros(16000, dtype=np.float32)


def test_alinhamento_que_falha_nao_repete_a_transcricao(tmp_path, monkeypatch):
    falso = WhisperXFalso()
    monkeypatch.setitem(sys.modules, "whisperx", falso.modulo)
    cache = CacheDeSegmentos(tmp_path / "segmentos_asr.json", ArquivoJson())
    transcritor = TranscritorWhisperX(
        VocabularioDaSessao(nomes=()),
        LiberadorDeGpu(),
        dispositivo="cpu",
        cache_segmentos=cache,
    )
    with pytest.raises(LookupError):
        transcritor.transcrever(FonteFalsa())
    assert cache.ler() == [{"start": 1.0, "end": 2.5, "text": " Bom dia"}]

    falso.alinhamento_falha = False
    transcricao = transcritor.transcrever(FonteFalsa())
    assert falso.transcricoes == 1
    assert [p.texto for p in transcricao.palavras] == ["Bom", "dia"]
