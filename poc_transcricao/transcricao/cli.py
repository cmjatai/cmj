"""Linha de comando da prova de conceito: ``python -m transcricao <comando> <vid>``."""

import argparse
import ipaddress
import json
import os
import socket
import sys

from .configuracao import ConfiguracaoPoc, FabricaDaPoc
from .emulacao import ErroDeEmulacao, TrechoFora
from .identificacao import (
    AvaliadorDeSugestoes,
    IdentificacaoInterativa,
    RegistradorDeIdentificacao,
    SeletorDeTrechos,
)
from .processamento import ErroDeEntrada, ProcessadorDeVideo
from .sincronizacao import ErroDeSincronizacao
from .tempo import FormatadorDeTempo


class ModoOffline:
    """Impede que as bibliotecas do Hugging Face baixem algo durante a execução.

    Os pesos são baixados antes, pelos comandos do README. Sem eles no cache,
    a etapa falha em vez de ir à rede.
    """

    variaveis = {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_DATASETS_OFFLINE": "1",
    }

    def ativar(self) -> None:
        for nome, valor in self.variaveis.items():
            os.environ.setdefault(nome, valor)


class ErroDeRedeBloqueada(ConnectionError):
    pass


class GuardaDeRede:
    """Recusa conexões a destinos fora da máquina e da rede privada.

    Garante que nenhuma etapa vá à internet, mesmo uma biblioteca que baixe
    pesos por fora do Hugging Face. ``POC_PERMITIR_REDE=1`` desliga a guarda:
    só para o usuário baixar pesos, por decisão dele.
    """

    def __init__(self, socket_modulo, ipaddress_modulo):
        self.socket = socket_modulo
        self.ipaddress = ipaddress_modulo
        self._connect = socket_modulo.socket.connect
        self._connect_ex = socket_modulo.socket.connect_ex
        self._getaddrinfo = socket_modulo.getaddrinfo

    def ativar(self) -> None:
        guarda = self
        self.socket.socket.connect = lambda s, endereco: guarda._verificar(
            endereco, guarda._connect, s
        )
        self.socket.socket.connect_ex = lambda s, endereco: guarda._verificar(
            endereco, guarda._connect_ex, s
        )
        self.socket.getaddrinfo = self._resolver

    def _permitido(self, host) -> bool:
        if host in (None, "", "localhost"):
            return True
        try:
            ip = self.ipaddress.ip_address(str(host).split("%")[0])
        except ValueError:
            return False
        return ip.is_loopback or ip.is_private or ip.is_link_local

    def _verificar(self, endereco, original, sock):
        if sock.family in (self.socket.AF_INET, self.socket.AF_INET6):
            if not self._permitido(endereco[0]):
                raise ErroDeRedeBloqueada(
                    f"Conexão a {endereco[0]} bloqueada pela prova de conceito: "
                    "falta algum peso no cache (veja o README)."
                )
        return original(sock, endereco)

    def _resolver(self, host, *args, **kwargs):
        if isinstance(host, bytes):
            host = host.decode()
        if not self._permitido(host):
            raise ErroDeRedeBloqueada(
                f"Resolução de {host} bloqueada pela prova de conceito: "
                "falta algum peso no cache (veja o README)."
            )
        return self._getaddrinfo(host, *args, **kwargs)


