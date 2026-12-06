"""Dublês da API do Transferegov para os testes (docs/specs/transferegov/coleta.md,
TGV-COL-090).

As respostas gravadas da API real ficam em ``respostas/``, reduzidas a poucos registros e
com os campos de contato e os nomes de pessoas fictícios. A ``ApiFalsa`` faz as vezes da
sessão HTTP: filtra como a API (igualdade, "contém" sem acento nos campos de nome, ou
lista separada por vírgula, que o filtro inteiro recusa com 422; filtro desconhecido é
ignorado), pagina e guarda cada chamada.
"""

import copy
import json
import math
from pathlib import Path
from urllib.parse import urlparse

from cmj.transferegov.coleta.alcance import TextoNormalizado
from cmj.transferegov.coleta.catalogo import CatalogoDeFontes, Modulo
from cmj.transferegov.coleta.cliente import ClienteTransferegov
from cmj.transferegov.coleta.contrato import ContratoOpenApi
from cmj.transferegov.coleta.diario import DiarioDaExecucao
from cmj.transferegov.models import Captura
from cmj.transferegov.services.s_abrangencia import ServicoDeAbrangencia
from cmj.transferegov.services.s_coleta import ServicoDeColeta


class Respostas:
    """Repository das respostas gravadas."""

    PASTA = Path(__file__).resolve().parent / "respostas"

    @classmethod
    def arquivo(cls, identificador):
        return cls.PASTA / f"{identificador.replace('/', '__')}.json"

    @classmethod
    def carregar(cls, identificador):
        return json.loads(cls.arquivo(identificador).read_text("utf-8"))

    @classmethod
    def modelo(cls, identificador, **alteracoes):
        """Uma cópia do primeiro registro gravado da fonte, com as alterações."""
        registro = copy.deepcopy(cls.carregar(identificador)["data"][0])
        registro.update(alteracoes)
        return registro


class RespostaFalsa:
    def __init__(self, status, corpo=b"{}"):
        self.status_code = status
        self.corpo = corpo
        self.fechada = False

    @classmethod
    def json(cls, dados, status=200):
        return cls(status, json.dumps(dados, ensure_ascii=False).encode("utf-8"))

    def iter_content(self, chunk_size=1):
        for inicio in range(0, len(self.corpo), chunk_size):
            yield self.corpo[inicio : inicio + chunk_size]

    def close(self):
        self.fechada = True


class ChamadaFalsa:
    """O que a sessão recebeu numa chamada."""

    def __init__(self, url, params, timeout, allow_redirects, headers, stream):
        self.url = url
        self.caminho = urlparse(url).path.lstrip("/")
        self.params = dict(params or {})
        self.timeout = timeout
        self.allow_redirects = allow_redirects
        self.headers = dict(headers or {})
        self.stream = stream

    @property
    def sonda(self):
        return str(self.params.get("tamanho_da_pagina")) == "1"


