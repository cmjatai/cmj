"""Leitura do desenho em CAD (docs/specs/zoneamento/dados.md, ZON-DAD-030, 031, 082 e 083;
docs/specs/zoneamento/atualizacao.md, ZON-ATU-017, 086 e 087)."""

import math
import os
import resource
import shutil
import signal
import subprocess
import tempfile
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path


class FalhaDoCad(Exception):
    """O arquivo não pôde ser convertido ou lido."""


class ConversorAusente(FalhaDoCad):
    """O programa que lê DWG não está instalado."""


class LimitesDoProcesso:
    """O que o conversor pode gastar (ZON-ATU-086). Vale só para o processo filho."""

    MEMORIA = 2 * 1024**3
    SAIDA = 600 * 1024**2

    def __init__(self, segundos, memoria=MEMORIA, saida=SAIDA):
        self.limites = (
            (resource.RLIMIT_CPU, segundos),
            (resource.RLIMIT_AS, memoria),
            (resource.RLIMIT_FSIZE, saida),
            (resource.RLIMIT_CORE, 0),
        )

    def aplicar(self):
        for recurso, limite in self.limites:
            resource.setrlimit(recurso, (limite, limite))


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
            raise ConversorAusente(f"O conversor {self.programa} não está instalado.")
        limites = LimitesDoProcesso(segundos=math.ceil(self.limite))
        processo = subprocess.Popen(
            [programa, "-v0", "-y", "-o", str(destino), str(Path(origem).resolve())],
            cwd=destino.parent,
            env={"PATH": os.defpath, "LANG": "C.UTF-8", **self.bibliotecas()},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            preexec_fn=limites.aplicar,
        )
        try:
            processo.wait(timeout=self.limite)
        except subprocess.TimeoutExpired as erro:
            raise FalhaDoCad("A conversão passou do tempo limite.") from erro
        finally:
            self.encerrar(processo)
        # o código de saída do LibreDWG acusa avisos: o que vale é ter gerado o DXF
        if not destino.is_file() or not destino.stat().st_size:
            raise FalhaDoCad("O conversor não gerou o DXF.")

    @classmethod
    def encerrar(cls, processo):
        """Nada que o conversor tenha aberto continua depois dele."""
        if processo.poll() is None:
            os.killpg(processo.pid, signal.SIGKILL)
            processo.wait()

    @classmethod
    def bibliotecas(cls):
        """O caminho das bibliotecas, para o programa instalado fora do lugar padrão."""
        caminho = os.environ.get("LD_LIBRARY_PATH")
        return {"LD_LIBRARY_PATH": caminho} if caminho else {}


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
    # o bloco em que ela está definida; vazio é o desenho em si
    bloco: str = ""

    def primeiro(self, *codigos, padrao=None):
        for codigo, valor in self.pares:
            if codigo in codigos:
                return valor
        return padrao

    @property
    def camada(self):
        return self.primeiro(8, padrao="")

    @property
    def na_prancha(self):
        """Está numa folha de impressão, e não no desenho."""
        return (self.primeiro(67, padrao="") or "").strip() == "1"

    @property
    def ponto(self):
        """Onde a entidade está; ``None`` quando o arquivo não diz."""
        try:
            x, y = float(self.primeiro(10)), float(self.primeiro(20))
        except (TypeError, ValueError):
            return None
        return (x, y) if math.isfinite(x) and math.isfinite(y) else None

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


class LugarNoDxf:
    """Em que seção e em que bloco do arquivo o leitor está. O nome dos dois vem no primeiro
    código 2 depois do começo deles."""

    DESENHO, BLOCOS = "ENTITIES", "BLOCKS"
    NOME = 2

    def __init__(self):
        self.secao = ""
        self.bloco = ""
        self.espera = ""

    def comecar(self, tipo):
        self.espera = tipo if tipo in ("SECTION", "BLOCK") else ""
        if tipo in ("ENDSEC", "ENDBLK"):
            self.bloco = ""
            self.secao = "" if tipo == "ENDSEC" else self.secao

    def nomear(self, nome):
        if self.espera == "SECTION":
            self.secao = nome.strip()
        else:
            self.bloco = nome.strip()
        self.espera = ""

    def serve(self, blocos):
        return self.secao == self.DESENHO or (
            blocos and self.secao == self.BLOCOS and bool(self.bloco)
        )


