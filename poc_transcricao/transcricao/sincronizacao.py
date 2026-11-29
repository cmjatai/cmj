"""Defasagem entre o arquivo original e o áudio do YouTube (seção 1 do plano).

O áudio do YouTube serve só de régua. Em vários pontos dele, uma janela do
envelope de energia é procurada no envelope do original por correlação cruzada
normalizada (FFT). Pontos com o mesmo deslocamento formam um trecho; onde o
deslocamento muda (corte ou pausa da transmissão), o limite é refinado por
bisseção com janelas menores.

Convenção: ``deslocamento = tempo_original - tempo_youtube``.
"""

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median

import numpy as np

from .audio import CarregadorDeAudio


class ErroDeSincronizacao(Exception):
    """Nenhum ponto confiável entre o original e o YouTube."""


# --------------------------------------------------------------------------
# Value Objects
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Alinhamento:
    atraso_quadros: int
    correlacao: float
    confianca: float


@dataclass(frozen=True)
class PontoDeSincronizacao:
    """Medida num ponto do YouTube; ``centro_youtube`` é o meio da janela."""

    centro_youtube: float
    janela_s: float
    deslocamento: float
    correlacao: float
    confianca: float
    valido: bool
    refino: bool = False


@dataclass(frozen=True)
class TrechoSincronizado:
    inicio_youtube: float
    fim_youtube: float
    deslocamento: float
    correlacao_minima: float
    pontos: int

    @property
    def inicio_original(self) -> float:
        return self.inicio_youtube + self.deslocamento

    @property
    def fim_original(self) -> float:
        return self.fim_youtube + self.deslocamento


@dataclass(frozen=True)
class TabelaDeSincronizacao:
    trechos: tuple[TrechoSincronizado, ...]
    pontos: tuple[PontoDeSincronizacao, ...] = ()
    duracao_youtube: float = 0.0
    duracao_original: float = 0.0

    @classmethod
    def deslocamento_fixo(
        cls, deslocamento: float, duracao_youtube: float, duracao_original: float = 0.0
    ) -> "TabelaDeSincronizacao":
        trecho = TrechoSincronizado(0.0, duracao_youtube, deslocamento, 1.0, 0)
        return cls((trecho,), (), duracao_youtube, duracao_original)

    def para_youtube(self, tempo_original: float) -> float | None:
        """Tempo no YouTube, ou None se o instante não está no vídeo publicado."""
        ultimo = len(self.trechos) - 1
        for i, trecho in enumerate(self.trechos):
            tempo = tempo_original - trecho.deslocamento
            dentro_do_fim = tempo < trecho.fim_youtube or (
                i == ultimo and tempo <= trecho.fim_youtube
            )
            if trecho.inicio_youtube <= tempo and dentro_do_fim:
                return tempo
        return None

    @property
    def tem_cortes(self) -> bool:
        return len(self.trechos) > 1

    def para_dict(self) -> dict:
        return {
            "duracao_youtube": self.duracao_youtube,
            "duracao_original": self.duracao_original,
            "trechos": [
                {
                    **asdict(t),
                    "inicio_original": t.inicio_original,
                    "fim_original": t.fim_original,
                }
                for t in self.trechos
            ],
            "pontos": [asdict(p) for p in self.pontos],
        }

    @classmethod
    def de_dict(cls, dados: dict) -> "TabelaDeSincronizacao":
        campos_trecho = TrechoSincronizado.__dataclass_fields__
        return cls(
            trechos=tuple(
                TrechoSincronizado(**{k: v for k, v in t.items() if k in campos_trecho})
                for t in dados["trechos"]
            ),
            pontos=tuple(PontoDeSincronizacao(**p) for p in dados.get("pontos", [])),
            duracao_youtube=dados.get("duracao_youtube", 0.0),
            duracao_original=dados.get("duracao_original", 0.0),
        )


# --------------------------------------------------------------------------
# Strategies
# --------------------------------------------------------------------------


class ExtratorDeEnvelope(ABC):
    """Strategy: reduz o áudio a uma série temporal comparável entre arquivos."""

    quadros_por_segundo: int

    @abstractmethod
    def extrair(self, sinal: np.ndarray, taxa: int) -> np.ndarray: ...


