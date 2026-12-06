"""A coleta: o ponto que a task e o command chamam (docs/specs/transferegov/coleta.md,
TGV-COL-018, 026, 028, 051, 060 a 064 e 070)."""

import logging
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from cmj.transferegov.coleta.aplicador import AplicadorDeCapturas, LimiteDeAusencia
from cmj.transferegov.coleta.catalogo import CatalogoDeFontes
from cmj.transferegov.coleta.cliente import (
    ClienteTransferegov,
    FalhaDaFonte,
    OrcamentoEsgotado,
)
from cmj.transferegov.coleta.configuracao import ConfiguracaoDaColeta
from cmj.transferegov.coleta.diario import DiarioDaExecucao
from cmj.transferegov.coleta.plano import OrcamentoDaExecucao, PlanoDaConsulta
from cmj.transferegov.coleta.trava import TravaDaColeta
from cmj.transferegov.coleta.unidade import (
    ColetaDaUnidade,
    ExecucaoInterrompida,
    ResultadoDaUnidade,
)
from cmj.transferegov.models import ExecucaoDaColeta, ResultadoDaColeta
from cmj.transferegov.services.s_abrangencia import ServicoDeAbrangencia
from cmj.transferegov.unificado.transformador import TransformadorDeCapturas

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PedidoDaColeta:
    """Value Object: o que a task ou o command pediram."""

    pedida_por: str = ExecucaoDaColeta.PedidaPor.COMMAND
    modulo: str = None
    municipio: int = None
    forcar: bool = False
    simular: bool = False
    ausencias_acima_do_limite: bool = False


@dataclass
class RelatoDaExecucao:
    """O que a execução fez, para a task e o command."""

    situacao: str
    resultados: list = field(default_factory=list)
    chamadas: int = 0
    mensagem: str = ""
    simulada: bool = False

    SEM_TRAVA = "sem_trava"

    @property
    def concluida(self):
        return self.situacao == ExecucaoDaColeta.Resultado.CONCLUIDA


@dataclass(frozen=True)
class LinhaDoPlano:
    """Value Object: uma consulta planejada, ou uma fonte que só é planejada depois da
    fonte-pai (TGV-COL-028)."""

    modulo: str
    municipio: object
    fonte: object
    consulta: object = None
    total: int = None
    paginas: int = None
    acima_do_teto: bool = False
    nota: str = ""


@dataclass
class PlanoDaExecucao:
    """O plano mostrado pelo ``--planejar``."""

    linhas: list = field(default_factory=list)
    chamadas: int = 0
    teto_de_chamadas: int = 0
    interrompido: bool = False

    @property
    def chamadas_previstas(self):
        return self.chamadas + sum(linha.paginas or 0 for linha in self.linhas)


class SituacaoDaExecucao:
    """Strategy do resultado da execução a partir dos resultados das unidades
    (TGV-COL-061)."""

    Situacao = ResultadoDaColeta.Situacao
    Resultado = ExecucaoDaColeta.Resultado
    FALHAS = (Situacao.FALHOU, Situacao.TETO_EXCEDIDO)

    @classmethod
    def de(cls, resultados, interrompida):
        if interrompida:
            return cls.Resultado.ORCAMENTO_EXCEDIDO
        if any(resultado.situacao in cls.FALHAS for resultado in resultados):
            return cls.Resultado.CONCLUIDA_COM_FALHAS
        return cls.Resultado.CONCLUIDA


