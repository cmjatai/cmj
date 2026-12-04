"""Cliente da API do Transferegov (docs/specs/transferegov/coleta.md, TGV-COL-010 a 014,
022, 026, 101, 102 e 104).

Só faz GET, só por HTTPS, só para o host configurado, sem seguir redirecionamento, com
novas tentativas, pausa entre chamadas, teto de chamadas e tamanho máximo de resposta.
As mensagens de falha levam a fonte, a página e o código da resposta, nunca o conteúdo.
"""

import json
import re
import time
from dataclasses import dataclass

import requests


class FalhaDaFonte(Exception):
    """A fonte não respondeu como esperado. A mensagem nunca traz o conteúdo da
    resposta (TGV-COL-102)."""

    def __init__(self, motivo, caminho="", pagina=None, codigo=None):
        self.motivo = motivo
        self.caminho = caminho
        self.pagina = pagina
        self.codigo = codigo
        super().__init__(self.mensagem)

    @property
    def mensagem(self):
        partes = [self.caminho] if self.caminho else []
        if self.pagina is not None:
            partes.append(f"página {self.pagina}")
        texto = f"{' '.join(partes)}: {self.motivo}" if partes else self.motivo
        if self.codigo is not None:
            texto += f" (HTTP {self.codigo})"
        return texto


class OrcamentoEsgotado(FalhaDaFonte):
    """A chamada passaria do teto de chamadas da execução (TGV-COL-026)."""


class FiltroNaoPermitido(FalhaDaFonte):
    """O catálogo não permite o filtro para a fonte (TGV-COL-022)."""


class Relogio:
    """Strategy do tempo do cliente: os testes trocam por um que não dorme."""

    def dormir(self, segundos):
        time.sleep(segundos)


@dataclass(frozen=True)
class EnvelopeDaPagina:
    """Value Object: uma página da API, com o envelope conferido (TGV-COL-012)."""

    registros: tuple
    total_items: int
    total_pages: int

    CAMPOS = ("total_pages", "total_items", "page_number", "page_size")

    @classmethod
    def de(cls, dados, caminho, pagina):
        registros = dados.get("data")
        if not isinstance(registros, list) or not all(
            isinstance(registro, dict) for registro in registros
        ):
            raise FalhaDaFonte("envelope sem a lista data", caminho, pagina)
        for campo in cls.CAMPOS:
            valor = dados.get(campo)
            if not isinstance(valor, int) or isinstance(valor, bool) or valor < 0:
                raise FalhaDaFonte(f"envelope sem {campo}", caminho, pagina)
        return cls(tuple(registros), dados["total_items"], dados["total_pages"])


class ClienteTransferegov:
    """Gateway da API. Recebe a sessão HTTP e o relógio no construtor; conta as
    chamadas da execução, inclusive as novas tentativas."""

    TENTATIVAS = 3
    ESPERA_INICIAL = 1.0
    PAUSA = 0.2
    TEMPO_LIMITE = (10, 60)
    TAMANHO_MAXIMO = 20 * 1024 * 1024
    TAMANHO_DA_PAGINA = 200
    USER_AGENT = "coleta-transferegov/1.0"
    # só módulo e caminho em minúsculas, com hífen, sublinhado ou ponto: nada vindo de
    # fora monta o endereço (TGV-COL-101)
    CAMINHO = re.compile(r"^[a-z]+(/[a-z0-9][a-z0-9_.\-]*)+$")

    def __init__(self, url_base, teto_de_chamadas, sessao, relogio=None):
        self.url_base = url_base.rstrip("/")
        self.teto_de_chamadas = teto_de_chamadas
        self.sessao = sessao
        self.relogio = relogio or Relogio()
        self.chamadas = 0

    @classmethod
    def from_configuracao(cls, configuracao):
        return cls(
            configuracao.url_base, configuracao.teto_de_chamadas, requests.Session()
        )

    @property
    def restantes(self):
        return max(self.teto_de_chamadas - self.chamadas, 0)

    def pagina(self, consulta, numero, tamanho=TAMANHO_DA_PAGINA):
        fonte = consulta.fonte
        filtros = consulta.filtros
        nao_permitidos = fonte.nao_permitidos(filtros)
        if nao_permitidos:
            raise FiltroNaoPermitido(
                f"filtro fora do catálogo: {', '.join(nao_permitidos)}",
                fonte.identificador,
            )
        parametros = {
            **filtros,
            "pagina": int(numero),
            "tamanho_da_pagina": max(1, min(int(tamanho), self.TAMANHO_DA_PAGINA)),
        }
        dados = self.obter(fonte.endereco, parametros, pagina=numero)
        return EnvelopeDaPagina.de(dados, fonte.identificador, numero)

    def data_da_fonte(self, modulo):
        caminho = f"{modulo}/data-atualizacao"
        valor = self.obter(caminho).get("data_ultima_atualizacao")
        if not isinstance(valor, str) or not valor.strip() or len(valor) > 40:
            raise FalhaDaFonte("resposta sem data_ultima_atualizacao", caminho)
        return valor.strip()

    def openapi(self, modulo):
        return self.obter(f"{modulo}/openapi.json")

    def obter(self, caminho, parametros=None, pagina=None):
        if not self.CAMINHO.match(caminho):
            raise FalhaDaFonte("caminho inválido", caminho)
        url = f"{self.url_base}/{caminho}"
        falha = None
        for tentativa in range(self.TENTATIVAS):
            if self.chamadas >= self.teto_de_chamadas:
                raise OrcamentoEsgotado(
                    f"teto de {self.teto_de_chamadas} chamadas", caminho, pagina
                )
            if self.chamadas:
                self.relogio.dormir(self.PAUSA)
            self.chamadas += 1
            try:
                resposta = self.sessao.get(
                    url,
                    params=parametros or {},
                    timeout=self.TEMPO_LIMITE,
                    allow_redirects=False,
                    headers={
                        "User-Agent": self.USER_AGENT,
                        "Accept": "application/json",
                    },
                    stream=True,
                )
            except (requests.ConnectionError, requests.Timeout):
                falha = FalhaDaFonte("sem resposta", caminho, pagina)
            else:
                try:
                    if resposta.status_code == 200:
                        return self.json(resposta, caminho, pagina)
                    falha = FalhaDaFonte(
                        "resposta inesperada", caminho, pagina, resposta.status_code
                    )
                    if resposta.status_code < 500:
                        raise falha
                finally:
                    resposta.close()
            if tentativa + 1 < self.TENTATIVAS:
                self.relogio.dormir(self.ESPERA_INICIAL * 2**tentativa)
        raise falha

    def json(self, resposta, caminho, pagina):
        corpo = bytearray()
        for pedaco in resposta.iter_content(chunk_size=65536):
            corpo.extend(pedaco)
            if len(corpo) > self.TAMANHO_MAXIMO:
                raise FalhaDaFonte("resposta acima do tamanho máximo", caminho, pagina)
        try:
            dados = json.loads(bytes(corpo).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise FalhaDaFonte("resposta não é JSON", caminho, pagina) from None
        if not isinstance(dados, dict):
            raise FalhaDaFonte("resposta não é um objeto JSON", caminho, pagina)
        return dados
