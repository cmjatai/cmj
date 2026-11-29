"""Relatório literal: ``[hh:mm:ss] Nome (ou Pessoa N): texto`` (seção 4.4)."""

from dataclasses import asdict, dataclass

from .identificacao import MapaDeIdentificacao
from .modelos import Fala, VideoProcessado
from .sincronizacao import TabelaDeSincronizacao
from .tempo import FormatadorDeTempo


@dataclass(frozen=True)
class LinhaDoRelatorio:
    indice: int
    falante: str
    nome: str
    pessoa_id: str | None
    inicio_original: float
    fim_original: float
    inicio_youtube: float | None
    link: str | None
    texto: str


@dataclass(frozen=True)
class Relatorio:
    vid: str
    titulo: str
    linhas: tuple[LinhaDoRelatorio, ...]
    tabela: TabelaDeSincronizacao
    formatador: FormatadorDeTempo

    def para_dict(self) -> dict:
        return {
            "vid": self.vid,
            "titulo": self.titulo,
            "sincronizacao": self.tabela.para_dict()["trechos"],
            "falas": [asdict(linha) for linha in self.linhas],
        }

    def para_markdown(self) -> str:
        f = self.formatador
        partes = [
            f"# {self.titulo or self.vid}",
            "",
            f"Vídeo: https://youtu.be/{self.vid}",
            "",
        ]
        partes += self._sincronizacao_md()
        partes += self._falantes_md()
        partes += ["## Transcrição", ""]
        for linha in self.linhas:
            if linha.inicio_youtube is None:
                quando = f"[fora do vídeo · original {f.hms(linha.inicio_original)}]"
            else:
                quando = f"[{f.hms(linha.inicio_youtube)}]({linha.link})"
            partes.append(f"{quando} **{linha.nome}:** {linha.texto}")
            partes.append("")
        return "\n".join(partes)

    def _sincronizacao_md(self) -> list[str]:
        f = self.formatador
        linhas = ["## Sincronização com o YouTube", ""]
        if not self.tabela.pontos:
            desloc = self.tabela.trechos[0].deslocamento if self.tabela.trechos else 0.0
            return linhas + [f"Deslocamento fixo informado: {desloc:+.2f} s.", ""]
        linhas.append(
            "| YouTube | Original | Deslocamento | Pontos | Correlação mínima |"
        )
        linhas.append("| --- | --- | --- | --- | --- |")
        for t in self.tabela.trechos:
            linhas.append(
                f"| {f.hms(t.inicio_youtube)}–{f.hms(t.fim_youtube)} "
                f"| {f.hms(t.inicio_original)}–{f.hms(t.fim_original)} "
                f"| {t.deslocamento:+.2f} s | {t.pontos} | {t.correlacao_minima:.2f} |"
            )
        descartados = sum(1 for p in self.tabela.pontos if not p.valido)
        if descartados:
            linhas.append("")
            linhas.append(f"{descartados} ponto(s) de baixa confiança descartado(s).")
        return linhas + [""]

    def _falantes_md(self) -> list[str]:
        f = self.formatador
        tempos: dict[str, float] = {}
        for linha in self.linhas:
            tempos[linha.nome] = tempos.get(linha.nome, 0.0) + (
                linha.fim_original - linha.inicio_original
            )
        linhas = ["## Falantes", ""]
        for nome, tempo in sorted(tempos.items(), key=lambda item: -item[1]):
            linhas.append(f"- {nome}: {f.duracao(tempo)}")
        return linhas + [""]


class RelatorioLiteral:
    """Builder do relatório: vídeo, sincronização e identificação, depois ``construir``.

    Falas seguidas da mesma pessoa, depois das junções, viram uma linha só
    quando a pausa entre elas é menor que ``pausa_maxima_s``.
    """

    def __init__(self, formatador: FormatadorDeTempo, pausa_maxima_s: float = 1.5):
        self.formatador = formatador
        self.pausa_maxima_s = pausa_maxima_s
        self._video: VideoProcessado | None = None
        self._titulo = ""
        self._tabela: TabelaDeSincronizacao | None = None
        self._mapa: MapaDeIdentificacao | None = None

    def do_video(self, video: VideoProcessado, titulo: str = "") -> "RelatorioLiteral":
        self._video = video
        self._titulo = titulo
        return self

    def com_sincronizacao(self, tabela: TabelaDeSincronizacao) -> "RelatorioLiteral":
        self._tabela = tabela
        return self

    def com_identificacao(self, mapa: MapaDeIdentificacao) -> "RelatorioLiteral":
        self._mapa = mapa
        return self

    def construir(self) -> Relatorio:
        if self._video is None or self._tabela is None:
            raise ValueError("O relatório precisa do vídeo e da sincronização.")
        mapa = self._mapa or MapaDeIdentificacao(self._video.vid)
        video = mapa.aplicar(self._video)
        linhas = tuple(
            self._linha(i, fala, mapa)
            for i, fala in enumerate(self._juntar(video.falas))
        )
        return Relatorio(
            self._video.vid, self._titulo, linhas, self._tabela, self.formatador
        )

    def _juntar(self, falas: tuple[Fala, ...]) -> list[Fala]:
        juntas: list[Fala] = []
        for fala in falas:
            anterior = juntas[-1] if juntas else None
            if (
                anterior
                and anterior.falante == fala.falante
                and fala.inicio - anterior.fim < self.pausa_maxima_s
            ):
                juntas[-1] = Fala(
                    anterior.indice, anterior.falante, anterior.palavras + fala.palavras
                )
            else:
                juntas.append(fala)
        return juntas

    def _linha(
        self, indice: int, fala: Fala, mapa: MapaDeIdentificacao
    ) -> LinhaDoRelatorio:
        nome = mapa.nome_de(fala.falante)
        inicio_youtube = self._tabela.para_youtube(fala.inicio)
        link = None
        if inicio_youtube is not None:
            link = f"https://youtu.be/{self._video.vid}?t={int(inicio_youtube)}"
        return LinhaDoRelatorio(
            indice=indice,
            falante=fala.falante,
            nome=nome.nome if nome else fala.falante,
            pessoa_id=nome.pessoa_id if nome else None,
            inicio_original=fala.inicio,
            fim_original=fala.fim,
            inicio_youtube=inicio_youtube,
            link=link,
            texto=fala.texto,
        )