class LeitorDeDxf:
    """Iterator em fluxo: guarda na memória só a entidade corrente, e só entrega as dos
    tipos e camadas pedidos. A definição de bloco e a folha de impressão não são o desenho:
    as coordenadas delas são outras (ZON-ATU-019)."""

    # no desenho da cidade inteira, a maior entidade tem uns seis mil pares
    MAXIMO_DE_PARES = 200_000
    FIM = "EOF"

    def __init__(self, caminho, maximo_de_pares=MAXIMO_DE_PARES):
        self.caminho = caminho
        self.maximo_de_pares = maximo_de_pares

    def pares(self):
        with open(self.caminho, encoding="utf-8-sig", errors="replace") as arquivo:
            while linha := arquivo.readline():
                try:
                    codigo = int(linha)
                except ValueError:
                    # o conversor deixa quebra de linha dentro de textos: ressincroniza
                    continue
                # o banco não guarda o caractere nulo
                yield codigo, arquivo.readline().rstrip("\r\n").replace("\0", "")

    def entidades(self, tipos, camadas, blocos=False):
        """``blocos``: entrega também o que está dentro da definição de um bloco.

        O desenho sem a marca do fim foi cortado, na conversão ou no envio: o que falta
        pareceria retirado do mapa, então ele é recusado."""
        corrente, ultima, lugar = None, "", LugarNoDxf()
        for codigo, valor in self.pares():
            if codigo == 0:
                ultima = valor.strip()
                if (
                    corrente is not None
                    and corrente.camada in camadas
                    and not corrente.na_prancha
                ):
                    yield corrente
                lugar.comecar(ultima)
                corrente = None
                if ultima in tipos and lugar.serve(blocos):
                    corrente = EntidadeDxf(ultima, bloco=lugar.bloco)
            elif corrente is not None:
                if len(corrente.pares) >= self.maximo_de_pares:
                    raise FalhaDoCad("O desenho tem um contorno grande demais.")
                corrente.pares.append((codigo, valor))
            elif codigo == lugar.NOME and lugar.espera:
                lugar.nomear(valor)
        if ultima != self.FIM:
            raise FalhaDoCad(
                "O desenho está incompleto: o arquivo foi cortado. Peça que salvem e "
                "enviem de novo."
            )


class CurvaDeNos:
    """Uma curva B-spline, pelos nós e pelos pontos de controle (algoritmo de De Boor)."""

    PASSOS_POR_TRECHO = 8

    def __init__(self, grau, nos, controles, pesos=None):
        self.grau = grau
        self.nos = nos
        pesos = pesos or [1.0] * len(controles)
        # em coordenadas homogêneas, para a curva racional
        self.controles = [
            (x * peso, y * peso, peso) for (x, y), peso in zip(controles, pesos)
        ]
        if grau < 1 or len(nos) != len(controles) + grau + 1:
            raise ValueError("Curva com nós fora do formato.")

    def pontos(self):
        pontos = []
        for trecho in range(self.grau, len(self.controles)):
            inicio, fim = self.nos[trecho], self.nos[trecho + 1]
            if fim <= inicio:
                continue
            passo = (fim - inicio) / self.PASSOS_POR_TRECHO
            pontos += [
                self.ponto(trecho, inicio + passo * i)
                for i in range(self.PASSOS_POR_TRECHO)
            ]
        ultimo = max(t for t in range(self.grau, len(self.controles)) if self.valido(t))
        return [*pontos, self.ponto(ultimo, self.nos[ultimo + 1])]

    def valido(self, trecho):
        return self.nos[trecho + 1] > self.nos[trecho]

    def ponto(self, trecho, valor):
        grau, nos = self.grau, self.nos
        partes = list(self.controles[trecho - grau : trecho + 1])
        for nivel in range(1, grau + 1):
            for i in range(grau, nivel - 1, -1):
                esquerda = nos[i + trecho - grau]
                vao = nos[i + 1 + trecho - nivel] - esquerda
                razao = (valor - esquerda) / vao if vao else 0.0
                partes[i] = tuple(
                    (1 - razao) * a + razao * b
                    for a, b in zip(partes[i - 1], partes[i])
                )
        x, y, peso = partes[grau]
        return x / peso, y / peso


