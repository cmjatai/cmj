"""O que a tela da página recebe (docs/specs/cms/pagina-institucional.md, CMS-PIN-040 a
044 e 055).

- ``ImagemDoBloco``, ``BlocoPronto`` e ``PaginaPronta`` (Value Objects): os dados já
  prontos para o template.
- ``TrilhaDasSecoes`` (Service): o Início, as seções acima e a página.
- ``LocalizadorDePagina`` (Service): a página de um caminho, para quem a lê, e o
  endereço em que ela é exibida.
- ``MontadorDaPagina`` (Builder): junta tudo com um número fixo de consultas.
"""

from dataclasses import dataclass, field, replace

from cmj.cms.models import (
    Bloco,
    Caminho,
    ItemDeGaleria,
    Pagina,
    Secao,
    VersaoDeMidia,
)
from cmj.cms.services.s_arquivo import NomeDoTipoDeArquivo
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_incorporacao import FormatoDeIncorporacao


@dataclass(frozen=True)
class ImagemDoBloco:
    src: str
    srcset: str
    alt: str
    original: str


@dataclass(frozen=True)
class ItemDeGaleriaPronto:
    """Uma imagem da grade: a miniatura, a imagem grande, o texto alternativo e a
    legenda."""

    miniatura: str
    grande: str
    alt: str = ""
    legenda: str = ""
    credito: str = ""


@dataclass(frozen=True)
class BlocoPronto:
    tipo: str
    largura: str
    titulo: str = ""
    texto: str = ""
    legenda: str = ""
    credito: str = ""
    alinhamento: str = ""
    imagem: ImagemDoBloco = None
    endereco: str = ""
    formato: str = ""
    tipo_de_arquivo: str = ""
    itens: tuple = ()
    papel: str = ""
    ancora: str = ""


@dataclass(frozen=True)
class PaginaPronta:
    titulo: str
    descricao: str
    resumo: str
    publicada_em: object
    alterada_em: object
    blocos: tuple = ()
    trilha: tuple = field(default_factory=tuple)
    autor: str = ""


class TrilhaDasSecoes:
    """Início, as seções acima, da raiz para a folha, e a página. A seção que o usuário
    não lê não entra, nem com o nome. Duas consultas, qualquer que seja a profundidade.
    """

    INICIO = ("Início", "/")

    def niveis(self, pagina, usuario):
        niveis = self._ate_a_secao(pagina.secao_id, usuario)
        if pagina.secao.capa_id == pagina.pk and len(niveis) > 1:
            # a capa é exibida no endereço da seção: a seção é o último nível
            return self._sem_link_no_ultimo(niveis)
        return [*niveis, (pagina.titulo, None)]

    def niveis_da_secao(self, secao, usuario):
        """A trilha da tela da própria seção: ela é o último nível, sem link
        (docs/specs/cms/listagem.md, CMS-LIS-025)."""
        niveis = self._ate_a_secao(secao.pk, usuario)
        if len(niveis) > 1:
            return self._sem_link_no_ultimo(niveis)
        return [*niveis, (str(secao), None)]

    def niveis_do_album(self, album, usuario):
        """A trilha da tela de um álbum do acervo: as seções acima que o usuário lê e
        o álbum, por último e sem link (docs/specs/cms/acervo.md, CMS-ACV-033)."""
        return [*self._ate_a_secao(album.secao_id, usuario), (album.titulo, None)]

    def _sem_link_no_ultimo(self, niveis):
        return [*niveis[:-1], (niveis[-1][0], None)]

    def _ate_a_secao(self, secao_id, usuario):
        secoes = {
            secao.pk: secao
            for secao in Secao.service.visiveis(usuario, Secao.objects.all()).only(
                "pai_id", "titulo", "rotulo"
            )
        }
        todas = dict(Secao.objects.values_list("pk", "pai_id"))
        cadeia, atual = [], secao_id
        while atual is not None and atual not in cadeia:
            cadeia.append(atual)
            atual = todas.get(atual)
        cadeia.reverse()
        enderecos = dict(
            Caminho.objects.filter(secao_id__in=cadeia, canonico=True).values_list(
                "secao_id", "endereco"
            )
        )
        niveis = [self.INICIO]
        for pk in cadeia:
            if pk in secoes:
                endereco = enderecos.get(pk)
                niveis.append((str(secoes[pk]), f"/{endereco}" if endereco else None))
        return niveis


