import pytest

from transcricao.contexto import (
    CatalogoDeParlamentares,
    NormalizadorDeTexto,
    Parlamentar,
)
from transcricao.modelos import Diarizacao, Fala, Palavra, Turno, VideoProcessado
from transcricao.persistencia import ArquivoJson
from transcricao.vozes import BaseDeVozes


class FabricaDeFalas:
    """Monta falas de teste a partir de (falante, início, fim, texto)."""

    def falas(self, itens) -> tuple[Fala, ...]:
        falas = []
        for indice, (falante, inicio, fim, texto) in enumerate(itens):
            palavras = texto.split()
            passo = (fim - inicio) / len(palavras)
            falas.append(
                Fala(
                    indice,
                    falante,
                    tuple(
                        Palavra(inicio + i * passo, inicio + (i + 1) * passo, p)
                        for i, p in enumerate(palavras)
                    ),
                )
            )
        return tuple(falas)

    def video(
        self, itens, embeddings=None, vid="vidB", modelo="emb-teste"
    ) -> VideoProcessado:
        falas = self.falas(itens)
        turnos = tuple(Turno(f.inicio, f.fim, f.falante) for f in falas)
        return VideoProcessado(vid, falas, Diarizacao(turnos, embeddings or {}, modelo))


@pytest.fixture
def fabrica_de_falas():
    return FabricaDeFalas()


@pytest.fixture
def normalizador():
    return NormalizadorDeTexto()


@pytest.fixture
def base(tmp_path, normalizador):
    return BaseDeVozes(tmp_path / "vozes", ArquivoJson(), normalizador)


@pytest.fixture
def catalogo():
    return CatalogoDeParlamentares(
        (
            Parlamentar(1, "Ana Souza", "Ana Maria Souza", True),
            Parlamentar(2, "Zé do Posto", "José Pereira", True),
            Parlamentar(3, "Carlão", "Carlos Lima", False),
        ),
        {},
    )
