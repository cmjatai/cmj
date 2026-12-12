"""Leitura do desenho em CAD (docs/specs/zoneamento/dados.md, ZON-DAD-030, 031, 082 e
083)."""

import math
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path


class FalhaDoCad(Exception):
    """O arquivo não pôde ser convertido ou lido."""


class ConversorDeDwg:
    """Adapter do ``dwg2dxf`` (LibreDWG): converte numa pasta temporária, em processo
    separado, sem shell e com tempo limite. O arquivo já em DXF passa direto.

    Uso: ``with conversor.dxf(caminho) as dxf: ...``; a pasta some ao sair."""

    PROGRAMA = "dwg2dxf"

    def __init__(self, programa=PROGRAMA, limite=120):
        self.programa = programa
        self.limite = limite

    def dxf(self, caminho):
        return DxfTemporario(self, Path(caminho))

    def converter(self, origem, destino):
        programa = shutil.which(self.programa)
        if programa is None:
            raise FalhaDoCad(f"O conversor {self.programa} não está instalado.")
        try:
            subprocess.run(
                [programa, "-v0", "-y", "-o", str(destino), str(origem)],
                check=False,
                capture_output=True,
                timeout=self.limite,
            )
        except subprocess.TimeoutExpired as erro:
            raise FalhaDoCad("A conversão passou do tempo limite.") from erro
        # o código de saída do LibreDWG acusa avisos: o que vale é ter gerado o DXF
        if not destino.is_file() or not destino.stat().st_size:
            raise FalhaDoCad("O conversor não gerou o DXF.")


class DxfTemporario:
    """Context manager do DXF de um arquivo de CAD."""

    ASSINATURA_DWG = b"AC10"

    def __init__(self, conversor, origem):
        self.conversor = conversor
        self.origem = origem
        self.pasta = None

    def __enter__(self):
        if not self.origem.is_file():
            raise FalhaDoCad(f"Arquivo não encontrado: {self.origem.name}")
        with self.origem.open("rb") as arquivo:
            if arquivo.read(4) != self.ASSINATURA_DWG:
                return self.origem
        self.pasta = tempfile.TemporaryDirectory(prefix="zoneamento-")
        destino = Path(self.pasta.name) / "desenho.dxf"
        try:
            self.conversor.converter(self.origem, destino)
        except FalhaDoCad:
            self.pasta.cleanup()
            raise
        return destino

    def __exit__(self, *_):
        if self.pasta is not None:
            self.pasta.cleanup()


@dataclass
class EntidadeDxf:
    """Uma entidade do desenho, com os pares de código e valor na ordem do arquivo."""

    tipo: str
    pares: list = field(default_factory=list)

    def primeiro(self, *codigos, padrao=None):
        for codigo, valor in self.pares:
            if codigo in codigos:
                return valor
        return padrao

    @property
    def camada(self):
        return self.primeiro(8, padrao="")

    @property
    def ponto(self):
        return float(self.primeiro(10)), float(self.primeiro(20))

    @property
    def texto(self):
        return " ".join((self.primeiro(1, padrao="") or "").split())

    def vertices(self):
        """Os vértices de uma ``LWPOLYLINE``, sem as curvas."""
        pontos = []
        for codigo, valor in self.pares:
            if codigo == 10:
                pontos.append([float(valor), None])
            elif codigo == 20 and pontos and pontos[-1][1] is None:
                pontos[-1][1] = float(valor)
        return [tuple(ponto) for ponto in pontos if ponto[1] is not None]


class LeitorDeDxf:
    """Iterator em fluxo: guarda na memória só a entidade corrente, e só entrega as dos
    tipos e camadas pedidos."""

    def __init__(self, caminho):
        self.caminho = caminho

    def pares(self):
        with open(self.caminho, encoding="utf-8", errors="replace") as arquivo:
            while linha := arquivo.readline():
                try:
                    codigo = int(linha)
                except ValueError:
                    # o conversor deixa quebra de linha dentro de textos: ressincroniza
                    continue
                yield codigo, arquivo.readline().rstrip("\r\n")

    def entidades(self, tipos, camadas):
        corrente = None
        for codigo, valor in self.pares():
            if codigo == 0:
                if corrente is not None and corrente.camada in camadas:
                    yield corrente
                corrente = EntidadeDxf(valor) if valor in tipos else None
            elif corrente is not None:
                corrente.pares.append((codigo, valor))


