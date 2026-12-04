"""Regras da abrangência: os municípios monitorados (docs/specs/transferegov/coleta.md,
TGV-COL-015 a 018)."""

import logging

from django.core.exceptions import ValidationError

from cmj.core.models import Municipio
from cmj.transferegov.coleta.alcance import MunicipioDaAbrangencia
from cmj.transferegov.coleta.configuracao import ConfiguracaoDaColeta, UnidadesDoTed
from cmj.transferegov.models import MunicipioMonitorado
from cmj.utils import UF

logger = logging.getLogger(__name__)


class ServicoDeAbrangencia:
    """Monitorar exige município do cadastro, com uma das 27 UFs, dentro do teto de
    municípios; deixar de monitorar desativa sem apagar. Só este serviço grava o
    município monitorado."""

    UFS = frozenset(sigla for sigla, _ in UF if sigla != "EX")

    def __init__(self, configuracao):
        self.configuracao = configuracao

    @classmethod
    def from_settings(cls):
        return cls(ConfiguracaoDaColeta.from_settings())

    @classmethod
    def valor(cls, registro):
        return MunicipioDaAbrangencia(
            ibge=registro.municipio_id,
            nome=registro.municipio.nome,
            uf=registro.municipio.uf,
            unidades_ted=tuple(registro.unidades_ted or ()),
        )

    def registros(self):
        return MunicipioMonitorado.objects.select_related("municipio").order_by(
            "municipio_id"
        )

    def ativos(self):
        return tuple(self.valor(r) for r in self.registros().filter(ativo=True))

    def acima_do_teto(self):
        return (
            MunicipioMonitorado.objects.filter(ativo=True).count()
            > self.configuracao.teto_de_municipios
        )

    def inicial(self):
        """A abrangência inicial das settings, sem gravar: para planejar antes da
        primeira execução."""
        municipios = Municipio.objects.in_bulk(
            [entrada.ibge for entrada in self.configuracao.abrangencia_inicial]
        )
        valores = []
        for entrada in self.configuracao.abrangencia_inicial:
            municipio = municipios.get(entrada.ibge)
            if municipio is not None and municipio.uf in self.UFS:
                valores.append(
                    MunicipioDaAbrangencia(
                        entrada.ibge, municipio.nome, municipio.uf, entrada.unidades_ted
                    )
                )
        return tuple(valores[: self.configuracao.teto_de_municipios])

    def ativos_ou_inicial(self):
        if MunicipioMonitorado.objects.exists():
            return self.ativos()
        return self.inicial()

    def semear_se_vazia(self):
        """Enquanto não há nenhum município monitorado, nem inativo, grava a abrangência
        inicial das settings (TGV-COL-017). Entrada recusada é ignorada."""
        if MunicipioMonitorado.objects.exists():
            return ()
        gravados = []
        for entrada in self.configuracao.abrangencia_inicial:
            try:
                self.monitorar(entrada.ibge, entrada.unidades_ted)
            except ValidationError as erro:
                logger.warning(
                    "transferegov: abrangência inicial %s ignorada: %s",
                    entrada.ibge,
                    "; ".join(erro.messages),
                )
                continue
            gravados.append(entrada.ibge)
        return tuple(gravados)

    def monitorar(self, ibge, unidades=None):
        """Monitora ou reativa o município; com ``unidades``, grava as siglas do TED."""
        municipio = Municipio.objects.filter(pk=ibge).first()
        if municipio is None:
            raise ValidationError(f"O município {ibge} não está no cadastro.")
        if municipio.uf not in self.UFS:
            raise ValidationError(
                f"O município {ibge} não tem uma das 27 UFs no cadastro."
            )
        registro = MunicipioMonitorado.objects.filter(municipio_id=ibge).first()
        if registro is None or not registro.ativo:
            ativos = MunicipioMonitorado.objects.filter(ativo=True).count()
            if ativos + 1 > self.configuracao.teto_de_municipios:
                raise ValidationError(
                    f"A abrangência já tem {ativos} municípios ativos, e o teto é "
                    f"{self.configuracao.teto_de_municipios}."
                )
        if registro is None:
            registro = MunicipioMonitorado(municipio=municipio)
        registro.ativo = True
        if unidades is not None:
            registro.unidades_ted = list(UnidadesDoTed.ler(",".join(unidades)))
        registro.save()
        return registro

    def deixar_de_monitorar(self, ibge):
        registro = MunicipioMonitorado.objects.filter(municipio_id=ibge).first()
        if registro is None:
            raise ValidationError(f"O município {ibge} não está na abrangência.")
        if registro.ativo:
            registro.ativo = False
            registro.save()
        return registro
