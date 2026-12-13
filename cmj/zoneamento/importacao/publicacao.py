"""As mudanças aceitas no mapa, e a volta (docs/specs/zoneamento/atualizacao.md, ZON-ATU-039 a
049 e 082).

Só as tarefas importam este módulo: ele carrega a biblioteca de geometria.
"""

import logging
from collections import defaultdict
from copy import copy
from dataclasses import dataclass, field
from functools import partial

from django.db import transaction
from django.db.models import F
from django.db.models.base import ModelState
from django.utils import timezone
from shapely import make_valid
from shapely.geometry import Polygon
from shapely.ops import unary_union

from cmj.zoneamento.importacao.comparacao import Limpeza
from cmj.zoneamento.importacao.execucao import TravaOcupada
from cmj.zoneamento.importacao.geometria import ConversorGeoJson, Poligonos
from cmj.zoneamento.importacao.mapa import LeitorDoMapa, ZonasDaMudanca
from cmj.zoneamento.models import (
    ArquivoDeZoneamento,
    DesenhoDaZona,
    MudancaDoArquivo,
    PublicacaoDoZoneamento,
    TrocaDeDesenho,
    Zona,
)
from cmj.zoneamento.services.s_lei import LeitorDaLei
from cmj.zoneamento.services.s_pintura import PintorDoMapa
from cmj.zoneamento.services.s_trava import TravaDoMapa

logger = logging.getLogger(__name__)
Situacao = ArquivoDeZoneamento.Situacao


@dataclass(frozen=True)
class MudancaReaberta:
    """Uma mudança a decidir de novo, com o que ela encontra no mapa de hoje. As zonas vêm
    pelo endereço curto."""

    mudanca: object
    atingidas: list
    sobrepostas: list
    destinos: list
    diverge: bool


class PublicacaoRecusada(Exception):
    """O mapa não é mais o que a pessoa viu: nada muda, e a mensagem diz onde.
    ``reabertas``: as de ``MudancaReaberta``."""

    def __init__(self, mensagem, reabertas=()):
        super().__init__(mensagem)
        self.reabertas = reabertas


@dataclass(frozen=True)
class AreaAceita:
    """Uma área a aplicar. ``destino`` vazio: ela sai do mapa. ``de``: o tipo de antes."""

    geometria: object
    destino: str = ""
    de: str = ""


@dataclass
class ZonaNoPlano:
    """A geometria de uma zona durante a aplicação."""

    chave: str
    geometria: object
    recortavel: bool
    tipo: str = ""
    # o que aparecia dela no mapa antes; ``None`` é inteira
    pintada: object = None
    prevalece: object = None
    mudou: bool = False
    # os destinos que tiraram área dela
    cedeu_a: set = field(default_factory=set)

    def __post_init__(self):
        self.visivel = self.geometria if self.pintada is None else self.pintada
        if self.prevalece is not None:
            # onde uma redação mais nova já passou por cima, ela não prevalece mais
            self.prevalece = Poligonos.comum(self.prevalece, self.visivel)
        self.prevalecia = self.prevalece


@dataclass
class MapaMudado:
    """O resultado da aplicação: a geometria nova de cada zona que mudou, em que ``None`` é a
    que saiu do mapa, e a parte em que ela prevalece, quando há. ``intactas``: as de que só
    essa parte mudou."""

    geometrias: dict = field(default_factory=dict)
    prevalecem: dict = field(default_factory=dict)
    intactas: set = field(default_factory=set)


