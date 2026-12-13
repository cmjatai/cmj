"""Carga dos dados versionados no banco (docs/specs/zoneamento/dados.md, ZON-DAD-061 a 064;
docs/specs/zoneamento/atualizacao.md, ZON-ATU-039, 046, 047, 054, 056 e 061)."""

from dataclasses import dataclass, field
from decimal import Decimal

from django.apps import apps
from django.db import transaction

from cmj.zoneamento.importacao.geometria import ConversorGeoJson
from cmj.zoneamento.models import DesenhoDaZona, TipoDeZona, Zona
from cmj.zoneamento.services.s_dados import DadosVersionados
from cmj.zoneamento.services.s_lei import LeitorDaLei
from cmj.zoneamento.services.s_pintura import PintorDoMapa
from cmj.zoneamento.services.s_trava import TravaDoMapa
from sapl.compilacao.models import Dispositivo


@dataclass
class ResultadoDaCarga:
    """O que a carga criou, mudou e avisou."""

    criados: list = field(default_factory=list)
    alterados: list = field(default_factory=list)
    publicados: list = field(default_factory=list)
    pintados: list = field(default_factory=list)
    trilhas: list = field(default_factory=list)
    avisos: list = field(default_factory=list)

    @property
    def mudou(self):
        return any(
            (
                self.criados,
                self.alterados,
                self.publicados,
                self.pintados,
                self.trilhas,
            )
        )


