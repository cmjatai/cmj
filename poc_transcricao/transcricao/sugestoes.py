"""Sugestões de nome para cada "Pessoa N" (seção 6.1)."""

import re
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass

import numpy as np

from .contexto import CatalogoDeParlamentares, NormalizadorDeTexto
from .modelos import VideoProcessado
from .vozes import TIPO_PARLAMENTAR, BaseDeVozes

ORIGEM_VOZ = "voz"
ORIGEM_MENCAO = "menção"


@dataclass(frozen=True)
class Sugestao:
    pessoa_id: str
    nome: str
    origem: str
    pontuacao: float
    marcada: bool = False
    parlamentar_id: int | None = None
    detalhe: str = ""

    def para_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def de_dict(cls, dados: dict) -> "Sugestao":
        return cls(**dados)


class SugeridorDeFalantes(ABC):
    """Strategy: candidatos para um falante do vídeo, do mais provável ao menos."""

    @abstractmethod
    def sugerir(self, video: VideoProcessado, falante: str) -> list[Sugestao]: ...


class SugeridorPorVoz(SugeridorDeFalantes):
    """Cosseno entre o embedding do falante e o centróide de cada pessoa.

    Só compara amostras do mesmo modelo de embedding e ignora as do próprio
    vídeo, para que uma segunda rodada não se reconheça.
    """

    def __init__(
        self,
        base: BaseDeVozes,
        limiar_marcar: float = 0.75,
        limiar_sugerir: float = 0.45,
        maximo: int = 5,
    ):
        self.base = base
        self.limiar_marcar = limiar_marcar
        self.limiar_sugerir = limiar_sugerir
        self.maximo = maximo

    def sugerir(self, video: VideoProcessado, falante: str) -> list[Sugestao]:
        vetor = video.diarizacao.embeddings.get(falante)
        if vetor is None:
            return []
        alvo = self._unitario(np.asarray(vetor, dtype=np.float64))
        por_pessoa: dict[str, list[np.ndarray]] = {}
        for amostra, embedding in self.base.amostras(
            modelo=video.diarizacao.modelo, excluir_vid=video.vid
        ):
            if embedding.shape != alvo.shape:
                continue
            por_pessoa.setdefault(amostra.pessoa_id, []).append(
                self._unitario(embedding.astype(np.float64))
            )

        sugestoes = []
        for pessoa_id, vetores in por_pessoa.items():
            centroide = self._unitario(np.mean(vetores, axis=0))
            similaridade = float(np.dot(alvo, centroide))
            pessoa = self.base.pessoa(pessoa_id)
            if similaridade < self.limiar_sugerir or pessoa is None:
                continue
            sugestoes.append(
                Sugestao(
                    pessoa_id=pessoa_id,
                    nome=pessoa.nome,
                    origem=ORIGEM_VOZ,
                    pontuacao=similaridade,
                    marcada=similaridade >= self.limiar_marcar,
                    parlamentar_id=pessoa.parlamentar_id,
                    detalhe=f"voz {similaridade:.2f} ({len(vetores)} amostra(s))",
                )
            )
        sugestoes.sort(key=lambda s: -s.pontuacao)
        return sugestoes[: self.maximo]

    def _unitario(self, vetor: np.ndarray) -> np.ndarray:
        norma = np.linalg.norm(vetor)
        return vetor / norma if norma > 0 else vetor


