"""Junção das palavras da transcrição com os turnos da diarização (seção 4)."""

from bisect import bisect_left
from dataclasses import replace

from .modelos import Diarizacao, Fala, Palavra, Transcricao, Turno

FALANTE_DESCONHECIDO = "Desconhecido"


class AtribuidorDePalavras:
    """Dá a cada palavra o falante com maior sobreposição de tempo.

    Sem sobreposição, a palavra vai para o turno mais próximo do meio dela.
    """

    def atribuir(
        self, palavras: tuple[Palavra, ...], turnos: tuple[Turno, ...]
    ) -> list[str]:
        if not turnos:
            return [FALANTE_DESCONHECIDO] * len(palavras)
        ordenados = sorted(turnos, key=lambda t: t.inicio)
        inicios = [t.inicio for t in ordenados]
        # maior_fim[j]: índice do turno de maior fim entre 0..j. Interrompe a
        # varredura para trás e acha o vizinho anterior mais próximo.
        maior_fim = []
        for j, turno in enumerate(ordenados):
            if j == 0 or turno.fim > ordenados[maior_fim[-1]].fim:
                maior_fim.append(j)
            else:
                maior_fim.append(maior_fim[-1])
        return [
            self._falante(palavra, ordenados, inicios, maior_fim)
            for palavra in palavras
        ]

    def _falante(
        self,
        palavra: Palavra,
        turnos: list[Turno],
        inicios: list[float],
        maior_fim: list[int],
    ) -> str:
        limite = bisect_left(inicios, palavra.fim)
        sobreposicao: dict[str, float] = {}
        j = limite - 1
        while j >= 0 and turnos[maior_fim[j]].fim > palavra.inicio:
            valor = turnos[j].sobreposicao(palavra.inicio, palavra.fim)
            if valor > 0:
                falante = turnos[j].falante
                sobreposicao[falante] = sobreposicao.get(falante, 0.0) + valor
            j -= 1
        if sobreposicao:
            return max(sobreposicao.items(), key=lambda item: item[1])[0]
        # Sem sobreposição (ou palavra de duração zero): o turno anterior de
        # maior fim e o seguinte são os únicos que podem estar mais perto.
        candidatos = []
        if limite > 0:
            candidatos.append(turnos[maior_fim[limite - 1]])
        if limite < len(turnos):
            candidatos.append(turnos[limite])
        return min(candidatos, key=lambda t: t.distancia(palavra.meio)).falante


class MontadorDeFalas:
    """Agrupa palavras seguidas do mesmo falante em falas.

    - pausa de ``pausa_maxima_s`` ou mais separa duas falas do mesmo falante;
    - fala com menos de ``duracao_minima_s`` entre duas falas de um mesmo
      falante, sem pausa longa, é absorvida por elas (erro típico da
      diarização numa interjeição ou numa respiração).
    """

    def __init__(
        self,
        atribuidor: AtribuidorDePalavras,
        pausa_maxima_s: float = 1.5,
        duracao_minima_s: float = 1.0,
    ):
        self.atribuidor = atribuidor
        self.pausa_maxima_s = pausa_maxima_s
        self.duracao_minima_s = duracao_minima_s

    def montar(self, transcricao: Transcricao, diarizacao: Diarizacao) -> list[Fala]:
        palavras = tuple(sorted(transcricao.palavras, key=lambda p: p.inicio))
        if not palavras:
            return []
        falantes = self.atribuidor.atribuir(palavras, diarizacao.turnos)
        falas = self._agrupar(palavras, falantes)
        falas = self._absorver_curtas(falas)
        return [fala.com_indice(i) for i, fala in enumerate(falas)]

    def _agrupar(
        self, palavras: tuple[Palavra, ...], falantes: list[str]
    ) -> list[Fala]:
        falas: list[Fala] = []
        atuais = [palavras[0]]
        for anterior, palavra, falante, falante_anterior in zip(
            palavras, palavras[1:], falantes[1:], falantes
        ):
            pausa = palavra.inicio - anterior.fim
            if falante != falante_anterior or pausa >= self.pausa_maxima_s:
                falas.append(Fala(len(falas), falante_anterior, tuple(atuais)))
                atuais = []
            atuais.append(palavra)
        falas.append(Fala(len(falas), falantes[-1], tuple(atuais)))
        return falas

    def _absorver_curtas(self, falas: list[Fala]) -> list[Fala]:
        resultado: list[Fala] = []
        for fala in falas:
            resultado.append(fala)
            if len(resultado) < 3:
                continue
            antes, meio, depois = resultado[-3:]
            if (
                meio.duracao < self.duracao_minima_s
                and antes.falante == depois.falante != meio.falante
                and depois.inicio - antes.fim < self.pausa_maxima_s
            ):
                unida = replace(
                    antes, palavras=antes.palavras + meio.palavras + depois.palavras
                )
                resultado[-3:] = [unida]
        return resultado