class AplicadorDeAreas:
    """Dá cada área ao destino e tira das outras zonas que repartem a cidade. Só geometria:
    não lê nem grava o banco."""

    # fecha a fresta entre a área do arquivo e a divisa que o mapa já tinha
    FECHO = 0.5
    MINIMO = 1.0
    # menos que isto, uma zona sobre a outra é borda de traço, e o mapa não pinta
    MINIMO_QUE_PINTA = 500.0

    def __init__(self, limpeza=None):
        self.limpeza = limpeza or Limpeza()

    def aplicar(self, zonas, areas):
        """``zonas``: as de ``ZonaNoPlano`` por chave, com os destinos novos já incluídos,
        de geometria vazia. ``areas``: as ``AreaAceita``."""
        antes = {chave: zona.geometria for chave, zona in zonas.items()}
        for area in areas:
            self.prevalecer(zonas, area)
        por_destino = defaultdict(list)
        for area in areas:
            por_destino[area.destino].append(area.geometria)
        for destino, formas in sorted(por_destino.items()):
            self.cortar(zonas, unary_union(formas), destino)
        for destino, formas in sorted(por_destino.items()):
            if destino:
                self.somar(zonas, zonas[destino], unary_union(formas))
        return self.resultado(zonas, antes, set(por_destino) - {""})

    def prevalecer(self, zonas, area):
        """Na área aceita aparece o destino, mesmo onde outro parágrafo da lei, de redação
        mais nova, a descreve por baixo: esse fica só com o contorno (ZON-ATU-039). Das
        zonas desenhadas por cima, a que mostrava ali o tipo de antes perde a área, e a que
        mostrava outro continua por cima, mesmo que a redação do destino seja mais nova.
        """
        seguem_por_cima = []
        for zona in zonas.values():
            if zona.chave == area.destino:
                continue
            aparece = Poligonos.comum(zona.visivel, area.geometria)
            do_tipo_de_antes = bool(area.de) and zona.tipo == area.de
            if zona.recortavel or do_tipo_de_antes:
                if zona.prevalece is not None:
                    zona.prevalece = zona.prevalece.difference(area.geometria)
                if not zona.recortavel:
                    self.tirar(zona, aparece, area.destino)
                continue
            seguem_por_cima.append(aparece)
            if area.destino and aparece.area >= self.MINIMO_QUE_PINTA:
                self.dar(zona, aparece)
        if area.destino:
            livre = area.geometria.difference(unary_union(seguem_por_cima))
            self.dar(zonas[area.destino], livre)

    @classmethod
    def dar(cls, zona, area):
        """A zona passa a prevalecer também nesta área."""
        tinha = [] if zona.prevalece is None else [zona.prevalece]
        zona.prevalece = unary_union([*tinha, area])
        zona.mudou = True

    def cortar(self, zonas, area, destino):
        """Tira a área de todas as zonas que repartem a cidade, menos da que a recebe. O
        destino desenhado por cima das outras não corta nenhuma."""
        if destino and not zonas[destino].recortavel:
            return
        for zona in zonas.values():
            if zona.recortavel and zona.chave != destino:
                self.tirar(zona, area, destino)

    def somar(self, zonas, destino, area):
        tinha = destino.geometria
        junta = unary_union([tinha, area])
        fechada = make_valid(
            junta.buffer(self.FECHO, join_style="mitre").buffer(
                -self.FECHO, join_style="mitre"
            )
        )
        destino.geometria = Poligonos.de(unary_union([junta, fechada]))
        destino.mudou = True
        if destino.recortavel:
            # a vizinha perde a área já fechada, sem fresta nem sobreposição. O que o destino
            # já tinha não corta ninguém: há zona que fica por dentro de outra
            ganha = destino.geometria.difference(tinha)
            for zona in zonas.values():
                if zona.recortavel and zona is not destino:
                    self.tirar(zona, ganha, destino.chave)

    def tirar(self, zona, area, destino):
        if zona.geometria.intersection(area).area < self.MINIMO / 10:
            return
        zona.geometria = Poligonos.de(zona.geometria.difference(area))
        zona.mudou = True
        zona.cedeu_a.add(destino)

    def resultado(self, zonas, antes, destinos):
        """A zona que só ficou com restos de divisa sai do mapa, e os restos vão para quem
        ficou com a área dela (ZON-ATU-048)."""
        mudado = MapaMudado()
        for zona in zonas.values():
            if not zona.cedeu_a or zona.chave in destinos:
                continue
            if not self.limpeza.vazia(zona.geometria):
                continue
            herdeiros = [
                zonas[chave]
                for chave in sorted(zona.cedeu_a)
                if chave and zonas[chave].recortavel
            ]
            for resto in Poligonos.partes(zona.geometria):
                if herdeiros:
                    herdeiro = max(herdeiros, key=partial(self.proximidade, resto))
                    herdeiro.geometria = unary_union([herdeiro.geometria, resto])
                    self.dar(herdeiro, resto)
            zona.geometria = Poligonos.unir(())
        for chave, zona in zonas.items():
            if not zona.mudou:
                continue
            if zona.geometria.is_empty:
                mudado.geometrias[chave] = None
                continue
            # o destino entra mesmo quando já tinha a área, por baixo de outra
            if chave not in destinos and not self.outra(zona.geometria, antes[chave]):
                if not self.outra(
                    zona.prevalece or Polygon(), zona.prevalecia or Polygon()
                ):
                    continue
                mudado.intactas.add(chave)
            mudado.geometrias[chave] = zona.geometria
            if zona.prevalece is not None:
                prevalece = Poligonos.de(
                    Poligonos.comum(zona.prevalece, zona.geometria)
                )
                if not prevalece.is_empty:
                    mudado.prevalecem[chave] = prevalece
        return mudado

    @classmethod
    def proximidade(cls, resto, zona):
        """A maior divisa com o resto e, sem divisa nenhuma, a menor distância."""
        divisa = zona.geometria.intersection(resto.buffer(1)).area
        return divisa, -zona.geometria.distance(resto)

    def outra(self, geometria, antes):
        return geometria.symmetric_difference(antes).area > self.MINIMO


