"""Transcrição com tempo por palavra (seção 2 do plano).

As bibliotecas pesadas (whisperx, faster_whisper, torch) só são importadas
dentro das Strategies, para que o resto do pacote rode e seja testado sem elas.
Nenhuma classe daqui baixa pesos: o comando do README liga o modo offline do
Hugging Face antes de chamá-las.
"""

import gc
import inspect
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .audio import FonteDeAudio
from .modelos import Palavra, Transcricao
from .persistencia import ArquivoJson

TAXA_ASR = 16000


@dataclass(frozen=True)
class VocabularioDaSessao:
    """Nomes e termos que orientam o Whisper (``initial_prompt`` e ``hotwords``)."""

    nomes: tuple[str, ...] = ()
    termos: tuple[str, ...] = (
        "Câmara Municipal de Jataí",
        "requerimento",
        "indicação",
        "moção",
        "projeto de lei",
        "projeto de resolução",
        "expediente",
        "ordem do dia",
        "pequeno expediente",
        "grande expediente",
        "tribuna",
        "vereador",
        "vereadora",
        "presidente",
    )
    limite_caracteres: int = 600

    def prompt(self) -> str:
        texto = "Sessão da Câmara Municipal de Jataí, Goiás."
        if self.nomes:
            texto += " Vereadores: " + ", ".join(self.nomes) + "."
        texto += " " + ", ".join(self.termos[1:]) + "."
        return texto[: self.limite_caracteres]

    def hotwords(self) -> str:
        return " ".join(self.nomes)[: self.limite_caracteres]


class LiberadorDeGpu:
    """Devolve a memória da GPU entre um modelo e outro."""

    def liberar(self) -> None:
        gc.collect()
        try:
            import torch
        except ImportError:
            return
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class NormalizadorDePalavras:
    """Converte a saída do Whisper em ``Palavra`` e preenche tempos faltantes.

    O alinhamento por wav2vec2 deixa sem tempo as palavras que não têm letras
    do vocabulário dele (números, por exemplo). Elas recebem o fim da palavra
    anterior e o início da seguinte, dentro do segmento.
    """

    def normalizar(self, segmentos: list[dict]) -> tuple[Palavra, ...]:
        palavras: list[Palavra] = []
        for segmento in segmentos:
            brutas = segmento.get("words") or []
            inicio_seg = float(segmento.get("start", 0.0))
            fim_seg = float(segmento.get("end", inicio_seg))
            for i, bruta in enumerate(brutas):
                texto = (bruta.get("word") or "").strip()
                if not texto:
                    continue
                inicio = bruta.get("start")
                fim = bruta.get("end")
                if inicio is None:
                    inicio = palavras[-1].fim if palavras else inicio_seg
                    inicio = max(inicio, inicio_seg)
                if fim is None:
                    fim = self._proximo_inicio(brutas, i + 1, fim_seg)
                inicio, fim = float(inicio), float(fim)
                palavras.append(
                    Palavra(inicio, max(fim, inicio), texto, bruta.get("score"))
                )
        return tuple(palavras)

    def _proximo_inicio(self, brutas: list[dict], desde: int, padrao: float) -> float:
        for bruta in brutas[desde:]:
            if bruta.get("start") is not None:
                return float(bruta["start"])
        return padrao


class Transcritor(ABC):
    """Strategy: áudio mono de 16 kHz (``TAXA_ASR``) em ``Transcricao``."""

    @abstractmethod
    def transcrever(self, fonte: FonteDeAudio) -> Transcricao: ...


class CacheDeSegmentos:
    """Repository dos segmentos do Whisper antes do alinhamento.

    Se o alinhamento falhar, a transcrição na GPU, que é a parte demorada, não
    se repete.
    """

    def __init__(self, caminho: Path, arquivo: ArquivoJson):
        self.caminho = caminho
        self.arquivo = arquivo

    def ler(self) -> list[dict] | None:
        if not self.caminho.exists():
            return None
        return self.arquivo.ler(self.caminho)

    def gravar(self, segmentos: list[dict]) -> None:
        self.arquivo.gravar(
            self.caminho,
            [
                {"start": float(s["start"]), "end": float(s["end"]), "text": s["text"]}
                for s in segmentos
            ],
        )


