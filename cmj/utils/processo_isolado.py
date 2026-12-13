"""Executa um programa externo que só alcança os caminhos informados (Linux, Landlock).

O isolamento é do kernel, vale para o programa e para os processos que ele criar, e não
exige privilégio: o programa não abre arquivo fora das listas nem, quando o kernel
oferece (6.7 ou mais novo), conexão TCP. Sem o recurso, o programa não é executado.

``ProcessoIsolado`` inicia este mesmo arquivo como script, que aplica as regras a si
mesmo e se troca pelo programa. Por isso só usa a biblioteca padrão.
"""

import ctypes
import os
import signal
import subprocess
import sys


class IsolamentoIndisponivel(OSError):
    """O kernel, ou o container, não oferece o isolamento."""


class _Atributos(ctypes.Structure):
    _fields_ = [("arquivos", ctypes.c_uint64), ("rede", ctypes.c_uint64)]


class _RegraDeCaminho(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("acesso", ctypes.c_uint64), ("descritor", ctypes.c_int32)]


class Landlock:
    """Adapter das chamadas de sistema do Landlock, na ordem em que o kernel as espera."""

    CRIAR, ACRESCENTAR, RESTRINGIR = 444, 445, 446
    PERGUNTAR_VERSAO = 1
    REGRA_DE_CAMINHO = 1
    SEM_NOVOS_PRIVILEGIOS = 38  # prctl: PR_SET_NO_NEW_PRIVS

    EXECUTAR, GRAVAR, LER, LISTAR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
    REMOVER_ARQUIVO, CRIAR_SOQUETE = 1 << 5, 1 << 9
    # o que existe desde a versão 1, e o que veio na 2 (mover) e na 3 (truncar)
    TODOS_NA_V1 = (1 << 13) - 1
    MOVER, TRUNCAR = 1 << 13, 1 << 14
    ABRIR_E_CONECTAR_TCP = 0b11  # versão 4

    LEITURA = EXECUTAR | LER | LISTAR
    SOQUETE = CRIAR_SOQUETE | REMOVER_ARQUIVO

    def __init__(self):
        self._libc = ctypes.CDLL(None, use_errno=True)
        try:
            self.versao = self._chamar(self.CRIAR, None, 0, self.PERGUNTAR_VERSAO)
        except OSError as erro:
            raise IsolamentoIndisponivel(erro.errno, erro.strerror) from erro
        self.todos = self.TODOS_NA_V1
        if self.versao >= 2:
            self.todos |= self.MOVER
        if self.versao >= 3:
            self.todos |= self.TRUNCAR
        self._de_arquivo = self.todos & (
            self.EXECUTAR | self.GRAVAR | self.LER | self.TRUNCAR
        )
        atributos = _Atributos(
            self.todos, self.ABRIR_E_CONECTAR_TCP if self.versao >= 4 else 0
        )
        tamanho = ctypes.sizeof(atributos) if self.versao >= 4 else 8
        self._regras = self._chamar(self.CRIAR, ctypes.byref(atributos), tamanho, 0)

    def _chamar(self, *argumentos):
        retorno = self._libc.syscall(*argumentos)
        if retorno < 0:
            numero = ctypes.get_errno()
            raise OSError(numero, os.strerror(numero))
        return retorno

    def permitir(self, caminho, acesso):
        """Libera o caminho e o que há dentro dele. O que não existe é ignorado."""
        try:
            descritor = os.open(caminho, os.O_PATH | os.O_CLOEXEC)
        except FileNotFoundError:
            return
        try:
            if not os.path.isdir(caminho):
                acesso &= self._de_arquivo
            regra = _RegraDeCaminho(acesso, descritor)
            self._chamar(
                self.ACRESCENTAR,
                self._regras,
                self.REGRA_DE_CAMINHO,
                ctypes.byref(regra),
                0,
            )
        finally:
            os.close(descritor)

    def aplicar(self):
        """Daqui em diante, este processo e os filhos só alcançam o que foi liberado."""
        if self._libc.prctl(self.SEM_NOVOS_PRIVILEGIOS, 1, 0, 0, 0):
            raise IsolamentoIndisponivel("o processo não abriu mão de privilégios")
        self._chamar(self.RESTRINGIR, self._regras, 0)


