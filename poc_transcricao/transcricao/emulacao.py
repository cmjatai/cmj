"""Original emulado a partir do áudio do YouTube, enquanto o original não chega.

O original de verdade costuma começar antes da transmissão e ter trechos que
não foram ao ar (intervalos, cortes). A emulação reproduz isso sobre o áudio do
YouTube: um enchimento no início (o atraso) e enchimentos inseridos em pontos
do vídeo. O enchimento é um pedaço do próprio áudio tocado ao contrário, que
tem a energia de fala sem correlacionar com o trecho original.

O que a emulação não reproduz: o original de verdade não passou pela
compressão do YouTube e pode ter outra mixagem. A correlação aqui fica mais
fácil que na sessão real.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path


class ErroDeEmulacao(ValueError):
    pass


@dataclass(frozen=True)
class TrechoFora:
    """Trecho do original que não foi ao ar, inserido na posição dada do YouTube."""

    posicao_youtube: float
    duracao: float

    @classmethod
    def de_texto(cls, texto: str) -> "TrechoFora":
        """``"900:120"``: 120 s fora do vídeo, inseridos aos 900 s do YouTube."""
        try:
            posicao, duracao = (float(p) for p in texto.split(":"))
        except ValueError as erro:
            raise ErroDeEmulacao(
                f"Trecho '{texto}' inválido; use posição:duração em segundos."
            ) from erro
        return cls(posicao, duracao)


@dataclass(frozen=True)
class PedacoDoOriginal:
    """Um pedaço do áudio do YouTube que entra no original emulado."""

    inicio: float
    fim: float | None
    invertido: bool


@dataclass(frozen=True)
class RoteiroDeEmulacao:
    """Value Object: como o original emulado difere do áudio do YouTube."""

    duracao_youtube: float
    atraso: float = 0.0
    trechos_fora: tuple[TrechoFora, ...] = ()
    ganho: float = 1.0

    def __post_init__(self):
        if self.atraso < 0:
            raise ErroDeEmulacao("O atraso não pode ser negativo.")
        enchimentos = [self.atraso] + [t.duracao for t in self.trechos_fora]
        if max(enchimentos) >= self.duracao_youtube / 2:
            raise ErroDeEmulacao(
                "Atraso e trechos fora têm de ser menores que metade do vídeo."
            )
        anterior = 0.0
        for trecho in self.trechos_fora:
            if trecho.duracao <= 0:
                raise ErroDeEmulacao("A duração de um trecho fora tem de ser positiva.")
            if not anterior < trecho.posicao_youtube < self.duracao_youtube:
                raise ErroDeEmulacao(
                    f"Posição {trecho.posicao_youtube:.0f} s fora de ordem ou além "
                    f"do vídeo ({self.duracao_youtube:.0f} s)."
                )
            anterior = trecho.posicao_youtube

    def pedacos(self) -> list[PedacoDoOriginal]:
        enchimentos = [self.atraso] + [t.duracao for t in self.trechos_fora]
        cortes = [0.0] + [t.posicao_youtube for t in self.trechos_fora]
        pedacos = []
        for indice, (enchimento, inicio) in enumerate(zip(enchimentos, cortes)):
            if enchimento > 0:
                pedacos.append(self._enchimento(enchimento, indice))
            fim = cortes[indice + 1] if indice + 1 < len(cortes) else None
            pedacos.append(PedacoDoOriginal(inicio, fim, invertido=False))
        return pedacos

    def deslocamentos_esperados(self) -> list[tuple[float, float]]:
        """(início no YouTube, deslocamento) de cada trecho que a sincronização deve achar."""
        esperados = [(0.0, self.atraso)]
        acumulado = self.atraso
        for trecho in self.trechos_fora:
            acumulado += trecho.duracao
            esperados.append((trecho.posicao_youtube, acumulado))
        return esperados

    def _enchimento(self, duracao: float, indice: int) -> PedacoDoOriginal:
        # Pedaços do meio do vídeo, um depois do outro, longe das bordas.
        meio = self.duracao_youtube / 2
        inicio = (meio + indice * duracao) % max(1.0, self.duracao_youtube - duracao)
        return PedacoDoOriginal(inicio, inicio + duracao, invertido=True)

    def para_dict(self) -> dict:
        return {
            "duracao_youtube": self.duracao_youtube,
            "atraso": self.atraso,
            "trechos_fora": [
                {"posicao_youtube": t.posicao_youtube, "duracao": t.duracao}
                for t in self.trechos_fora
            ],
            "ganho": self.ganho,
            "deslocamentos_esperados": [
                {"inicio_youtube": i, "deslocamento": d}
                for i, d in self.deslocamentos_esperados()
            ],
        }


class GrafoDeFiltrosFfmpeg:
    """Builder do ``-filter_complex`` que monta o original a partir dos pedaços."""

    def __init__(self, taxa: int):
        self.taxa = taxa

    def construir(self, roteiro: RoteiroDeEmulacao) -> str:
        pedacos = roteiro.pedacos()
        rotulos = "".join(f"[e{i}]" for i in range(len(pedacos)))
        partes = [
            f"[0:a]aresample={self.taxa},aformat=channel_layouts=mono,"
            f"asplit={len(pedacos)}{rotulos}"
        ]
        for indice, pedaco in enumerate(pedacos):
            corte = f"atrim=start={pedaco.inicio:.3f}"
            if pedaco.fim is not None:
                corte += f":end={pedaco.fim:.3f}"
            corte += ",asetpts=PTS-STARTPTS"
            if pedaco.invertido:
                corte += ",areverse"
            partes.append(f"[e{indice}]{corte}[p{indice}]")
        entradas = "".join(f"[p{i}]" for i in range(len(pedacos)))
        partes.append(
            f"{entradas}concat=n={len(pedacos)}:v=0:a=1,"
            f"volume={roteiro.ganho:.3f}[saida]"
        )
        return ";".join(partes)


class EmuladorDeOriginal:
    """Grava o original emulado em FLAC mono, pronto para a prova de conceito."""

    def __init__(
        self,
        grafo: GrafoDeFiltrosFfmpeg,
        executor=subprocess.run,
        executavel: str = "ffmpeg",
    ):
        self.grafo = grafo
        self.executor = executor
        self.executavel = executavel

    def comando(self, youtube: Path, destino: Path, roteiro: RoteiroDeEmulacao):
        return [
            self.executavel,
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            str(youtube),
            "-filter_complex",
            self.grafo.construir(roteiro),
            "-map",
            "[saida]",
            "-c:a",
            "flac",
            str(destino),
        ]

    def emular(self, youtube: Path, destino: Path, roteiro: RoteiroDeEmulacao) -> None:
        temporario = destino.with_name(f".{destino.stem}.tmp{destino.suffix}")
        try:
            self.executor(
                self.comando(youtube, temporario, roteiro),
                check=True,
                capture_output=True,
            )
            temporario.replace(destino)
        finally:
            temporario.unlink(missing_ok=True)
