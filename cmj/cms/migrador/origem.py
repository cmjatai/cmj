"""Leitura do sigad para o migrador (docs/specs/cms/migrador.md, CMS-MIG-001, 010 e 020).

Só lê. É, com o resto deste pacote, o único lugar do cms que conhece o sigad.
"""

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field

from django.contrib.contenttypes.models import ContentType
from django.db import connection

from cmj.sigad.models import (
    CaixaPublicacao,
    CaixaPublicacaoRelationship,
    Classe,
    Documento,
    Midia,
    PermissionsUserClasse,
    PermissionsUserDocumento,
    ReferenciaEntreDocumentos,
    RelacionamentoEntreClasses,
    VersaoDeMidia,
)
from cmj.videos.models import VideoParte


@dataclass
class Citacao:
    """Uma imagem citada por uma parte de galeria: a referência, a imagem, a mídia e as
    versões dela e, quando a imagem é do Banco de Imagens, o documento do álbum."""

    referencia: dict
    imagem: Documento
    midia: Midia = None
    versoes: list = field(default_factory=list)
    album: Documento = None


@dataclass
class AgregadoDePagina:
    """A página inteira na origem: raiz, contêineres, partes, mídias e versões."""

    raiz: Documento
    conteineres: list = field(default_factory=list)
    partes: dict = field(default_factory=dict)  # id do contêiner -> partes na ordem
    midias: dict = field(default_factory=dict)  # id da parte -> Midia
    versoes: dict = field(default_factory=dict)  # id da mídia -> versões
    parlamentares: tuple = ()
    materias: tuple = ()
    classes_relacionadas: tuple = ()
    # id do documento (raiz ou parte) -> (id do vídeo do canal, identificador dele)
    videos: dict = field(default_factory=dict)
    # id da parte de galeria -> citações na ordem
    citacoes: dict = field(default_factory=dict)
    digital: str = ""