class ConferenteDaPublicacao:
    """Cada área aceita ainda tira de cada zona o que a pessoa viu (ZON-ATU-044)."""

    TOLERANCIA = 0.1

    def conferir(self, mudancas, formas, mapa, slugs):
        """``slugs``: o endereço curto por chave de zona."""
        zonas = ZonasDaMudanca(mapa)
        diferentes = []
        for mudanca in mudancas:
            vistas = {slugs.get(a["zona"]): a["hectares"] for a in mudanca.atingidas}
            destino = slugs.get(mudanca.destino_id)
            agora = {
                a["zona"]: a["hectares"]
                for a in zonas.atingidas(formas[mudanca.pk], mudanca.de)
                if a["zona"] != destino
            }
            vistas.pop(destino, None)
            if any(
                abs(vistas.get(zona, 0) - agora.get(zona, 0)) > self.TOLERANCIA
                for zona in {*vistas, *agora}
            ):
                diferentes.append(mudanca)
        if diferentes:
            lista = ", ".join(str(mudanca.ordem) for mudanca in diferentes)
            raise PublicacaoRecusada(
                f"O mapa mudou depois desta comparação nas mudanças de número {lista}. "
                "Elas voltaram para sem decisão, com as zonas de hoje: decida de novo.",
                [self.reaberta(zonas, m, formas[m.pk]) for m in diferentes],
            )

    @classmethod
    def reaberta(cls, zonas, mudanca, forma):
        return MudancaReaberta(
            mudanca=mudanca,
            atingidas=zonas.atingidas(forma, mudanca.de),
            sobrepostas=zonas.sobrepostas(forma, mudanca.de),
            destinos=zonas.destinos(mudanca.para, forma),
            diverge=zonas.diverge(forma, mudanca.de),
        )


class DesenhistaDaPublicacao:
    """Monta o desenho novo de uma zona, com o que ele herda do anterior (ZON-ATU-041 e
    049)."""

    SEM_LEI = "O {titulo} mudou a área sem lei indicada."

    def __init__(self, geojson, leitor):
        self.geojson = geojson
        self.leitor = leitor

    def desenhar(self, zona, anterior, geometria, prevalece, arquivo, mudancas):
        """``anterior``: o último desenho que valeu para a zona, mesmo que ela já tenha saído
        do mapa. ``mudancas``: as que deram área a ela; vazio quando ela só perdeu."""
        conferencia = DesenhoDaZona.Conferencia
        novo = DesenhoDaZona(
            zona=zona,
            geometria=self.geojson.para_geojson(geometria),
            prevalece=(
                None if prevalece is None else self.geojson.para_geojson(prevalece)
            ),
            hectares=round(geometria.area / 10000, 1),
            origem=DesenhoDaZona.Origem.ARQUIVO,
            fonte=f"{arquivo.titulo} ({arquivo.data:%m/%Y})",
        )
        if anterior is None:
            # só a zona nova nasce com o texto de hoje: a outra continua a dever conferência
            novo.impressao_digital = self.leitor.da_zona(zona).impressao_digital
        else:
            DesenhoDaZona.service.herdar_conferencia(novo, anterior)
            novo.leis_aplicadas = list(anterior.leis_aplicadas)
            if self.mesmo_contorno(anterior, geometria):
                # já tinha a área, por baixo de outra: sem isto, só os pontos mudariam de
                # lugar, e a volta não a reconheceria (ZON-ATU-056)
                novo.geometria = anterior.geometria
        for mudanca in mudancas:
            if mudanca.lei and mudanca.lei not in novo.leis_aplicadas:
                novo.leis_aplicadas = [*novo.leis_aplicadas, mudanca.lei]
        if any(not mudanca.lei for mudanca in mudancas):
            novo.conferencia = conferencia.DIVERGENTE
            # quem marcou foi a publicação
            novo.conferido_por = novo.conferido_em = None
            aviso = self.SEM_LEI.format(titulo=arquivo.titulo)
            if aviso not in novo.observacao:
                novo.observacao = f"{novo.observacao} {aviso}".strip()
        return novo

    def mesmo_contorno(self, anterior, geometria):
        antes = self.geojson.para_utm(anterior.geometria)
        return antes.symmetric_difference(geometria).area <= AplicadorDeAreas.MINIMO

    def manter(self, anterior, prevalece):
        """O mesmo desenho, com outra área em que a zona prevalece: a origem, a fonte e a
        conferência continuam as dele, porque o contorno não mudou."""
        novo = copy(anterior)
        novo.pk = None
        novo._state = ModelState()
        novo.prevalece = (
            None if prevalece is None else self.geojson.para_geojson(prevalece)
        )
        return novo


