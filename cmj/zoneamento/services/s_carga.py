"""Carga dos dados versionados no banco (docs/specs/zoneamento/dados.md, ZON-DAD-061 a
064)."""

from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction

from cmj.zoneamento.importacao.geometria import ConversorGeoJson
from cmj.zoneamento.importacao.pintura import CalculadorDePintura, Camada
from cmj.zoneamento.models import DesenhoDaZona, TipoDeZona, Zona
from cmj.zoneamento.services.s_dados import DadosVersionados
from cmj.zoneamento.services.s_lei import LeitorDaLei
from sapl.compilacao.models import Dispositivo


@dataclass
class ResultadoDaCarga:
    """O que a carga criou, mudou e avisou."""

    criados: list = field(default_factory=list)
    alterados: list = field(default_factory=list)
    publicados: list = field(default_factory=list)
    pintados: list = field(default_factory=list)
    avisos: list = field(default_factory=list)

    @property
    def mudou(self):
        return bool(self.criados or self.alterados or self.publicados or self.pintados)


class ServicoDeCarga:
    """Grava tipos, zonas e desenhos dos dados versionados. Repetir não muda nada."""

    # o dispositivo tem de ser de uma destas leis: protege de vínculo com registro trocado
    LEIS = {("3068", 2010), ("4149", 2019)}
    COMPARADOS = (
        "geometria",
        "hectares",
        "origem",
        "fonte",
        "leis_aplicadas",
        "observacao",
    )

    def __init__(self, dados, leitor, geojson, pintura=None):
        self.dados = dados
        self.leitor = leitor
        self.geojson = geojson
        self.pintura = pintura or CalculadorDePintura(geojson)

    @classmethod
    def from_settings(cls):
        return cls(
            dados=DadosVersionados.from_settings(),
            leitor=LeitorDaLei.from_settings(),
            geojson=ConversorGeoJson.from_settings(),
        )

    def carregar(self, simular=False):
        resultado = ResultadoDaCarga()
        with transaction.atomic():
            tipos = self.tipos(resultado)
            feicoes = {
                f["properties"]["slug"]: f for f in self.dados.desenhos["features"]
            }
            for dados in self.dados.zonas:
                zona = self.zona(dados, tipos, resultado)
                self.desenho(zona, dados, feicoes[zona.slug], resultado)
            self.sobras(resultado)
            self.pintar(resultado)
            if simular:
                transaction.set_rollback(True)
        return resultado

    def gravar(self, model, chave, campos, resultado):
        """Cria ou altera um registro, e só grava o que mudou."""
        registro = model.objects.filter(**chave).first()
        nome = next(iter(chave.values()))
        if registro is None:
            registro = model.objects.create(**chave, **campos)
            resultado.criados.append(nome)
            return registro
        mudancas = [c for c, v in campos.items() if getattr(registro, c) != v]
        if mudancas:
            for campo in mudancas:
                setattr(registro, campo, campos[campo])
            registro.save()
            resultado.alterados.append(f"{nome} ({', '.join(mudancas)})")
        return registro

    def tipos(self, resultado):
        tipos = {}
        for dados in self.dados.tipos:
            campos = {c: v for c, v in dados.items() if c != "sigla"}
            tipos[dados["sigla"]] = self.gravar(
                TipoDeZona, {"sigla": dados["sigla"]}, campos, resultado
            )
        return tipos

    def zona(self, dados, tipos, resultado):
        campos = {
            "tipo": tipos[dados["tipo"]],
            "nome": dados["nome"],
            "ordem": dados["ordem"],
            "faixa": dados.get("faixa", False),
            "citacao": dados.get("citacao", ""),
            "dispositivo": self.dispositivo(dados, resultado),
        }
        return self.gravar(Zona, {"slug": dados["slug"]}, campos, resultado)

    def dispositivo(self, dados, resultado):
        if dados["dispositivo"] is None:
            return None
        dispositivo = (
            Dispositivo.objects.select_related("ta")
            .filter(pk=dados["dispositivo"])
            .first()
        )
        if (
            dispositivo is None
            or (dispositivo.ta.numero, dispositivo.ta.ano) not in self.LEIS
        ):
            resultado.avisos.append(
                f"{dados['slug']}: o dispositivo {dados['dispositivo']} não existe ou "
                "não é da lei esperada; a zona fica sem vínculo com o texto."
            )
            return None
        return dispositivo

    def desenho(self, zona, dados, feicao, resultado):
        texto = self.leitor.da_zona(zona)
        novo = DesenhoDaZona(
            zona=zona,
            geometria=self.geojson.conferir(feicao["geometry"]),
            hectares=Decimal(str(feicao["properties"]["hectares"])),
            origem=feicao["properties"]["origem"],
            fonte=self.fonte(feicao["properties"]["origem"]),
            leis_aplicadas=dados.get("leis", []),
            impressao_digital=texto.impressao_digital,
            conferencia=dados.get(
                "conferencia", DesenhoDaZona.Conferencia.EM_CONFERENCIA
            ),
            observacao=dados.get("observacao", ""),
        )
        atual = DesenhoDaZona.service.publicado(zona)
        if atual is not None and not self.substitui(atual, novo):
            return
        DesenhoDaZona.service.publicar(novo)
        resultado.publicados.append(zona.slug)

    def substitui(self, atual, novo):
        """Só troca o que veio de outra carga e mudou (ZON-DAD-062)."""
        if atual.origem == DesenhoDaZona.Origem.ARQUIVO:
            return False
        return any(getattr(atual, c) != getattr(novo, c) for c in self.COMPARADOS)

    def pintar(self, resultado):
        """Refaz a área pintada dos desenhos publicados (ZON-TEL-011)."""
        desenhos = list(
            DesenhoDaZona.objects.filter(situacao=DesenhoDaZona.Situacao.PUBLICADO)
            .select_related("zona__dispositivo")
            .order_by("zona__ordem")
        )
        textos = self.leitor.das_zonas([d.zona for d in desenhos])
        camadas = [
            Camada(d.geometria, textos[d.zona_id].redacao_mais_recente, d.zona.faixa)
            for d in desenhos
        ]
        for desenho, pintura in zip(desenhos, self.pintura.calcular(camadas)):
            if desenho.pintura != pintura:
                desenho.pintura = pintura
                desenho.save(update_fields=["pintura", "modificado_em"])
                resultado.pintados.append(desenho.zona.slug)

    def fonte(self, origem):
        fontes = self.dados.fontes
        return {
            DesenhoDaZona.Origem.BASE: fontes["base"]["titulo"],
            DesenhoDaZona.Origem.MAPA: fontes["mapa"]["titulo"],
            DesenhoDaZona.Origem.COORDENADAS: "Coordenadas do texto da lei",
            DesenhoDaZona.Origem.MEMORIAL: (
                f"Vias citadas no texto da lei, sobre o {fontes['vias']['titulo']}"
            ),
        }[origem]

    def sobras(self, resultado):
        slugs = [dados["slug"] for dados in self.dados.zonas]
        for slug in Zona.objects.exclude(slug__in=slugs).values_list("slug", flat=True):
            resultado.avisos.append(f"{slug}: está no banco e não está nos dados.")