class LeitorDaOrigem:
    """Repository: entrega as classes e os agregados de página do sigad, com a
    impressão digital de cada agregado calculada no banco."""

    PERFIS_DE_REDIRECIONAMENTO = (
        Classe.CLASSE_REDIRECT_VIEWS,
        Classe.CLASSE_REDIRECT,
    )
    # o documento de galeria entra com a parte dele (docs/specs/cms/albuns.md,
    # CMS-ALB-001), o de vídeo, com a dele (docs/specs/cms/videos.md, CMS-VID-001), e o
    # de áudio também (docs/specs/cms/audios.md, CMS-AUD-001)
    TIPOS_DE_PAGINA = (
        Documento.TD_DOC,
        Documento.TD_NEWS,
        Documento.TD_GALERIA_PUBLICA,
        Documento.TD_VIDEO_NEWS,
        Documento.TD_AUDIO_NEWS,
    )
    # o contêiner de arquivos é tratado como um contêiner comum
    # (docs/specs/cms/arquivo.md, CMS-ARQ-005)
    CONTEINERES = (
        Documento.TPD_CONTAINER_SIMPLES,
        Documento.TPD_CONTAINER_EXTENDIDO,
        Documento.TPD_CONTAINER_FILE,
    )
    PARTES_ACEITAS = (
        Documento.TPD_TEXTO,
        Documento.TPD_IMAGE,
        Documento.TPD_VIDEO,
        Documento.TPD_AUDIO,
        Documento.TPD_FILE,
        Documento.TPD_GALLERY,
    )

    # Campos do documento que migram: mudança fora deles não faz do agregado um candidato.
    CAMPOS_DA_DIGITAL = (
        "id",
        "parent_id",
        "classe_id",
        "owner_id",
        "tipo",
        "template_doc",
        "ordem",
        "alinhamento",
        "visibilidade",
        "listar",
        "public_date",
        "public_end_date",
        "created",
        "slug",
        "old_path",
        "titulo",
        "descricao",
        "autor",
        "texto",
    )

    def classes(self):
        return list(Classe.objects.order_by("id"))

    def capas(self):
        """Id da classe para o id do documento de capa."""
        return dict(
            Classe.objects.filter(capa__isnull=False).values_list("id", "capa_id")
        )

    def ids_de_pagina(self):
        """As raízes que esta versão do migrador copia e as que ficam para depois: as
        que têm parte que ainda não existe no cms. São as páginas institucionais, as de
        capa de subsite, as notícias, os documentos de galeria e os de vídeo
        (docs/specs/cms/noticia.md, CMS-NOT-001 e 004, docs/specs/cms/subsite.md,
        CMS-SUB-001, docs/specs/cms/albuns.md, CMS-ALB-001, e docs/specs/cms/videos.md,
        CMS-VID-001)."""
        raizes = Documento.objects.filter(
            parent__isnull=True, tipo__in=self.TIPOS_DE_PAGINA
        )
        todas = set(raizes.values_list("id", flat=True))
        adiadas = set(
            Documento.objects.filter(raiz__in=raizes)
            .exclude(tipo__in=self.CONTEINERES + self.PARTES_ACEITAS)
            .values_list("raiz_id", flat=True)
        )
        return todas - adiadas, adiadas

    def ids_de_album(self):
        """Os álbuns do Banco de Imagens que são copiados e os privados, que não são
        (docs/specs/cms/acervo.md, CMS-ACV-001 e 004)."""
        albuns = Documento.objects.filter(parent__isnull=True, tipo=Documento.TD_BI)
        privados = set(
            albuns.filter(visibilidade=Documento.STATUS_PRIVATE).values_list(
                "id", flat=True
            )
        )
        return set(albuns.values_list("id", flat=True)) - privados, privados

    def digitais(self, ids):
        """Impressão digital de cada agregado, calculada no banco sobre as linhas dele,
        só com os campos que migram."""
        if not ids:
            return {}
        d, m, v = (
            modelo._meta.db_table for modelo in (Documento, Midia, VersaoDeMidia)
        )
        campos = ", ".join(f"d.{campo}" for campo in self.CAMPOS_DA_DIGITAL)
        consulta = f"""
            SELECT COALESCE(d.raiz_id, d.id),
                   md5(string_agg(md5(ROW({campos}, d.metadata::text, d.extra_data::text,
                                              m.id, vs.linhas)::text),
                                  '' ORDER BY d.id))
              FROM {d} d
              LEFT JOIN {m} m ON m.documento_id = d.id
              LEFT JOIN LATERAL (
                    SELECT string_agg(ROW(v.id, v.file, v.content_type, v.owner_id,
                                          v.created)::text, ',' ORDER BY v.id) AS linhas
                      FROM {v} v
                     WHERE v.midia_id = m.id
                   ) vs ON TRUE
             WHERE COALESCE(d.raiz_id, d.id) = ANY(%s)
             GROUP BY 1
        """
        with connection.cursor() as cursor:
            cursor.execute(consulta, [list(ids)])
            do_banco = dict(cursor.fetchall())
        relacoes = self._relacoes(ids)
        videos = self._videos(ids)
        citacoes = self._digitais_das_citacoes(ids)
        return {
            raiz: hashlib.md5(
                "|".join(
                    (
                        digital,
                        str(relacoes[raiz]),
                        str(sorted(videos.get(raiz, {}).items())),
                        citacoes.get(raiz, ""),
                    )
                ).encode(),
                usedforsecurity=False,
            ).hexdigest()
            for raiz, digital in do_banco.items()
        }

    def _digitais_das_citacoes(self, ids):
        """Por raiz, a impressão digital das imagens que as galerias dela citam:
        a referência, a imagem, o álbum, a mídia e as versões. A mudança numa imagem
        citada faz da página que a cita uma candidata (CMS-GAL-017)."""
        d, m, v, r = (
            modelo._meta.db_table
            for modelo in (Documento, Midia, VersaoDeMidia, ReferenciaEntreDocumentos)
        )
        consulta = f"""
            SELECT g.raiz_id,
                   md5(string_agg(md5(ROW(r.id, r.slug, r.titulo, r.descricao, r.autor,
                                          r.ordem, i.id, i.slug, i.old_path, i.titulo,
                                          i.descricao, i.autor, i.ordem, i.owner_id,
                                          i.created, i.raiz_id, a.tipo, a.visibilidade, a.titulo,
                                          a.descricao, a.public_date, a.classe_id,
                                          m.id, vs.linhas)::text), '' ORDER BY r.id))
              FROM {r} r
              JOIN {d} g ON g.id = r.referente_id
              JOIN {d} i ON i.id = r.referenciado_id
              LEFT JOIN {d} a ON a.id = i.raiz_id
              LEFT JOIN {m} m ON m.documento_id = i.id
              LEFT JOIN LATERAL (
                    SELECT string_agg(ROW(v.id, v.file, v.content_type, v.owner_id,
                                          v.created)::text, ',' ORDER BY v.id) AS linhas
                      FROM {v} v
                     WHERE v.midia_id = m.id
                   ) vs ON TRUE
             WHERE g.raiz_id = ANY(%s) AND g.tipo = %s
             GROUP BY 1
        """
        with connection.cursor() as cursor:
            cursor.execute(consulta, [list(ids), Documento.TPD_GALLERY])
            return dict(cursor.fetchall())

    def _citacoes(self, galerias):
        """As citações de cada parte de galeria, na ordem, com tudo o que a
        transformação precisa, em consultas fixas."""
        if not galerias:
            return {}
        referencias = list(
            ReferenciaEntreDocumentos.objects.filter(referente_id__in=galerias)
            .order_by("referente_id", "ordem", "id")
            .values(
                "id",
                "slug",
                "titulo",
                "descricao",
                "autor",
                "referente_id",
                "referenciado_id",
            )
        )
        imagens = {
            imagem.id: imagem
            for imagem in Documento.objects.filter(
                id__in={ref["referenciado_id"] for ref in referencias}
            )
        }
        midias = {
            midia.documento_id: midia
            for midia in Midia.objects.filter(documento_id__in=list(imagens))
        }
        versoes = defaultdict(list)
        for versao in VersaoDeMidia.objects.filter(
            midia_id__in=[midia.id for midia in midias.values()]
        ).order_by("id"):
            versoes[versao.midia_id].append(versao)
        albuns = {
            album.id: album
            for album in Documento.objects.filter(
                id__in={imagem.raiz_id for imagem in imagens.values()},
                tipo=Documento.TD_BI,
            ).exclude(visibilidade=Documento.STATUS_PRIVATE)
            # a imagem de álbum privado vem só pela citação, sem o álbum
            # (docs/specs/cms/acervo.md, CMS-ACV-004)
        }
        citacoes = defaultdict(list)
        for referencia in referencias:
            imagem = imagens.get(referencia["referenciado_id"])
            if imagem is None:
                continue
            midia = midias.get(imagem.id)
            citacoes[referencia["referente_id"]].append(
                Citacao(
                    referencia=referencia,
                    imagem=imagem,
                    midia=midia,
                    versoes=versoes[midia.id] if midia else [],
                    album=albuns.get(imagem.raiz_id),
                )
            )
        return citacoes

    def _videos(self, ids):
        """Por raiz, o vídeo do canal ligado a ela ou a uma parte de vídeo dela, pelo
        vínculo de vídeo. Só lê o registro já guardado no app de vídeos."""
        partes = dict(
            Documento.objects.filter(
                raiz_id__in=ids, tipo=Documento.TPD_VIDEO
            ).values_list("id", "raiz_id")
        )
        raiz_de = {**partes, **{raiz: raiz for raiz in ids}}
        videos = defaultdict(dict)
        vinculos = VideoParte.objects.filter(
            content_type=ContentType.objects.get_for_model(Documento),
            object_id__in=list(raiz_de),
        ).order_by("id")
        for documento_id, video_id, vid in vinculos.values_list(
            "object_id", "video_id", "video__vid"
        ):
            videos[raiz_de[documento_id]][documento_id] = (video_id, vid)
        return videos

    def _relacoes(self, ids):
        relacoes = defaultdict(lambda: ((), (), ()))
        por_campo = []
        for campo in ("parlamentares", "materias", "classes_relacionadas"):
            through = getattr(Documento, campo).through
            destino = [
                f.attname
                for f in through._meta.fields
                if f.is_relation and f.attname != "documento_id"
            ][0]
            pares = defaultdict(list)
            for raiz, alvo in through.objects.filter(documento_id__in=ids).values_list(
                "documento_id", destino
            ):
                pares[raiz].append(alvo)
            por_campo.append(pares)
        for raiz in ids:
            relacoes[raiz] = tuple(tuple(sorted(pares[raiz])) for pares in por_campo)
        return relacoes

    def agregados(self, ids):
        """Os agregados das raízes pedidas, cada um com a digital do estado lido."""
        if not ids:
            return []
        digitais = self.digitais(ids)
        relacoes = self._relacoes(ids)
        videos = self._videos(ids)
        documentos = list(
            Documento.objects.filter(raiz_id__in=ids).order_by("ordem", "id")
        )
        midias = {
            midia.documento_id: midia
            for midia in Midia.objects.filter(
                documento_id__in=[doc.id for doc in documentos]
            )
        }
        versoes = defaultdict(list)
        for versao in VersaoDeMidia.objects.filter(
            midia_id__in=[midia.id for midia in midias.values()]
        ).order_by("id"):
            versoes[versao.midia_id].append(versao)
        citacoes = self._citacoes(
            [doc.id for doc in documentos if doc.tipo == Documento.TPD_GALLERY]
        )
        agregados = {
            raiz.id: AgregadoDePagina(
                raiz=raiz,
                parlamentares=relacoes[raiz.id][0],
                materias=relacoes[raiz.id][1],
                classes_relacionadas=relacoes[raiz.id][2],
                videos=dict(videos.get(raiz.id, {})),
                digital=digitais.get(raiz.id, ""),
            )
            for raiz in Documento.objects.filter(id__in=ids).order_by("id")
        }
        for doc in documentos:
            agregado = agregados[doc.raiz_id]
            if doc.tipo in self.CONTEINERES:
                agregado.conteineres.append(doc)
                agregado.partes.setdefault(doc.id, [])
            else:
                agregado.partes.setdefault(doc.parent_id, []).append(doc)
                if doc.tipo == Documento.TPD_GALLERY:
                    agregado.citacoes[doc.id] = citacoes.get(doc.id, [])
                if doc.id in midias:
                    agregado.midias[doc.id] = midias[doc.id]
                    agregado.versoes[midias[doc.id].id] = versoes[midias[doc.id].id]
        return list(agregados.values())

    def relacoes(self):
        """As relações entre classes, que dão os itens do Acesso Rápido e dos Serviços."""
        return list(
            RelacionamentoEntreClasses.objects.order_by("ordem", "id").values(
                "id", "referente_id", "referenciada_id", "ordem"
            )
        )

    def documentos_pntp(self):
        """Os documentos públicos marcados como PNTP, como a página atual os lista
        (docs/specs/cms/transparencia.md, CMS-TRA-040)."""
        return list(
            Documento.objects.public_all_docs()
            .filter(pntp=True, classe__isnull=False)
            .order_by("-public_date", "-created", "id")
            .values(
                "id",
                "classe_id",
                "titulo",
                "descricao",
                "icon_doc",
                "owner_id",
                "created",
            )
        )

    def caixas(self, chaves):
        """As caixas de publicação das chaves pedidas (docs/specs/cms/capa-destaques.md,
        CMS-CAP-010)."""
        return list(
            CaixaPublicacao.objects.filter(key__in=chaves)
            .order_by("id")
            .values("id", "key", "nome")
        )

    def documentos_das_caixas(self, caixas):
        """Os documentos das caixas, na ordem em que a capa atual os mostra."""
        return list(
            CaixaPublicacaoRelationship.objects.filter(caixapublicacao_id__in=caixas)
            .order_by("caixapublicacao_id", "ordem", "-documento_id")
            .values("id", "caixapublicacao_id", "documento_id")
        )

    def regras_de_classe(self):
        """As regras de classe que têm usuário: a regra só de permissão não migra
        (CMS-MIG-101)."""
        return list(
            PermissionsUserClasse.objects.filter(user__isnull=False)
            .order_by("id")
            .values("id", "user_id", "classe_id", "owner_id", "created")
        )

    def regras_de_documento(self):
        return list(
            PermissionsUserDocumento.objects.filter(user__isnull=False)
            .order_by("id")
            .values("id", "user_id", "documento_id", "owner_id", "created")
        )

    def visibilidades(self, ids):
        """Visibilidade atual de cada raiz, para tirar do público o que deixou de ser
        público mesmo quando a transformação falha."""
        return dict(
            Documento.objects.filter(id__in=ids).values_list("id", "visibilidade")
        )