class Publicador:
    """Aplica as mudanças aceitas de um arquivo, numa transação só."""

    def __init__(self, geojson, aplicador, conferente, desenhista, pintor):
        self.geojson = geojson
        self.aplicador = aplicador
        self.conferente = conferente
        self.desenhista = desenhista
        self.pintor = pintor

    @classmethod
    def from_settings(cls):
        geojson = ConversorGeoJson.from_settings()
        return cls(
            geojson=geojson,
            aplicador=AplicadorDeAreas(),
            conferente=ConferenteDaPublicacao(),
            desenhista=DesenhistaDaPublicacao(geojson, LeitorDaLei.from_settings()),
            pintor=PintorDoMapa.from_settings(),
        )

    def publicar(self, arquivo):
        """Devolve a publicação feita."""
        mudancas = list(
            arquivo.mudancas.filter(
                decisao=MudancaDoArquivo.Decisao.ACEITA, publicacao=None
            ).select_related("destino__tipo")
        )
        if not mudancas:
            raise PublicacaoRecusada("Não há mudança aceita para publicar.")
        for mudanca in mudancas:
            if mudanca.destino and mudanca.destino.tipo.sigla != mudanca.para:
                raise PublicacaoRecusada(
                    f"{mudanca.destino} não é mais do tipo {mudanca.para}. Escolha outro "
                    f"destino para a mudança de número {mudanca.ordem}."
                )
        # a lei pode ter mudado depois da última pintura, e é pelo que aparece no mapa que se
        # sabe quem continua por cima
        self.pintor.pintar()
        leitor = LeitorDoMapa(self.geojson)
        desenhos = leitor.desenhos()
        mapa = leitor.mapa(desenhos)
        formas = {m.pk: self.geojson.para_utm(m.geometria) for m in mudancas}
        slugs = dict(Zona.objects.values_list("pk", "slug"))
        self.conferente.conferir(mudancas, formas, mapa, slugs)
        mudado = self.aplicador.aplicar(
            self.zonas(mapa, mudancas),
            [
                AreaAceita(formas[m.pk], m.destino.slug if m.destino else "", m.de)
                for m in mudancas
            ],
        )
        return self.gravar(arquivo, mudancas, desenhos, mudado)

    @classmethod
    def zonas(cls, mapa, mudancas):
        zonas = {
            zona.chave: ZonaNoPlano(
                zona.chave,
                zona.geometria,
                zona.recortavel,
                zona.tipo,
                zona.pintada,
                zona.prevalece,
            )
            for zona in mapa.zonas.values()
        }
        for mudanca in mudancas:
            destino = mudanca.destino
            if destino is not None and destino.slug not in zonas:
                zonas[destino.slug] = ZonaNoPlano(
                    destino.slug,
                    Poligonos.unir(()),
                    destino.recortavel,
                    destino.tipo.sigla,
                )
        return zonas

    def gravar(self, arquivo, mudancas, desenhos, mudado):
        publicacao = PublicacaoDoZoneamento.objects.create(
            arquivo=arquivo, publicada_por=arquivo.publicacao_pedida_por
        )
        por_destino = defaultdict(list)
        for mudanca in mudancas:
            if mudanca.destino is not None:
                por_destino[mudanca.destino.slug].append(mudanca)
        registros = {z.slug: z for z in Zona.objects.filter(slug__in=mudado.geometrias)}
        for slug, geometria in sorted(mudado.geometrias.items()):
            zona, anterior, novo = registros[slug], desenhos.get(slug), None
            if geometria is None:
                if anterior is None:
                    # destino novo que outra mudança cobriu inteiro: não chega ao mapa
                    continue
                DesenhoDaZona.service.retirar(anterior)
            elif slug in mudado.intactas:
                novo = self.desenhista.manter(anterior, mudado.prevalecem.get(slug))
                DesenhoDaZona.service.publicar(novo)
            else:
                herdado = anterior or self.ultimo_que_valeu(zona)
                novo = self.desenhista.desenhar(
                    zona,
                    herdado,
                    geometria,
                    mudado.prevalecem.get(slug),
                    arquivo,
                    por_destino[slug],
                )
                DesenhoDaZona.service.publicar(novo)
            TrocaDeDesenho.objects.create(
                publicacao=publicacao, zona=zona, anterior=anterior, novo=novo
            )
        arquivo.mudancas.filter(pk__in=[m.pk for m in mudancas]).update(
            publicacao=publicacao
        )
        self.pintor.pintar()
        return publicacao

    @classmethod
    def ultimo_que_valeu(cls, zona):
        """O desenho de uma zona que saiu do mapa, sem contar os de publicação desfeita: é
        dele que vêm os avisos que ela ainda deve (ZON-ATU-049)."""
        desfeitos = TrocaDeDesenho.objects.filter(
            zona=zona, novo__isnull=False, publicacao__desfeita_em__isnull=False
        ).values("novo")
        return zona.desenhos.exclude(pk__in=desfeitos).order_by("-pk").first()


