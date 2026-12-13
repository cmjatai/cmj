"""Leitura do texto vigente das zonas na compilação (docs/specs/zoneamento/dados.md,
ZON-DAD-020 a 026). Só lê: nada aqui grava na compilação (ZON-ROT-022)."""

import hashlib
import html
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from django.utils.html import strip_tags

from sapl.compilacao.models import Dispositivo


class TextoPuro:
    """Tira o HTML guardado na compilação e normaliza os espaços (ZON-DAD-025)."""

    QUEBRA = re.compile(r"<\s*(br|/p|/div|/li|/tr)\b[^>]*>", re.I)
    ESPACOS = re.compile(r"\s+")

    @classmethod
    def de(cls, texto):
        texto = cls.QUEBRA.sub(" ", texto or "")
        # a compilação guarda entidades dentro e fora das marcas: tira, traduz e tira de novo
        texto = strip_tags(html.unescape(strip_tags(texto)))
        return cls.ESPACOS.sub(" ", texto).strip()


class TrechoCitado:
    """Acha no texto as frases que citam uma via ou área: é o que a ficha de uma faixa mostra
    (ZON-DAD-010)."""

    # fim de frase que não é abreviação: "Av.", "Dep.", "J. O. França"
    FRASES = re.compile(
        r"(?<=[.;])"
        + "".join(
            rf"(?<!\b{sigla}\.)"
            for sigla in (
                "Av",
                "Al",
                "Dr",
                "Dep",
                "Prof",
                "Pres",
                "Cel",
                "Eng",
                "[A-Z]",
            )
        )
        + r"\s+(?=[^\W\d_]|∙)|(?=\bObs\b)|(?=\bExcluindo\b)|(?=∙)"
    )

    @classmethod
    def chave(cls, texto):
        sem_acento = unicodedata.normalize("NFKD", texto.casefold())
        sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
        return re.sub(r"\W+", " ", sem_acento).strip()

    @classmethod
    def em(cls, texto, citacao):
        procurado = cls.chave(citacao)
        return tuple(
            frase.strip(" ∙")
            for frase in cls.FRASES.split(texto)
            if frase and procurado in cls.chave(frase)
        )


@dataclass(frozen=True)
class ItemDaZona:
    """Um trecho vigente do texto da zona, com a lei que lhe deu a redação
    (ZON-DAD-024). ``redacao`` vazia é a redação original."""

    papel: str
    rotulo: str
    texto: str
    desde: date
    redacao: str = ""
    dispositivo_id: int | None = None
    ta_id: int | None = None


@dataclass(frozen=True)
class TextoDaZona:
    """O texto vigente de uma zona (Value Object)."""

    titulo: str
    itens: tuple
    avisos: tuple = ()
    trechos: tuple = ()

    CONCEITUACAO = "conceituacao"
    MEMORIAL = "memorial"
    COMPLEMENTO = "complemento"

    def do_papel(self, papel):
        return tuple(item for item in self.itens if item.papel == papel)

    @property
    def conceituacao(self):
        return self.do_papel(self.CONCEITUACAO)

    @property
    def memorial(self):
        return self.do_papel(self.MEMORIAL)

    @property
    def complementos(self):
        return self.do_papel(self.COMPLEMENTO)

    @property
    def redacao_mais_recente(self):
        """A data que decide qual zona pinta por cima numa sobreposição (ZON-DAD-009)."""
        return max((item.desde for item in self.itens), default=None)

    @property
    def impressao_digital(self):
        """Resumo do texto vigente, insensível a HTML, espaços e maiúsculas
        (ZON-DAD-026)."""
        texto = "\n".join(
            f"{item.papel}:{item.texto.casefold()}" for item in self.itens
        )
        return hashlib.sha256(texto.encode()).hexdigest()