class ContornoDeHachura:
    """Os anéis de uma ``HATCH``: linhas, arcos, elipses, curvas e polilinhas viram
    pontos."""

    LINHA, ARCO, ELIPSE, CURVA = 1, 2, 3, 4
    PASSOS_DO_ARCO = 24
    PASSOS_DA_ELIPSE = 96
    PASSOS_DA_CURVA = 12
    # o ``resultado`` de montar os anéis cresce com o quadrado da quantidade
    MAXIMO_DE_ANEIS = 300

    def aneis(self, entidade):
        pares = entidade.pares
        try:
            posicao = next(i for i, (codigo, _) in enumerate(pares) if codigo == 91)
            quantidade, aneis = int(pares[posicao][1]), []
            if quantidade > self.MAXIMO_DE_ANEIS:
                raise FalhaDoCad("Hachura com contornos demais.")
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
            ler = {
                self.LINHA: partial(self.de_tamanho, self.linha, 4),
                self.ARCO: partial(self.de_tamanho, self.arco, 6),
                self.ELIPSE: partial(self.de_tamanho, self.elipse, 8),
                self.CURVA: self.curva_de_nos,
            }[tipo]
            trecho, posicao = ler(pares, posicao)
            if pontos and math.dist(pontos[-1], trecho[-1]) < math.dist(
                pontos[-1], trecho[0]
            ):
                trecho.reverse()
            pontos.extend(trecho)
        return pontos, posicao

    @classmethod
    def de_tamanho(cls, montar, tamanho, pares, posicao):
        """Uma borda com quantidade fixa de valores, logo depois do tipo dela."""
        valores = [
            float(valor) for _, valor in pares[posicao + 1 : posicao + 1 + tamanho]
        ]
        return montar(*valores), posicao + tamanho

    @classmethod
    def linha(cls, xa, ya, xb, yb):
        return [(xa, ya), (xb, yb)]

    def arco(self, x, y, raio, inicio, fim, antihorario):
        return [
            (x + raio * math.cos(a), y + raio * math.sin(a))
            for a in self.angulos(inicio, fim, antihorario, self.PASSOS_DO_ARCO)
        ]

    def elipse(self, x, y, eixo_x, eixo_y, razao, inicio, fim, antihorario):
        """``eixo``: a ponta do eixo maior, a partir do centro; ``razao``: o menor sobre o
        maior."""
        return [
            (
                x + eixo_x * math.cos(a) - eixo_y * razao * math.sin(a),
                y + eixo_y * math.cos(a) + eixo_x * razao * math.sin(a),
            )
            for a in self.angulos(inicio, fim, antihorario, self.PASSOS_DA_ELIPSE)
        ]

    @classmethod
    def angulos(cls, inicio, fim, antihorario, passos):
        inicio, fim = math.radians(inicio), math.radians(fim)
        if not antihorario:
            inicio, fim = -inicio, -fim
        elif fim < inicio:
            fim += 2 * math.pi
        passo = (fim - inicio) / (passos - 1)
        return [inicio + passo * i for i in range(passos)]

    def curva_de_nos(self, pares, posicao):
        """Uma borda em curva: grau, quantidades, nós, pontos de controle e pesos."""
        cabecalho = {}
        while len(cabecalho) < 5:
            posicao += 1
            codigo, valor = pares[posicao]
            if codigo not in (94, 73, 74, 95, 96):
                raise ValueError("Curva sem cabeçalho.")
            cabecalho[codigo] = int(valor)
        nos, xs, ys, pesos = [], [], [], []
        por_codigo = {40: nos, 10: xs, 20: ys, 42: pesos}
        while posicao + 1 < len(pares) and pares[posicao + 1][0] in por_codigo:
            posicao += 1
            codigo, valor = pares[posicao]
            por_codigo[codigo].append(float(valor))
        if (len(nos), len(xs)) != (cabecalho[95], cabecalho[96]) or len(xs) != len(ys):
            raise ValueError("Curva com quantidades que não batem.")
        curva = CurvaDeNos(cabecalho[94], nos, list(zip(xs, ys)), pesos)
        return curva.pontos(), posicao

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