class Desfazedor:
    """Volta cada zona ao desenho que tinha antes de uma publicação (ZON-ATU-045)."""

    def __init__(self, pintor):
        self.pintor = pintor

    @classmethod
    def from_settings(cls):
        return cls(PintorDoMapa.from_settings())

    def desfazer(self, publicacao):
        if PublicacaoDoZoneamento.service.ultima() != publicacao:
            raise PublicacaoRecusada("Só a última publicação pode ser desfeita.")
        servico = DesenhoDaZona.service
        trocas = list(publicacao.trocas.select_related("zona", "anterior", "novo"))
        for troca in trocas:
            if servico.publicado(troca.zona) != troca.novo:
                raise PublicacaoRecusada(
                    f"O desenho de {troca.zona} já não é o desta publicação."
                )
        for troca in trocas:
            if troca.novo is not None:
                servico.retirar(troca.novo)
            if troca.anterior is not None:
                self.manter_conferencia(publicacao, troca)
                servico.publicar(troca.anterior)
        publicacao.mudancas.update(publicacao=None)
        PublicacaoDoZoneamento.objects.filter(pk=publicacao.pk).update(
            desfeita_em=timezone.now()
        )
        self.vencer_os_seguintes(publicacao)
        self.pintor.pintar()

    @classmethod
    def manter_conferencia(cls, publicacao, troca):
        """O que alguém concluiu ou desfez depois da publicação, num contorno que é o mesmo,
        continua valendo (ZON-ATU-056)."""
        novo, anterior = troca.novo, troca.anterior
        if (
            novo is not None
            and novo.anotado_em is not None
            and novo.anotado_em > publicacao.publicada_em
            and novo.geometria == anterior.geometria
        ):
            DesenhoDaZona.service.levar_conferencia(novo, anterior)

    AVISO = (
        "Uma publicação com que este desenho contava foi desfeita. Leia o arquivo de novo, "
        "para as mudanças dela voltarem à lista. Até lá, ele não aceita decisão."
    )

    def vencer_os_seguintes(self, publicacao):
        """A comparação que contou com a publicação venceu, e só a releitura a refaz."""
        for arquivo in PublicacaoDoZoneamento.service.comparados_depois(publicacao):
            ArquivoDeZoneamento.objects.filter(pk=arquivo.pk).update(
                mensagem=self.AVISO, leitura={**arquivo.leitura, "vencida": True}
            )


