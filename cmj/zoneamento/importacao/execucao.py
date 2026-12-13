"""A leitura de um arquivo enviado, do começo ao fim (docs/specs/zoneamento/atualizacao.md,
ZON-ATU-006 a 027, 045, 082, 083 e 086).

Só as tarefas importam este módulo: ele carrega a biblioteca de geometria.
"""

import logging
from collections import defaultdict

from django.db import transaction
from django.utils import timezone
from shapely.geometry import MultiPolygon, mapping, shape

from cmj.zoneamento.importacao.cad import ConversorDeDwg, FalhaDoCad
from cmj.zoneamento.importacao.comparacao import (
    AreasPorTipo,
    ComparadorDeDesenhos,
    MedidorDeDeslocamento,
)
from cmj.zoneamento.importacao.geometria import (
    ConversorGeoJson,
    GeometriaRecusada,
    Poligonos,
)
from cmj.zoneamento.importacao.legenda import TiposDasHachuras
from cmj.zoneamento.importacao.leitura import (
    ArquivoRecusado,
    HachuraLida,
    LeitorDeGeoJson,
    LeitorDoDesenho,
)
from cmj.zoneamento.importacao.mapa import LeitorDoMapa, ZonasDaMudanca
from cmj.zoneamento.models import (
    ArquivoDeZoneamento,
    MudancaDoArquivo,
    TipoDeZona,
    Zona,
)
from cmj.zoneamento.services.s_dados import DadosVersionados
from cmj.zoneamento.services.s_trava import TravaDoMapa

logger = logging.getLogger(__name__)
Situacao = ArquivoDeZoneamento.Situacao


class TravaOcupada(Exception):
    """Outra leitura ou publicação está em curso: a tarefa volta mais tarde."""


class DesenhoGuardado:
    """As áreas lidas de um arquivo, entre a geometria e o JSON do registro. Ficam em UTM,
    com três casas, para a comparação seguinte ser exata."""

    CASAS = 3

    def para_json(self, areas):
        """``areas``: combinação, tipo e geometria de cada uma."""
        return [
            {
                "combinacao": combinacao,
                "tipo": tipo,
                "contornos": self.arredondar(mapping(self.multi(forma))["coordinates"]),
            }
            for combinacao, tipo, forma in areas
        ]

    @classmethod
    def multi(cls, forma):
        return MultiPolygon(Poligonos.partes(forma))

    def arredondar(self, valor):
        if isinstance(valor, (list, tuple)):
            return [self.arredondar(item) for item in valor]
        return round(valor, self.CASAS)

    @classmethod
    def forma(cls, area):
        return shape({"type": "MultiPolygon", "coordinates": area["contornos"]}).buffer(
            0
        )

    def hachuras(self, arquivo):
        return [
            HachuraLida(area["combinacao"], self.forma(area))
            for area in arquivo.desenho
        ]

    def por_tipo(self, arquivo):
        return AreasPorTipo(
            [
                (area["tipo"], self.forma(area))
                for area in arquivo.desenho
                if area["tipo"]
            ]
        )


class ResumoDaLeitura:
    """O que a página mostra de uma leitura, em qualquer situação (ZON-ATU-018)."""

    def montar(self, lido, tipos, origens, sugestoes):
        por_combinacao = defaultdict(list)
        for hachura in lido.hachuras:
            por_combinacao[hachura.combinacao].append(hachura.geometria)
        combinacoes = [
            {
                "combinacao": combinacao,
                "areas": len(formas),
                "hectares": round(sum(f.area for f in formas) / 10000, 2),
                "tipo": tipos.get(combinacao),
                "origem": origens.get(combinacao, ""),
                "sugestao": sugestoes.get(combinacao, ""),
            }
            for combinacao, formas in por_combinacao.items()
        ]
        combinacoes.sort(key=self.tamanho, reverse=True)
        return {
            "camadas": lido.camadas,
            "usadas": lido.usadas,
            "com_legenda": bool(lido.amostras),
            "combinacoes": combinacoes,
        }

    @classmethod
    def tamanho(cls, combinacao):
        return combinacao["hectares"]