class SugeridorPorMencao(SugeridorDeFalantes):
    """Nome citado logo antes da fala ("concedo a palavra ao vereador X").

    Olha o fim da fala anterior, de outro falante, quando ele tem uma expressão
    de passagem da palavra. A pontuação é a fração das falas do falante em que
    aquele nome foi o último citado. Nunca vem marcada.
    """

    gatilhos = (
        "palavra",
        "tribuna",
        "vereador",
        "vereadora",
        "senhor",
        "senhora",
        "nobre",
        "colega",
    )

    def __init__(
        self,
        catalogo: CatalogoDeParlamentares,
        base: BaseDeVozes,
        normalizador: NormalizadorDeTexto,
        palavras_no_fim: int = 30,
        duracao_minima_s: float = 5.0,
        maximo: int = 3,
    ):
        self.catalogo = catalogo
        self.base = base
        self.normalizador = normalizador
        self.palavras_no_fim = palavras_no_fim
        self.duracao_minima_s = duracao_minima_s
        self.maximo = maximo

    def sugerir(self, video: VideoProcessado, falante: str) -> list[Sugestao]:
        candidatos = self._candidatos()
        if not candidatos:
            return []
        votos: dict[str, int] = {}
        consideradas = 0
        for anterior, fala in zip(video.falas, video.falas[1:]):
            if fala.falante != falante or anterior.falante == falante:
                continue
            if fala.duracao < self.duracao_minima_s:
                continue
            consideradas += 1
            citado = self._ultimo_citado(anterior.texto, candidatos)
            if citado:
                votos[citado] = votos.get(citado, 0) + 1

        sugestoes = []
        for pessoa_id, quantidade in votos.items():
            nome, parlamentar_id, _padrao = candidatos[pessoa_id]
            sugestoes.append(
                Sugestao(
                    pessoa_id=pessoa_id,
                    nome=nome,
                    origem=ORIGEM_MENCAO,
                    pontuacao=quantidade / consideradas,
                    parlamentar_id=parlamentar_id,
                    detalhe=f"citado antes de {quantidade}/{consideradas} fala(s)",
                )
            )
        sugestoes.sort(key=lambda s: -s.pontuacao)
        return sugestoes[: self.maximo]

    def _candidatos(self) -> dict[str, tuple[str, int | None, re.Pattern]]:
        candidatos = {}
        for parlamentar in self.catalogo.todos():
            candidatos[f"{TIPO_PARLAMENTAR}:{parlamentar.id}"] = (
                parlamentar.nome_parlamentar,
                parlamentar.id,
                self._padrao(parlamentar.nome_parlamentar),
            )
        for pessoa in self.base.pessoas():
            candidatos.setdefault(
                pessoa.id,
                (pessoa.nome, pessoa.parlamentar_id, self._padrao(pessoa.nome)),
            )
        return candidatos

    def _padrao(self, nome: str) -> re.Pattern:
        return re.compile(rf"\b{re.escape(self.normalizador.normalizar(nome))}\b")

    def _ultimo_citado(self, texto: str, candidatos: dict) -> str | None:
        fim = " ".join(texto.split()[-self.palavras_no_fim :])
        fim = self.normalizador.normalizar(fim)
        if not any(g in fim.split() for g in self.gatilhos):
            return None
        melhor, posicao = None, -1
        for pessoa_id, (_nome, _parlamentar_id, padrao) in candidatos.items():
            for achado in padrao.finditer(fim):
                if achado.start() > posicao:
                    melhor, posicao = pessoa_id, achado.start()
        return melhor


class SugeridorComposto(SugeridorDeFalantes):
    """Composite: junta as sugestões por pessoa, com a voz na frente."""

    def __init__(self, sugeridores: list[SugeridorDeFalantes], maximo: int = 5):
        self.sugeridores = sugeridores
        self.maximo = maximo

    def sugerir(self, video: VideoProcessado, falante: str) -> list[Sugestao]:
        por_pessoa: dict[str, list[Sugestao]] = {}
        for sugeridor in self.sugeridores:
            for sugestao in sugeridor.sugerir(video, falante):
                por_pessoa.setdefault(sugestao.pessoa_id, []).append(sugestao)
        juntas = [self._juntar(lista) for lista in por_pessoa.values()]
        juntas.sort(key=self._ordem)
        return juntas[: self.maximo]

    def _juntar(self, lista: list[Sugestao]) -> Sugestao:
        voz = max(
            (s for s in lista if s.origem == ORIGEM_VOZ),
            default=None,
            key=lambda s: s.pontuacao,
        )
        principal = voz or max(lista, key=lambda s: s.pontuacao)
        origens = sorted({s.origem for s in lista}, key=lambda o: o != ORIGEM_VOZ)
        return Sugestao(
            pessoa_id=principal.pessoa_id,
            nome=principal.nome,
            origem="+".join(origens),
            pontuacao=principal.pontuacao,
            marcada=any(s.marcada for s in lista),
            parlamentar_id=principal.parlamentar_id,
            detalhe=" · ".join(s.detalhe for s in lista),
        )

    def _ordem(self, sugestao: Sugestao) -> tuple:
        tem_voz = ORIGEM_VOZ in sugestao.origem.split("+")
        return (not sugestao.marcada, not tem_voz, -sugestao.pontuacao)
