"""Transformação da origem em projeções (docs/specs/cms/migrador.md, CMS-MIG-050 a 094).

- ``Acertos`` (Specification): as mudanças de dado decididas pelo responsável.
- ``Relator`` (Collecting Parameter): contagens e divergências de uma execução.
- ``SecoesDasPaginas`` (Strategy): a seção de cada página, pela classe dela.
- ``TransformadorDeSecoes`` e ``TransformadorDePagina`` (Strategy): geram as projeções.
"""

import json
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import urlsplit

from django.utils.html import urlize

from cmj.cms.migrador.destaques import TransformadorDeDestaques
from cmj.cms.migrador.navegacao import TransformadorDeNavegacoes
from cmj.cms.migrador.origem import LeitorDaOrigem
from cmj.cms.migrador.projecao import (
    ProjecaoDeAcervo,
    ProjecaoDeAlbum,
    ProjecaoDeBloco,
    ProjecaoDeItemDeGaleria,
    ProjecaoDeMidia,
    ProjecaoDePagina,
    ProjecaoDeRegra,
    ProjecaoDeSecao,
    ProjecaoDeVersao,
)
from cmj.cms.services.s_enderecos import EnderecosDoCms
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_incorporacao import EnderecosDeIncorporacao
from cmj.cms.services.s_leitura import PRIVADA, PUBLICA, RESTRITA, VisibilidadeEfetiva
from cmj.cms.services.s_navegacao import AlvosDeAtalho
from cmj.sigad.models import Documento
from sapl.base.templatetags.common_tags import markdown


class Acertos:
    """Acertos de dado decididos (docs/specs/cms/servicos.md, D2): as seções que só
    agrupam conteúdo público migram como públicas. A da rádio só guarda a página da
    rádio, que é pública (docs/specs/cms/audios.md, CMS-AUD-003)."""

    SECOES_PUBLICAS = frozenset(
        {
            "galerias",
            "old",
            "old/sessoes",
            "old/sessoes/sessoes-plenarias",
            "radio-cmj",
        }
    )

    # o tema de cada subsite, da lista fechada da seção (docs/specs/cms/subsite.md, D1)
    TEMAS_DE_SUBSITE = {
        "institucional/egel": "egel",
        "institucional/procuradoria-da-mulher": "procuradoria-da-mulher",
    }
    TEMA_PADRAO = "padrao"

    # a seção que espelha o canal de vídeos: só as páginas de vídeo dela apontam o
    # registro do vídeo (docs/specs/cms/videos.md, CMS-VID-002)
    SECOES_DO_CANAL = frozenset({"galerias/videos"})

    def secao_publica(self, endereco):
        return endereco in self.SECOES_PUBLICAS

    def secao_do_canal(self, endereco):
        return endereco in self.SECOES_DO_CANAL

    def tema_de_subsite(self, endereco):
        return self.TEMAS_DE_SUBSITE.get(endereco, self.TEMA_PADRAO)

    def tem_tema_proprio(self, endereco):
        return endereco in self.TEMAS_DE_SUBSITE


@dataclass(frozen=True)
class Divergencia:
    tipo: str
    origem_papel: str
    origem_id: int
    frase: str
    raiz_papel: str = ""
    raiz_id: int = None


