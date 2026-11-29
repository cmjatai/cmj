"""Arquivos de trabalho de cada vídeo (padrão Repository)."""

import json
import os
import tempfile
from pathlib import Path


class ArquivoJson:
    """Leitura e gravação atômica de JSON em UTF-8."""

    def ler(self, caminho: Path):
        with open(caminho, encoding="utf-8") as arquivo:
            return json.load(arquivo)

    def gravar(self, caminho: Path, dados) -> None:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        descritor, temporario = tempfile.mkstemp(
            dir=caminho.parent, prefix=f".{caminho.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
                json.dump(dados, arquivo, ensure_ascii=False, indent=2)
            os.replace(temporario, caminho)
        except BaseException:
            Path(temporario).unlink(missing_ok=True)
            raise


class PastaDoVideo:
    """Onde ficam os arquivos de entrada e as saídas de um vídeo.

    Entradas esperadas (o usuário traz):
      - ``original.*``: o arquivo original da gravação;
      - ``youtube.*``: o áudio baixado do YouTube, só para a sincronização.

    Sem ``original.*``, o áudio do YouTube faz as vezes do original.
    """

    ENTRADA_ORIGINAL = "original"
    ENTRADA_YOUTUBE = "youtube"

    def __init__(self, raiz: Path, vid: str):
        self.vid = vid
        self.raiz = raiz / vid

    def _entrada(self, prefixo: str) -> Path | None:
        candidatos = sorted(
            p
            for p in self.raiz.glob(f"{prefixo}.*")
            if p.is_file() and not p.name.endswith((".json", ".md", ".tmp"))
        )
        return candidatos[0] if candidatos else None

    @property
    def original(self) -> Path | None:
        return self._entrada(self.ENTRADA_ORIGINAL)

    @property
    def youtube(self) -> Path | None:
        return self._entrada(self.ENTRADA_YOUTUBE)

    @property
    def destino_original_emulado(self) -> Path:
        return self.raiz / "original.flac"

    @property
    def emulacao(self) -> Path:
        return self.raiz / "emulacao.json"

    @property
    def sincronizacao(self) -> Path:
        return self.raiz / "sincronizacao.json"

    @property
    def segmentos_asr(self) -> Path:
        return self.raiz / "segmentos_asr.json"

    @property
    def transcricao(self) -> Path:
        return self.raiz / "transcricao.json"

    @property
    def diarizacao(self) -> Path:
        return self.raiz / "diarizacao.json"

    @property
    def falas(self) -> Path:
        return self.raiz / "falas.json"

    @property
    def sugestoes(self) -> Path:
        return self.raiz / "sugestoes.json"

    @property
    def identificacao(self) -> Path:
        return self.raiz / "identificacao.json"

    @property
    def relatorio_md(self) -> Path:
        return self.raiz / "relatorio.md"

    @property
    def relatorio_json(self) -> Path:
        return self.raiz / "relatorio.json"

    @property
    def recursos(self) -> Path:
        return self.raiz / "recursos.json"