class ApiFalsa:
    """Faz as vezes da ``requests.Session`` do cliente."""

    CONTEM = frozenset(
        {
            "nome_municipio_ente_recebedor_plano_acao",
            "nome_beneficiario",
            "sigla_unidade_descentralizada",
        }
    )
    PAGINACAO = frozenset({"pagina", "tamanho_da_pagina"})

    def __init__(self):
        # toda fonte do catálogo responde, mesmo sem registros, como a API
        self.catalogo = CatalogoDeFontes.padrao()
        self.contrato = ContratoOpenApi.versionado(self.catalogo.modulos())
        self.fontes = {fonte.identificador: [] for fonte in self.catalogo}
        self.datas = {
            modulo: Respostas.carregar(f"{modulo}/data-atualizacao")[
                "data_ultima_atualizacao"
            ]
            for modulo in Modulo.values
        }
        self.openapis = {}
        self.chamadas = []
        self.roteiro = {}

    def com(self, identificador, *registros):
        self.fontes.setdefault(identificador, []).extend(registros)
        return self

    def responder_antes(self, caminho, *respostas):
        """Respostas (status ou exceção) dadas a ``caminho`` antes da normal."""
        self.roteiro.setdefault(caminho, []).extend(respostas)
        return self

    def chamadas_a(self, caminho, sondas=None):
        return [
            chamada
            for chamada in self.chamadas
            if chamada.caminho == caminho
            and (sondas is None or chamada.sonda == sondas)
        ]

    def get(
        self,
        url,
        params=None,
        timeout=None,
        allow_redirects=True,
        headers=None,
        stream=False,
    ):
        chamada = ChamadaFalsa(url, params, timeout, allow_redirects, headers, stream)
        self.chamadas.append(chamada)
        pendentes = self.roteiro.get(chamada.caminho)
        if pendentes:
            resposta = pendentes.pop(0)
            if isinstance(resposta, Exception):
                raise resposta
            if isinstance(resposta, RespostaFalsa):
                return resposta
            return RespostaFalsa(resposta, b"{}")
        modulo, _, resto = chamada.caminho.partition("/")
        if resto == "data-atualizacao":
            return RespostaFalsa.json({"data_ultima_atualizacao": self.datas[modulo]})
        if resto == "openapi.json":
            documento = (
                self.openapis.get(modulo)
                or ContratoOpenApi.versionado([modulo]).documentos[modulo]
            )
            return RespostaFalsa.json(documento)
        if chamada.caminho not in self.fontes:
            return RespostaFalsa(404)
        if self.recusa_lista(chamada):
            return RespostaFalsa.json({"detail": [{"type": "int_parsing"}]}, 422)
        return RespostaFalsa.json(self.pagina(chamada))

    def recusa_lista(self, chamada):
        """O filtro inteiro com vírgula responde 422, como a API (TGV-INS-002)."""
        fonte = self.catalogo.fonte(chamada.caminho)
        return any(
            "," in str(valor) and not self.contrato.aceita_lista(fonte, nome)
            for nome, valor in chamada.params.items()
            if nome not in self.PAGINACAO
        )

    def pagina(self, chamada):
        registros = [
            registro
            for registro in self.fontes[chamada.caminho]
            if self.passa(registro, chamada.params)
        ]
        tamanho = int(chamada.params.get("tamanho_da_pagina", 50))
        numero = int(chamada.params.get("pagina", 1))
        inicio = (numero - 1) * tamanho
        return {
            "data": registros[inicio : inicio + tamanho],
            "total_pages": math.ceil(len(registros) / tamanho),
            "total_items": len(registros),
            "page_number": numero,
            "page_size": tamanho,
        }

    def passa(self, registro, params):
        for nome, valor in params.items():
            if nome in self.PAGINACAO or nome not in registro:
                continue  # a API ignora o filtro que não conhece
            if nome in self.CONTEM:
                if TextoNormalizado.de(valor) not in TextoNormalizado.de(
                    registro[nome]
                ):
                    return False
            elif str(registro[nome]) not in str(valor).split(","):
                return False
        return True


class RelogioParado:
    """Relógio do cliente que não dorme e guarda as esperas pedidas."""

    def __init__(self):
        self.esperas = []

    def dormir(self, segundos):
        self.esperas.append(segundos)