class ExecutorNoMapa:
    """Template Method das duas tarefas que mudam o mapa: pega a trava, age numa transação e
    devolve o arquivo à situação certa, dê certo ou não."""

    def __init__(self, acao, trava):
        self.acao = acao
        self.trava = trava

    def executar(self, chave):
        """Devolve a situação em que o arquivo ficou; vazio quando não havia o que fazer."""
        alvo, arquivo = self.achar(chave)
        if alvo is None or arquivo.situacao != Situacao.PUBLICANDO:
            return ""
        try:
            with transaction.atomic():
                if not self.trava.tentar():
                    raise TravaOcupada
                self.agir(alvo)
                self.terminar(arquivo, "")
        except TravaOcupada:
            raise
        except PublicacaoRecusada as erro:
            self.reabrir(erro.reabertas)
            self.terminar(arquivo, str(erro))
        except Exception as erro:
            logger.error(
                "zoneamento: a publicação do arquivo %s falhou (%s)",
                arquivo.pk,
                type(erro).__name__,
            )
            self.terminar(
                arquivo, "O sistema não conseguiu mudar o mapa, que ficou como estava."
            )
        return arquivo.situacao

    @classmethod
    def reabrir(cls, reabertas):
        """Devolve as mudanças a quem decide, com as zonas que perdem área hoje."""
        chaves = dict(Zona.objects.values_list("slug", "pk"))
        for reaberta in reabertas:
            MudancaDoArquivo.objects.filter(pk=reaberta.mudanca.pk).update(
                atingidas=[
                    {**a, "zona": chaves[a["zona"]]} for a in reaberta.atingidas
                ],
                sobrepostas=[
                    {**s, "zona": chaves[s["zona"]]} for s in reaberta.sobrepostas
                ],
                sugestoes=[chaves[slug] for slug in reaberta.destinos],
                # o mapa já não é o da comparação: não entra no aceite em grupo
                diverge=reaberta.mudanca.diverge or reaberta.diverge,
                decisao=MudancaDoArquivo.Decisao.PENDENTE,
                destino=F("indicada"),
                lei="",
                decidido_por=None,
                decidido_em=None,
            )

    @classmethod
    def terminar(cls, arquivo, mensagem):
        """Com mudança em aberto, o arquivo volta à revisão (ZON-ATU-004 e 042)."""
        em_aberto = arquivo.mudancas.filter(publicacao=None).exclude(
            decisao=MudancaDoArquivo.Decisao.RECUSADA
        )
        arquivo.service.mudar(
            arquivo,
            Situacao.EM_REVISAO if em_aberto.exists() else Situacao.PUBLICADO,
            (Situacao.PUBLICANDO,),
            mensagem=mensagem[:500],
        )

    def achar(self, chave):
        raise NotImplementedError

    def agir(self, alvo):
        raise NotImplementedError


class ExecutorDaPublicacao(ExecutorNoMapa):
    @classmethod
    def from_settings(cls):
        return cls(Publicador.from_settings(), TravaDoMapa())

    def achar(self, chave):
        arquivo = ArquivoDeZoneamento.objects.filter(pk=chave).first()
        # a volta usa a mesma situação: ela tem a tarefa dela
        if arquivo is None or self.voltando(arquivo):
            return None, None
        return arquivo, arquivo

    @classmethod
    def voltando(cls, arquivo):
        return (
            arquivo.publicacoes.filter(desfeita_em=None)
            .exclude(volta_pedida_por=None)
            .exists()
        )

    def agir(self, arquivo):
        """Já com a trava: nenhum outro desenho é lido enquanto este publica. O que mudou
        enquanto a tarefa esperava por ela é conferido aqui."""
        if arquivo.service.mais_novo(arquivo) is not None:
            raise PublicacaoRecusada(
                "Um desenho mais novo foi lido antes desta publicação. As mudanças que "
                "faltavam estão nele."
            )
        arquivo.refresh_from_db(fields=["leitura"])
        if arquivo.leitura.get("vencida"):
            raise PublicacaoRecusada(Desfazedor.AVISO)
        self.acao.publicar(arquivo)


class ExecutorDaVolta(ExecutorNoMapa):
    @classmethod
    def from_settings(cls):
        return cls(Desfazedor.from_settings(), TravaDoMapa())

    def achar(self, chave):
        publicacao = (
            PublicacaoDoZoneamento.objects.select_related("arquivo")
            .filter(pk=chave, desfeita_em=None)
            .exclude(volta_pedida_por=None)
            .first()
        )
        return (publicacao, publicacao.arquivo) if publicacao else (None, None)

    def agir(self, publicacao):
        self.acao.desfazer(publicacao)

    def terminar(self, arquivo, mensagem):
        arquivo.publicacoes.filter(desfeita_em=None).update(volta_pedida_por=None)
        super().terminar(arquivo, mensagem)