class Relator:
    """Recolhe as contagens e as divergências. Leva só tipo e id: nenhum nome, e-mail
    ou trecho de conteúdo (CMS-MIG-124).

    Guarda também a raiz examinada de cada divergência, a seção ou a página que a
    execução transformou: é por ela que o diário sabe quais divergências refazer
    (docs/specs/cms/operacao-migrador.md, CMS-OPE-051)."""

    def __init__(self):
        self.contagens = Counter()
        self.divergencias = []
        self.examinadas = set()
        self.papeis_inteiros = set()
        self._raiz = None

    def contar(self, chave, quantidade=1):
        self.contagens[chave] += quantidade

    @contextmanager
    def examinando(self, papel, origem_id):
        """As divergências vistas aqui dentro são da raiz ``(papel, origem_id)``."""
        anterior, self._raiz = self._raiz, (papel, origem_id)
        self.examinadas.add(self._raiz)
        try:
            yield
        finally:
            self._raiz = anterior

    def examinar_papel(self, papel):
        """Todas as raízes do papel foram examinadas nesta execução."""
        self.papeis_inteiros.add(papel)

    def divergir(self, tipo, origem_papel, origem_id, frase):
        """Divergência da raiz em exame ou, fora de um exame, do próprio registro."""
        raiz_papel, raiz_id = self._raiz or (origem_papel, origem_id)
        self.divergencias.append(
            Divergencia(tipo, origem_papel, origem_id, frase, raiz_papel, raiz_id)
        )

    def divergir_geral(self, tipo, origem_papel, origem_id, frase):
        """Divergência que não é de uma raiz: recalculada por inteiro a cada execução
        sem recorte."""
        self.divergencias.append(Divergencia(tipo, origem_papel, origem_id, frase))


class SecoesDasPaginas:
    """Strategy: a seção de uma página, pela classe dela. É a classe mais próxima, ela
    ou acima, que vira seção; para a classe de redirecionamento sem seção acima, é a
    seção a que ela redireciona. Diz também se a classe é a do espelho do canal de
    vídeos (docs/specs/cms/videos.md, CMS-VID-002 e 005)."""

    def __init__(self, secao_de, de_destino=None, do_canal=()):
        self.secao_de = secao_de
        self.de_destino = de_destino or {}
        self.do_canal = frozenset(do_canal)

    def de(self, classe_id):
        return self.secao_de.get(classe_id) or self.de_destino.get(classe_id)

    def e_do_canal(self, classe_id):
        return classe_id in self.do_canal