class EnvelopeDeEnergia(ExtratorDeEnvelope):
    """Log da energia a cada ``passo_s``, sem a tendência lenta.

    Tirar a média móvel deixa o envelope indiferente ao ganho de cada gravação,
    e o piso de ``faixa_db`` evita que o silêncio digital domine a correlação.
    """

    def __init__(
        self, passo_s: float = 0.01, janela_media_s: float = 2.0, faixa_db: float = 60
    ):
        self.passo_s = passo_s
        self.janela_media_s = janela_media_s
        self.faixa_db = faixa_db
        self.quadros_por_segundo = int(round(1 / passo_s))

    def extrair(self, sinal: np.ndarray, taxa: int) -> np.ndarray:
        amostras = int(round(taxa * self.passo_s))
        quantidade = len(sinal) // amostras
        if quantidade == 0:
            return np.zeros(0, dtype=np.float32)
        quadros = sinal[: quantidade * amostras].astype(np.float64)
        quadros = quadros.reshape(quantidade, amostras)
        energia = np.log10(np.mean(quadros**2, axis=1) + 1e-12)
        piso = np.percentile(energia, 99) - self.faixa_db / 10
        energia = np.maximum(energia, piso)
        largura = int(round(self.janela_media_s / self.passo_s))
        if 1 < largura < quantidade:
            media = np.convolve(energia, np.ones(largura) / largura, mode="same")
            energia = energia - media
        return energia.astype(np.float32)


class Correlacionador(ABC):
    """Strategy: acha onde ``trecho`` está dentro de ``referencia``."""

    @abstractmethod
    def alinhar(self, referencia: np.ndarray, trecho: np.ndarray) -> Alinhamento: ...


class CorrelacaoNormalizadaPorFft(Correlacionador):
    """Correlação de Pearson em cada atraso, calculada por FFT.

    A confiança é a razão entre o pico e o maior valor fora de
    ``exclusao_quadros`` em torno dele (o segundo pico).
    """

    def __init__(self, exclusao_quadros: int = 100):
        self.exclusao_quadros = exclusao_quadros

    def alinhar(self, referencia: np.ndarray, trecho: np.ndarray) -> Alinhamento:
        ref = referencia.astype(np.float64)
        jan = trecho.astype(np.float64)
        n, m = len(ref), len(jan)
        if m == 0 or n < m:
            return Alinhamento(0, 0.0, 0.0)
        jan = jan - jan.mean()
        desvio_jan = jan.std()
        if desvio_jan == 0:
            return Alinhamento(0, 0.0, 0.0)

        tamanho = 1 << int(np.ceil(np.log2(n + m)))
        espectro = np.fft.rfft(ref, tamanho) * np.conj(np.fft.rfft(jan, tamanho))
        numerador = np.fft.irfft(espectro, tamanho)[: n - m + 1]

        acumulada = np.concatenate(([0.0], np.cumsum(ref)))
        acumulada2 = np.concatenate(([0.0], np.cumsum(ref**2)))
        soma = acumulada[m:] - acumulada[:-m]
        soma2 = acumulada2[m:] - acumulada2[:-m]
        variancia = np.maximum(soma2 / m - (soma / m) ** 2, 0.0)
        desvio_ref = np.sqrt(variancia)
        piso = max(ref.std() * 1e-3, 1e-12)
        r = np.where(desvio_ref > piso, numerador / (m * desvio_jan * desvio_ref), 0.0)

        pico = int(np.argmax(r))
        valor = float(r[pico])
        resto = r.copy()
        inicio = max(0, pico - self.exclusao_quadros)
        resto[inicio : pico + self.exclusao_quadros + 1] = -np.inf
        segundo = float(resto.max()) if np.isfinite(resto).any() else 0.0
        confianca = valor / segundo if segundo > 0 else float("inf")
        return Alinhamento(pico, valor, confianca)


# --------------------------------------------------------------------------
# Serviço
# --------------------------------------------------------------------------