class ContornoDeHachura:
    """Os anéis de uma ``HATCH``: linhas, arcos e curvas de polilinha viram pontos."""

    LINHA, ARCO = 1, 2
    PASSOS_DO_ARCO = 24
    PASSOS_DA_CURVA = 12

    def aneis(self, entidade):
        pares = entidade.pares
        try:
            posicao = next(i for i, (codigo, _) in enumerate(pares) if codigo == 91)
            quantidade, aneis = int(pares[posicao][1]), []
            for _ in range(quantidade):
                posicao = self.ate(pares, posicao + 1, 92)
                polilinha = int(pares[posicao][1]) & 2
                posicao = self.ate(pares, posicao, 93)
                partes = int(pares[posicao][1])
                ler = self.polilinha if polilinha else self.segmentos
                pontos, posicao = ler(pares, posicao + 1, partes)
                aneis.append(pontos)
        except (StopIteration, IndexError, ValueError, KeyError) as erro:
            raise FalhaDoCad("Hachura com contorno fora do formato.") from erro
        return aneis

    @classmethod
    def ate(cls, pares, posicao, codigo):
        while pares[posicao][0] != codigo:
            posicao += 1
        return posicao

    def polilinha(self, pares, posicao, partes):
        vertices = []
        while len(vertices) < partes or pares[posicao][0] in (20, 42):
            codigo, valor = pares[posicao]
            if codigo == 10:
                vertices.append([float(valor), 0.0, 0.0])
            elif codigo == 20:
                vertices[-1][1] = float(valor)
            elif codigo == 42:
                vertices[-1][2] = float(valor)
            posicao += 1
        pontos = []
        for indice, (x, y, curva) in enumerate(vertices):
            seguinte = vertices[(indice + 1) % partes]
            pontos.append((x, y))
            pontos.extend(self.curva((x, y), (seguinte[0], seguinte[1]), curva))
        return pontos, posicao - 1

    def segmentos(self, pares, posicao, partes):
        pontos = []
        for _ in range(partes):
            posicao = self.ate(pares, posicao, 72)
            tipo = int(pares[posicao][1])
            tamanho = {self.LINHA: 4, self.ARCO: 6}[tipo]
            valores = [
                float(valor) for _, valor in pares[posicao + 1 : posicao + 1 + tamanho]
            ]
            posicao += tamanho
            if tipo == self.LINHA:
                trecho = [tuple(valores[:2]), tuple(valores[2:])]
            else:
                trecho = self.arco(*valores)
            if pontos and math.dist(pontos[-1], trecho[-1]) < math.dist(
                pontos[-1], trecho[0]
            ):
                trecho.reverse()
            pontos.extend(trecho)
        return pontos, posicao

    def arco(self, x, y, raio, inicio, fim, antihorario):
        inicio, fim = math.radians(inicio), math.radians(fim)
        if not antihorario:
            inicio, fim = -inicio, -fim
        elif fim < inicio:
            fim += 2 * math.pi
        passo = (fim - inicio) / (self.PASSOS_DO_ARCO - 1)
        angulos = [inicio + passo * i for i in range(self.PASSOS_DO_ARCO)]
        return [(x + raio * math.cos(a), y + raio * math.sin(a)) for a in angulos]

    def curva(self, inicio, fim, curvatura):
        """Os pontos intermediários do arco de uma polilinha (``bulge``)."""
        if abs(curvatura) < 1e-9:
            return []
        p, q = complex(*inicio), complex(*fim)
        centro = (p + q) / 2 + 1j * (q - p) * (1 - curvatura**2) / (4 * curvatura)
        giro = 4 * math.atan(curvatura) / self.PASSOS_DA_CURVA
        pontos = [
            centro + (p - centro) * complex(math.cos(giro * i), math.sin(giro * i))
            for i in range(1, self.PASSOS_DA_CURVA)
        ]
        return [(ponto.real, ponto.imag) for ponto in pontos]