class LeituraDoArquivo:
    """Lê um arquivo e compara: Template Method, com um passo por formato. Roda dentro da
    transação que segura a trava."""

    CAMADA = DadosVersionados.from_settings().fontes["base"]["camada"]

    def __init__(self, conversor, geojson, comparador, medidor, guardado, resumo):
        self.conversor = conversor
        self.geojson = geojson
        self.comparador = comparador
        self.medidor = medidor
        self.guardado = guardado
        self.resumo = resumo

    @classmethod
    def from_settings(cls):
        return cls(
            conversor=ConversorDeDwg(),
            geojson=ConversorGeoJson.from_settings(),
            comparador=ComparadorDeDesenhos(),
            medidor=MedidorDeDeslocamento(),
            guardado=DesenhoGuardado(),
            resumo=ResumoDaLeitura(),
        )

    def ler(self, arquivo):
        """Deixa o arquivo na situação seguinte, com o resumo e as mudanças."""
        mapa = LeitorDoMapa(self.geojson).mapa()
        arquivo.mudancas.all().delete()
        siglas = list(TipoDeZona.objects.values_list("sigla", flat=True))
        lido_em = timezone.now().isoformat()
        local = arquivo.service.cofre.local(arquivo.caminho)
        if arquivo.completo:
            self.completo(arquivo, local, siglas, mapa)
        else:
            self.parcial(arquivo, local, siglas, mapa)
        # a volta de uma publicação vence a comparação feita depois dela (ZON-ATU-045)
        arquivo.leitura["lido_em"] = lido_em

    # --- GeoJSON

    def parcial(self, arquivo, local, siglas, mapa):
        tipos = dict(Zona.objects.values_list("slug", "tipo__sigla"))
        # só a zona que está no mapa tem com o que ser comparada
        no_mapa = {slug: tipos[slug] for slug in mapa.zonas}
        areas = LeitorDeGeoJson(self.geojson, siglas, no_mapa).ler(local)
        resultado = self.comparador.sobrepor(areas, mapa)
        arquivo.desenho = self.guardado.para_json(
            [(area.zona, area.tipo, area.geometria) for area in areas]
        )
        arquivo.leitura = {"areas": len(areas)}
        self.concluir(arquivo, resultado, mapa)

    # --- DWG e DXF

    def completo(self, arquivo, local, siglas, mapa):
        anterior = arquivo.service.anterior(arquivo)
        self.conferir_anterior(arquivo, anterior)
        pedidas = self.camadas(arquivo, anterior)
        leitor = LeitorDoDesenho.para_os_tipos(siglas)
        with self.conversor.dxf(local) as dxf:
            sumario = leitor.sumario(dxf)
            # se a camada não puder ser lida, a página ainda mostra as outras
            arquivo.leitura = {
                "camadas": sumario.camadas,
                "usadas": [c for c in pedidas if c in sumario.camadas],
            }
            lido = leitor.montar(dxf, sumario, pedidas)
        arquivo.anterior = anterior
        arquivo.leitura = self.resumo.montar(lido, {}, {}, {})
        if not lido.usadas:
            return self.a_completar(
                arquivo,
                "A camada do zoneamento não está no desenho. Escolha a camada certa.",
            )
        self.conferir_lugar(lido)
        tipos, origens = self.tipos(arquivo, anterior, lido, siglas)
        faltam = {h.combinacao for h in lido.hachuras} - set(tipos)
        sugestoes = self.sugestoes(lido, faltam, mapa)
        arquivo.leitura = self.resumo.montar(lido, tipos, origens, sugestoes)
        arquivo.desenho = self.guardado.para_json(
            [
                (h.combinacao, tipos.get(h.combinacao), h.geometria)
                for h in lido.hachuras
            ]
        )
        if not lido.amostras and not arquivo.escolhas.get("confirmado"):
            # todas aparecem, até as herdadas: confirmar o que não se vê não é confirmar
            self.mostrar_onde(arquivo, lido, faltam | set(tipos))
            return self.a_completar(
                arquivo,
                "O desenho não tem legenda que o sistema reconheça. Confirme o tipo de "
                "cada hachura.",
            )
        if faltam:
            self.mostrar_onde(arquivo, lido, faltam)
            return self.a_completar(
                arquivo,
                "A legenda do desenho não explica a hachura de algumas áreas. Veja no mapa "
                "onde elas estão e diga o tipo.",
            )
        return self.comparar(arquivo, anterior, lido, mapa)

    @classmethod
    def conferir_anterior(cls, arquivo, anterior):
        """O que pode ter mudado entre o envio e a leitura."""
        if anterior is None:
            return
        if arquivo.data < anterior.data:
            raise ArquivoRecusado(
                f"Este desenho é de {arquivo.data:%d/%m/%Y}, e “{anterior.titulo}”, que "
                f"já foi lido, é de {anterior.data:%d/%m/%Y}. Um mais antigo desfaria o que "
                "veio depois."
            )
        if anterior.leitura.get("vencida"):
            raise ArquivoRecusado(
                f"Antes deste, leia de novo “{anterior.titulo}”: uma publicação com que ele "
                "contava foi desfeita."
            )

    def camadas(self, arquivo, anterior):
        escolhidas = arquivo.escolhas.get("camadas")
        if escolhidas:
            return escolhidas
        if anterior is not None and anterior.leitura.get("usadas"):
            return anterior.leitura["usadas"]
        return [self.CAMADA]

    def conferir_lugar(self, lido):
        """Cada área tem de cair no município (ZON-ATU-014)."""
        for hachura in lido.hachuras:
            try:
                self.geojson.para_geojson(hachura.geometria)
            except (GeometriaRecusada, ValueError, OverflowError) as erro:
                raise ArquivoRecusado(
                    "Há áreas fora do município. O desenho tem de estar em UTM, fuso 22 "
                    "sul, SIRGAS 2000, sem mudar de lugar."
                ) from erro

    @classmethod
    def ainda_existem(cls, tipos, siglas):
        """Sem os tipos que foram excluídos do cadastro (ZON-ATU-069); ``None`` é a
        combinação a ignorar."""
        return {c: t for c, t in tipos.items() if t is None or t in siglas}

    def tipos(self, arquivo, anterior, lido, siglas):
        """O tipo de cada combinação e de onde ele veio (ZON-ATU-012)."""
        escolhidos = self.ainda_existem(arquivo.escolhas.get("tipos", {}), siglas)
        anteriores = anterior.leitura.get("combinacoes", []) if anterior else []
        herdados = self.ainda_existem(
            {c["combinacao"]: c["tipo"] for c in anteriores}, siglas
        )
        resolvidos = TiposDasHachuras(herdados).resolver(lido.hachuras, lido.amostras)
        da_legenda = {amostra.hachura.combinacao for amostra in lido.amostras}
        usadas = {hachura.combinacao for hachura in lido.hachuras}
        tipos, origens = {}, {}
        for combinacao in usadas:
            if combinacao in escolhidos:
                tipos[combinacao] = escolhidos[combinacao]
                origens[combinacao] = "pessoa"
            elif combinacao in resolvidos:
                tipos[combinacao] = resolvidos[combinacao]
                origens[combinacao] = (
                    "legenda" if combinacao in da_legenda else "anterior"
                )
        return tipos, origens

    def sugestoes(self, lido, faltam, mapa):
        """O tipo que hoje predomina onde estão as áreas sem tipo (ZON-ATU-013)."""
        sugestoes = {}
        for combinacao in faltam:
            junta = Poligonos.unir(
                h.geometria for h in lido.hachuras if h.combinacao == combinacao
            )
            sugestoes[combinacao] = self.comparador.predominante(
                junta, mapa.recortaveis
            )
        return sugestoes

    def mostrar_onde(self, arquivo, lido, combinacoes):
        """Põe no resumo o contorno das áreas cujo tipo a pessoa tem de dizer."""
        for resumida in arquivo.leitura["combinacoes"]:
            if resumida["combinacao"] in combinacoes:
                junta = Poligonos.unir(
                    h.geometria
                    for h in lido.hachuras
                    if h.combinacao == resumida["combinacao"]
                )
                resumida["geometria"] = self.geojson.para_geojson(junta)

    def comparar(self, arquivo, anterior, lido, mapa):
        if anterior is None:
            arquivo.situacao = Situacao.REFERENCIA
            return
        deslocamento = self.medidor.medir(
            self.guardado.hachuras(anterior), lido.hachuras
        )
        if deslocamento:
            raise ArquivoRecusado(
                f"O desenho está {deslocamento:.0f} metros fora do lugar em relação ao "
                "anterior. Ele deve ter sido salvo em outro sistema de coordenadas: peça "
                "em SIRGAS 2000, UTM 22 sul."
            )
        antes = self.anterior_ajustado(anterior)
        agora = self.guardado.por_tipo(arquivo)
        sumidos = sorted(set(antes.tipos) - set(agora.tipos))
        arquivo.leitura["tipos_que_sumiram"] = sumidos
        self.concluir(arquivo, self.comparador.comparar(antes, agora, mapa), mapa)

    def anterior_ajustado(self, anterior):
        """O desenho anterior com as áreas que ele mudava e que não foram ao mapa devolvidas
        ao tipo de antes: assim elas voltam a aparecer (ZON-ATU-027)."""
        em_aberto = anterior.mudancas.filter(publicacao=None).exclude(
            decisao=MudancaDoArquivo.Decisao.RECUSADA
        )
        trocas = [(m.de, self.geojson.para_utm(m.geometria)) for m in em_aberto]
        desenho = self.guardado.por_tipo(anterior)
        return desenho.com(trocas) if trocas else desenho

    # --- o fim comum

    def a_completar(self, arquivo, mensagem):
        arquivo.situacao = Situacao.A_COMPLETAR
        arquivo.mensagem = mensagem

    def concluir(self, arquivo, resultado, mapa):
        zonas = ZonasDaMudanca(mapa)
        chaves = dict(Zona.objects.values_list("slug", "pk"))
        mudancas = []
        for ordem, mudanca in enumerate(resultado.mudancas, 1):
            destinos = zonas.destinos(mudanca.para, mudanca.geometria)
            atingidas = [
                {**perda, "zona": chaves[perda["zona"]]}
                for perda in zonas.atingidas(mudanca.geometria, mudanca.de)
                if perda["zona"] != mudanca.zona
            ]
            sobrepostas = [
                {**outra, "zona": chaves[outra["zona"]]}
                for outra in zonas.sobrepostas(mudanca.geometria, mudanca.de)
                if outra["zona"] != mudanca.zona
            ]
            mudancas.append(
                MudancaDoArquivo(
                    arquivo=arquivo,
                    ordem=ordem,
                    de=mudanca.de,
                    para=mudanca.para,
                    geometria=self.geojson.para_geojson(mudanca.geometria),
                    hectares=round(mudanca.geometria.area / 10000, 2),
                    diverge=mudanca.diverge,
                    atingidas=atingidas,
                    sobrepostas=sobrepostas,
                    sugestoes=[chaves[slug] for slug in destinos],
                    destino_id=chaves.get(mudanca.zona),
                    indicada_id=chaves.get(mudanca.zona),
                )
            )
        MudancaDoArquivo.objects.bulk_create(mudancas)
        arquivo.leitura["no_mapa"] = len(resultado.no_mapa)
        arquivo.leitura["descartadas"] = resultado.descartadas
        arquivo.situacao = Situacao.EM_REVISAO if mudancas else Situacao.SEM_MUDANCAS


