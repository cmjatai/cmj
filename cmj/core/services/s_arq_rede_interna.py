"""Faixas de rede que alcançam o arq e a auditoria (docs/specs/infra/arq-rede-interna.md).

Só biblioteca padrão: o ``docker/start.sh`` roda este arquivo antes de subir o nginx.

    python3 cmj/core/services/s_arq_rede_interna.py
"""

import ipaddress
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

VARIAVEL = "ARQ_REDE_INTERNA"
ARQUIVO_DO_NGINX = "/etc/nginx/arq_rede_interna.conf"
ROTAS_DO_KERNEL = "/proc/net/route"


class FaixaRecusada(Exception):
    pass


class RedesDoContainer:
    """Redes a que o container está ligado, pela tabela de rotas do kernel (Gateway)."""

    def __init__(self, arquivo=ROTAS_DO_KERNEL):
        self.arquivo = Path(arquivo)

    def ler(self):
        redes = []
        for linha in self.arquivo.read_text().splitlines()[1:]:
            colunas = linha.split()
            destino, mascara = self._endereco(colunas[1]), self._endereco(colunas[7])
            if int(mascara):  # a rota padrão não é uma rede do container
                redes.append(ipaddress.ip_network(f"{destino}/{mascara}"))
        return redes

    @staticmethod
    def _endereco(hexadecimal):
        # o kernel escreve o endereço em hexadecimal, com os bytes invertidos
        return ipaddress.IPv4Address(bytes.fromhex(hexadecimal)[::-1])


class RegraDeFaixa:
    """Diz se uma entrada da lista pode valer (Specification)."""

    PREFIXO_MINIMO = {4: 8, 6: 32}

    def __init__(self, redes_do_container):
        self.redes_do_container = redes_do_container

    def conferir(self, texto):
        try:
            if "%" in texto:  # interface do IPv6: o ipaddress aceita, o nginx não
                raise ValueError(texto)
            faixa = ipaddress.ip_network(texto, strict=False)
        except ValueError:
            raise FaixaRecusada("não é um endereço nem uma faixa CIDR")
        if faixa.prefixlen < self.PREFIXO_MINIMO[faixa.version]:
            raise FaixaRecusada("larga demais")
        if any(
            faixa.version == rede.version and faixa.overlaps(rede)
            for rede in self.redes_do_container
        ):
            raise FaixaRecusada("cruza a rede do próprio container")
        return faixa


@dataclass(frozen=True)
class ListaDeFaixas:
    """As faixas aceitas e as entradas recusadas, com o motivo (Value Object)."""

    aceitas: tuple
    recusadas: tuple

    @classmethod
    def do_texto(cls, texto, regra):
        aceitas, recusadas = [], []
        for entrada in re.split(r"[\s,]+", texto.strip(" \t\r\n,")):
            if not entrada:
                continue
            try:
                aceitas.append(regra.conferir(entrada))
            except FaixaRecusada as motivo:
                recusadas.append((entrada, str(motivo)))
        return cls(tuple(dict.fromkeys(aceitas)), tuple(recusadas))

    def para_o_nginx(self):
        return "".join(f"allow {faixa};\n" for faixa in self.aceitas)


class RedeInternaDoArq:
    """Refaz, a cada subida, o arquivo que o nginx inclui nas rotas restritas."""

    def __init__(self, texto, redes, arquivo, avisar=print):
        self.texto = texto
        self.redes = redes
        self.arquivo = Path(arquivo)
        self.avisar = avisar

    @classmethod
    def from_ambiente(cls):
        return cls(
            os.environ.get(VARIAVEL, ""), RedesDoContainer(), ARQUIVO_DO_NGINX, print
        )

    def gravar(self):
        # vazio primeiro: uma falha daqui em diante deixa as rotas fechadas
        self.arquivo.write_text("")
        lista = ListaDeFaixas.do_texto(self.texto, RegraDeFaixa(self.redes.ler()))
        self.arquivo.write_text(lista.para_o_nginx())

        for entrada, motivo in lista.recusadas:
            self.avisar(f"{VARIAVEL}: {entrada!r} ignorada: {motivo}.")
        if lista.aceitas:
            self.avisar(f"{VARIAVEL}: {len(lista.aceitas)} faixa(s) alcançam o arq.")
        else:
            self.avisar(
                f"{VARIAVEL} sem faixa válida: arq e auditoria fechados para todos."
            )
        return lista


if __name__ == "__main__":
    try:
        RedeInternaDoArq.from_ambiente().gravar()
    except Exception as erro:
        sys.exit(f"{VARIAVEL}: arq e auditoria fechados para todos ({erro}).")