class LocalizadorDePagina:
    """Acha a página de um caminho, o dela ou o da seção de que ela é capa, só entre as
    que o usuário lê (CMS-PIN-031, 032 e 051)."""

    def pagina_de(self, caminho, usuario):
        pk = caminho.pagina_id or (caminho.secao.capa_id if caminho.secao_id else None)
        if pk is None:
            return None
        return (
            Pagina.service.visiveis(usuario, Pagina.objects.filter(pk=pk))
            .select_related("secao")
            .first()
        )

    def endereco_de_exibicao(self, pagina):
        """O endereço da seção, quando a página é a capa dela, ou o canônico da página."""
        capa_da_secao = pagina.secao.capa_id == pagina.pk
        alvo = {"secao": pagina.secao_id} if capa_da_secao else {"pagina": pagina.pk}
        return (
            Caminho.objects.filter(canonico=True, **alvo)
            .values_list("endereco", flat=True)
            .first()
        )


class MontadorDaPagina:
    """Monta a página para o template. As larguras de imagem saem de uma lista fechada,
    e o endereço da imagem, do caminho gravado (CMS-PIN-042 e 054)."""

    LARGURAS = (512, 1024)
    TITULO_DE_ARQUIVO = "Arquivo"
    LARGURA_DA_MINIATURA = 256
    PAPEL_DA_CITACAO = "sigad.referenciaentredocumentos.slug"
    TAMANHO_DO_RESUMO = 300

    def __init__(
        self, politica=None, trilha=None, formatos=None, tipos_de_arquivo=None
    ):
        self.politica = politica or PoliticaDeHtml.from_settings()
        self.trilha = trilha or TrilhaDasSecoes()
        self.formatos = formatos or FormatoDeIncorporacao()
        self.tipos_de_arquivo = tipos_de_arquivo or NomeDoTipoDeArquivo()

    def montar(self, pagina, usuario, com_trilha=True):
        """``com_trilha`` falso deixa a trilha de fora: na tela, quem a pede é a porta
        de trilha do v8, e ela não é calculada duas vezes."""
        blocos = list(
            Bloco.service.visiveis(usuario, Bloco.objects.filter(pagina=pagina))
            .select_related("midia")
            .order_by("ordem")
        )
        enderecos = dict(
            Caminho.objects.filter(
                midia_id__in=[bloco.midia_id for bloco in blocos if bloco.midia_id],
                canonico=True,
            ).values_list("midia_id", "endereco")
        )
        tipos = self._tipos_de_conteudo(
            [b.midia_id for b in blocos if b.tipo == Bloco.Tipo.ARQUIVO]
        )
        itens = self._itens_de_galeria(
            [b.pk for b in blocos if b.tipo == Bloco.Tipo.GALERIA], usuario
        )
        return PaginaPronta(
            titulo=pagina.titulo,
            descricao=pagina.descricao,
            resumo=self.politica.texto(pagina.descricao)[: self.TAMANHO_DO_RESUMO],
            publicada_em=pagina.inicio,
            alterada_em=pagina.modified,
            autor=pagina.autor,
            blocos=tuple(
                pronto
                for bloco in blocos
                if (pronto := self.bloco(bloco, enderecos, tipos, itens)) is not None
            ),
            trilha=(tuple(self.trilha.niveis(pagina, usuario)) if com_trilha else ()),
        )

    def bloco(self, bloco, enderecos, tipos_de_conteudo=None, itens=None):
        """O bloco pronto, com o papel de origem dele, ou ``None`` quando não é
        exibido."""
        pronto = self._bloco(bloco, enderecos, tipos_de_conteudo, itens)
        if pronto is None or not bloco.origem_papel:
            return pronto
        return replace(pronto, papel=bloco.origem_papel)

    def _bloco(self, bloco, enderecos, tipos_de_conteudo=None, itens=None):
        tipos_de_conteudo = tipos_de_conteudo or {}
        if bloco.tipo == Bloco.Tipo.GALERIA:
            da_galeria = (itens or {}).get(bloco.pk, ())
            if not da_galeria:
                return None
            return BlocoPronto(
                tipo=bloco.tipo,
                largura=bloco.largura,
                titulo=bloco.titulo,
                legenda=bloco.descricao,
                itens=tuple(da_galeria),
                ancora=self.ancora_da_galeria(bloco.pk),
            )
        if bloco.tipo == Bloco.Tipo.TEXTO:
            return BlocoPronto(
                tipo=bloco.tipo,
                largura=bloco.largura,
                titulo=bloco.titulo,
                texto=bloco.texto,
            )
        if bloco.tipo == Bloco.Tipo.ARQUIVO:
            if bloco.midia_id not in enderecos:
                # sem endereço da mídia não há como abrir o arquivo
                return None
            return BlocoPronto(
                tipo=bloco.tipo,
                largura=bloco.largura,
                titulo=bloco.titulo or self.TITULO_DE_ARQUIVO,
                legenda=bloco.descricao,
                credito=bloco.autor,
                endereco=f"/{enderecos[bloco.midia_id]}",
                tipo_de_arquivo=self.tipos_de_arquivo.de(
                    tipos_de_conteudo.get(bloco.midia_id)
                ),
            )
        if bloco.tipo == Bloco.Tipo.INCORPORACAO:
            return BlocoPronto(
                tipo=bloco.tipo,
                largura=bloco.largura,
                titulo=bloco.titulo,
                legenda=bloco.descricao,
                endereco=bloco.endereco,
                formato=self.formatos.de(bloco.endereco),
            )
        if bloco.tipo == Bloco.Tipo.IMAGEM and bloco.midia_id in enderecos:
            return BlocoPronto(
                tipo=bloco.tipo,
                largura=bloco.largura,
                titulo=bloco.titulo,
                legenda=bloco.descricao,
                credito=bloco.autor or bloco.midia.credito,
                alinhamento=bloco.alinhamento,
                imagem=self.imagem(bloco, enderecos[bloco.midia_id]),
            )
        return None

    PREFIXO_DA_ANCORA = "galeria-"

    @classmethod
    def ancora_da_galeria(cls, bloco_id):
        """O ``id`` do bloco de galeria na página, para a lista de álbuns levar até
        ele (docs/specs/cms/albuns.md, CMS-ALB-022)."""
        return f"{cls.PREFIXO_DA_ANCORA}{bloco_id}"

    def _itens_de_galeria(self, galerias, usuario):
        """Por bloco de galeria, os itens prontos, na ordem. Duas consultas, qualquer
        que seja o número de galerias e de imagens, e só quando a página tem galeria.
        O endereço da imagem é o da citação ou, sem ele, o canônico da mídia; o item
        sem endereço não sai (docs/specs/cms/galeria.md, CMS-GAL-030, 032 e 042)."""
        if not galerias:
            return {}
        itens = list(
            ItemDeGaleria.service.visiveis(
                usuario, ItemDeGaleria.objects.filter(bloco_id__in=galerias)
            )
            .select_related("midia")
            .order_by("bloco_id", "ordem")
        )
        da_citacao, da_midia = {}, {}
        for origem_papel, origem_id, midia_id, canonico, endereco in (
            Caminho.objects.filter(midia_id__in={item.midia_id for item in itens})
            .order_by("id")
            .values_list(
                "origem_papel", "origem_id", "midia_id", "canonico", "endereco"
            )
        ):
            if origem_papel == self.PAPEL_DA_CITACAO:
                da_citacao[origem_id] = endereco
            elif canonico:
                da_midia[midia_id] = endereco
        prontos = {}
        for item in itens:
            endereco = da_citacao.get(item.origem_id) or da_midia.get(item.midia_id)
            if not endereco:
                continue
            titulo = item.titulo or item.midia.titulo
            prontos.setdefault(item.bloco_id, []).append(
                ItemDeGaleriaPronto(
                    miniatura=f"/{endereco}.{self.LARGURA_DA_MINIATURA}",
                    grande=f"/{endereco}.{self.LARGURAS[-1]}",
                    alt=titulo,
                    legenda=titulo,
                    credito=item.autor or item.midia.credito,
                )
            )
        return prontos

    def _tipos_de_conteudo(self, midias):
        """Por mídia, o tipo de conteúdo da versão em uso, que é a mais recente. Uma
        consulta, e só quando a página tem bloco de arquivo."""
        if not midias:
            return {}
        return dict(
            VersaoDeMidia.objects.filter(midia_id__in=midias)
            .order_by("id")
            .values_list("midia_id", "tipo_conteudo")
        )

    def imagem(self, bloco, endereco):
        maior = self.LARGURAS[-1]
        return ImagemDoBloco(
            src=f"/{endereco}.{maior}",
            srcset=", ".join(f"/{endereco}.{w} {w}w" for w in self.LARGURAS),
            alt=bloco.titulo
            or self.politica.texto(bloco.descricao)
            or bloco.midia.titulo,
            original=f"/{endereco}",
        )
