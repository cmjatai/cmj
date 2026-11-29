"""Dados do portal exportados para JSON (parlamentares e sessão do vídeo).

O ``exportar_contexto.py`` gera o arquivo pelo Django; daqui para frente tudo
roda sem o portal.
"""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .persistencia import ArquivoJson


class NormalizadorDeTexto:
    """Minúsculas, sem acento e com espaços simples, para comparar nomes."""

    def normalizar(self, texto: str) -> str:
        sem_acento = unicodedata.normalize("NFKD", texto)
        sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
        return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", sem_acento.lower())).strip()


@dataclass(frozen=True)
class Parlamentar:
    id: int
    nome_parlamentar: str
    nome_completo: str = ""
    ativo: bool = False


@dataclass(frozen=True)
class SessaoDoVideo:
    """Sessão ligada ao vídeo pelo ``VideoParte``, quando houver."""

    id: int
    titulo: str
    presentes: tuple[int, ...] = ()
    pauta: tuple[str, ...] = ()


class CatalogoDeParlamentares:
    """Repository somente leitura sobre o JSON exportado."""

    def __init__(
        self,
        parlamentares: tuple[Parlamentar, ...],
        sessoes: dict[str, SessaoDoVideo],
        titulos: dict[str, str] | None = None,
    ):
        self._parlamentares = parlamentares
        self._por_id = {p.id: p for p in parlamentares}
        self._sessoes = sessoes
        self._titulos = titulos or {}

    @classmethod
    def vazio(cls) -> "CatalogoDeParlamentares":
        return cls((), {}, {})

    @classmethod
    def de_arquivo(
        cls, caminho: Path, arquivo: ArquivoJson
    ) -> "CatalogoDeParlamentares":
        if not caminho.exists():
            return cls.vazio()
        dados = arquivo.ler(caminho)
        parlamentares = tuple(
            Parlamentar(
                id=int(p["id"]),
                nome_parlamentar=p["nome_parlamentar"],
                nome_completo=p.get("nome_completo", ""),
                ativo=bool(p.get("ativo")),
            )
            for p in dados.get("parlamentares", [])
        )
        sessoes, titulos = {}, {}
        for vid, video in dados.get("videos", {}).items():
            titulos[vid] = video.get("titulo") or ""
            sessao = video.get("sessao")
            if sessao:
                sessoes[vid] = SessaoDoVideo(
                    id=int(sessao["id"]),
                    titulo=sessao.get("titulo", ""),
                    presentes=tuple(int(x) for x in sessao.get("presentes", [])),
                    pauta=tuple(sessao.get("pauta", [])),
                )
        return cls(parlamentares, sessoes, titulos)

    def todos(self) -> tuple[Parlamentar, ...]:
        return self._parlamentares

    def obter(self, parlamentar_id: int) -> Parlamentar | None:
        return self._por_id.get(parlamentar_id)

    def titulo(self, vid: str) -> str:
        sessao = self.sessao(vid)
        return self._titulos.get(vid) or (sessao.titulo if sessao else "")

    def sessao(self, vid: str) -> SessaoDoVideo | None:
        return self._sessoes.get(vid)

    def presentes(self, vid: str) -> tuple[Parlamentar, ...]:
        sessao = self.sessao(vid)
        if not sessao:
            return ()
        return tuple(p for i in sessao.presentes if (p := self.obter(i)))

    def nomes_para_vocabulario(self, vid: str) -> tuple[str, ...]:
        """Presentes na sessão; sem sessão, os ativos."""
        presentes = self.presentes(vid)
        escolhidos = presentes or tuple(p for p in self._parlamentares if p.ativo)
        return tuple(p.nome_parlamentar for p in escolhidos)

    def buscar(
        self, termo: str, normalizador: NormalizadorDeTexto
    ) -> list[Parlamentar]:
        alvo = normalizador.normalizar(termo)
        return [
            p
            for p in self._parlamentares
            if alvo
            in normalizador.normalizar(f"{p.nome_parlamentar} {p.nome_completo}")
        ]
