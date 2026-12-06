"""Coleta de uma unidade: um módulo de um município (docs/specs/transferegov/coleta.md,
TGV-COL-023, 025 a 027, 031, 050 e 051)."""

import logging
from dataclasses import dataclass

from django.db import transaction

from cmj.transferegov.coleta.cliente import FalhaDaFonte, OrcamentoEsgotado
from cmj.transferegov.coleta.detalhes import LigadorDeDetalhes
from cmj.transferegov.coleta.plano import Paginador, PlanoDaConsulta
from cmj.transferegov.models import ResultadoDaColeta

logger = logging.getLogger(__name__)


@dataclass
class ResultadoDaUnidade:
    """O que aconteceu com uma unidade: vira um ``ResultadoDaColeta`` no diário."""

    modulo: str
    municipio: object
    situacao: str = ResultadoDaColeta.Situacao.COLETADA
    data_da_fonte: str = ""
    consultas: int = 0
    paginas: int = 0
    chamadas: int = 0
    lidos: int = 0
    novos: int = 0
    alterados: int = 0
    ausentes: int = 0
    descartados: int = 0
    repetidos: int = 0
    transferencias_criadas: int = 0
    transferencias_alteradas: int = 0
    mensagem: str = ""
    ausencia_retida: bool = False

    TAMANHO_DA_MENSAGEM = 250

    def anotar(self, frase):
        texto = f"{self.mensagem}; {frase}" if self.mensagem else frase
        self.mensagem = texto[: self.TAMANHO_DA_MENSAGEM]


class ExecucaoInterrompida(Exception):
    """O orçamento da execução acabou numa unidade (TGV-COL-026)."""

    def __init__(self, resultado):
        self.resultado = resultado
        super().__init__(resultado.mensagem)


class ColetaDaUnidade:
    """Template Method: para cada fonte do módulo, com a fonte-pai antes, monta as
    consultas do município, sonda os totais, confere o teto e o orçamento, lê as
    páginas e confere o município de cada registro. Só no fim aplica tudo, numa
    transação, e liga os detalhes às capturas principais
    (docs/specs/transferegov/instrumento.md, TGV-INS-006 e 007)."""

    Situacao = ResultadoDaColeta.Situacao

    def __init__(
        self,
        catalogo,
        cliente,
        orcamento,
        teto_por_consulta,
        aplicador,
        transformador=None,
        ligador=None,
    ):
        self.catalogo = catalogo
        self.cliente = cliente
        self.orcamento = orcamento
        self.teto_por_consulta = teto_por_consulta
        self.aplicador = aplicador
        self.transformador = transformador
        self.ligador = ligador or LigadorDeDetalhes(catalogo)
        # os registros das consultas de fonte compartilhada já lidas nesta execução
        # (docs/specs/transferegov/programas-abertos.md, TGV-PAB-003)
        self.compartilhadas = {}

    def executar(self, modulo, municipio, data_da_fonte, execucao_id):
        resultado = ResultadoDaUnidade(modulo, municipio, data_da_fonte=data_da_fonte)
        chamadas_antes = self.cliente.chamadas
        try:
            lidas = self.ler(modulo, municipio, resultado)
            if lidas is not None:
                with transaction.atomic():
                    for fonte, registros in lidas:
                        self.aplicador.aplicar(
                            fonte, municipio, registros, execucao_id, resultado
                        )
                    self.ligador.ligar(modulo, municipio)
                    self.transformar(modulo, municipio, resultado)
                resultado.situacao = (
                    self.Situacao.AUSENCIA_RETIDA
                    if resultado.ausencia_retida
                    else self.Situacao.COLETADA
                )
        except OrcamentoEsgotado as erro:
            resultado.situacao = self.Situacao.ORCAMENTO_EXCEDIDO
            resultado.anotar(erro.mensagem)
            raise ExecucaoInterrompida(resultado) from None
        except ExecucaoInterrompida:
            raise
        except FalhaDaFonte as erro:
            resultado.situacao = self.Situacao.FALHOU
            resultado.anotar(erro.mensagem)
        except Exception as erro:  # a falha de uma unidade não para as outras
            logger.exception(
                "transferegov: falha na unidade %s de %s", modulo, municipio
            )
            resultado.situacao = self.Situacao.FALHOU
            resultado.anotar(f"erro interno ({type(erro).__name__})")
        finally:
            resultado.chamadas = self.cliente.chamadas - chamadas_antes
        return resultado

    def transformar(self, modulo, municipio, resultado):
        """Na mesma transação da aplicação, as capturas da unidade que mudaram viram
        transferências (docs/specs/transferegov/registro-unificado.md, TGV-UNI-050)."""
        if self.transformador is None:
            return
        fontes = [fonte.identificador for fonte in self.catalogo.do_modulo(modulo)]
        criadas, refeitas = self.transformador.transformar(
            self.transformador.pendentes().filter(
                fonte__in=fontes, municipio_id=municipio.ibge
            )
        )
        resultado.transferencias_criadas += criadas
        resultado.transferencias_alteradas += refeitas

    def ler(self, modulo, municipio, resultado):
        """As fontes lidas e conferidas, ou ``None`` quando uma consulta passa do teto
        (TGV-COL-023)."""
        lidas = []
        conferidos_por_caminho = {}
        for fonte in self.catalogo.do_modulo(modulo):
            pais = conferidos_por_caminho.get(fonte.pai, ()) if fonte.pai else ()
            consultas = fonte.alcance.consultas(fonte, municipio, pais)
            resultado.consultas += len(consultas)
            registros = []
            if fonte.compartilhada:
                lidas_antes = [c for c in consultas if c in self.compartilhadas]
                for consulta in lidas_antes:
                    registros.extend(self.compartilhadas[consulta])
                consultas = [c for c in consultas if c not in self.compartilhadas]
            planos = [PlanoDaConsulta.sondar(self.cliente, c) for c in consultas]
            acima = [plano for plano in planos if plano.excede(self.teto_por_consulta)]
            if acima:
                resultado.situacao = self.Situacao.TETO_EXCEDIDO
                resultado.anotar(
                    f"{acima[0].consulta}: {acima[0].total} registros, acima do teto "
                    f"de {self.teto_por_consulta}"
                )
                return None
            previstas = sum(plano.paginas for plano in planos)
            if not self.orcamento.cabe(previstas):
                resultado.situacao = self.Situacao.ORCAMENTO_EXCEDIDO
                resultado.anotar(
                    f"{fonte}: {previstas} chamadas previstas não cabem no orçamento "
                    f"(restam {self.cliente.restantes})"
                )
                raise ExecucaoInterrompida(resultado)
            for plano in planos:
                lidos = list(Paginador(self.cliente, plano, self.teto_por_consulta))
                if fonte.compartilhada:
                    self.compartilhadas[plano.consulta] = lidos
                registros.extend(lidos)
                resultado.paginas += plano.paginas
            resultado.lidos += len(registros)
            conferidos = [
                r for r in registros if fonte.alcance.confere(r, municipio, pais)
            ]
            resultado.descartados += len(registros) - len(conferidos)
            conferidos_por_caminho[fonte.caminho] = conferidos
            lidas.append((fonte, conferidos))
        return lidas