class TransformadorDeSecoes:
    """Das classes do sigad para as seções, do pai para a filha, já com a visibilidade
    efetiva (CMS-MIG-050, 053 e 054)."""

    PAPEL = "sigad.classe"
    APRESENTACOES = {
        1: "lista",
        2: "galerias",
        3: "parlamentares",
        4: "parlamentar",
        5: "acervo",
        6: "audios",
        7: "videos",
        99: "pagina_unica",
        500: "subsite",
        501: "subsite",
        998: "transparencia",
        999: "mapa",
    }
    TIPOS_PADRAO = {
        0: "noticia",
        5: "pagina",
        20: "galeria",
        30: "audio",
        40: "video",
    }
    VISIBILIDADES = {0: PUBLICA, 1: RESTRITA}
    MARCA_DE_VAZIO = "__"

    def __init__(self, politica, acertos, enderecos, efetiva, relator, alvos=None):
        self.alvos = alvos or AlvosDeAtalho.from_settings()
        self.politica = politica
        self.acertos = acertos
        self.enderecos = enderecos
        self.efetiva = efetiva
        self.relator = relator

    def vira_secao(self, classe):
        return classe.perfil not in LeitorDaOrigem.PERFIS_DE_REDIRECIONAMENTO and not (
            classe.titulo or ""
        ).startswith("__")

    def secao_de(self, classes):
        """Para cada classe, o id da classe mais próxima, ela ou acima, que vira seção."""
        por_id = {classe.id: classe for classe in classes}
        achada = {}
        for classe in classes:
            atual, vistos = classe, set()
            while atual is not None and atual.id not in vistos:
                if self.vira_secao(atual):
                    break
                vistos.add(atual.id)
                atual = por_id.get(atual.parent_id)
            achada[classe.id] = atual.id if atual is not None else None
        return achada

    def projetar(self, classes):
        por_id = {classe.id: classe for classe in classes}
        secao_de = self.secao_de(classes)
        prontas = {}

        def pronta(classe_id):
            if classe_id in prontas:
                return prontas[classe_id]
            classe = por_id[classe_id]
            pai_id = secao_de.get(classe.parent_id) if classe.parent_id else None
            efetiva_do_pai = pronta(pai_id).visibilidade_efetiva if pai_id else PUBLICA
            visibilidade = self.visibilidade(classe)
            prontas[classe_id] = ProjecaoDeSecao(
                origem_id=classe.id,
                pai_origem_id=pai_id,
                titulo=self.politica.texto(classe.titulo)[:250],
                rotulo=self.politica.texto(classe.apelido)[:250],
                subtitulo=self.politica.texto(classe.subtitle)[:250],
                descricao=self.politica.html(classe.descricao),
                ordem=classe.codigo or 0,
                visibilidade=visibilidade,
                visibilidade_efetiva=self.efetiva.da_secao(
                    visibilidade, efetiva_do_pai
                ),
                apresentacao=self.APRESENTACOES.get(classe.template_classe, "lista"),
                tipo_padrao=self.TIPOS_PADRAO.get(classe.tipo_doc_padrao, ""),
                tema=(
                    self.acertos.tema_de_subsite(classe.slug)
                    if classe.template_classe in (500, 501)
                    else ""
                ),
                destino=self.destino(classe),
                parlamentar_id=classe.parlamentar_id,
                endereco=self.endereco(classe),
                owner_id=classe.owner_id,
                created=classe.created,
            )
            return prontas[classe_id]

        # pai antes da filha: a ordem de criação segue a profundidade
        ordenadas = []
        for classe in sorted(classes, key=lambda c: (len(c.slug.split("/")), c.id)):
            if self.vira_secao(classe):
                ordenadas.append(pronta(classe.id))
        if any((classe.metadata or {}).get("styles") for classe in classes):
            for classe in classes:
                if (
                    (classe.metadata or {}).get("styles")
                    and self.vira_secao(classe)
                    and not self.acertos.tem_tema_proprio(classe.slug)
                ):
                    self.relator.divergir(
                        "estilo_livre_nao_copiado",
                        self.PAPEL,
                        classe.id,
                        "A seção de subsite migra com o tema padrão.",
                    )
        return ordenadas, secao_de

    def secoes_das_paginas(self, classes, secao_de):
        """A seção de cada página. A classe de redirecionamento sem seção acima leva
        as páginas dela para a seção de destino, quando o destino é o endereço de uma
        classe que vira seção (docs/specs/cms/videos.md, CMS-VID-005)."""
        por_endereco = {
            (classe.slug or "").lower(): classe.id
            for classe in classes
            if secao_de.get(classe.id) == classe.id
        }
        de_destino = {}
        for classe in classes:
            if secao_de.get(classe.id) is not None:
                continue
            if classe.perfil not in LeitorDaOrigem.PERFIS_DE_REDIRECIONAMENTO:
                continue
            caminho = self.alvos.classificar(classe.url_redirect).caminho
            endereco = urlsplit(caminho or "").path.strip("/").lower()
            if endereco in por_endereco:
                de_destino[classe.id] = por_endereco[endereco]
        return SecoesDasPaginas(
            secao_de,
            de_destino,
            {
                classe.id
                for classe in classes
                if self.acertos.secao_do_canal(classe.slug or "")
            },
        )

    def destino(self, classe):
        """Para onde o endereço da classe leva hoje, já conferido: caminho do portal
        ou endereço externo. O que não é nem um nem outro não é copiado
        (docs/specs/cms/listagem.md, CMS-LIS-002)."""
        escrito = (classe.url_redirect or "").strip()
        if not escrito or escrito.startswith(self.MARCA_DE_VAZIO):
            return ""
        alvo = self.alvos.classificar(escrito)
        return alvo.caminho or alvo.externo

    def visibilidade(self, classe):
        if self.acertos.secao_publica(classe.slug):
            return PUBLICA
        if classe.visibilidade in self.VISIBILIDADES:
            return self.VISIBILIDADES[classe.visibilidade]
        self.relator.divergir(
            "secao_privada",
            self.PAPEL,
            classe.id,
            "Classe privada migra como seção restrita.",
        )
        return RESTRITA

    def endereco(self, classe):
        motivo = self.enderecos.motivo_da_recusa(classe.slug or "")
        if motivo:
            self.relator.divergir("endereco_recusado", self.PAPEL, classe.id, motivo)
            return ""
        return classe.slug


