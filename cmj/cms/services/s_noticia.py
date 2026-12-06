"""O que a página de notícia tem em volta do conteúdo (docs/specs/cms/noticia.md,
CMS-NOT-011 a 024 e 031 a 035).

- ``ParlamentarLigado``, ``MateriaLigada``, ``NoticiaVizinha`` e ``NoticiaPronta``
  (Value Objects): os dados já prontos para o template.
- ``LigacoesDaPagina`` (Repository): os parlamentares e as matérias ligados à página,
  lidos dos apps do SAPL com consultas fixas.
- ``PrimeiraImagem`` (Repository): a imagem que representa cada página numa lista.
- ``VizinhasDaNoticia`` (Query Object): a anterior, a próxima e as relacionadas, entre
  as notícias que o usuário lê.
- ``MontadorDaNoticia`` (Builder): junta a página pronta, as ligações e as vizinhas.

Nada aqui recebe a requisição.
"""

from dataclasses import dataclass

from django.db.models import Exists, OuterRef
from django.urls import NoReverseMatch, reverse

from cmj.cms.models import Bloco, Caminho, ItemDeGaleria, Pagina, Secao
from cmj.cms.services.s_pagina_tela import MontadorDaPagina, PaginaPronta
from cmj.v8.services.s_avatar import FonteDoParlamentar


@dataclass(frozen=True)
class ParlamentarLigado:
    nome: str
    foto: str = ""
    url: str = ""


@dataclass(frozen=True)
class MateriaLigada:
    rotulo: str
    url: str = ""
    apresentada_em: object = None
    autoria: str = ""
    ementa: str = ""
    texto_original: str = ""


@dataclass(frozen=True)
class NoticiaVizinha:
    titulo: str
    url: str
    publicada_em: object = None
    imagem: str = ""


@dataclass(frozen=True)
class NoticiaPronta:
    """A página pronta e o que a tela mostra em volta dela. ``anterior`` e ``proxima``
    só existem na página do tipo notícia e na de vídeo; ``relacionadas``, só na de
    notícia; ``video``, só na de vídeo (docs/specs/cms/videos.md)."""

    pagina: PaginaPronta
    parlamentares: tuple = ()
    materias: tuple = ()
    anterior: NoticiaVizinha = None
    proxima: NoticiaVizinha = None
    relacionadas: tuple = ()
    video: object = None


class LigacoesDaPagina:
    """Do parlamentar sai só o nome parlamentar e a fotografia; da matéria, o que a
    tela pública dela já mostra. A página do parlamentar é a seção dele, quando o
    usuário a lê. A fotografia é a do avatar do v8: a variação recortada de 256 px
    (docs/specs/v8/avatar.md, V8-AVT-011)."""

    ROTA_DA_MATERIA = "sapl.materia:materialegislativa_detail"

    def __init__(self, avatar=None):
        self.avatar = avatar or FonteDoParlamentar()

    def parlamentares(self, pagina, usuario):
        return self.parlamentares_de([pagina.pk], usuario).get(pagina.pk, ())

    def parlamentares_de(self, paginas, usuario):
        """Por página, os parlamentares ligados, em ordem de nome. Duas consultas,
        qualquer que seja o número de páginas."""
        ligacoes = list(
            Pagina.parlamentares.through.objects.filter(pagina_id__in=paginas)
            .select_related("parlamentar")
            .only(
                "pagina_id",
                "parlamentar__nome_parlamentar",
                "parlamentar__fotografia",
            )
            .order_by("parlamentar__nome_parlamentar", "parlamentar_id")
        )
        if not ligacoes:
            return {}
        secoes = Secao.service.visiveis(
            usuario,
            Secao.objects.filter(
                parlamentar_id__in={ligacao.parlamentar_id for ligacao in ligacoes}
            ),
        )
        enderecos = {}
        for parlamentar_id, endereco in (
            Caminho.objects.filter(canonico=True, secao__in=secoes)
            .order_by("-id")
            .values_list("secao__parlamentar_id", "endereco")
        ):
            enderecos[parlamentar_id] = f"/{endereco}"
        prontos = {}
        for ligacao in ligacoes:
            parlamentar = ligacao.parlamentar
            prontos.setdefault(ligacao.pagina_id, []).append(
                ParlamentarLigado(
                    nome=parlamentar.nome_parlamentar,
                    foto=self.avatar.imagem(parlamentar),
                    url=enderecos.get(parlamentar.pk, ""),
                )
            )
        return {pagina_id: tuple(lista) for pagina_id, lista in prontos.items()}

    def materias(self, pagina):
        ligadas = list(
            pagina.materias.select_related("tipo")
            .prefetch_related("autores")
            .order_by("-data_apresentacao", "-id")
        )
        return tuple(
            MateriaLigada(
                rotulo=(
                    f"{materia.tipo.sigla} {materia.numero}/{materia.ano} - "
                    f"{materia.tipo.descricao}"
                ),
                url=self._url_da_materia(materia),
                apresentada_em=materia.data_apresentacao,
                autoria=", ".join(str(autor) for autor in materia.autores.all()),
                ementa=materia.ementa or "",
                texto_original=(
                    materia.texto_original.url if materia.texto_original else ""
                ),
            )
            for materia in ligadas
        )

    def _url_da_materia(self, materia):
        try:
            return reverse(self.ROTA_DA_MATERIA, kwargs={"pk": materia.pk})
        except NoReverseMatch:
            return ""