class TranscritorWhisperX(Transcritor):
    """faster-whisper em lote mais o alinhamento wav2vec2 do WhisperX.

    Os dois modelos rodam em sequência; o primeiro é liberado antes do segundo
    carregar, para caber nos 8 GB da GPU.
    """

    def __init__(
        self,
        vocabulario: VocabularioDaSessao,
        liberador: LiberadorDeGpu,
        modelo: str = "large-v3-turbo",
        compute_type: str = "int8_float16",
        batch_size: int = 8,
        idioma: str = "pt",
        dispositivo: str = "cuda",
        modelo_alinhamento: str | None = None,
        cache_segmentos: CacheDeSegmentos | None = None,
    ):
        self.cache_segmentos = cache_segmentos
        self.vocabulario = vocabulario
        self.liberador = liberador
        self.modelo = modelo
        self.compute_type = compute_type
        self.batch_size = batch_size
        self.idioma = idioma
        self.dispositivo = dispositivo
        self.modelo_alinhamento = modelo_alinhamento
        self.normalizador = NormalizadorDePalavras()

    def transcrever(self, fonte: FonteDeAudio) -> Transcricao:
        import whisperx

        audio = fonte.amostras
        segmentos = self.cache_segmentos.ler() if self.cache_segmentos else None
        if segmentos is None:
            segmentos = self._transcrever(whisperx, audio)
            self.liberador.liberar()
            if self.cache_segmentos:
                self.cache_segmentos.gravar(segmentos)
        alinhados = self._alinhar(whisperx, segmentos, audio)
        self.liberador.liberar()
        return Transcricao(
            idioma=self.idioma,
            modelo=f"whisperx:{self.modelo}:{self.compute_type}",
            palavras=self.normalizador.normalizar(alinhados),
        )

    def _transcrever(self, whisperx, audio: np.ndarray) -> list[dict]:
        opcoes = {"initial_prompt": self.vocabulario.prompt()}
        if self.vocabulario.nomes:
            opcoes["hotwords"] = self.vocabulario.hotwords()
        extras = {}
        if "vad_method" in inspect.signature(whisperx.load_model).parameters:
            # O VAD do pyannote vem dentro do pacote whisperx; o silero
            # baixaria pesos pelo torch.hub.
            extras["vad_method"] = "pyannote"
        try:
            modelo = whisperx.load_model(
                self.modelo,
                self.dispositivo,
                compute_type=self.compute_type,
                language=self.idioma,
                asr_options=opcoes,
                **extras,
            )
        except TypeError:
            # Versão do faster-whisper sem ``hotwords``.
            opcoes.pop("hotwords", None)
            modelo = whisperx.load_model(
                self.modelo,
                self.dispositivo,
                compute_type=self.compute_type,
                language=self.idioma,
                asr_options=opcoes,
                **extras,
            )
        resultado = modelo.transcribe(
            audio, batch_size=self.batch_size, language=self.idioma
        )
        del modelo
        return resultado["segments"]

    def _alinhar(
        self, whisperx, segmentos: list[dict], audio: np.ndarray
    ) -> list[dict]:
        modelo, metadados = whisperx.load_align_model(
            language_code=self.idioma,
            device=self.dispositivo,
            model_name=self.modelo_alinhamento,
        )
        resultado = whisperx.align(
            segmentos,
            modelo,
            metadados,
            audio,
            self.dispositivo,
            return_char_alignments=False,
        )
        del modelo
        return resultado["segments"]


class TranscritorFasterWhisper(Transcritor):
    """Alternativa sem o alinhamento wav2vec2: tempos de palavra do próprio Whisper.

    Usa o VAD silero que vem dentro do pacote faster-whisper (ONNX local).
    """

    def __init__(
        self,
        vocabulario: VocabularioDaSessao,
        liberador: LiberadorDeGpu,
        modelo: str = "large-v3-turbo",
        compute_type: str = "int8_float16",
        idioma: str = "pt",
        dispositivo: str = "cuda",
        beam_size: int = 5,
    ):
        self.vocabulario = vocabulario
        self.liberador = liberador
        self.modelo = modelo
        self.compute_type = compute_type
        self.idioma = idioma
        self.dispositivo = dispositivo
        self.beam_size = beam_size
        self.normalizador = NormalizadorDePalavras()

    def transcrever(self, fonte: FonteDeAudio) -> Transcricao:
        from faster_whisper import WhisperModel

        audio = fonte.amostras
        modelo = WhisperModel(
            self.modelo, device=self.dispositivo, compute_type=self.compute_type
        )
        opcoes = {
            "language": self.idioma,
            "beam_size": self.beam_size,
            "word_timestamps": True,
            "vad_filter": True,
            "condition_on_previous_text": False,
            "initial_prompt": self.vocabulario.prompt(),
        }
        if self.vocabulario.nomes:
            opcoes["hotwords"] = self.vocabulario.hotwords()
        segmentos, _info = modelo.transcribe(audio, **opcoes)
        brutos = [
            {
                "start": s.start,
                "end": s.end,
                "words": [
                    {
                        "word": w.word,
                        "start": w.start,
                        "end": w.end,
                        "score": w.probability,
                    }
                    for w in (s.words or [])
                ],
            }
            for s in segmentos
        ]
        del modelo
        self.liberador.liberar()
        return Transcricao(
            idioma=self.idioma,
            modelo=f"faster-whisper:{self.modelo}:{self.compute_type}",
            palavras=self.normalizador.normalizar(brutos),
        )


class TranscritorEmCache(Transcritor):
    """Decorator: reaproveita a transcrição gravada em disco."""

    def __init__(self, interno: Transcritor, caminho: Path, arquivo: ArquivoJson):
        self.interno = interno
        self.caminho = caminho
        self.arquivo = arquivo

    def transcrever(self, fonte: FonteDeAudio) -> Transcricao:
        if self.caminho.exists():
            return Transcricao.de_dict(self.arquivo.ler(self.caminho))
        transcricao = self.interno.transcrever(fonte)
        self.arquivo.gravar(self.caminho, transcricao.para_dict())
        return transcricao