class TransformadorDePagina:
    """De um agregado de página do sigad para a projeção da página, com os blocos, as
    mídias e os endereços (CMS-MIG-060 a 094)."""

    PAPEL = "sigad.documento"
    TIPOS = {
        Documento.TD_DOC: "pagina",
        Documento.TD_NEWS: "noticia",
        Documento.TD_GALERIA_PUBLICA: "galeria",
        Documento.TD_VIDEO_NEWS: "video",
        Documento.TD_AUDIO_NEWS: "audio",
    }
    VISIBILIDADES = {0: PUBLICA, 1: RESTRITA, 99: PRIVADA}
    ALINHAMENTOS = {
        Documento.ALINHAMENTO_LEFT: "esquerda",
        Documento.ALINHAMENTO_JUSTIFY: "justificado",
        Documento.ALINHAMENTO_RIGHT: "direita",
        Documento.ALINHAMENTO_CENTER: "centro",
        Documento.ALINHAMENTO_EXPAND: "expandido",
    }
    PALAVRA_DE_MARKDOWN = "markdown"
    PARTES_DE_INCORPORACAO = (Documento.TPD_VIDEO, Documento.TPD_AUDIO)
    PAPEL_DE_REFERENCIA = "sigad.referenciaentredocumentos"

    def __init__(self, politica, enderecos, relator, incorporacoes=None):
        self.politica = politica
        self.enderecos = enderecos
        self.relator = relator
        self.incorporacoes = incorporacoes or EnderecosDeIncorporacao()

    def projetar(self, agregado, secao_de, secoes=None):
        """``secoes`` diz a seção da página; sem ela, vale só ``secao_de``."""
        raiz = agregado.raiz
        self._secao_de = secao_de
        secoes = secoes or SecoesDasPaginas(secao_de)
        return ProjecaoDePagina(
            origem_id=raiz.id,
            secao_origem_id=secoes.de(raiz.classe_id),
            tipo=self.TIPOS[raiz.tipo],
            titulo=self.politica.texto(raiz.titulo)[:250],
            descricao=self.html(raiz.descricao),
            autor=self.politica.texto(raiz.autor)[:250],
            visibilidade=self.VISIBILIDADES[raiz.visibilidade],
            inicio=raiz.public_date,
            fim=raiz.public_end_date,
            listar=bool(raiz.listar),
            envio=json.dumps((raiz.metadata or {}).get("send") or {}, sort_keys=True),
            owner_id=raiz.owner_id,
            created=raiz.created,
            endereco=self.endereco(self.PAPEL, raiz),
            blocos=tuple(self.blocos(agregado)),
            parlamentares=tuple(agregado.parlamentares),
            materias=tuple(agregado.materias),
            secoes_relacionadas=tuple(
                sorted(
                    {
                        secao_de[classe]
                        for classe in agregado.classes_relacionadas
                        if secao_de.get(classe)
                    }
                )
            ),
            apelido=self.apelido(raiz),
            video_id=self.video(agregado, secoes),
        )

    def video(self, agregado, secoes):
        """O registro do vídeo que a página aponta: só o da página de vídeo do espelho
        do canal, achado pelo vínculo de vídeo do documento ou, sem ele, pelo da
        primeira parte que o tem. A página de vídeo de outra seção não aponta registro,
        mesmo com vínculo (docs/specs/cms/videos.md, CMS-VID-002)."""
        raiz = agregado.raiz
        if raiz.tipo != Documento.TD_VIDEO_NEWS or not secoes.e_do_canal(
            raiz.classe_id
        ):
            return None
        vinculo = agregado.videos.get(raiz.id) or next(
            (agregado.videos[parte] for parte in sorted(agregado.videos)), None
        )
        return vinculo[0] if vinculo else None

    def com_secoes(self, secao_de):
        """Diz a seção de cada classe a quem projeta fora de uma página, como o
        transformador de álbum."""
        self._secao_de = secao_de
        return self

    def blocos(self, agregado):
        ordem = 0
        if (agregado.raiz.texto or "").strip():
            ordem += 1
            yield ProjecaoDeBloco(
                origem_papel=f"{self.PAPEL}.texto",
                origem_id=agregado.raiz.id,
                ordem=ordem,
                tipo="texto",
                largura="normal",
                texto=self.texto_da_raiz(agregado.raiz.texto),
            )
        for conteiner in sorted(agregado.conteineres, key=lambda c: (c.ordem, c.id)):
            largura = (
                "estendida"
                if conteiner.tipo == Documento.TPD_CONTAINER_EXTENDIDO
                else "normal"
            )
            titulo_do_conteiner = self.politica.texto(conteiner.titulo)[:250]
            partes = sorted(
                agregado.partes.get(conteiner.id, []), key=lambda p: (p.ordem, p.id)
            )
            if len({parte.ordem for parte in partes}) < len(partes):
                # no portal atual a ordem entre partes de mesma ordem não é definida
                self.relator.divergir(
                    "ordem_repetida",
                    self.PAPEL,
                    conteiner.id,
                    "Partes do contêiner têm a mesma ordem; ficam na ordem de criação.",
                )
            projetados = [
                bloco
                for parte in partes
                if (bloco := self.bloco(parte, largura, agregado)) is not None
            ]
            if titulo_do_conteiner:
                projetados = self.com_titulo_do_conteiner(
                    conteiner, titulo_do_conteiner, projetados, largura
                )
            for bloco in projetados:
                ordem += 1
                yield self.na_ordem(bloco, ordem)

    def com_titulo_do_conteiner(self, conteiner, titulo, blocos, largura):
        """O título do contêiner passa ao primeiro bloco dele, se esse bloco não tiver
        título. Senão vira um bloco só de título, antes dos demais (CMS-MIG-065)."""
        if blocos and not blocos[0].titulo:
            primeiro = blocos[0]
            campos = {**primeiro.__dict__, "titulo": titulo}
            return [ProjecaoDeBloco(**campos), *blocos[1:]]
        so_titulo = ProjecaoDeBloco(
            origem_papel=f"{self.PAPEL}.titulo",
            origem_id=conteiner.id,
            ordem=0,
            tipo="texto",
            largura=largura,
            titulo=titulo,
        )
        return [so_titulo, *blocos]

    def na_ordem(self, bloco, ordem):
        return ProjecaoDeBloco(**{**bloco.__dict__, "ordem": ordem})

    def bloco(self, parte, largura, agregado):
        if parte.tipo == Documento.TPD_TEXTO:
            texto = self.html(parte.texto)
            titulo = self.politica.texto(parte.titulo)[:250]
            if not texto.strip() and not titulo:
                # a parte só com espaços não vira bloco
                return None
            return ProjecaoDeBloco(
                origem_papel=self.PAPEL,
                origem_id=parte.id,
                ordem=0,
                tipo="texto",
                largura=largura,
                titulo=titulo,
                texto=texto,
            )
        if parte.tipo in self.PARTES_DE_INCORPORACAO:
            return self.incorporacao(parte, largura, agregado)
        if parte.tipo == Documento.TPD_FILE:
            return self.arquivo(parte, largura, agregado)
        if parte.tipo == Documento.TPD_GALLERY:
            return self.galeria(parte, largura, agregado)
        midia = self.midia(parte, agregado)
        if midia is None:
            self.relator.divergir(
                "imagem_sem_midia",
                self.PAPEL,
                parte.id,
                "A parte de imagem não tem mídia com arquivo.",
            )
            return None
        return ProjecaoDeBloco(
            origem_papel=self.PAPEL,
            origem_id=parte.id,
            ordem=0,
            tipo="imagem",
            largura=largura,
            titulo=self.politica.texto(parte.titulo)[:250],
            descricao=self.html(parte.descricao),
            autor=self.politica.texto(parte.autor)[:250],
            alinhamento=self.ALINHAMENTOS.get(parte.alinhamento, "justificado"),
            midia=midia,
        )

    def arquivo(self, parte, largura, agregado):
        """A parte de arquivo vira bloco que aponta a mídia dela; sem mídia com
        arquivo, não vira bloco (CMS-MIG-067)."""
        midia = self.midia(parte, agregado)
        if midia is None:
            self.relator.divergir(
                "arquivo_sem_midia",
                self.PAPEL,
                parte.id,
                "A parte de arquivo não tem mídia com arquivo.",
            )
            return None
        return ProjecaoDeBloco(
            origem_papel=self.PAPEL,
            origem_id=parte.id,
            ordem=0,
            tipo="arquivo",
            largura=largura,
            titulo=self.politica.texto(parte.titulo)[:250],
            descricao=self.html(parte.descricao),
            autor=self.politica.texto(parte.autor)[:250],
            midia=midia,
        )

    def incorporacao(self, parte, largura, agregado):
        """A parte de vídeo ou de áudio vira bloco de incorporação. O endereço é o do
        ``iframe`` colado ou, sem ele, o do vídeo do canal ligado à parte ou ao
        documento; sem nenhum, a parte não vira bloco (CMS-MIG-066)."""
        vinculo = agregado.videos.get(parte.id) or agregado.videos.get(agregado.raiz.id)
        endereco = (
            self.incorporacoes.do_codigo(parte.texto)
            or (self.incorporacoes.do_video(vinculo[1]) if vinculo else "")
            or self.incorporacoes.dos_dados(parte.extra_data)
            or self.incorporacoes.dos_dados(agregado.raiz.extra_data)
        )
        if not endereco:
            self.relator.divergir(
                "incorporacao_sem_endereco",
                self.PAPEL,
                parte.id,
                "A parte de vídeo ou de áudio não tem iframe nem vídeo do canal.",
            )
            return None
        return ProjecaoDeBloco(
            origem_papel=self.PAPEL,
            origem_id=parte.id,
            ordem=0,
            tipo="incorporacao",
            largura=largura,
            titulo=self.politica.texto(parte.titulo)[:250],
            descricao=self.html(parte.descricao),
            endereco=endereco,
            video_id=vinculo[0] if vinculo else None,
        )

    def galeria(self, parte, largura, agregado):
        """A parte de galeria vira bloco de galeria, e cada citação, um item, na ordem.
        A citação de imagem sem mídia com arquivo não vira item; a galeria sem item não
        vira bloco (CMS-MIG-068; docs/specs/cms/galeria.md, CMS-GAL-011 a 015)."""
        itens = []
        for citacao in agregado.citacoes.get(parte.id, ()):
            referencia = citacao.referencia
            midia = self.midia_de(
                citacao.imagem, citacao.midia, citacao.versoes, citacao.album
            )
            if midia is None:
                self.relator.divergir(
                    "citacao_sem_midia",
                    self.PAPEL_DE_REFERENCIA,
                    referencia["id"],
                    "A imagem citada não tem mídia com arquivo.",
                )
                continue
            endereco = (referencia["slug"] or "").strip("/")
            if self.enderecos.motivo_da_recusa(endereco):
                endereco = ""
            itens.append(
                ProjecaoDeItemDeGaleria(
                    origem_id=referencia["id"],
                    ordem=len(itens) + 1,
                    titulo=self.politica.texto(referencia["titulo"])[:250],
                    descricao=self.html(referencia["descricao"]),
                    autor=self.politica.texto(referencia["autor"])[:250],
                    endereco=endereco,
                    midia=midia,
                )
            )
        if not itens:
            self.relator.divergir(
                "galeria_vazia",
                self.PAPEL,
                parte.id,
                "A parte de galeria não cita nenhuma imagem com arquivo.",
            )
            return None
        return ProjecaoDeBloco(
            origem_papel=self.PAPEL,
            origem_id=parte.id,
            ordem=0,
            tipo="galeria",
            largura=largura,
            titulo=self.politica.texto(parte.titulo)[:250],
            descricao=self.html(parte.descricao),
            itens=tuple(itens),
        )

    def album(self, documento):
        """O documento do Banco de Imagens vira álbum, que é interno (CMS-MIG-080)."""
        if documento is None:
            return None
        return ProjecaoDeAlbum(
            origem_id=documento.id,
            titulo=self.politica.texto(documento.titulo)[:250] or "Álbum",
            descricao=self.html(documento.descricao),
            data=documento.public_date or documento.created,
            secao_origem_id=self._secao_de.get(documento.classe_id),
            owner_id=documento.owner_id,
            created=documento.created,
        )

    def midia(self, parte, agregado):
        origem = agregado.midias.get(parte.id)
        if origem is None:
            return None
        return self.midia_de(parte, origem, agregado.versoes.get(origem.id, []))

    def midia_de(self, parte, origem, versoes_de_origem, album=None):
        """A mídia de uma parte de imagem ou de arquivo, com as versões que têm
        arquivo; ``None`` quando não há mídia ou nenhuma versão serve."""
        if origem is None:
            return None
        versoes = tuple(
            ProjecaoDeVersao(
                origem_id=versao.id,
                arquivo=versao.file.name,
                tipo_conteudo=versao.content_type or "",
                owner_id=versao.owner_id,
                created=versao.created,
            )
            for versao in versoes_de_origem
            if self.arquivo_aceito(versao)
        )
        if not versoes:
            return None
        return ProjecaoDeMidia(
            origem_id=origem.id,
            parte_id=parte.id,
            titulo=self.politica.texto(parte.titulo)[:250],
            descricao=self.politica.html(parte.descricao),
            credito=self.politica.texto(parte.autor)[:250],
            endereco=self.endereco(self.PAPEL, parte),
            owner_id=parte.owner_id,
            created=parte.created,
            versoes=versoes,
            apelido=self.apelido(parte),
            album=self.album(album),
            ordem=(parte.ordem or 0) if album is not None else 0,
        )

    def arquivo_aceito(self, versao):
        """O caminho copiado é relativo ao armazenamento: o que é absoluto ou sobe de
        pasta não é gravado (CMS-MIG-125). A versão sem arquivo não migra."""
        nome = versao.file.name if versao.file else ""
        if not nome:
            self.relator.divergir(
                "versao_sem_arquivo",
                "sigad.versaodemidia",
                versao.id,
                "A versão não tem arquivo.",
            )
            return False
        caminho = PurePosixPath(nome)
        if caminho.is_absolute() or ".." in caminho.parts:
            self.relator.divergir(
                "caminho_de_arquivo_recusado",
                "sigad.versaodemidia",
                versao.id,
                "O caminho do arquivo é absoluto ou sobe de pasta.",
            )
            return False
        return True

    def texto_da_raiz(self, texto):
        """O texto do documento, convertido como a tela do portal atual o converte: por
        markdown, quando traz essa palavra, ou com os endereços virando links."""
        if self.PALAVRA_DE_MARKDOWN in texto:
            return self.politica.html(markdown(texto))
        return self.html(texto)

    def html(self, texto):
        """HTML de conteúdo como o portal atual o exibe: o endereço escrito por extenso
        vira link, e depois vale a política do cms."""
        return self.politica.html(urlize(texto or ""))

    def apelido(self, documento):
        """O endereço do portal anterior, como apelido (CMS-MIG-092). O que tem ponto
        ou parâmetros não é endereço de conteúdo do cms: continua atendido pelo portal
        atual, e não vira apelido."""
        antigo = (documento.old_path or "").strip().strip("/")
        if not antigo or self.enderecos.motivo_da_recusa(antigo):
            return ""
        return antigo

    def endereco(self, papel, documento):
        motivo = self.enderecos.motivo_da_recusa(documento.slug or "")
        if motivo:
            self.relator.divergir("endereco_recusado", papel, documento.id, motivo)
            return ""
        return documento.slug


