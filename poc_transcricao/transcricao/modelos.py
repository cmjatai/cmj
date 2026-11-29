"""Objetos de valor da prova de conceito (padrão Value Object).

Todos os tempos estão em segundos, na base de tempo do arquivo original, salvo
quando o nome do campo diz outra coisa (``*_youtube``).
"""

from dataclasses import asdict, dataclass, field, replace


@dataclass(frozen=True)
class Palavra:
    inicio: float
    fim: float
    texto: str
    probabilidade: float | None = None

    @property
    def meio(self) -> float:
        return (self.inicio + self.fim) / 2

    def para_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def de_dict(cls, dados: dict) -> "Palavra":
        return cls(
            inicio=float(dados["inicio"]),
            fim=float(dados["fim"]),
            texto=dados["texto"],
            probabilidade=dados.get("probabilidade"),
        )


@dataclass(frozen=True)
class Transcricao:
    idioma: str
    palavras: tuple[Palavra, ...]
    modelo: str = ""

    def para_dict(self) -> dict:
        return {
            "idioma": self.idioma,
            "modelo": self.modelo,
            "palavras": [p.para_dict() for p in self.palavras],
        }

    @classmethod
    def de_dict(cls, dados: dict) -> "Transcricao":
        return cls(
            idioma=dados.get("idioma", ""),
            modelo=dados.get("modelo", ""),
            palavras=tuple(Palavra.de_dict(p) for p in dados["palavras"]),
        )


@dataclass(frozen=True)
class Turno:
    inicio: float
    fim: float
    falante: str

    def sobreposicao(self, inicio: float, fim: float) -> float:
        return max(0.0, min(self.fim, fim) - max(self.inicio, inicio))

    def distancia(self, instante: float) -> float:
        if self.inicio <= instante <= self.fim:
            return 0.0
        return min(abs(self.inicio - instante), abs(self.fim - instante))

    def para_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def de_dict(cls, dados: dict) -> "Turno":
        return cls(float(dados["inicio"]), float(dados["fim"]), dados["falante"])


@dataclass(frozen=True)
class Diarizacao:
    """Turnos de fala e o embedding de voz de cada falante.

    ``embeddings`` mapeia o rótulo do falante a uma lista de floats, para que o
    objeto seja serializável sem numpy.
    """

    turnos: tuple[Turno, ...]
    embeddings: dict[str, tuple[float, ...]] = field(default_factory=dict)
    modelo: str = ""

    @property
    def falantes(self) -> list[str]:
        return sorted({t.falante for t in self.turnos})

    def para_dict(self) -> dict:
        return {
            "modelo": self.modelo,
            "turnos": [t.para_dict() for t in self.turnos],
            "embeddings": {k: list(v) for k, v in self.embeddings.items()},
        }

    @classmethod
    def de_dict(cls, dados: dict) -> "Diarizacao":
        return cls(
            modelo=dados.get("modelo", ""),
            turnos=tuple(Turno.de_dict(t) for t in dados["turnos"]),
            embeddings={
                k: tuple(float(x) for x in v)
                for k, v in dados.get("embeddings", {}).items()
            },
        )


@dataclass(frozen=True)
class Fala:
    """Palavras seguidas de um mesmo falante."""

    indice: int
    falante: str
    palavras: tuple[Palavra, ...]

    @property
    def inicio(self) -> float:
        return self.palavras[0].inicio

    @property
    def fim(self) -> float:
        return self.palavras[-1].fim

    @property
    def duracao(self) -> float:
        return self.fim - self.inicio

    @property
    def texto(self) -> str:
        return " ".join(p.texto.strip() for p in self.palavras if p.texto.strip())

    def com_falante(self, falante: str) -> "Fala":
        return replace(self, falante=falante)

    def com_indice(self, indice: int) -> "Fala":
        return replace(self, indice=indice)

    def para_dict(self) -> dict:
        return {
            "indice": self.indice,
            "falante": self.falante,
            "inicio": self.inicio,
            "fim": self.fim,
            "texto": self.texto,
            "palavras": [p.para_dict() for p in self.palavras],
        }

    @classmethod
    def de_dict(cls, dados: dict) -> "Fala":
        return cls(
            indice=int(dados["indice"]),
            falante=dados["falante"],
            palavras=tuple(Palavra.de_dict(p) for p in dados["palavras"]),
        )


@dataclass(frozen=True)
class VideoProcessado:
    """Falas e diarização de um vídeo, prontas para a identificação."""

    vid: str
    falas: tuple[Fala, ...]
    diarizacao: Diarizacao

    def falas_de(self, falante: str) -> list[Fala]:
        return [f for f in self.falas if f.falante == falante]

    def tempo_de_fala(self, falante: str) -> float:
        return sum(f.duracao for f in self.falas_de(falante))

    @property
    def falantes(self) -> list[str]:
        """Do que mais fala para o que menos fala."""
        nomes = {f.falante for f in self.falas}
        return sorted(nomes, key=lambda n: (-self.tempo_de_fala(n), n))
