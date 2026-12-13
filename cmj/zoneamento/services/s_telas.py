"""Dados da tela do mapa (docs/specs/zoneamento/tela.md)."""

import hashlib

from django.urls import reverse

from cmj.zoneamento.models import DesenhoDaZona, TipoDeZona, Zona
from cmj.zoneamento.services.s_lei import LeitorDaLei


class EnderecosDoMapa:
    """Os endereços que a tela usa: os do conjunto da troca de portal e o do texto da lei."""

    URLCONF = "cmj.v8.urls_raiz"

    @property
    def pagina(self):
        return reverse("zoneamento_mapa", urlconf=self.URLCONF)

    @property
    def desenhos(self):
        return reverse("zoneamento_json_desenhos", urlconf=self.URLCONF)

    @property
    def portal(self):
        return reverse("portal_inicio", urlconf=self.URLCONF)

    def dispositivo(self, item):
        texto = reverse("sapl.compilacao:ta_text", kwargs={"ta_id": item.ta_id})
        return f"{texto}#{item.dispositivo_id}"

    def para_a_ilha(self):
        return {
            "pagina": self.pagina,
            "desenhos": self.desenhos,
            "portal": self.portal,
        }


class ServicoDoMapa:
    """Monta as zonas que o usuário lê, com o texto vigente e a situação do desenho."""

    def __init__(self, leitor, enderecos):
        self.leitor = leitor
        self.enderecos = enderecos

    @classmethod
    def from_settings(cls):
        return cls(leitor=LeitorDaLei.from_settings(), enderecos=EnderecosDoMapa())

    def publicados(self, usuario):
        """Os desenhos publicados que o usuário lê, pelo contrato dos models
        (ZON-TEL-081)."""
        zonas = Zona.service.visiveis(usuario, Zona.objects.all())
        return DesenhoDaZona.service.visiveis(
            usuario,
            DesenhoDaZona.objects.filter(
                situacao=DesenhoDaZona.Situacao.PUBLICADO, zona__in=zonas
            ),
        ).order_by("zona__tipo__ordem", "zona__ordem")

    def pagina(self, usuario, pedida=""):
        """Os dados da página: os tipos com as zonas de cada um e a zona pedida no
        endereço, se existir."""
        desenhos = list(
            self.publicados(usuario)
            .defer("geometria", "pintura", "prevalece")
            .select_related("zona__tipo", "zona__dispositivo")
        )
        textos = self.leitor.das_zonas([desenho.zona for desenho in desenhos])
        zonas = [self.zona(desenho, textos[desenho.zona_id]) for desenho in desenhos]
        self.ordenar(zonas)
        slugs = {zona["slug"] for zona in zonas}
        return {
            "tipos": self.tipos(desenhos, zonas),
            "escolhida": pedida if pedida in slugs else "",
            "enderecos": self.enderecos.para_a_ilha(),
        }

    @classmethod
    def ordenar(cls, zonas):
        """A precedência de cada zona num ponto com mais de uma: a mesma ordem da pintura
        (ZON-TEL-011 e 013)."""
        for posicao, zona in enumerate(sorted(zonas, key=cls.peso, reverse=True)):
            zona["precedencia"] = posicao

    @classmethod
    def peso(cls, zona):
        return zona["desde"], zona["faixa"], -zona["hectares"]

    @classmethod
    def tipos(cls, desenhos, zonas):
        grupos = {}
        for desenho, zona in zip(desenhos, zonas):
            tipo = desenho.zona.tipo
            grupo = grupos.setdefault(
                tipo.pk,
                {
                    "sigla": tipo.sigla,
                    "nome": tipo.nome,
                    "cor": f"--cor-{tipo.cor}",
                    "outra_lei": tipo.grupo == TipoDeZona.Grupo.OUTRAS_LEIS,
                    "zonas": [],
                },
            )
            grupo["zonas"].append(zona)
        return list(grupos.values())

    def zona(self, desenho, texto):
        zona = desenho.zona
        return {
            "slug": zona.slug,
            "nome": zona.nome,
            "faixa": zona.faixa,
            "hectares": float(desenho.hectares),
            "conferencia": {
                "valor": desenho.conferencia,
                "rotulo": desenho.get_conferencia_display(),
            },
            "desatualizada": DesenhoDaZona.service.desatualizado(desenho, texto),
            "avisos": list(texto.avisos),
            "observacao": desenho.observacao,
            "trechos": list(texto.trechos),
            "itens": [self.item(item) for item in texto.itens],
            "desde": self.data(texto.redacao_mais_recente),
            "fonte": desenho.fonte,
            "leis": desenho.leis_aplicadas,
        }

    def item(self, item):
        return {
            "papel": item.papel,
            "rotulo": item.rotulo,
            "texto": item.texto,
            "redacao": item.redacao,
            "desde": self.data(item.desde),
            "endereco": self.enderecos.dispositivo(item),
        }

    @classmethod
    def data(cls, data):
        return data.isoformat() if data else ""

    def versao(self, usuario):
        """Identifica o conjunto de desenhos que o usuário lê: muda quando algum é publicado,
        trocado ou repintado (ZON-TEL-003)."""
        resumo = hashlib.sha256()
        for pk, modificado in self.publicados(usuario).values_list(
            "pk", "modificado_em"
        ):
            resumo.update(f"{pk}:{modificado.isoformat()};".encode())
        return resumo.hexdigest()[:32]

    def desenhos(self, usuario):
        """As geometrias, pelo endereço curto da zona. ``pintura`` só vem quando é
        diferente da geometria."""
        zonas = {}
        for slug, geometria, pintura in self.publicados(usuario).values_list(
            "zona__slug", "geometria", "pintura"
        ):
            zonas[slug] = {"geometria": geometria}
            if pintura is not None:
                zonas[slug]["pintura"] = pintura
        return {"zonas": zonas}