class TransformadorDeAlbum:
    """De um álbum do Banco de Imagens, com todas as imagens dele, para a projeção do
    álbum inteiro. O álbum e cada mídia saem iguais aos que a citação de uma galeria
    projeta: os dois caminhos gravam o mesmo registro (docs/specs/cms/acervo.md,
    CMS-ACV-001, 002 e 007)."""

    # raiz das divergências do álbum: o papel do documento é o das páginas
    PAPEL = "sigad.album"

    def __init__(self, pagina, relator):
        self.pagina = pagina
        self.relator = relator

    def projetar(self, agregado, secao_de):
        raiz = agregado.raiz
        pagina = self.pagina.com_secoes(secao_de)
        midias = []
        for imagem in self.imagens(agregado):
            origem = agregado.midias.get(imagem.id)
            midia = pagina.midia_de(
                imagem,
                origem,
                agregado.versoes.get(origem.id, []) if origem else [],
                album=raiz,
            )
            if midia is None:
                self.relator.divergir(
                    "imagem_do_acervo_sem_midia",
                    pagina.PAPEL,
                    imagem.id,
                    "A imagem do álbum não tem mídia com arquivo.",
                )
                continue
            midias.append(midia)
        return ProjecaoDeAcervo(
            album=pagina.album(raiz),
            endereco=pagina.endereco(pagina.PAPEL, raiz),
            midias=tuple(midias),
        )

    def imagens(self, agregado):
        """As imagens do álbum, contêiner a contêiner, na ordem delas."""
        for conteiner in sorted(agregado.conteineres, key=lambda c: (c.ordem, c.id)):
            for parte in sorted(
                agregado.partes.get(conteiner.id, []), key=lambda p: (p.ordem, p.id)
            ):
                if parte.tipo == Documento.TPD_IMAGE:
                    yield parte