class ServicoDeCarga:
    """Cria os tipos, as zonas e os desenhos que faltam e publica o contorno que mudou nos
    dados versionados. Repetir não muda nada."""

    # o dispositivo tem de ser de uma destas leis: protege de vínculo com registro trocado
    LEIS = {("3068", 2010), ("4149", 2019)}
    # o que os dados dizem de um contorno que não mudou
    DO_DESENHO = ("hectares", "origem", "fonte", "leis_aplicadas")
    # o cadastro para o qual o desenho foi recortado
    DO_DESENHAR = {"tipo", "recortavel", "dispositivo"}

    def __init__(self, dados, leitor, geojson, pintor=None, trava=None):
        self.dados = dados
        self.leitor = leitor
        self.geojson = geojson
        self.pintor = pintor or PintorDoMapa.from_settings()
        self.trava = trava or TravaDoMapa()
        self.veio_de_arquivo = False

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
            self.trava.esperar()
            self.veio_de_arquivo = DesenhoDaZona.objects.filter(
                situacao=DesenhoDaZona.Situacao.PUBLICADO,
                origem=DesenhoDaZona.Origem.ARQUIVO,
                zona__recortavel=True,
            ).exists()
            tipos = self.tipos(resultado)
            feicoes = {
                f["properties"]["slug"]: f for f in self.dados.desenhos["features"]
            }
            for dados in self.dados.zonas:
                zona, difere = self.zona(dados, tipos, resultado)
                if zona is not None:
                    self.desenho(zona, dados, feicoes[zona.slug], difere, resultado)
            self.sobras(resultado)
            self.trilhas(resultado)
            resultado.pintados = self.pintor.pintar()
            if simular:
                transaction.set_rollback(True)
        return resultado

    def cadastrar(self, model, chave, campos, unico, resultado):
        """Cria o registro que falta. O que existe é de quem cuida do cadastro: a diferença
        só vira aviso (ZON-ATU-054). Devolve o registro e os campos em que ele difere.
        ``unico``: o campo que não pode repetir o de outro registro."""
        nome = next(iter(chave.values()))
        registro = model.objects.filter(**chave).first()
        if registro is not None:
            difere = {c for c, v in campos.items() if getattr(registro, c) != v}
            if difere:
                resultado.avisos.append(
                    f"{nome}: o cadastro difere dos dados em {', '.join(sorted(difere))}; "
                    "fica o cadastro."
                )
            return registro, difere
        outro = model.objects.filter(**{f"{unico}__iexact": campos[unico]}).first()
        if outro is not None:
            resultado.avisos.append(
                f"{nome}: não foi criado, porque {outro} já usa {campos[unico]}."
            )
            return None, set()
        resultado.criados.append(nome)
        return model.objects.create(**chave, **campos), set()

    def tipos(self, resultado):
        tipos = {}
        for dados in self.dados.tipos:
            campos = {c: v for c, v in dados.items() if c != "sigla"}
            tipo, _ = self.cadastrar(
                TipoDeZona, {"sigla": dados["sigla"]}, campos, "cor", resultado
            )
            tipos[dados["sigla"]] = tipo
        return tipos

    def zona(self, dados, tipos, resultado):
        """A zona e os campos em que ela difere dos dados; nada quando não há como criá-la."""
        tipo = tipos[dados["tipo"]]
        if tipo is None:
            resultado.avisos.append(f"{dados['slug']}: falta o tipo {dados['tipo']}.")
            return None, set()
        campos = {
            "tipo": tipo,
            "nome": dados["nome"],
            "ordem": dados["ordem"],
            "faixa": dados.get("faixa", False),
            "citacao": dados.get("citacao", ""),
            "dispositivo": self.dispositivo(dados, resultado),
            "recortavel": self.dados.reparte(dados),
        }
        return self.cadastrar(Zona, {"slug": dados["slug"]}, campos, "nome", resultado)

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

    def desenho(self, zona, dados, feicao, difere, resultado):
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
        if atual is not None and atual.origem == DesenhoDaZona.Origem.ARQUIVO:
            return
        if atual is not None and atual.geometria == novo.geometria:
            self.acertar(atual, novo, resultado)
            return
        motivo = self.recusa(zona, atual, difere)
        if motivo:
            resultado.avisos.append(f"{zona.slug}: {motivo}")
            return
        if atual is not None:
            self.herdar(novo, atual)
        DesenhoDaZona.service.publicar(novo)
        resultado.publicados.append(zona.slug)

    def acertar(self, atual, novo, resultado):
        """O contorno é o mesmo: acerta o que os dados dizem dele, sem mexer no que uma
        pessoa escreveu ou concluiu (ZON-ATU-056)."""
        campos = list(self.DO_DESENHO)
        if atual.anotado_em is None:
            campos += ["observacao", "conferencia"]
        mudam = [c for c in campos if getattr(atual, c) != getattr(novo, c)]
        if mudam:
            for campo in mudam:
                setattr(atual, campo, getattr(novo, campo))
            atual.save(update_fields=[*mudam, "modificado_em"])
            resultado.alterados.append(f"{atual.zona.slug} ({', '.join(mudam)})")

    @classmethod
    def herdar(cls, novo, atual):
        """O contorno mudou. O que um arquivo publicado deu à zona continua valendo
        (ZON-ATU-039), e o que uma pessoa escreveu também (ZON-ATU-056)."""
        novo.prevalece = atual.prevalece
        if atual.anotado_em is not None:
            DesenhoDaZona.service.herdar_conferencia(novo, atual)

    def recusa(self, zona, atual, difere):
        """Por que o desenho dos dados não entra: ele foi feito para outro cadastro
        (ZON-ATU-054), ou o mapa já foi atualizado por arquivo (ZON-ATU-047)."""
        if atual is None and zona.desenhos.exists():
            return (
                "saiu do mapa numa publicação por arquivo; a carga não a traz de volta."
            )
        if zona.recortavel and self.veio_de_arquivo:
            return (
                "o desenho dos dados mudou, mas o mapa já foi atualizado por arquivo; "
                "envie a mudança pela Administração."
            )
        if difere & self.DO_DESENHAR:
            return (
                "o desenho dos dados não entra, porque foi feito para outro cadastro."
            )
        return ""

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

    # as telas da Administração: o CRUD gerado tem um registro só, o do namespace dele
    TRILHAS = (
        ("rota", "zoneamento_arquivos"),
        ("rota", "zoneamento_arquivo"),
        ("rota", "zoneamento_conferencias"),
        ("rota", "zoneamento_conferencia"),
        ("namespace", "autocrud:zoneamento"),
    )

    def trilhas(self, resultado):
        """Cria o registro de trilha que faltar. O que existe é de quem mantém as trilhas
        (ZON-ATU-061)."""
        registros = apps.get_model("cms", "TrilhaDeRota")
        for alcance, nome in self.TRILHAS:
            # a mesma rota pode ter outros registros, com parâmetros (CMS-TRI-002)
            _, criada = registros.objects.get_or_create(
                alcance=alcance, nome=nome, parametros=""
            )
            if criada:
                resultado.trilhas.append(nome)

    def sobras(self, resultado):
        slugs = [dados["slug"] for dados in self.dados.zonas]
        for slug in Zona.objects.exclude(slug__in=slugs).values_list("slug", flat=True):
            resultado.avisos.append(f"{slug}: está no banco e não está nos dados.")