class ServicoDeColeta:
    """Facade da coleta. Recebe as colaboradoras no construtor; ``from_settings()`` monta
    a configuração padrão."""

    Situacao = ResultadoDaColeta.Situacao
    Resultado = ExecucaoDaColeta.Resultado

    def __init__(
        self,
        configuracao,
        catalogo,
        abrangencia,
        diario,
        fabrica_de_cliente,
        fabrica_de_trava=TravaDaColeta,
        agora=timezone.now,
        transformador=None,
    ):
        self.configuracao = configuracao
        self.catalogo = catalogo
        self.abrangencia = abrangencia
        self.diario = diario
        self.fabrica_de_cliente = fabrica_de_cliente
        self.fabrica_de_trava = fabrica_de_trava
        self.agora = agora
        self.transformador = transformador or TransformadorDeCapturas.padrao()

    @classmethod
    def from_settings(cls):
        configuracao = ConfiguracaoDaColeta.from_settings()
        return cls(
            configuracao,
            CatalogoDeFontes.padrao(),
            ServicoDeAbrangencia(configuracao),
            DiarioDaExecucao(configuracao.RETENCAO_EM_DIAS),
            ClienteTransferegov.from_configuracao,
        )

    def modulos(self, pedido):
        modulos = self.catalogo.modulos()
        if pedido.modulo and pedido.modulo not in modulos:
            raise ValidationError(f"O módulo {pedido.modulo} não está no catálogo.")
        return tuple(m for m in modulos if not pedido.modulo or m == pedido.modulo)

    def municipios(self, pedido, abrangencia):
        if pedido.municipio is None:
            return abrangencia
        escolhidos = tuple(m for m in abrangencia if m.ibge == pedido.municipio)
        if not escolhidos:
            raise ValidationError(
                f"O município {pedido.municipio} não está na abrangência ativa."
            )
        return escolhidos

    def executar(self, pedido):
        modulos = self.modulos(pedido)
        with self.fabrica_de_trava() as obtida:
            if not obtida:
                return RelatoDaExecucao(
                    RelatoDaExecucao.SEM_TRAVA,
                    mensagem="outra execução da coleta está em andamento",
                )
            if not pedido.simular:
                return self.conduzir(pedido, modulos)
            with transaction.atomic():
                relato = self.conduzir(pedido, modulos)
                relato.simulada = True
                transaction.set_rollback(True)
            return relato

    def conduzir(self, pedido, modulos):
        self.abrangencia.semear_se_vazia()
        municipios = self.municipios(pedido, self.abrangencia.ativos())
        cliente = self.fabrica_de_cliente(self.configuracao)
        execucao = self.diario.abrir(pedido.pedida_por)
        if self.abrangencia.acima_do_teto():
            mensagem = (
                "os municípios ativos passam do teto de "
                f"{self.configuracao.teto_de_municipios}"
            )
            situacao = self.Resultado.ABRANGENCIA_ACIMA_DO_TETO
            self.diario.fechar(execucao, situacao, cliente.chamadas, mensagem)
            return RelatoDaExecucao(situacao, mensagem=mensagem)

        unidade = ColetaDaUnidade(
            self.catalogo,
            cliente,
            OrcamentoDaExecucao(cliente),
            self.configuracao.teto_de_registros_por_consulta,
            AplicadorDeCapturas(
                LimiteDeAusencia(), self.agora, pedido.ausencias_acima_do_limite
            ),
            self.transformador,
        )
        resultados = []
        interrompida = False
        for modulo in modulos:
            data_da_fonte = None
            if not interrompida:
                try:
                    data_da_fonte = cliente.data_da_fonte(modulo)
                except OrcamentoEsgotado:
                    interrompida = True
                except FalhaDaFonte as erro:
                    for municipio in municipios:
                        resultado = ResultadoDaUnidade(
                            modulo, municipio, situacao=self.Situacao.FALHOU
                        )
                        resultado.anotar(erro.mensagem)
                        resultados.append(self.registrar(execucao, resultado))
                    continue
            for municipio in municipios:
                if interrompida:
                    resultado = ResultadoDaUnidade(
                        modulo, municipio, situacao=self.Situacao.ORCAMENTO_EXCEDIDO
                    )
                elif not pedido.forcar and (
                    self.diario.ultima_data_aplicada(modulo, municipio.ibge)
                    == data_da_fonte
                ):
                    resultado = ResultadoDaUnidade(
                        modulo,
                        municipio,
                        situacao=self.Situacao.SEM_CARGA_NOVA,
                        data_da_fonte=data_da_fonte,
                    )
                else:
                    try:
                        resultado = unidade.executar(
                            modulo, municipio, data_da_fonte, execucao.pk
                        )
                    except ExecucaoInterrompida as erro:
                        resultado = erro.resultado
                        interrompida = True
                resultados.append(self.registrar(execucao, resultado))

        falha = self.transformar_pendentes()
        situacao = SituacaoDaExecucao.de(resultados, interrompida)
        if falha and situacao == self.Resultado.CONCLUIDA:
            situacao = self.Resultado.CONCLUIDA_COM_FALHAS
        self.diario.fechar(execucao, situacao, cliente.chamadas, falha)
        self.diario.limpar()
        return RelatoDaExecucao(situacao, resultados, cliente.chamadas, falha)

    def transformar_pendentes(self):
        """Transforma o que ficou para trás, como as transferências de uma versão antiga
        do normalizador (docs/specs/transferegov/registro-unificado.md, TGV-UNI-052). A
        falha fica registrada na execução, sem derrubá-la."""
        try:
            with transaction.atomic():
                self.transformador.transformar(self.transformador.pendentes())
        except Exception as erro:
            logger.exception("transferegov: falha ao transformar as pendentes")
            return f"transformação das pendentes falhou ({type(erro).__name__})"
        return ""

    def registrar(self, execucao, resultado):
        self.diario.registrar(execucao, resultado)
        return resultado

    def planejar(self, pedido):
        """Sonda as consultas das fontes sem pai e devolve o plano, sem baixar páginas
        e sem gravar (TGV-COL-028)."""
        modulos = self.modulos(pedido)
        municipios = self.municipios(pedido, self.abrangencia.ativos_ou_inicial())
        cliente = self.fabrica_de_cliente(self.configuracao)
        orcamento = OrcamentoDaExecucao(cliente)
        teto = self.configuracao.teto_de_registros_por_consulta
        plano = PlanoDaExecucao(teto_de_chamadas=self.configuracao.teto_de_chamadas)
        for modulo in modulos:
            for municipio in municipios:
                for fonte in self.catalogo.do_modulo(modulo):
                    if fonte.pai:
                        plano.linhas.append(
                            LinhaDoPlano(
                                modulo,
                                municipio,
                                fonte,
                                nota=f"planejada depois de {fonte.pai}",
                            )
                        )
                        continue
                    for consulta in fonte.alcance.consultas(fonte, municipio):
                        if plano.interrompido or not orcamento.cabe(1):
                            plano.interrompido = True
                            break
                        try:
                            sonda = PlanoDaConsulta.sondar(cliente, consulta)
                        except FalhaDaFonte as erro:
                            plano.linhas.append(
                                LinhaDoPlano(
                                    modulo,
                                    municipio,
                                    fonte,
                                    consulta,
                                    nota=erro.mensagem,
                                )
                            )
                            continue
                        plano.linhas.append(
                            LinhaDoPlano(
                                modulo,
                                municipio,
                                fonte,
                                consulta,
                                total=sonda.total,
                                paginas=sonda.paginas,
                                acima_do_teto=sonda.excede(teto),
                            )
                        )
        plano.chamadas = cliente.chamadas
        return plano