class TransformadorDeRegras:
    """Das regras de classe e de documento que têm usuário para regras de acesso de
    leitor (CMS-MIG-101). A regra de classe que não virou seção não migra: levá-la à
    seção de cima daria ao usuário mais do que ele lê hoje."""

    PAPEL_DE_CLASSE = "sigad.permissionsuserclasse"
    PAPEL_DE_DOCUMENTO = "sigad.permissionsuserdocumento"
    PAPEIS = (PAPEL_DE_CLASSE, PAPEL_DE_DOCUMENTO)

    def __init__(self, relator):
        self.relator = relator

    def projetar(self, de_classe, de_documento, secao_de):
        projecoes = []
        for regra in de_classe:
            if secao_de.get(regra["classe_id"]) != regra["classe_id"]:
                self.relator.divergir(
                    "regra_sem_alvo",
                    self.PAPEL_DE_CLASSE,
                    regra["id"],
                    "A classe da regra não virou seção.",
                )
                continue
            projecoes.append(self.regra(self.PAPEL_DE_CLASSE, regra))
        for regra in de_documento:
            projecoes.append(self.regra(self.PAPEL_DE_DOCUMENTO, regra))
        return projecoes

    def regra(self, papel, regra):
        return ProjecaoDeRegra(
            origem_papel=papel,
            origem_id=regra["id"],
            usuario_id=regra["user_id"],
            classe_id=regra.get("classe_id"),
            documento_id=regra.get("documento_id"),
            owner_id=regra["owner_id"],
            created=regra["created"],
        )


class Transformadores:
    """Monta os transformadores com as mesmas colaboradoras."""

    def __init__(
        self, relator, politica=None, acertos=None, enderecos=None, alvos=None
    ):
        politica = politica or PoliticaDeHtml.from_settings()
        enderecos = enderecos or EnderecosDoCms()
        alvos = alvos or AlvosDeAtalho.from_settings()
        self.secoes = TransformadorDeSecoes(
            politica,
            acertos or Acertos(),
            enderecos,
            VisibilidadeEfetiva(),
            relator,
            alvos,
        )
        self.pagina = TransformadorDePagina(politica, enderecos, relator)
        self.album = TransformadorDeAlbum(self.pagina, relator)
        self.regras = TransformadorDeRegras(relator)
        self.navegacoes = TransformadorDeNavegacoes(politica, alvos, enderecos, relator)
        self.destaques = TransformadorDeDestaques(relator)
