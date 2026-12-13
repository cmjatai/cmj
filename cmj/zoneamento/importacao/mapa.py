"""O mapa publicado, do banco para a geometria (docs/specs/zoneamento/atualizacao.md,
ZON-ATU-024 e 025)."""

from cmj.zoneamento.importacao.comparacao import MapaPublicado, ZonaNoMapa
from cmj.zoneamento.models import DesenhoDaZona


class LeitorDoMapa:
    """Repository dos desenhos publicados, em UTM."""

    def __init__(self, geojson):
        self.geojson = geojson

    def desenhos(self):
        return {
            desenho.zona.slug: desenho
            for desenho in DesenhoDaZona.objects.filter(
                situacao=DesenhoDaZona.Situacao.PUBLICADO
            ).select_related("zona__tipo")
        }

    def mapa(self, desenhos=None):
        desenhos = self.desenhos() if desenhos is None else desenhos
        return MapaPublicado(
            [self.zona(desenho) for _, desenho in sorted(desenhos.items())]
        )

    def zona(self, desenho):
        zona = desenho.zona
        return ZonaNoMapa(
            chave=zona.slug,
            tipo=zona.tipo.sigla,
            geometria=self.geojson.para_utm(desenho.geometria),
            recortavel=zona.recortavel,
            pintada=self.parte(desenho.pintura),
            prevalece=self.parte(desenho.prevalece),
        )

    def parte(self, geojson):
        return None if geojson is None else self.geojson.para_utm(geojson)


class ZonasDaMudanca:
    """Quem perde área com uma mudança e quem pode recebê-la."""

    # em metros quadrados: menos que isto é encosto de divisa
    MINIMO = 100.0
    ENCOSTO = 1.0

    def __init__(self, mapa):
        self.mapa = mapa

    def atingidas(self, geometria, de=""):
        """Os hectares que cada zona perde, da maior para a menor: as que repartem a cidade e
        a desenhada por cima que mostra ali o tipo de antes (ZON-ATU-040)."""
        perdas = [
            (perde.intersection(geometria).area, zona.chave)
            for zona in self.mapa.zonas.values()
            for perde in [self.o_que_perde(zona, de)]
            if perde is not None and perde.intersects(geometria)
        ]
        return [
            {"zona": chave, "hectares": round(area / 10000, 2)}
            for area, chave in sorted(perdas, reverse=True)
            if area >= self.MINIMO
        ]

    @classmethod
    def o_que_perde(cls, zona, de):
        if zona.recortavel:
            return zona.geometria
        return zona.visivel if de and zona.tipo == de else None

    def sobrepostas(self, geometria, de=""):
        """As zonas desenhadas por cima que continuam ali, e se são elas que aparecem no mapa
        ou se só têm o contorno (ZON-ATU-025)."""
        achadas = []
        for chave, zona in self.mapa.zonas.items():
            if zona.recortavel or not zona.geometria.intersects(geometria):
                continue
            aparece = zona.visivel.intersection(geometria).area >= self.MINIMO
            if aparece and de and zona.tipo == de:
                # esta perde a área
                continue
            if zona.geometria.intersection(geometria).area >= self.MINIMO:
                achadas.append({"zona": chave, "aparece": aparece})
        return achadas

    def diverge(self, geometria, de):
        """O mapa mostra ali outro tipo, que não o do desenho anterior."""
        return any(
            self.mapa.zonas[perda["zona"]].tipo != de
            for perda in self.atingidas(geometria, de)
        ) or any(s["aparece"] for s in self.sobrepostas(geometria, de))

    def destinos(self, tipo, geometria):
        """As zonas do tipo que encostam na área, da maior divisa para a menor. Quando o
        tipo reparte a cidade, só as que repartem."""
        if not tipo:
            return []
        do_tipo = [zona for zona in self.mapa.zonas.values() if zona.tipo == tipo]
        repartem = [zona for zona in do_tipo if zona.recortavel]
        faixa = geometria.buffer(self.ENCOSTO)
        divisas = [
            (zona.geometria.intersection(faixa).area, zona.chave)
            for zona in repartem or do_tipo
            if zona.geometria.intersects(faixa)
        ]
        return [chave for _, chave in sorted(divisas, reverse=True)]