class InterfaceDeLinhaDeComando:
    def __init__(self, fabrica: FabricaDaPoc, formatador: FormatadorDeTempo):
        self.fabrica = fabrica
        self.formatador = formatador

    @classmethod
    def from_settings(cls) -> "InterfaceDeLinhaDeComando":
        if os.environ.get("POC_PERMITIR_REDE") != "1":
            ModoOffline().ativar()
            GuardaDeRede(socket, ipaddress).ativar()
        return cls(FabricaDaPoc(ConfiguracaoPoc.from_settings()), FormatadorDeTempo())

    def analisador(self) -> argparse.ArgumentParser:
        raiz = argparse.ArgumentParser(
            prog="python -m transcricao", description=__doc__
        )
        comandos = raiz.add_subparsers(dest="comando", required=True)

        sinc = self._subcomando(
            comandos, "sincronizar", "defasagem entre o original e o YouTube"
        )
        sinc.add_argument("--deslocamento", type=float, help="segundos, sem calcular")
        sinc.add_argument("--refazer", action="store_true")

        em = self._subcomando(
            comandos,
            "emular-original",
            "gera original.flac a partir do áudio do YouTube, com atraso e trechos fora",
        )
        em.add_argument(
            "--atraso",
            type=float,
            default=0.0,
            help="segundos do original antes do início do vídeo",
        )
        em.add_argument(
            "--fora",
            type=TrechoFora.de_texto,
            action="append",
            default=[],
            metavar="POSICAO:DURACAO",
            help="trecho que não foi ao ar, inserido na posição do YouTube (repetível)",
        )
        em.add_argument(
            "--ganho", type=float, default=1.0, help="multiplica o volume do original"
        )
        em.add_argument("--refazer", action="store_true")

        tr = self._subcomando(
            comandos, "transcrever", "ASR com tempo por palavra (GPU)"
        )
        tr.add_argument("--refazer", action="store_true")

        di = self._subcomando(comandos, "diarizar", "quem fala quando (GPU)")
        di.add_argument("--min-falantes", type=int)
        di.add_argument("--max-falantes", type=int)
        di.add_argument("--refazer", action="store_true")

        self._subcomando(
            comandos, "montar", "junta palavras e falantes e grava as sugestões"
        )

        pr = self._subcomando(comandos, "processar", "todas as etapas e o relatório")
        pr.add_argument("--deslocamento", type=float)
        pr.add_argument("--min-falantes", type=int)
        pr.add_argument("--max-falantes", type=int)

        idn = self._subcomando(
            comandos, "identificar", "nomeia os falantes no terminal"
        )
        idn.add_argument(
            "--sem-biometria",
            action="store_true",
            help="não grava embeddings na base de vozes",
        )
        idn.add_argument(
            "--revisar", action="store_true", help="inclui os já decididos"
        )

        self._subcomando(
            comandos, "relatorio", "regera o relatório com os nomes confirmados"
        )
        self._subcomando(
            comandos, "avaliar", "acertos das sugestões contra os nomes confirmados"
        )
        return raiz

    def _subcomando(self, comandos, nome: str, ajuda: str) -> argparse.ArgumentParser:
        sub = comandos.add_parser(nome, help=ajuda)
        sub.add_argument("vid", help="id do vídeo no YouTube (nome da pasta)")
        return sub

    def executar(self, argumentos: list[str]) -> int:
        opcoes = self.analisador().parse_args(argumentos)
        processador = ProcessadorDeVideo(
            self.fabrica, self.fabrica.pasta(opcoes.vid), self.fabrica.monitor()
        )
        try:
            getattr(self, f"_{opcoes.comando.replace('-', '_')}")(processador, opcoes)
        except (ErroDeEntrada, ErroDeSincronizacao, ErroDeEmulacao) as erro:
            print(f"Erro: {erro}", file=sys.stderr)
            return 1
        finally:
            processador.gravar_recursos()
        return 0

    # Comandos -----------------------------------------------------------

    def _emular_original(self, processador: ProcessadorDeVideo, opcoes) -> None:
        roteiro = processador.emular_original(
            opcoes.atraso, opcoes.fora, opcoes.ganho, opcoes.refazer
        )
        print(f"Original emulado em {processador.pasta.destino_original_emulado}")
        self._mostrar_esperados(roteiro.para_dict())

    def _mostrar_esperados(self, emulacao: dict) -> None:
        print("A sincronização deve achar (original emulado):")
        for esperado in emulacao["deslocamentos_esperados"]:
            print(
                f"  YouTube a partir de {self.formatador.hms(esperado['inicio_youtube'])}: "
                f"deslocamento {esperado['deslocamento']:+.2f} s"
            )

    def _sincronizar(self, processador: ProcessadorDeVideo, opcoes) -> None:
        tabela = processador.sincronizar(opcoes.deslocamento, opcoes.refazer)
        self._mostrar_tabela(processador, tabela)

    def _mostrar_tabela(self, processador: ProcessadorDeVideo, tabela) -> None:
        if processador.sem_original:
            print("Sem original.*: o áudio do YouTube é transcrito, deslocamento zero.")
        f = self.formatador
        for t in tabela.trechos:
            print(
                f"YouTube {f.hms(t.inicio_youtube)}–{f.hms(t.fim_youtube)}: "
                f"deslocamento {t.deslocamento:+.2f} s "
                f"({t.pontos} ponto(s), correlação mínima {t.correlacao_minima:.2f})"
            )
        descartados = [p for p in tabela.pontos if not p.valido]
        if descartados:
            print(f"{len(descartados)} ponto(s) de baixa confiança descartado(s).")
        emulacao = processador.emulacao()
        if emulacao is not None:
            self._mostrar_esperados(emulacao)

    def _transcrever(self, processador: ProcessadorDeVideo, opcoes) -> None:
        transcricao = processador.transcrever(opcoes.refazer)
        print(f"{len(transcricao.palavras)} palavras ({transcricao.modelo}).")

    def _diarizar(self, processador: ProcessadorDeVideo, opcoes) -> None:
        diarizacao = processador.diarizar(
            opcoes.min_falantes, opcoes.max_falantes, opcoes.refazer
        )
        print(
            f"{len(diarizacao.falantes)} falantes, {len(diarizacao.turnos)} turnos, "
            f"{len(diarizacao.embeddings)} embeddings."
        )

    def _montar(self, processador: ProcessadorDeVideo, opcoes) -> None:
        video = processador.montar()
        processador.sugerir(video)
        print(f"{len(video.falas)} falas de {len(video.falantes)} falantes.")

    def _processar(self, processador: ProcessadorDeVideo, opcoes) -> None:
        relatorio = processador.processar(
            opcoes.deslocamento, opcoes.min_falantes, opcoes.max_falantes
        )
        self._mostrar_tabela(processador, processador.tabela())
        print(f"{len(relatorio.linhas)} linhas em {processador.pasta.relatorio_md}")

    def _identificar(self, processador: ProcessadorDeVideo, opcoes) -> None:
        video = processador.video()
        repositorio = processador.repositorio_identificacao()
        registrador = RegistradorDeIdentificacao(
            self.fabrica.base_de_vozes,
            repositorio,
            gravar_biometria=not opcoes.sem_biometria,
        )
        interativa = IdentificacaoInterativa(
            registrador,
            self.fabrica.catalogo,
            self.fabrica.normalizador,
            SeletorDeTrechos(),
            self.formatador,
            entrada=input,
            saida=print,
        )
        mapa = repositorio.obter(video.vid)
        try:
            interativa.executar(
                video,
                mapa,
                processador.tabela(),
                processador.sugestoes(),
                opcoes.revisar,
            )
        except (KeyboardInterrupt, EOFError):
            print("\nInterrompido; o que foi confirmado já está gravado.")
        repositorio.gravar(mapa)
        processador.relatorio()
        print(f"Relatório atualizado: {processador.pasta.relatorio_md}")

    def _relatorio(self, processador: ProcessadorDeVideo, opcoes) -> None:
        relatorio = processador.relatorio()
        print(f"{len(relatorio.linhas)} linhas em {processador.pasta.relatorio_md}")

    def _avaliar(self, processador: ProcessadorDeVideo, opcoes) -> None:
        mapa = processador.repositorio_identificacao().obter(processador.pasta.vid)
        resultado = AvaliadorDeSugestoes().avaliar(processador.sugestoes(), mapa)
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