class SincronizadorDeAudio:
    """Monta a ``TabelaDeSincronizacao`` entre o original e o YouTube."""

    def __init__(
        self,
        carregador: CarregadorDeAudio,
        extrator: ExtratorDeEnvelope,
        correlacionador: Correlacionador,
        taxa: int = 8000,
        janela_s: float = 120.0,
        passo_s: float = 900.0,
        janela_refino_s: float = 30.0,
        precisao_limite_s: float = 20.0,
        tolerancia_s: float = 0.25,
        correlacao_minima: float = 0.3,
        confianca_minima: float = 1.3,
    ):
        self.carregador = carregador
        self.extrator = extrator
        self.correlacionador = correlacionador
        self.taxa = taxa
        self.janela_s = janela_s
        self.passo_s = passo_s
        self.janela_refino_s = janela_refino_s
        self.precisao_limite_s = precisao_limite_s
        self.tolerancia_s = tolerancia_s
        self.correlacao_minima = correlacao_minima
        self.confianca_minima = confianca_minima

    @classmethod
    def padrao(cls, carregador: CarregadorDeAudio, **opcoes) -> "SincronizadorDeAudio":
        return cls(
            carregador, EnvelopeDeEnergia(), CorrelacaoNormalizadaPorFft(), **opcoes
        )

    def sincronizar(self, original: Path, youtube: Path) -> TabelaDeSincronizacao:
        env_original = self._envelope(original)
        env_youtube = self._envelope(youtube)
        return self.sincronizar_envelopes(env_original, env_youtube)

    def sincronizar_envelopes(
        self, env_original: np.ndarray, env_youtube: np.ndarray
    ) -> TabelaDeSincronizacao:
        fps = self.extrator.quadros_por_segundo
        duracao_youtube = len(env_youtube) / fps
        duracao_original = len(env_original) / fps
        janela = min(self.janela_s, duracao_youtube, duracao_original)

        pontos = [
            self._medir(env_original, env_youtube, centro, janela)
            for centro in self._centros(duracao_youtube, janela)
        ]
        validos = [p for p in pontos if p.valido]
        if not validos:
            raise ErroDeSincronizacao(
                "Nenhum ponto confiável: confira se os dois arquivos são da mesma sessão."
            )

        grupos = self._agrupar(validos)
        limites = []
        for anterior, seguinte in zip(grupos, grupos[1:]):
            limite, refinos = self._refinar_limite(
                env_original, env_youtube, anterior[-1], seguinte[0]
            )
            limites.append(limite)
            pontos.extend(refinos)

        bordas = [0.0, *limites, duracao_youtube]
        trechos = tuple(
            TrechoSincronizado(
                inicio_youtube=bordas[i],
                fim_youtube=bordas[i + 1],
                deslocamento=median(p.deslocamento for p in grupo),
                correlacao_minima=min(p.correlacao for p in grupo),
                pontos=len(grupo),
            )
            for i, grupo in enumerate(grupos)
        )
        pontos.sort(key=lambda p: p.centro_youtube)
        return TabelaDeSincronizacao(
            trechos, tuple(pontos), duracao_youtube, duracao_original
        )

    # ------------------------------------------------------------------

    def _envelope(self, caminho: Path) -> np.ndarray:
        return self.extrator.extrair(
            self.carregador.carregar(caminho, self.taxa), self.taxa
        )

    def _centros(self, duracao_youtube: float, janela: float) -> list[float]:
        primeiro = janela / 2
        ultimo = duracao_youtube - janela / 2
        if ultimo <= primeiro:
            return [primeiro]
        centros = list(np.arange(primeiro, ultimo, self.passo_s))
        if ultimo - centros[-1] > janela:
            centros.append(ultimo)
        return [float(c) for c in centros]

    def _medir(
        self,
        env_original: np.ndarray,
        env_youtube: np.ndarray,
        centro: float,
        janela: float,
        refino: bool = False,
    ) -> PontoDeSincronizacao:
        fps = self.extrator.quadros_por_segundo
        tamanho = int(round(janela * fps))
        inicio = int(round((centro - janela / 2) * fps))
        inicio = max(0, min(inicio, len(env_youtube) - tamanho))
        trecho = env_youtube[inicio : inicio + tamanho]
        alinhamento = self.correlacionador.alinhar(env_original, trecho)
        valido = (
            alinhamento.correlacao >= self.correlacao_minima
            and alinhamento.confianca >= self.confianca_minima
        )
        return PontoDeSincronizacao(
            centro_youtube=(inicio + tamanho / 2) / fps,
            janela_s=tamanho / fps,
            deslocamento=(alinhamento.atraso_quadros - inicio) / fps,
            correlacao=alinhamento.correlacao,
            confianca=alinhamento.confianca,
            valido=valido,
            refino=refino,
        )

    def _agrupar(
        self, validos: list[PontoDeSincronizacao]
    ) -> list[list[PontoDeSincronizacao]]:
        grupos = [[validos[0]]]
        for ponto in validos[1:]:
            if (
                abs(ponto.deslocamento - grupos[-1][-1].deslocamento)
                <= self.tolerancia_s
            ):
                grupos[-1].append(ponto)
            else:
                grupos.append([ponto])
        return grupos

    def _refinar_limite(
        self,
        env_original: np.ndarray,
        env_youtube: np.ndarray,
        antes: PontoDeSincronizacao,
        depois: PontoDeSincronizacao,
    ) -> tuple[float, list[PontoDeSincronizacao]]:
        """Bisseção entre dois centros com deslocamentos diferentes.

        Uma janela que cruza o corte acompanha a parte maior dela, então o corte
        fica entre os centros da última janela que bate com ``antes`` e da
        primeira que bate com ``depois``.
        """
        baixo, alto = antes.centro_youtube, depois.centro_youtube
        refinos = []
        while alto - baixo > self.precisao_limite_s:
            meio = (baixo + alto) / 2
            ponto = self._medir(
                env_original, env_youtube, meio, self.janela_refino_s, refino=True
            )
            refinos.append(ponto)
            if not ponto.valido:
                break
            if abs(ponto.deslocamento - antes.deslocamento) <= self.tolerancia_s:
                baixo = meio
            elif abs(ponto.deslocamento - depois.deslocamento) <= self.tolerancia_s:
                alto = meio
            else:
                break
        return (baixo + alto) / 2, refinos