class ProcessoComPrazo:
    """Roda um comando sem shell. Na volta, com sucesso ou não, o comando e os processos
    que ele criou já foram encerrados."""

    def __init__(self, iniciar=subprocess.Popen):
        self.iniciar = iniciar

    def rodar(self, argumentos, tempo_limite, ambiente=None, pasta=None):
        """O ``CompletedProcess`` do comando, com a saída e os erros em texto."""
        argumentos = [str(argumento) for argumento in argumentos]
        processo = self.iniciar(
            argumentos,
            env=ambiente,
            cwd=pasta,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            start_new_session=True,
        )
        try:
            saida, _ = processo.communicate(timeout=tempo_limite)
        finally:
            # também no fim normal, e quando o worker é interrompido no meio da espera
            self._encerrar(processo)
        return subprocess.CompletedProcess(argumentos, processo.returncode, saida)

    ESPERA = 5  # segundos para o processo morto ser recolhido

    @classmethod
    def _encerrar(cls, processo):
        try:
            os.killpg(processo.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            processo.wait(cls.ESPERA)
        except subprocess.TimeoutExpired:
            pass
        # sem ler o resto: quem mudou de sessão pode manter a saída aberta
        processo.stdout.close()


class ProcessoIsolado:
    """Roda um comando que só alcança os caminhos de leitura, de escrita e de soquete.

    O ambiente também é só o informado: as variáveis da aplicação não são passadas. Se a
    aplicação roda como root, o comando roda com um usuário sem privilégio, dono das
    pastas de escrita: o Landlock não cobre sinais, permissões nem soquetes.
    """

    SEM_ISOLAMENTO = 97  # código de saída do script quando não há isolamento
    SEM_PRIVILEGIO = 65534  # nobody e nogroup

    def __init__(self, leitura, escrita, soquete=(), processo=None):
        self.leitura = [str(caminho) for caminho in leitura]
        self.escrita = [str(caminho) for caminho in escrita]
        self.soquete = [str(caminho) for caminho in soquete]
        self.processo = processo or ProcessoComPrazo()

    def argumentos(self, comando):
        return [
            sys.executable,
            "-I",
            os.path.abspath(__file__),
            os.pathsep.join(self.leitura),
            os.pathsep.join(self.escrita),
            os.pathsep.join(self.soquete),
            str(self.SEM_PRIVILEGIO) if os.geteuid() == 0 else "",
            *comando,
        ]

    def _entregar_pastas(self):
        for caminho in filter(os.path.isdir, self.escrita):
            for pasta, _, arquivos in os.walk(caminho):
                for nome in ("", *arquivos):
                    alvo = os.path.join(pasta, nome)
                    os.chown(alvo, self.SEM_PRIVILEGIO, self.SEM_PRIVILEGIO)

    def rodar(self, comando, ambiente, tempo_limite):
        if os.geteuid() == 0:
            self._entregar_pastas()
        # o comando não tem acesso garantido à pasta de onde a aplicação foi iniciada
        pasta = next(filter(os.path.isdir, self.escrita), "/")
        fim = self.processo.rodar(
            self.argumentos(comando), tempo_limite, ambiente, pasta
        )
        if fim.returncode == self.SEM_ISOLAMENTO:
            raise IsolamentoIndisponivel(fim.stdout.strip())
        return fim


class Lancador:
    """O lado do script: aplica as regras a si mesmo e se troca pelo comando."""

    def __init__(self, leitura, escrita, soquete, usuario, *comando):
        self.usuario = int(usuario) if usuario else None
        self.caminhos = {
            "LEITURA": leitura,
            "todos": escrita,
            "SOQUETE": soquete,
        }
        self.comando = comando

    def executar(self):
        try:
            landlock = Landlock()
            for acesso, caminhos in self.caminhos.items():
                for caminho in filter(None, caminhos.split(os.pathsep)):
                    landlock.permitir(caminho, getattr(landlock, acesso))
            if self.usuario is not None:
                os.setgroups([])
                os.setgid(self.usuario)
                os.setuid(self.usuario)
            landlock.aplicar()
        except OSError as erro:
            print(f"isolamento indisponível: {erro}")
            return ProcessoIsolado.SEM_ISOLAMENTO
        os.execvp(self.comando[0], self.comando)


if __name__ == "__main__":
    sys.exit(Lancador(*sys.argv[1:]).executar())