class ExecutorDaLeitura:
    """Facade da tarefa: pega a trava, lê e grava o resultado. A falha nunca deixa o arquivo
    preso, e o log só leva o nome do erro (ZON-ATU-083 e 087)."""

    GRAVADOS = ("leitura", "desenho", "anterior", "mensagem")

    def __init__(self, leitura, trava):
        self.leitura = leitura
        self.trava = trava

    @classmethod
    def from_settings(cls):
        return cls(LeituraDoArquivo.from_settings(), TravaDoMapa())

    def executar(self, arquivo_id):
        """Devolve a situação em que o arquivo ficou; vazio quando não havia o que ler."""
        arquivo = ArquivoDeZoneamento.objects.filter(pk=arquivo_id).first()
        servico = ArquivoDeZoneamento.service
        if arquivo is None or not servico.mudar(
            arquivo, Situacao.LENDO, (Situacao.RECEBIDO,)
        ):
            return ""
        try:
            with transaction.atomic():
                if not self.trava.tentar():
                    raise TravaOcupada
                self.leitura.ler(arquivo)
                final, arquivo.situacao = arquivo.situacao, Situacao.LENDO
                servico.mudar(arquivo, final, (Situacao.LENDO,), **self.campos(arquivo))
        except TravaOcupada:
            servico.mudar(arquivo, Situacao.RECEBIDO, (Situacao.LENDO,))
            raise
        except (ArquivoRecusado, FalhaDoCad) as erro:
            # o que já se leu continua na página: pode ser só a camada que está errada
            self.falhar(arquivo, str(erro), leitura=arquivo.leitura)
        except Exception as erro:
            logger.error(
                "zoneamento: a leitura do arquivo %s falhou (%s)",
                arquivo.pk,
                type(erro).__name__,
            )
            self.falhar(
                arquivo,
                "O sistema não conseguiu ler este arquivo. Se for DWG, tente em DXF.",
            )
        return arquivo.situacao

    def campos(self, arquivo):
        return {campo: getattr(arquivo, campo) for campo in self.GRAVADOS}

    @classmethod
    def falhar(cls, arquivo, mensagem, **campos):
        ArquivoDeZoneamento.service.mudar(
            arquivo,
            Situacao.FALHOU,
            (Situacao.LENDO,),
            mensagem=mensagem[:500],
            **campos,
        )