class PrimeiraImagem:
    """Repository: por página, o endereço da imagem que a representa numa lista. É a
    do primeiro bloco de imagem; sem ele, a primeira da primeira galeria, no endereço
    da citação. Uma consulta, e mais duas só quando alguma página fica sem imagem. O
    crédito vem nas mesmas consultas: o do bloco ou do item, ou o da mídia."""

    PAPEL_DA_CITACAO = MontadorDaPagina.PAPEL_DA_CITACAO

    def de(self, paginas, largura):
        return {
            pk: endereco
            for pk, (endereco, _credito) in self.com_credito(paginas, largura).items()
        }

    def com_credito(self, paginas, largura):
        """Por página, o endereço na largura pedida e o crédito da imagem
        (docs/specs/cms/capa-destaques.md, CMS-CAP-031)."""
        paginas = list(paginas)
        if not paginas:
            return {}
        imagens = {}
        for pagina_id, endereco, autor, credito in (
            Bloco.objects.filter(
                pagina_id__in=paginas,
                tipo=Bloco.Tipo.IMAGEM,
                midia__caminhos__canonico=True,
            )
            .order_by("pagina_id", "-ordem")
            .values_list(
                "pagina_id", "midia__caminhos__endereco", "autor", "midia__credito"
            )
        ):
            # ordem decrescente: fica a do primeiro bloco de imagem
            imagens[pagina_id] = (endereco, autor or credito)
        sem_imagem = [pk for pk in paginas if pk not in imagens]
        if sem_imagem:
            imagens.update(self._de_galeria(sem_imagem))
        return {
            pk: (f"/{endereco}.{largura}", credito)
            for pk, (endereco, credito) in imagens.items()
        }

    def _de_galeria(self, paginas):
        itens = {}
        for pagina_id, origem_id, midia_id, autor, credito in (
            ItemDeGaleria.objects.filter(bloco__pagina_id__in=paginas)
            .order_by("bloco__pagina_id", "-bloco__ordem", "-ordem")
            .values_list(
                "bloco__pagina_id", "origem_id", "midia_id", "autor", "midia__credito"
            )
        ):
            # ordem decrescente: fica o primeiro item da primeira galeria
            itens[pagina_id] = (origem_id, midia_id, autor or credito)
        if not itens:
            return {}
        da_citacao, da_midia = {}, {}
        for origem_papel, origem_id, midia_id, canonico, endereco in (
            Caminho.objects.filter(midia_id__in={m for _, m, _ in itens.values()})
            .order_by("id")
            .values_list(
                "origem_papel", "origem_id", "midia_id", "canonico", "endereco"
            )
        ):
            if origem_papel == self.PAPEL_DA_CITACAO:
                da_citacao[origem_id] = endereco
            elif canonico:
                da_midia[midia_id] = endereco
        achadas = {}
        for pagina_id, (origem_id, midia_id, credito) in itens.items():
            endereco = da_citacao.get(origem_id) or da_midia.get(midia_id)
            if endereco:
                achadas[pagina_id] = (endereco, credito)
        return achadas