class SeparadorDePapeis:
    """Diz se um texto é conceituação, memorial ou complemento pelo começo dele, e separa o
    parágrafo que traz tudo num texto só (ZON-DAD-022)."""

    CONCEITUACAO = re.compile(r"^\W*(?:\d\s*[-–.)]?\s*)?conceitua[çc][ãa]o\b", re.I)
    MEMORIAL = re.compile(r"^\W*(?:\d\s*[-–.)]?\s*)?memorial\b", re.I)
    JUNTOS = re.compile(
        r"(?=\b1\s*[-–]?\s*Conceituação\b)|(?=\b2\s*[-–]?\s*Memorial Descritivo\b)"
    )

    def papel(self, texto):
        if self.CONCEITUACAO.match(texto):
            return TextoDaZona.CONCEITUACAO
        if self.MEMORIAL.match(texto):
            return TextoDaZona.MEMORIAL
        return TextoDaZona.COMPLEMENTO

    def separar(self, texto):
        """O título e as partes ``(papel, texto)`` de um parágrafo inteiro."""
        partes = [parte.strip(" ;,") for parte in self.JUNTOS.split(texto)]
        titulo, *itens = partes
        return titulo, [(self.papel(item), item) for item in itens if item]


class DispositivosDoBanco:
    """Repository dos dispositivos, uma consulta por pedido: serve a uma zona só."""

    RELACIONADOS = ("ta", "ta_publicado")

    def seguinte(self, dispositivo):
        return dispositivo.dispositivo_subsequente

    def filhos(self, dispositivo):
        return list(
            Dispositivo.objects.filter(dispositivo_pai=dispositivo)
            .select_related(*self.RELACIONADOS)
            .order_by("ordem")
        )


class DispositivosEmLote(DispositivosDoBanco):
    """O mesmo repositório, com tudo lido de uma vez: o número de consultas não cresce com o
    de zonas (docs/specs/zoneamento/tela.md, ZON-TEL-004)."""

    def __init__(self, dispositivos):
        self.por_pk = {}
        self.por_pai = defaultdict(list)
        pedidos = {d.pk for d in dispositivos}
        leis = {d.ta_id for d in dispositivos}
        for dispositivo in (
            Dispositivo.objects.filter(pk__in=self.necessarios(pedidos, leis))
            .select_related(*self.RELACIONADOS)
            # o nome da norma sai do registro ligado ao texto articulado
            .prefetch_related("ta_publicado__content_object__tipo")
            .order_by("ordem")
        ):
            self.por_pk[dispositivo.pk] = dispositivo
            self.por_pai[dispositivo.dispositivo_pai_id].append(dispositivo)

    @classmethod
    def necessarios(cls, pedidos, leis):
        """Os pedidos, os que os substituíram e os filhos de todos eles."""
        relacoes = Dispositivo.objects.filter(ta_id__in=leis).values_list(
            "pk", "dispositivo_pai_id", "dispositivo_subsequente_id"
        )
        seguintes, filhos = {}, defaultdict(list)
        for pk, pai, seguinte in relacoes:
            seguintes[pk] = seguinte
            filhos[pai].append(pk)
        cadeia, fila = set(), list(pedidos)
        while fila:
            pk = fila.pop()
            if pk is not None and pk not in cadeia:
                cadeia.add(pk)
                fila.append(seguintes.get(pk))
        return cadeia | {filho for pk in cadeia for filho in filhos[pk]}

    def obter(self, pk):
        return self.por_pk[pk]

    def seguinte(self, dispositivo):
        return self.por_pk.get(dispositivo.dispositivo_subsequente_id)

    def filhos(self, dispositivo):
        return self.por_pai[dispositivo.pk]