class Cenario:
    """Builder: põe na ``ApiFalsa`` os registros de um município em cada fonte
    principal, a partir das respostas gravadas, com chaves distintas."""

    def __init__(self, api):
        self.api = api
        self.proximo = 900000

    def chave(self):
        self.proximo += 1
        return self.proximo

    def propostas(self, ibge, quantidade=1, fonte="discricionarias/propostas", **extra):
        registros = [
            Respostas.modelo(
                fonte,
                **{
                    "id_proposta": self.chave(),
                    # texto em propostas, número nas canceladas, como na API
                    "cod_munic_ibge": (
                        str(ibge) if fonte.endswith("propostas") else ibge
                    ),
                    **extra,
                },
            )
            for _ in range(quantidade)
        ]
        self.api.com(fonte, *registros)
        return registros

    def parcerias(self, ibge, quantidade=1):
        registros = [
            Respostas.modelo(
                "parcerias/proposta", id_proposta=self.chave(), cd_ibge_recebedor=ibge
            )
            for _ in range(quantidade)
        ]
        self.api.com("parcerias/proposta", *registros)
        return registros

    def fundo_a_fundo(self, ibge, nome, quantidade=1):
        registros = [
            Respostas.modelo(
                "fundoafundo/planos-acao",
                id_plano_acao=self.chave(),
                nome_municipio_ente_recebedor_plano_acao=nome.upper(),
                codigo_ibge_municipio_ente_recebedor_plano_acao=ibge,
            )
            for _ in range(quantidade)
        ]
        self.api.com("fundoafundo/planos-acao", *registros)
        return registros

    def especiais(self, nome, uf, planos=1, nome_do_beneficiario=None):
        beneficiario = Respostas.modelo(
            "especiais/beneficiarios-especiais",
            id_beneficiario=self.chave(),
            uf_beneficiario=uf,
            nome_beneficiario=nome_do_beneficiario
            or f"MUNICIPIO DE {TextoNormalizado.de(nome)}",
        )
        self.api.com("especiais/beneficiarios-especiais", beneficiario)
        registros = [
            Respostas.modelo(
                "especiais/planos-acao-especiais",
                id_plano_acao=self.chave(),
                id_beneficiario=beneficiario["id_beneficiario"],
            )
            for _ in range(planos)
        ]
        self.api.com("especiais/planos-acao-especiais", *registros)
        return beneficiario, registros

    def ted(self, sigla, quantidade=1):
        registros = [
            Respostas.modelo(
                "ted/planos-acao",
                id_plano_acao=self.chave(),
                sigla_unidade_descentralizada=sigla,
            )
            for _ in range(quantidade)
        ]
        self.api.com("ted/planos-acao", *registros)
        return registros

    def detalhes(self, identificador, pais, **extra):
        """Um registro da fonte de detalhe para cada pai, ligado pela chave dele
        (docs/specs/transferegov/instrumento.md, TGV-INS-001)."""
        fonte = self.api.catalogo.fonte(identificador)
        registros = [
            Respostas.modelo(
                identificador,
                **{
                    fonte.chave: self.chave(),
                    fonte.alcance.campo: pai[fonte.alcance.campo_no_pai],
                    **extra,
                },
            )
            for pai in pais
        ]
        self.api.com(identificador, *registros)
        return registros

    def municipio_completo(self, ibge, nome, uf, sigla=None):
        """Um registro em cada fonte principal do município."""
        self.propostas(ibge)
        self.propostas(ibge, fonte="discricionarias/propostas-canceladas")
        self.parcerias(ibge)
        self.fundo_a_fundo(ibge, nome)
        self.especiais(nome, uf)
        if sigla:
            self.ted(sigla)
        return self


class FabricaDeCliente:
    """Os clientes que o serviço cria usam a ``ApiFalsa`` e o ``RelogioParado``; o
    último fica guardado para as conferências."""

    def __init__(self, api, relogio):
        self.api = api
        self.relogio = relogio
        self.ultimo = None

    def __call__(self, configuracao):
        self.ultimo = ClienteTransferegov(
            configuracao.url_base, configuracao.teto_de_chamadas, self.api, self.relogio
        )
        return self.ultimo


class MontadorDoServico:
    """Builder: o ``ServicoDeColeta`` com a ``FabricaDeCliente`` dos testes; cada
    colaborador pode ser trocado."""

    def __init__(self, configuracao, fabrica_de_cliente):
        self.configuracao = configuracao
        self.fabrica_de_cliente = fabrica_de_cliente

    def montar(self, configuracao=None, **outros):
        configuracao = configuracao or self.configuracao
        partes = {
            "catalogo": CatalogoDeFontes.padrao(),
            "abrangencia": ServicoDeAbrangencia(configuracao),
            "diario": DiarioDaExecucao(configuracao.RETENCAO_EM_DIAS),
            "fabrica_de_cliente": self.fabrica_de_cliente,
        }
        partes.update(outros)
        return ServicoDeColeta(configuracao, **partes)


class TransformadorNulo:
    """Null Object: a coleta roda sem montar transferências, para guardar versões que a
    transformação reconstrói depois."""

    def pendentes(self):
        return Captura.objects.none()

    def transformar(self, capturas):
        return 0, 0


class TransformadorQueFalha(TransformadorNulo):
    """Falha ao transformar, depois de a unidade ter aplicado as capturas."""

    def transformar(self, capturas):
        raise RuntimeError("falha simulada na transformação")