class VizinhasDaNoticia:
    """A anterior e a próxima, da mesma seção, e até quatro relacionadas, de qualquer
    seção: sempre notícias que o usuário lê e que têm a marca de aparecer nas listagens,
    com algum dos parlamentares da notícia ou, quando ela não tem parlamentar, sem
    parlamentar. A própria notícia nunca entra."""

    RELACIONADAS = 4
    LARGURA_DA_IMAGEM = 512

    def __init__(self, imagens=None):
        self.imagens = imagens or PrimeiraImagem()

    def candidatas(self, pagina, usuario):
        ligacao = Pagina.parlamentares.through
        da_candidata = ligacao.objects.filter(pagina_id=OuterRef("pk"))
        parlamentares = list(
            ligacao.objects.filter(pagina_id=pagina.pk).values_list(
                "parlamentar_id", flat=True
            )
        )
        if parlamentares:
            criterio = Exists(da_candidata.filter(parlamentar_id__in=parlamentares))
        else:
            criterio = ~Exists(da_candidata)
        return (
            Pagina.service.visiveis(
                usuario,
                Pagina.objects.filter(tipo=Pagina.Tipo.NOTICIA, listar=True),
            )
            .filter(criterio)
            .exclude(pk=pagina.pk)
        )

    def de(self, pagina, usuario):
        """A anterior, a próxima e as relacionadas, já com o endereço e a imagem."""
        candidatas = self.candidatas(pagina, usuario)
        anterior = proxima = None
        if pagina.inicio is not None:
            da_secao = candidatas.filter(secao_id=pagina.secao_id)
            anterior = (
                da_secao.filter(inicio__lte=pagina.inicio)
                .order_by("-inicio", "-id")
                .first()
            )
            proxima = (
                da_secao.filter(inicio__gte=pagina.inicio)
                .order_by("inicio", "id")
                .first()
            )
        relacionadas = list(candidatas.order_by("-inicio", "-id")[: self.RELACIONADAS])
        prontas = self._prontas([p for p in (anterior, proxima) if p] + relacionadas)
        return (
            prontas.get(anterior.pk) if anterior else None,
            prontas.get(proxima.pk) if proxima else None,
            tuple(prontas[p.pk] for p in relacionadas if p.pk in prontas),
        )

    def _prontas(self, paginas):
        """Consultas fixas para todas: os endereços e a primeira imagem de cada uma. A
        página sem endereço canônico não é oferecida."""
        ids = [pagina.pk for pagina in paginas]
        if not ids:
            return {}
        enderecos = dict(
            Caminho.objects.filter(canonico=True, pagina_id__in=ids).values_list(
                "pagina_id", "endereco"
            )
        )
        imagens = self.imagens.de(ids, self.LARGURA_DA_IMAGEM)
        return {
            pagina.pk: NoticiaVizinha(
                titulo=pagina.titulo,
                url=f"/{enderecos[pagina.pk]}",
                publicada_em=pagina.inicio,
                imagem=imagens.get(pagina.pk, ""),
            )
            for pagina in paginas
            if pagina.pk in enderecos
        }


class MontadorDaNoticia:
    def __init__(self, da_pagina=None, ligacoes=None, vizinhas=None):
        self.da_pagina = da_pagina or MontadorDaPagina()
        self.ligacoes = ligacoes or LigacoesDaPagina()
        self.vizinhas = vizinhas or VizinhasDaNoticia()

    def montar(self, pagina, usuario):
        anterior = proxima = None
        relacionadas = ()
        if pagina.tipo == Pagina.Tipo.NOTICIA:
            anterior, proxima, relacionadas = self.vizinhas.de(pagina, usuario)
        return NoticiaPronta(
            pagina=self.da_pagina.montar(pagina, usuario, com_trilha=False),
            parlamentares=self.ligacoes.parlamentares(pagina, usuario),
            materias=self.ligacoes.materias(pagina),
            anterior=anterior,
            proxima=proxima,
            relacionadas=relacionadas,
        )
