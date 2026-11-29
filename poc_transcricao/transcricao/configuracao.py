"""Configuração da prova de conceito e montagem das peças (padrão Factory)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .asr import (
    TAXA_ASR,
    CacheDeSegmentos,
    LiberadorDeGpu,
    Transcritor,
    TranscritorEmCache,
    TranscritorFasterWhisper,
    TranscritorWhisperX,
    VocabularioDaSessao,
)
from .audio import CarregadorFfmpeg
from .contexto import CatalogoDeParlamentares, NormalizadorDeTexto
from .diarizacao import (
    Diarizador,
    DiarizadorEmCache,
    DiarizadorPyannote,
    NumeradorDeFalantes,
)
from .emulacao import EmuladorDeOriginal, GrafoDeFiltrosFfmpeg
from .montagem import AtribuidorDePalavras, MontadorDeFalas
from .persistencia import ArquivoJson, PastaDoVideo
from .recursos import LeitorDeMemoriaGpu, MonitorDeRecursos
from .sincronizacao import SincronizadorDeAudio
from .sugestoes import (
    SugeridorComposto,
    SugeridorDeFalantes,
    SugeridorPorMencao,
    SugeridorPorVoz,
)
from .vozes import BaseDeVozes

PASTA_PADRAO = Path.home() / "desenvolvimento" / "poc_transcricao_dados"


@dataclass(frozen=True)
class ConfiguracaoPoc:
    dados: Path = PASTA_PADRAO
    dispositivo: str = "cuda"
    motor_asr: str = "whisperx"
    modelo_asr: str = "large-v3-turbo"
    compute_type: str = "int8_float16"
    batch_size: int = 8
    modelo_diarizacao: str = "pyannote/speaker-diarization-community-1"
    hf_token: str | None = None
    limiar_marcar: float = 0.75
    limiar_sugerir: float = 0.45

    @classmethod
    def from_settings(
        cls, ambiente: Mapping[str, str] | None = None
    ) -> "ConfiguracaoPoc":
        """Lê as variáveis ``POC_*`` (e ``HF_TOKEN``) do ambiente."""
        env = os.environ if ambiente is None else ambiente
        padrao = cls()
        return cls(
            dados=Path(env.get("POC_DADOS", str(padrao.dados))).expanduser(),
            dispositivo=env.get("POC_DISPOSITIVO", padrao.dispositivo),
            motor_asr=env.get("POC_MOTOR_ASR", padrao.motor_asr),
            modelo_asr=env.get("POC_MODELO_ASR", padrao.modelo_asr),
            compute_type=env.get("POC_COMPUTE_TYPE", padrao.compute_type),
            batch_size=int(env.get("POC_BATCH_SIZE", padrao.batch_size)),
            modelo_diarizacao=env.get(
                "POC_MODELO_DIARIZACAO", padrao.modelo_diarizacao
            ),
            hf_token=env.get("HF_TOKEN") or None,
            limiar_marcar=float(env.get("POC_LIMIAR_MARCAR", padrao.limiar_marcar)),
            limiar_sugerir=float(env.get("POC_LIMIAR_SUGERIR", padrao.limiar_sugerir)),
        )

    @property
    def pasta_videos(self) -> Path:
        return self.dados / "videos"

    @property
    def pasta_vozes(self) -> Path:
        return self.dados / "vozes"

    @property
    def arquivo_contexto(self) -> Path:
        return self.dados / "contexto" / "contexto.json"


class FabricaDaPoc:
    """Monta as Strategies e os Repositories a partir da configuração."""

    def __init__(self, configuracao: ConfiguracaoPoc):
        self.configuracao = configuracao
        self.arquivo = ArquivoJson()
        self.normalizador = NormalizadorDeTexto()
        self.carregador = CarregadorFfmpeg()
        self.liberador = LiberadorDeGpu()
        self._catalogo: CatalogoDeParlamentares | None = None
        self._base: BaseDeVozes | None = None

    def pasta(self, vid: str) -> PastaDoVideo:
        return PastaDoVideo(self.configuracao.pasta_videos, vid)

    @property
    def catalogo(self) -> CatalogoDeParlamentares:
        if self._catalogo is None:
            self._catalogo = CatalogoDeParlamentares.de_arquivo(
                self.configuracao.arquivo_contexto, self.arquivo
            )
        return self._catalogo

    @property
    def base_de_vozes(self) -> BaseDeVozes:
        if self._base is None:
            self._base = BaseDeVozes(
                self.configuracao.pasta_vozes, self.arquivo, self.normalizador
            )
        return self._base

    def monitor(self) -> MonitorDeRecursos:
        return MonitorDeRecursos(LeitorDeMemoriaGpu())

    def sincronizador(self) -> SincronizadorDeAudio:
        return SincronizadorDeAudio.padrao(self.carregador)

    def emulador(self) -> EmuladorDeOriginal:
        return EmuladorDeOriginal(GrafoDeFiltrosFfmpeg(TAXA_ASR))

    def transcritor(self, pasta: PastaDoVideo) -> Transcritor:
        c = self.configuracao
        vocabulario = VocabularioDaSessao(
            nomes=self.catalogo.nomes_para_vocabulario(pasta.vid)
        )
        if c.motor_asr == "faster-whisper":
            interno = TranscritorFasterWhisper(
                vocabulario,
                self.liberador,
                c.modelo_asr,
                c.compute_type,
                dispositivo=c.dispositivo,
            )
        elif c.motor_asr == "whisperx":
            interno = TranscritorWhisperX(
                vocabulario,
                self.liberador,
                c.modelo_asr,
                c.compute_type,
                c.batch_size,
                dispositivo=c.dispositivo,
                cache_segmentos=CacheDeSegmentos(pasta.segmentos_asr, self.arquivo),
            )
        else:
            raise ValueError(f"POC_MOTOR_ASR desconhecido: {c.motor_asr}")
        return TranscritorEmCache(interno, pasta.transcricao, self.arquivo)

    def diarizador(self, pasta: PastaDoVideo) -> Diarizador:
        c = self.configuracao
        interno = DiarizadorPyannote(
            self.liberador,
            NumeradorDeFalantes(),
            modelo=c.modelo_diarizacao,
            token=c.hf_token,
            dispositivo=c.dispositivo,
        )
        return DiarizadorEmCache(interno, pasta.diarizacao, self.arquivo)

    def montador(self) -> MontadorDeFalas:
        return MontadorDeFalas(AtribuidorDePalavras())

    def sugeridor(self) -> SugeridorDeFalantes:
        c = self.configuracao
        return SugeridorComposto(
            [
                SugeridorPorVoz(self.base_de_vozes, c.limiar_marcar, c.limiar_sugerir),
                SugeridorPorMencao(
                    self.catalogo, self.base_de_vozes, self.normalizador
                ),
            ]
        )