class LeitorDaLei:
    """Do dispositivo da zona ao texto que vale hoje. Só lê."""

    SEM_TEXTO = TextoDaZona(
        titulo="", itens=(), avisos=("Sem parágrafo da lei que a descreva.",)
    )

    def __init__(self, separador, dispositivos=None):
        self.separador = separador
        self.dispositivos = dispositivos or DispositivosDoBanco()

    @classmethod
    def from_settings(cls):
        return cls(separador=SeparadorDePapeis())

    def da_zona(self, zona):
        """O texto vigente de uma zona, que pode não ter dispositivo (ZON-DAD-054)."""
        if zona.dispositivo is None:
            return self.SEM_TEXTO
        return self.ler(zona.dispositivo, zona.citacao)

    def das_zonas(self, zonas):
        """O texto de cada zona, pela chave dela, com as leituras em lote."""
        com_texto = [zona.dispositivo for zona in zonas if zona.dispositivo_id]
        lote = DispositivosEmLote(com_texto)
        leitor = type(self)(self.separador, lote)
        return {
            zona.pk: (
                leitor.ler(lote.obter(zona.dispositivo_id), zona.citacao)
                if zona.dispositivo_id
                else self.SEM_TEXTO
            )
            for zona in zonas
        }

    def ler(self, dispositivo, citacao=""):
        """O ``TextoDaZona`` do dispositivo, que pode ser um parágrafo, com os itens dele, ou
        um item só. Com ``citacao``, traz também as frases vigentes que a citam."""
        atual = self.atual(dispositivo)
        filhos = self.dispositivos.filhos(atual)
        if filhos:
            titulo = TextoPuro.de(atual.texto)
            itens = [self.item(filho) for filho in filhos if self.aberto(filho)]
            avisos = self.avisos(itens, filhos)
        elif self.aberto(atual):
            titulo, partes = self.separador.separar(TextoPuro.de(atual.texto))
            itens = [self.item(atual, papel, texto) for papel, texto in partes]
            if not itens:
                # parágrafo sem marca nenhuma: o texto inteiro é o memorial
                titulo, itens = "", [self.item(atual, TextoDaZona.MEMORIAL)]
            avisos = []
        else:
            titulo, itens = TextoPuro.de(atual.texto), []
            avisos = self.avisos([], [atual])
        trechos = [t for i in itens for t in TrechoCitado.em(i.texto, citacao)]
        if not citacao:
            trechos = []
        elif not trechos:
            avisos = [*avisos, f"O texto vigente não cita {citacao}."]
        return TextoDaZona(
            titulo=titulo,
            itens=tuple(itens),
            avisos=tuple(avisos),
            trechos=tuple(trechos),
        )

    def atual(self, dispositivo):
        """Segue a cadeia de substituição até o fim (ZON-DAD-020)."""
        vistos = set()
        seguinte = dispositivo
        while seguinte is not None and seguinte.pk not in vistos:
            dispositivo = seguinte
            vistos.add(dispositivo.pk)
            seguinte = self.dispositivos.seguinte(dispositivo)
        return dispositivo

    @classmethod
    def aberto(cls, dispositivo):
        """Só vale a redação sem fim de vigência e sem marca de inconstitucionalidade
        (ZON-DAD-021)."""
        return (
            dispositivo.fim_vigencia is None and not dispositivo.inconstitucionalidade
        )

    def item(self, dispositivo, papel=None, texto=None):
        texto = texto or TextoPuro.de(dispositivo.texto)
        publicado = dispositivo.ta_publicado
        return ItemDaZona(
            papel=papel or self.separador.papel(texto),
            rotulo=dispositivo.rotulo,
            texto=texto,
            desde=dispositivo.inicio_vigencia,
            redacao=str(publicado) if publicado else "",
            dispositivo_id=dispositivo.pk,
            ta_id=dispositivo.ta_id,
        )

    def avisos(self, itens, candidatos):
        """O aviso de zona sem memorial vigente, com a norma que a deixou assim
        (ZON-DAD-023)."""
        if any(item.papel == TextoDaZona.MEMORIAL for item in itens):
            return []
        memoriais = [
            d
            for d in candidatos
            if self.separador.papel(TextoPuro.de(d.texto)) == TextoDaZona.MEMORIAL
        ]
        if not memoriais:
            return ["Sem memorial vigente."]
        ultimo = memoriais[-1]
        norma = str(ultimo.ta_publicado or ultimo.ta)
        if ultimo.inconstitucionalidade:
            motivo = f"a última redação, da {norma}, foi declarada inconstitucional"
        else:
            motivo = f"a última redação, da {norma}, não está mais em vigor"
        return [f"Sem memorial vigente: {motivo}."]
