"""Os trechos da lei que podem criar uma zona (docs/specs/zoneamento/atualizacao.md,
ZON-ATU-033 e 065). Só lê a compilação.

Este módulo não importa model: os serviços que os models declaram o usam.
"""

from django.apps import apps
from django.db.models import Q

from cmj.zoneamento.services.s_dados import DadosVersionados


class CatalogoDeTrechos:
    """Repository: os parágrafos vigentes dos artigos que criam zonas, como o Art. 5º, e os
    itens deles. Os artigos são os das zonas ligadas à lei e os dos dados do sistema: trocar
    o vínculo da única zona de uma lei não tira essa lei da lista."""

    def __init__(self, dados=None):
        self.dados = dados or DadosVersionados.from_settings()

    @property
    def dispositivos(self):
        return apps.get_model("compilacao", "Dispositivo").objects

    @property
    def em_uso(self):
        """As chaves dos que alguma zona já tem, até os de redação substituída."""
        zonas = apps.get_model("zoneamento", "Zona").objects
        return zonas.exclude(dispositivo=None).order_by().values("dispositivo")

    def vigentes(self):
        dos_dados = [zona["dispositivo"] for zona in self.dados.zonas]
        artigos = (
            self.dispositivos.filter(
                Q(pk__in=self.em_uso) | Q(pk__in=[pk for pk in dos_dados if pk]),
                rotulo__startswith="§",
            )
            .exclude(dispositivo_pai=None)
            .order_by()
            .values("dispositivo_pai")
        )
        abertos = self.dispositivos.filter(
            fim_vigencia=None, inconstitucionalidade=False
        )
        paragrafos = abertos.filter(dispositivo_pai__in=artigos).exclude(rotulo="")
        # o item vigente pode continuar preso ao parágrafo que foi substituído
        todos = self.dispositivos.filter(dispositivo_pai__in=artigos).order_by()
        itens = abertos.filter(dispositivo_pai__in=todos.values("pk"))
        return self.em_ordem(paragrafos | itens)

    def vigente(self, chave):
        return self.vigentes().filter(pk=chave).exists()

    def para_escolher(self, outros=None):
        """Os vigentes e ``outros``: o que uma zona já tem ou, sem dizer, todos os em
        uso."""
        outros = self.em_uso if outros is None else outros
        vigentes = self.vigentes().order_by().values("pk")
        return self.em_ordem(
            self.dispositivos.filter(Q(pk__in=vigentes) | Q(pk__in=outros))
        )

    def opcoes(self):
        return [
            {"chave": dispositivo.pk, "rotulo": self.rotulo(dispositivo)}
            for dispositivo in self.vigentes()
        ]

    @classmethod
    def em_ordem(cls, dispositivos):
        return dispositivos.select_related("ta", "dispositivo_pai").order_by(
            "ta__ano", "ta__numero", "ordem"
        )

    @classmethod
    def onde(cls, dispositivo):
        pai, lei = dispositivo.dispositivo_pai, dispositivo.ta
        rotulo = dispositivo.rotulo
        if pai is not None and pai.rotulo.startswith("§"):
            rotulo = f"{pai.rotulo}, item {rotulo}"
        return f"Lei {lei.numero}/{lei.ano}, {rotulo}"

    @classmethod
    def rotulo(cls, dispositivo):
        from cmj.zoneamento.services.s_lei import TextoPuro

        texto = TextoPuro.de(dispositivo.texto)
        resumo = texto if len(texto) <= 90 else f"{texto[:89]}…"
        if dispositivo.fim_vigencia is not None:
            # a leitura segue a substituição até a redação de hoje (ZON-DAD-020)
            resumo = "como está hoje"
        return f"{cls.onde(dispositivo)}: {resumo}"
