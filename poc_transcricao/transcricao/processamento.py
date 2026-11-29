"""Etapas de um vídeo, da sincronização ao relatório (padrão Facade)."""

from .asr import TAXA_ASR
from .audio import FonteDeAudio
from .configuracao import FabricaDaPoc
from .emulacao import RoteiroDeEmulacao, TrechoFora
from .identificacao import RepositorioDeIdentificacao
from .modelos import Diarizacao, Fala, Transcricao, VideoProcessado
from .persistencia import PastaDoVideo
from .recursos import MonitorDeRecursos
from .relatorio import Relatorio, RelatorioLiteral
from .sincronizacao import TabelaDeSincronizacao
from .sugestoes import Sugestao
from .tempo import FormatadorDeTempo


class ErroDeEntrada(Exception):
    """Falta um arquivo de entrada ou uma etapa anterior."""


class ProcessadorDeVideo:
    def __init__(
        self, fabrica: FabricaDaPoc, pasta: PastaDoVideo, monitor: MonitorDeRecursos
    ):
        self.fabrica = fabrica
        self.pasta = pasta
        self.monitor = monitor
        self.arquivo = fabrica.arquivo
        self._fonte: FonteDeAudio | None = None

    # Etapas -------------------------------------------------------------

    def sincronizar(
        self, deslocamento: float | None = None, refazer: bool = False
    ) -> TabelaDeSincronizacao:
        if self.pasta.sincronizacao.exists() and not refazer and deslocamento is None:
            return self.tabela()
        original = self._original()
        if deslocamento is None and self.sem_original:
            deslocamento = 0.0
        if deslocamento is not None:
            duracao = self.fabrica.carregador.duracao(original)
            tabela = TabelaDeSincronizacao.deslocamento_fixo(
                deslocamento, max(0.0, duracao - deslocamento), duracao
            )
        else:
            youtube = self.pasta.youtube
            if youtube is None:
                raise ErroDeEntrada(
                    f"Falta {self.pasta.raiz}/youtube.* (ou use --deslocamento)."
                )
            with self.monitor.medir("sincronizacao"):
                tabela = self.fabrica.sincronizador().sincronizar(original, youtube)
        self.arquivo.gravar(self.pasta.sincronizacao, tabela.para_dict())
        return tabela

    def emular_original(
        self,
        atraso: float,
        trechos_fora: list[TrechoFora],
        ganho: float = 1.0,
        refazer: bool = False,
    ) -> RoteiroDeEmulacao:
        """Grava ``original.flac`` a partir do áudio do YouTube (ver ``emulacao``)."""
        youtube = self.pasta.youtube
        if youtube is None:
            raise ErroDeEntrada(f"Falta {self.pasta.raiz}/youtube.*")
        original = self.pasta.original
        if original is not None and not refazer:
            raise ErroDeEntrada(
                f"Já existe {original.name}; use --refazer para trocá-lo pelo emulado."
            )
        if self.pasta.identificacao.exists():
            raise ErroDeEntrada(
                "Este vídeo já tem identificação; a emulação nova mudaria as falas. "
                f"Apague {self.pasta.identificacao.name} antes, se for o caso."
            )
        if original is not None and not self.pasta.emulacao.exists():
            raise ErroDeEntrada(
                f"{original.name} não foi emulado; apague-o à mão se quiser trocá-lo."
            )
        roteiro = RoteiroDeEmulacao(
            self.fabrica.carregador.duracao(youtube),
            atraso,
            tuple(sorted(trechos_fora, key=lambda t: t.posicao_youtube)),
            ganho,
        )
        if original is not None:
            original.unlink()
        self.fabrica.emulador().emular(
            youtube, self.pasta.destino_original_emulado, roteiro
        )
        self.arquivo.gravar(self.pasta.emulacao, roteiro.para_dict())
        # As etapas seguintes dependem do original: refaz tudo.
        for saida in (
            self.pasta.sincronizacao,
            self.pasta.segmentos_asr,
            self.pasta.transcricao,
            self.pasta.diarizacao,
            self.pasta.falas,
            self.pasta.sugestoes,
        ):
            saida.unlink(missing_ok=True)
        return roteiro

    def transcrever(self, refazer: bool = False) -> Transcricao:
        if refazer:
            self.pasta.segmentos_asr.unlink(missing_ok=True)
            self.pasta.transcricao.unlink(missing_ok=True)
        transcritor = self.fabrica.transcritor(self.pasta)
        if self.pasta.transcricao.exists():
            return transcritor.transcrever(self._fonte_original())
        fonte = self._fonte_original()
        with self.monitor.medir("transcricao", fonte.duracao):
            return transcritor.transcrever(fonte)

    def diarizar(
        self,
        min_falantes: int | None = None,
        max_falantes: int | None = None,
        refazer: bool = False,
    ) -> Diarizacao:
        if refazer:
            self.pasta.diarizacao.unlink(missing_ok=True)
        diarizador = self.fabrica.diarizador(self.pasta)
        if max_falantes is None:
            presentes = len(self.fabrica.catalogo.presentes(self.pasta.vid))
            # Presidente e oradores já estão entre os presentes; a folga cobre
            # convidados, servidores e o locutor.
            max_falantes = presentes + 6 if presentes else None
        if self.pasta.diarizacao.exists():
            return diarizador.diarizar(self._fonte_original())
        fonte = self._fonte_original()
        with self.monitor.medir("diarizacao", fonte.duracao):
            return diarizador.diarizar(fonte, min_falantes, max_falantes)

    def montar(self) -> VideoProcessado:
        transcricao = self._exigir(self.pasta.transcricao, Transcricao, "transcrever")
        diarizacao = self._exigir(self.pasta.diarizacao, Diarizacao, "diarizar")
        falas = self.fabrica.montador().montar(transcricao, diarizacao)
        self.arquivo.gravar(self.pasta.falas, {"falas": [f.para_dict() for f in falas]})
        return VideoProcessado(self.pasta.vid, tuple(falas), diarizacao)

    def sugerir(self, video: VideoProcessado) -> dict[str, list[Sugestao]]:
        """Grava as sugestões antes da identificação, para a avaliação depois."""
        sugeridor = self.fabrica.sugeridor()
        sugestoes = {f: sugeridor.sugerir(video, f) for f in video.falantes}
        self.arquivo.gravar(
            self.pasta.sugestoes,
            {f: [s.para_dict() for s in lista] for f, lista in sugestoes.items()},
        )
        return sugestoes

    def relatorio(self) -> Relatorio:
        relatorio = (
            RelatorioLiteral(FormatadorDeTempo())
            .do_video(self.video(), self.fabrica.catalogo.titulo(self.pasta.vid))
            .com_sincronizacao(self.tabela(), self.sem_original)
            .com_identificacao(self.repositorio_identificacao().obter(self.pasta.vid))
            .construir()
        )
        self.pasta.relatorio_md.write_text(relatorio.para_markdown(), encoding="utf-8")
        self.arquivo.gravar(self.pasta.relatorio_json, relatorio.para_dict())
        return relatorio

    def processar(
        self,
        deslocamento: float | None = None,
        min_falantes: int | None = None,
        max_falantes: int | None = None,
    ) -> Relatorio:
        self.sincronizar(deslocamento)
        self.transcrever()
        self.diarizar(min_falantes, max_falantes)
        self._descartar_audio()
        video = self.montar()
        self.sugerir(video)
        relatorio = self.relatorio()
        self.gravar_recursos()
        return relatorio

    # Leitura do que já foi feito -----------------------------------------

    def tabela(self) -> TabelaDeSincronizacao:
        return self._exigir(
            self.pasta.sincronizacao, TabelaDeSincronizacao, "sincronizar"
        )

    def video(self) -> VideoProcessado:
        dados = self._ler(self.pasta.falas, "montar")
        falas = tuple(Fala.de_dict(f) for f in dados["falas"])
        diarizacao = self._exigir(self.pasta.diarizacao, Diarizacao, "diarizar")
        return VideoProcessado(self.pasta.vid, falas, diarizacao)

    def sugestoes(self) -> dict[str, list[Sugestao]]:
        dados = self._ler(self.pasta.sugestoes, "processar")
        return {f: [Sugestao.de_dict(s) for s in lista] for f, lista in dados.items()}

    @property
    def sem_original(self) -> bool:
        """Sem ``original.*``, o áudio do YouTube é transcrito e o deslocamento é zero."""
        return self.pasta.original is None and self.pasta.youtube is not None

    def emulacao(self) -> dict | None:
        if not self.pasta.emulacao.exists():
            return None
        return self.arquivo.ler(self.pasta.emulacao)

    def repositorio_identificacao(self) -> RepositorioDeIdentificacao:
        return RepositorioDeIdentificacao(self.pasta.identificacao, self.arquivo)

    def gravar_recursos(self) -> None:
        if not self.monitor.medidas:
            return
        anteriores = {}
        if self.pasta.recursos.exists():
            anteriores = {m["etapa"]: m for m in self.arquivo.ler(self.pasta.recursos)}
        for medida in self.monitor.para_dict():
            anteriores[medida["etapa"]] = medida
        self.arquivo.gravar(self.pasta.recursos, list(anteriores.values()))

    # Interno ------------------------------------------------------------

    def _original(self):
        original = self.pasta.original or self.pasta.youtube
        if original is None:
            raise ErroDeEntrada(
                f"Falta o arquivo {self.pasta.raiz}/original.* (ou youtube.*)"
            )
        return original

    def _fonte_original(self) -> FonteDeAudio:
        if self._fonte is None:
            self._fonte = FonteDeAudio(
                self.fabrica.carregador, self._original(), TAXA_ASR
            )
        return self._fonte

    def _descartar_audio(self) -> None:
        if self._fonte is not None:
            self._fonte.descartar()

    def _ler(self, caminho, etapa: str):
        if not caminho.exists():
            raise ErroDeEntrada(f"Falta {caminho.name}: rode a etapa '{etapa}' antes.")
        return self.arquivo.ler(caminho)

    def _exigir(self, caminho, classe, etapa: str):
        return classe.de_dict(self._ler(caminho, etapa))
