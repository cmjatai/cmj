"""Gravação das projeções no cms (docs/specs/cms/migrador.md, CMS-MIG-010, 012, 023 e
040 a 044).

Grava em lote, sem ``save()`` por registro e sem exclusão por objeto, de modo que os
sinais globais do projeto não agem sobre os registros do cms nem gravam fora dele.
"""

import json

from django.db import transaction
from django.db.models.functions import Lower
from django.utils import timezone

from cmj.cms.migrador.destaques import GravadorDeDestaques
from cmj.cms.migrador.projecao import SeloDaVersao
from cmj.cms.models import (
    Album,
    Atalho,
    Bloco,
    Caminho,
    ItemDeGaleria,
    ItemDeNavegacao,
    Midia,
    Navegacao,
    Pagina,
    RegraDeAcesso,
    Secao,
    TrilhaDeRota,
    VersaoDeMidia,
)
from cmj.cms.services.s_leitura import PUBLICA


class GravadorDoDestino:
    """Repository do destino. Acha cada registro pela origem, compara a impressão
    digital da projeção com a gravada e só escreve o que mudou. Com ``simular``, decide
    do mesmo jeito e não escreve nada."""

    PAPEL_SECAO = "sigad.classe"
    PAPEL_PAGINA = "sigad.documento"
    PAPEL_MIDIA = "sigad.midia"
    PAPEL_VERSAO = "sigad.versaodemidia"
    PAPEL_ENDERECO_DE_SECAO = "sigad.classe.slug"
    PAPEL_ENDERECO_DE_DOCUMENTO = "sigad.documento.slug"
    PAPEL_APELIDO_DE_DOCUMENTO = "sigad.documento.old_path"
    PAPEL_ALBUM = "sigad.documento"
    PAPEL_REFERENCIA = "sigad.referenciaentredocumentos"
    PAPEL_ENDERECO_DE_REFERENCIA = "sigad.referenciaentredocumentos.slug"
    PAPEL_LEITOR = RegraDeAcesso.Papel.LEITOR

    CAMPOS_DA_SECAO = (
        "pai",
        "titulo",
        "rotulo",
        "subtitulo",
        "descricao",
        "ordem",
        "visibilidade",
        "visibilidade_efetiva",
        "apresentacao",
        "tipo_padrao",
        "tema",
        "destino",
        "parlamentar_id",
        "owner_id",
        "created",
        "modified",
        "projecao_digital",
    )
    CAMPOS_DA_PAGINA = (
        "secao_id",
        "tipo",
        "titulo",
        "descricao",
        "autor",
        "visibilidade",
        "inicio",
        "fim",
        "listar",
        "envio",
        "video_id",
        "owner_id",
        "created",
        "modified",
        "origem_digital",
        "projecao_digital",
    )

    def __init__(self, relator, simular=False, relogio=timezone.now, selo=None):
        self.selo = selo or SeloDaVersao()
        self.relator = relator
        self.simular = simular
        self.relogio = relogio
        # por execução: id do álbum já gravado, por id de origem
        self._albuns = {}
        self._secoes = {}
        self._citacoes_apagadas = set()

    # --- apoio ---------------------------------------------------------------------

    def _apagar(self, queryset):
        """Exclusão direta no banco, sem sinal por objeto."""
        return queryset._raw_delete(queryset.db)

    def _criar(self, objeto):
        type(objeto)._base_manager.bulk_create([objeto])
        return objeto

    def _alterar(self, objeto, campos):
        type(objeto)._base_manager.bulk_update([objeto], campos)

    def _caminho(self, papel, origem_id, endereco, canonico=True, **alvo):
        """Grava o caminho de um alvo, o canônico ou um apelido, e diz se gravou. Nunca
        toma o endereço de outro alvo (CMS-MIG-094)."""
        atual = Caminho.objects.filter(origem_papel=papel, origem_id=origem_id).first()
        if not endereco:
            if atual is not None:
                self._apagar(Caminho.objects.filter(pk=atual.pk))
            return atual is not None
        de_outro = (
            Caminho.objects.annotate(minusculo=Lower("endereco"))
            .filter(minusculo=endereco.lower())
            .exclude(origem_papel=papel, origem_id=origem_id)
            .exists()
        )
        if de_outro:
            self.relator.divergir(
                "endereco_em_uso", papel, origem_id, "O endereço já é de outro alvo."
            )
            return False
        (campo, valor), *_ = alvo.items()
        if atual is None:
            self._criar(
                Caminho(
                    endereco=endereco,
                    canonico=canonico,
                    origem_papel=papel,
                    origem_id=origem_id,
                    **alvo,
                )
            )
            return True
        if atual.endereco != endereco or getattr(atual, f"{campo}_id") != valor.pk:
            atual.endereco, atual.modified = endereco, self.relogio()
            atual.secao = atual.pagina = atual.midia = atual.album = None
            atual.destino = ""
            setattr(atual, campo, valor)
            self._alterar(
                atual,
                [
                    "endereco",
                    "secao",
                    "pagina",
                    "midia",
                    "album",
                    "destino",
                    "modified",
                ],
            )
            return True
        return False

    # --- seções --------------------------------------------------------------------

    def secoes(self, projecoes):
        """Grava as seções, do pai para a filha, e devolve, por id da classe, o id e a
        visibilidade efetiva da seção. Todas são examinadas a cada execução: o endereço
        que não pôde ser gravado é tentado de novo, e a divergência dele se mantém
        (docs/specs/cms/operacao-migrador.md, CMS-OPE-054)."""
        gravadas = {
            secao.origem_id: secao
            for secao in Secao.objects.filter(origem_papel=self.PAPEL_SECAO)
        }
        enderecos = dict(
            Caminho.objects.filter(
                origem_papel=self.PAPEL_ENDERECO_DE_SECAO
            ).values_list("origem_id", "endereco")
        )
        mapa = {}
        for projecao in projecoes:
            secao = gravadas.get(projecao.origem_id)
            digital = projecao.digital()
            pai_id = mapa[projecao.pai_origem_id][0] if projecao.pai_origem_id else None
            mudou = (
                secao is None
                or secao.projecao_digital != digital
                or secao.pai_id != pai_id
            )
            if mudou:
                self.relator.contar("secoes_gravadas")
            with self.relator.examinando(self.PAPEL_SECAO, projecao.origem_id):
                if mudou and not self.simular:
                    secao = self._gravar_secao(secao, projecao, digital, pai_id)
                elif (
                    not self.simular
                    and enderecos.get(projecao.origem_id, "") != projecao.endereco
                    and self._caminho(
                        self.PAPEL_ENDERECO_DE_SECAO,
                        projecao.origem_id,
                        projecao.endereco,
                        secao=secao,
                    )
                ):
                    self.relator.contar("caminhos_gravados")
            if secao is not None:
                mapa[projecao.origem_id] = (secao.pk, projecao.visibilidade_efetiva)
            elif self.simular:
                mapa[projecao.origem_id] = (None, projecao.visibilidade_efetiva)
        return mapa

    def mapa_de_secoes(self, projecoes):
        """O mesmo mapa de ``secoes``, lido do destino, sem gravar: para a execução
        limitada às páginas."""
        gravadas = dict(
            Secao.objects.filter(origem_papel=self.PAPEL_SECAO).values_list(
                "origem_id", "pk"
            )
        )
        return {
            projecao.origem_id: (
                gravadas[projecao.origem_id],
                projecao.visibilidade_efetiva,
            )
            for projecao in projecoes
            if projecao.origem_id in gravadas
        }

    def _gravar_secao(self, secao, projecao, digital, pai_id):
        nova = secao is None
        secao = secao or Secao(
            origem_papel=self.PAPEL_SECAO, origem_id=projecao.origem_id
        )
        secao.pai_id = pai_id
        for campo in (
            "titulo",
            "rotulo",
            "subtitulo",
            "descricao",
            "ordem",
            "visibilidade",
            "visibilidade_efetiva",
            "apresentacao",
            "tipo_padrao",
            "tema",
            "destino",
            "parlamentar_id",
            "owner_id",
            "created",
        ):
            setattr(secao, campo, getattr(projecao, campo))
        secao.modified = projecao.created if nova else self.relogio()
        secao.projecao_digital = digital
        if nova:
            self._criar(secao)
        else:
            self._alterar(secao, self.CAMPOS_DA_SECAO)
        self._caminho(
            self.PAPEL_ENDERECO_DE_SECAO,
            projecao.origem_id,
            projecao.endereco,
            secao=secao,
        )
        return secao

    def total_de_secoes(self):
        return Secao.objects.filter(origem_papel=self.PAPEL_SECAO).count()

    def secoes_ausentes(self, presentes):
        """As seções cuja classe não existe mais, a filha antes da mãe."""
        ausentes = Secao.objects.filter(origem_papel=self.PAPEL_SECAO).exclude(
            origem_id__in=presentes
        )
        return sorted(ausentes, key=lambda s: -s.pk)

    def excluir_secoes(self, ausentes):
        # a seção que ainda tem página ou filha fica para a próxima execução
        for secao in ausentes:
            if secao.paginas.exists() or secao.filhas.exists():
                continue
            self.relator.contar("secoes_excluidas")
            if not self.simular:
                self._apagar(Caminho.objects.filter(secao=secao))
                self._apagar(RegraDeAcesso.objects.filter(secao=secao))
                self._apagar_atalhos(Atalho.objects.filter(secao=secao))
                self._apagar(Secao.objects.filter(pk=secao.pk))

    def capas(self, capas):
        """Segunda passada: a capa de cada seção, que precisa ser página dela."""
        secoes = {
            secao.origem_id: secao
            for secao in Secao.objects.filter(origem_papel=self.PAPEL_SECAO)
        }
        paginas = dict(
            Pagina.objects.filter(
                origem_papel=self.PAPEL_PAGINA, origem_id__in=capas.values()
            ).values_list("origem_id", "pk")
        )
        da_secao = dict(
            Pagina.objects.filter(pk__in=paginas.values()).values_list("pk", "secao_id")
        )
        for classe_id, secao in secoes.items():
            capa = paginas.get(capas.get(classe_id))
            if capa is not None and da_secao.get(capa) != secao.pk:
                capa = None
            if secao.capa_id != capa:
                self.relator.contar("capas_gravadas")
                if not self.simular:
                    secao.capa_id = capa
                    self._alterar(secao, ["capa"])

    # --- páginas -------------------------------------------------------------------

    def paginas_gravadas(self):
        """Por id de origem: a digital de origem guardada."""
        return dict(
            Pagina.objects.filter(origem_papel=self.PAPEL_PAGINA).values_list(
                "origem_id", "origem_digital"
            )
        )

    def pagina(self, projecao, origem_digital, secoes):
        self._secoes = secoes
        secao_id = (secoes.get(projecao.secao_origem_id) or (None,))[0]
        if secao_id is None and not self.simular:
            self.relator.divergir(
                "pagina_sem_secao",
                self.PAPEL_PAGINA,
                projecao.origem_id,
                "A classe da página não virou seção.",
            )
            return
        pagina = Pagina.objects.filter(
            origem_papel=self.PAPEL_PAGINA, origem_id=projecao.origem_id
        ).first()
        digital = projecao.digital()
        if pagina is not None and pagina.projecao_digital == digital:
            # a origem mudou num ponto que não chega ao destino: só a digital dela muda
            if not self.simular:
                pagina.origem_digital = origem_digital
                self._alterar(pagina, ["origem_digital"])
            return
        self.relator.contar("paginas_gravadas")
        if self.simular:
            return
        with transaction.atomic():
            self._gravar_pagina(pagina, projecao, origem_digital, digital, secao_id)

    def _gravar_pagina(self, pagina, projecao, origem_digital, digital, secao_id):
        nova = pagina is None
        pagina = pagina or Pagina(
            origem_papel=self.PAPEL_PAGINA, origem_id=projecao.origem_id
        )
        pagina.secao_id = secao_id
        for campo in (
            "tipo",
            "titulo",
            "descricao",
            "autor",
            "visibilidade",
            "inicio",
            "fim",
            "listar",
            "owner_id",
            "created",
        ):
            setattr(pagina, campo, getattr(projecao, campo))
        pagina.envio = json.loads(projecao.envio)
        pagina.video_id = projecao.video_id
        # a data de alteração só anda quando a origem mudou, e não quando foi o
        # transformador que mudou (CMS-MIG-043)
        if nova:
            pagina.modified = projecao.inicio or projecao.created
        elif not self.selo.mesma_origem(pagina.origem_digital, origem_digital):
            pagina.modified = self.relogio()
        pagina.origem_digital, pagina.projecao_digital = origem_digital, digital
        if nova:
            self._criar(pagina)
        else:
            self._alterar(pagina, self.CAMPOS_DA_PAGINA)

        antigas = set(
            Bloco.objects.filter(pagina=pagina, midia__isnull=False).values_list(
                "midia_id", flat=True
            )
        )
        antigas |= self._apagar_itens_de_galeria([pagina.pk])
        self._apagar(Bloco.objects.filter(pagina=pagina))
        blocos, com_itens = [], []
        for bloco in projecao.blocos:
            midia = self._midia(bloco.midia) if bloco.midia else None
            if bloco.itens:
                com_itens.append((len(blocos), bloco))
            blocos.append(
                Bloco(
                    pagina=pagina,
                    ordem=bloco.ordem,
                    tipo=bloco.tipo,
                    largura=bloco.largura,
                    titulo=bloco.titulo,
                    descricao=bloco.descricao,
                    autor=bloco.autor,
                    texto=bloco.texto,
                    alinhamento=bloco.alinhamento,
                    midia=midia,
                    endereco=bloco.endereco,
                    video_id=bloco.video_id,
                    owner_id=projecao.owner_id,
                    created=projecao.created,
                    modified=pagina.modified,
                    origem_papel=bloco.origem_papel,
                    origem_id=bloco.origem_id,
                )
            )
        Bloco.objects.bulk_create(blocos)
        self._gravar_itens_de_galeria(
            [(blocos[posicao], bloco) for posicao, bloco in com_itens], projecao, pagina
        )
        self._apagar_midias_sem_uso(antigas)
        self._caminho(
            self.PAPEL_ENDERECO_DE_DOCUMENTO,
            projecao.origem_id,
            projecao.endereco,
            pagina=pagina,
        )
        self._caminho(
            self.PAPEL_APELIDO_DE_DOCUMENTO,
            projecao.origem_id,
            projecao.apelido,
            canonico=False,
            pagina=pagina,
        )
        pagina.parlamentares.set(projecao.parlamentares)
        pagina.materias.set(projecao.materias)
        pagina.secoes_relacionadas.set(
            Secao.objects.filter(
                origem_papel=self.PAPEL_SECAO,
                origem_id__in=projecao.secoes_relacionadas,
            )
        )

    def _midia(self, projecao):
        midia = Midia.objects.filter(
            origem_papel=self.PAPEL_MIDIA, origem_id=projecao.origem_id
        ).first()
        nova = midia is None
        midia = midia or Midia(
            origem_papel=self.PAPEL_MIDIA, origem_id=projecao.origem_id
        )
        digital = projecao.digital()
        if nova or midia.projecao_digital != digital:
            for campo in ("titulo", "descricao", "credito", "owner_id", "created"):
                setattr(midia, campo, getattr(projecao, campo))
            midia.album_id = self._album(projecao.album)
            midia.ordem = projecao.ordem
            midia.modified = projecao.created if nova else self.relogio()
            midia.projecao_digital = digital
            if nova:
                self._criar(midia)
            else:
                self._alterar(
                    midia,
                    [
                        "titulo",
                        "descricao",
                        "credito",
                        "album",
                        "ordem",
                        "owner_id",
                        "created",
                        "modified",
                        "projecao_digital",
                    ],
                )
            self._versoes(midia, projecao.versoes)
        self._caminho(
            self.PAPEL_ENDERECO_DE_DOCUMENTO,
            projecao.parte_id,
            projecao.endereco,
            midia=midia,
        )
        self._caminho(
            self.PAPEL_APELIDO_DE_DOCUMENTO,
            projecao.parte_id,
            projecao.apelido,
            canonico=False,
            midia=midia,
        )
        return midia

    def _album(self, projecao):
        """O id do álbum de uma mídia do acervo, gravado ou atualizado pela origem; uma
        vez por execução para cada álbum."""
        if projecao is None:
            return None
        if projecao.origem_id in self._albuns:
            return self._albuns[projecao.origem_id]
        album = Album.objects.filter(
            origem_papel=self.PAPEL_ALBUM, origem_id=projecao.origem_id
        ).first()
        nova = album is None
        album = album or Album(
            origem_papel=self.PAPEL_ALBUM, origem_id=projecao.origem_id
        )
        digital = projecao.digital()
        secao_id = (self._secoes.get(projecao.secao_origem_id) or (None,))[0]
        if nova or album.projecao_digital != digital or album.secao_id != secao_id:
            self.relator.contar("albuns_gravados")
            for campo in ("titulo", "descricao", "data", "owner_id", "created"):
                setattr(album, campo, getattr(projecao, campo))
            album.secao_id = secao_id
            album.modified = projecao.created if nova else self.relogio()
            album.projecao_digital = digital
            if nova:
                self._criar(album)
            else:
                self._alterar(
                    album,
                    [
                        "titulo",
                        "descricao",
                        "data",
                        "secao",
                        "owner_id",
                        "created",
                        "modified",
                        "projecao_digital",
                    ],
                )
        self._albuns[projecao.origem_id] = album.pk
        return album.pk

    # --- acervo --------------------------------------------------------------------

    def albuns_gravados(self):
        """Por id de origem: a digital de origem do álbum copiado inteiro."""
        return dict(
            Album.objects.filter(origem_papel=self.PAPEL_ALBUM).values_list(
                "origem_id", "origem_digital"
            )
        )

    def total_de_albuns(self):
        return Album.objects.filter(origem_papel=self.PAPEL_ALBUM).count()

    def albuns_ausentes(self, presentes):
        """Os álbuns cuja origem não existe mais, ou deixou de ser copiada: o id no
        cms e o de origem."""
        return list(
            Album.objects.filter(origem_papel=self.PAPEL_ALBUM)
            .exclude(origem_id__in=presentes)
            .values_list("pk", "origem_id")
        )

    def acervo(self, projecao, origem_digital, secoes):
        """Grava o álbum inteiro: o álbum, as mídias dele e o caminho. Sem mudança na
        projeção, só a digital de origem anda (docs/specs/cms/acervo.md, CMS-ACV-005).
        """
        self._secoes = secoes
        origem_id = projecao.album.origem_id
        album = Album.objects.filter(
            origem_papel=self.PAPEL_ALBUM, origem_id=origem_id
        ).first()
        digital = projecao.digital()
        if album is not None and album.acervo_digital == digital:
            if not self.simular and album.origem_digital != origem_digital:
                album.origem_digital = origem_digital
                self._alterar(album, ["origem_digital"])
            return
        self.relator.contar("albuns_copiados")
        if self.simular:
            return
        with transaction.atomic():
            self._albuns.pop(origem_id, None)
            album = Album.objects.get(pk=self._album(projecao.album))
            presentes = {self._midia(midia).pk for midia in projecao.midias}
            self.relator.contar("midias_de_acervo_lidas", len(presentes))
            self._soltar_midias(
                Midia.objects.filter(album=album).exclude(pk__in=presentes)
            )
            self._caminho(
                self.PAPEL_ENDERECO_DE_DOCUMENTO,
                origem_id,
                projecao.endereco,
                album=album,
            )
            album.origem_digital, album.acervo_digital = origem_digital, digital
            self._alterar(album, ["origem_digital", "acervo_digital"])

    def _soltar_midias(self, midias):
        """As mídias que saem de um álbum: a que alguma página cita fica, sem álbum;
        a que ninguém cita é apagada, com os caminhos e as versões. O arquivo não é
        tocado (CMS-ACV-006)."""
        ids = set(midias.values_list("pk", flat=True))
        if not ids:
            return
        citadas = set(
            Bloco.objects.filter(midia_id__in=ids).values_list("midia_id", flat=True)
        ) | set(
            ItemDeGaleria.objects.filter(midia_id__in=ids).values_list(
                "midia_id", flat=True
            )
        )
        if citadas:
            Midia.objects.filter(pk__in=citadas).update(
                album=None, ordem=0, projecao_digital=""
            )
        sem_uso = ids - citadas
        if sem_uso:
            self._apagar(Caminho.objects.filter(midia_id__in=sem_uso))
            self._apagar(VersaoDeMidia.objects.filter(midia_id__in=sem_uso))
            self._apagar(Midia.objects.filter(pk__in=sem_uso))

    def excluir_albuns(self, ausentes):
        """Exclusão por ausência do álbum, com as mídias que nenhuma página cita."""
        self.relator.contar("albuns_excluidos", len(ausentes))
        if not ausentes or self.simular:
            return
        with transaction.atomic():
            for pk in ausentes:
                self._soltar_midias(Midia.objects.filter(album_id=pk))
            self._apagar(Caminho.objects.filter(album_id__in=ausentes))
            self._apagar(Album.objects.filter(pk__in=ausentes))
        for origem_id in [o for o, pk in self._albuns.items() if pk in ausentes]:
            del self._albuns[origem_id]

    def _gravar_itens_de_galeria(self, galerias, projecao, pagina):
        """Os itens de cada bloco de galeria, em lote, com a mídia e o caminho da
        citação de cada um. O caminho da citação que saiu da página é apagado."""
        itens, enderecos = [], set()
        for bloco, do_bloco in galerias:
            for item in do_bloco.itens:
                midia = self._midia(item.midia)
                self._caminho(
                    self.PAPEL_ENDERECO_DE_REFERENCIA,
                    item.origem_id,
                    item.endereco,
                    canonico=False,
                    midia=midia,
                )
                enderecos.add(item.origem_id)
                itens.append(
                    ItemDeGaleria(
                        bloco=bloco,
                        midia=midia,
                        ordem=item.ordem,
                        titulo=item.titulo,
                        descricao=item.descricao,
                        autor=item.autor,
                        owner_id=projecao.owner_id,
                        created=projecao.created,
                        modified=pagina.modified,
                        origem_papel=self.PAPEL_REFERENCIA,
                        origem_id=item.origem_id,
                    )
                )
        ItemDeGaleria.objects.bulk_create(itens)
        sairam = self._citacoes_apagadas - enderecos
        if sairam:
            self._apagar(
                Caminho.objects.filter(
                    origem_papel=self.PAPEL_ENDERECO_DE_REFERENCIA, origem_id__in=sairam
                )
            )
        self._citacoes_apagadas = set()

    def _apagar_itens_de_galeria(self, paginas):
        """Apaga os itens de galeria das páginas e devolve as mídias que eles citavam,
        para a limpeza das que ficarem sem uso. Guarda as citações apagadas, para o
        caminho de cada uma."""
        blocos = list(
            Bloco.objects.filter(
                pagina_id__in=paginas, tipo=Bloco.Tipo.GALERIA
            ).values_list("pk", flat=True)
        )
        self._citacoes_apagadas = set()
        if not blocos:
            return set()
        itens = list(
            ItemDeGaleria.objects.filter(bloco_id__in=blocos).values_list(
                "midia_id", "origem_id"
            )
        )
        self._citacoes_apagadas = {origem for _midia, origem in itens if origem}
        self._apagar(ItemDeGaleria.objects.filter(bloco_id__in=blocos))
        return {midia for midia, _origem in itens}

    def _versoes(self, midia, projecoes):
        gravadas = {
            versao.origem_id: versao
            for versao in VersaoDeMidia.objects.filter(
                midia=midia, origem_papel=self.PAPEL_VERSAO
            )
        }
        presentes = set()
        for projecao in projecoes:
            presentes.add(projecao.origem_id)
            versao = gravadas.get(projecao.origem_id)
            digital = projecao.digital()
            if versao is not None and versao.projecao_digital == digital:
                continue
            nova = versao is None
            versao = versao or VersaoDeMidia(
                midia=midia,
                origem_papel=self.PAPEL_VERSAO,
                origem_id=projecao.origem_id,
            )
            versao.arquivo = projecao.arquivo
            versao.tipo_conteudo = projecao.tipo_conteudo
            versao.owner_id = projecao.owner_id
            versao.created = versao.modified = projecao.created
            versao.projecao_digital = digital
            if nova:
                self._criar(versao)
            else:
                self._alterar(
                    versao,
                    [
                        "arquivo",
                        "tipo_conteudo",
                        "owner_id",
                        "created",
                        "modified",
                        "projecao_digital",
                    ],
                )
        self._apagar(
            VersaoDeMidia.objects.filter(
                midia=midia, origem_papel=self.PAPEL_VERSAO
            ).exclude(origem_id__in=presentes)
        )

    def _apagar_midias_sem_uso(self, ids):
        """Apaga o registro da mídia que nenhum bloco nem item de galeria usa mais,
        quando ela não é de álbum: a de álbum fica. O arquivo não é tocado."""
        sem_uso = (
            set(ids)
            - set(
                Bloco.objects.filter(midia_id__in=ids).values_list(
                    "midia_id", flat=True
                )
            )
            - set(
                ItemDeGaleria.objects.filter(midia_id__in=ids).values_list(
                    "midia_id", flat=True
                )
            )
        )
        sem_uso = set(
            Midia.objects.filter(pk__in=sem_uso, album__isnull=True).values_list(
                "pk", flat=True
            )
        )
        if sem_uso:
            self._apagar(Caminho.objects.filter(midia_id__in=sem_uso))
            self._apagar(VersaoDeMidia.objects.filter(midia_id__in=sem_uso))
            self._apagar(Midia.objects.filter(pk__in=sem_uso))

    def total_de_paginas(self):
        return Pagina.objects.filter(origem_papel=self.PAPEL_PAGINA).count()

    def paginas_ausentes(self, presentes):
        """As páginas cuja origem não existe mais, ou deixou de ser copiada."""
        return list(
            Pagina.objects.filter(origem_papel=self.PAPEL_PAGINA)
            .exclude(origem_id__in=presentes)
            .values_list("pk", flat=True)
        )

    def publicas_no_destino(self, origens):
        """Dos ids de origem dados, os que estão públicos no destino."""
        return set(
            Pagina.objects.filter(
                origem_papel=self.PAPEL_PAGINA,
                origem_id__in=origens,
                visibilidade=PUBLICA,
            ).values_list("origem_id", flat=True)
        )

    def excluir_paginas(self, ausentes):
        """Exclusão por ausência: a página sai do cms com o que depende dela
        (CMS-MIG-023)."""
        self.relator.contar("paginas_excluidas", len(ausentes))
        if not ausentes or self.simular:
            return
        with transaction.atomic():
            midias = set(
                Bloco.objects.filter(
                    pagina_id__in=ausentes, midia__isnull=False
                ).values_list("midia_id", flat=True)
            )
            Secao.objects.filter(capa_id__in=ausentes).update(capa=None)
            midias |= self._apagar_itens_de_galeria(ausentes)
            if self._citacoes_apagadas:
                self._apagar(
                    Caminho.objects.filter(
                        origem_papel=self.PAPEL_ENDERECO_DE_REFERENCIA,
                        origem_id__in=self._citacoes_apagadas,
                    )
                )
            self._apagar(Bloco.objects.filter(pagina_id__in=ausentes))
            self._apagar(Caminho.objects.filter(pagina_id__in=ausentes))
            self._apagar(RegraDeAcesso.objects.filter(pagina_id__in=ausentes))
            self._apagar_atalhos(Atalho.objects.filter(pagina_id__in=ausentes))
            for campo in ("parlamentares", "materias", "secoes_relacionadas"):
                through = getattr(Pagina, campo).through
                self._apagar(through.objects.filter(pagina_id__in=ausentes))
            self._apagar(Pagina.objects.filter(pk__in=ausentes))
            self._apagar_midias_sem_uso(midias)

    # --- navegações ----------------------------------------------------------------

    PAPEL_NAVEGACAO = "sigad.navegacao"
    PAPEL_ATALHO = "sigad.classe.atalho"
    PAPEL_ATALHO_DE_DOCUMENTO = "sigad.documento.atalho"
    PAPEIS_DE_ATALHO = (PAPEL_ATALHO, PAPEL_ATALHO_DE_DOCUMENTO)
    PAPEIS_DE_ITEM = ("sigad.classe:", "sigad.relacao:", "sigad.documento:")
    CAMPOS_DO_ATALHO = (
        "rotulo",
        "subtitulo",
        "descricao",
        "icone",
        "codigo_de_transparencia",
        "caminho",
        "externo",
        "owner_id",
        "created",
    )

    def navegacoes(self, plano, apagar=True):
        """Segunda passada: navegações, atalhos, itens e caminhos de redirecionamento,
        achados pela origem. Com ``apagar`` falso, o que sumiu da origem fica: é o
        caso da exclusão retida pelo limite (CMS-NAV-042)."""
        atalhos = self._gravar_atalhos(plano.atalhos, apagar)
        navegacoes = self._gravar_navegacoes(plano.navegacoes, atalhos)
        self._gravar_itens(plano.itens, navegacoes, atalhos, apagar)
        self._apagar_atalhos_ausentes(plano.atalhos, apagar)
        self._gravar_redirecionamentos(plano.redirecionamentos, apagar)

    def _gravar_navegacoes(self, projecoes, atalhos):
        gravadas = {navegacao.chave: navegacao for navegacao in Navegacao.objects.all()}
        mapa = {}
        for projecao in projecoes:
            navegacao = gravadas.get(projecao.chave)
            digital = projecao.digital()
            # o atalho de raiz que não foi gravado deixa a navegação sem raiz
            raiz_id = atalhos.get((self.PAPEL_ATALHO, projecao.raiz_origem_id)) or None
            mudou = navegacao is None or navegacao.projecao_digital != digital
            if not mudou and not self.simular:
                mudou = navegacao.raiz_id != raiz_id
            if mudou:
                self.relator.contar("navegacoes_gravadas")
                if not self.simular:
                    nova = navegacao is None
                    navegacao = navegacao or Navegacao(chave=projecao.chave)
                    navegacao.titulo = projecao.titulo
                    navegacao.raiz_id = raiz_id
                    navegacao.origem_papel = self.PAPEL_NAVEGACAO
                    navegacao.origem_id = projecao.origem_id
                    navegacao.projecao_digital = digital
                    navegacao.modified = self.relogio()
                    if nova:
                        self._criar(navegacao)
                    else:
                        self._alterar(
                            navegacao,
                            [
                                "titulo",
                                "raiz",
                                "origem_papel",
                                "origem_id",
                                "projecao_digital",
                                "modified",
                            ],
                        )
            mapa[projecao.chave] = navegacao.pk if navegacao is not None else 0
        return mapa

    def _gravar_atalhos(self, projecoes, apagar):
        """Devolve, pela origem, papel e id da classe ou do documento, o id do
        atalho."""
        secoes = dict(
            Secao.objects.filter(origem_papel=self.PAPEL_SECAO).values_list(
                "origem_id", "pk"
            )
        )
        paginas = dict(
            Pagina.objects.filter(
                origem_papel=self.PAPEL_PAGINA,
                origem_id__in=[
                    projecao.pagina_origem_id
                    for projecao in projecoes
                    if projecao.pagina_origem_id is not None
                ],
            ).values_list("origem_id", "pk")
        )
        gravados = {
            (atalho.origem_papel, atalho.origem_id): atalho
            for atalho in Atalho.objects.filter(origem_papel__in=self.PAPEIS_DE_ATALHO)
        }
        mapa = {}
        for projecao in projecoes:
            with self.relator.examinando(projecao.origem_papel, projecao.origem_id):
                secao_id = pagina_id = None
                if projecao.secao_origem_id is not None:
                    secao_id = secoes.get(projecao.secao_origem_id)
                    if secao_id is None and not self.simular:
                        self.relator.divergir(
                            "atalho_sem_alvo",
                            projecao.origem_papel,
                            projecao.origem_id,
                            "A seção do atalho não está no cms.",
                        )
                        continue
                if projecao.pagina_origem_id is not None:
                    pagina_id = paginas.get(projecao.pagina_origem_id)
                    if pagina_id is None and not self.simular:
                        self.relator.divergir(
                            "atalho_sem_alvo",
                            projecao.origem_papel,
                            projecao.origem_id,
                            "A página do atalho não está no cms.",
                        )
                        continue
                atalho = gravados.get(projecao.origem)
                digital = projecao.digital()
                mudou = (
                    atalho is None
                    or atalho.projecao_digital != digital
                    or atalho.secao_id != secao_id
                    or atalho.pagina_id != pagina_id
                )
                if mudou:
                    self.relator.contar("atalhos_gravados")
                    if not self.simular:
                        atalho = self._gravar_atalho(
                            atalho, projecao, digital, secao_id, pagina_id
                        )
                mapa[projecao.origem] = atalho.pk if atalho is not None else 0
        return mapa

    def _gravar_atalho(self, atalho, projecao, digital, secao_id, pagina_id=None):
        nova = atalho is None
        atalho = atalho or Atalho(
            origem_papel=projecao.origem_papel, origem_id=projecao.origem_id
        )
        for campo in self.CAMPOS_DO_ATALHO:
            setattr(atalho, campo, getattr(projecao, campo))
        atalho.secao_id, atalho.pagina_id = secao_id, pagina_id
        atalho.projecao_digital = digital
        atalho.modified = projecao.created if nova else self.relogio()
        if nova:
            return self._criar(atalho)
        self._alterar(
            atalho,
            [
                *(campo.removesuffix("_id") for campo in self.CAMPOS_DO_ATALHO),
                "secao",
                "pagina",
                "projecao_digital",
                "modified",
            ],
        )
        return atalho

    def _itens_de_origem(self):
        filtro = None
        for prefixo in self.PAPEIS_DE_ITEM:
            parte = ItemDeNavegacao.objects.filter(origem_papel__startswith=prefixo)
            filtro = parte if filtro is None else filtro | parte
        return filtro

    def _gravar_itens(self, projecoes, navegacoes, atalhos, apagar):
        gravados = {
            (item.origem_papel, item.origem_id): item
            for item in self._itens_de_origem()
        }
        mapa, presentes = {}, set()
        for projecao in projecoes:
            if projecao.pai is not None and projecao.pai not in mapa:
                # o item de cima não foi gravado: este também não é
                continue
            atalho_id = None
            if projecao.atalho is not None:
                if projecao.atalho not in atalhos:
                    continue
                atalho_id = atalhos[projecao.atalho]
            navegacao_id = navegacoes[projecao.chave]
            pai_id = mapa[projecao.pai] if projecao.pai is not None else None
            item = gravados.get(projecao.origem)
            digital = projecao.digital()
            presentes.add(projecao.origem)
            mudou = item is None or item.projecao_digital != digital
            if not mudou and not self.simular:
                mudou = (item.navegacao_id, item.pai_id, item.atalho_id) != (
                    navegacao_id,
                    pai_id,
                    atalho_id,
                )
            if mudou:
                self.relator.contar("itens_gravados")
                if not self.simular:
                    item = self._gravar_item(
                        item, projecao, digital, navegacao_id, pai_id, atalho_id
                    )
            mapa[projecao.origem] = item.pk if item is not None else 0
        ausentes = [
            item.pk for origem, item in gravados.items() if origem not in presentes
        ]
        if apagar:
            self.relator.contar("itens_excluidos", len(ausentes))
            if ausentes and not self.simular:
                self._apagar_itens(ausentes)

    def _gravar_item(self, item, projecao, digital, navegacao_id, pai_id, atalho_id):
        nova = item is None
        item = item or ItemDeNavegacao(
            origem_papel=projecao.origem_papel, origem_id=projecao.origem_id
        )
        item.navegacao_id, item.pai_id, item.atalho_id = (
            navegacao_id,
            pai_id,
            atalho_id,
        )
        for campo in ("ordem", "tipo", "rotulo", "ativo", "coluna", "owner_id"):
            setattr(item, campo, getattr(projecao, campo))
        item.created = projecao.created
        item.projecao_digital = digital
        item.modified = projecao.created if nova else self.relogio()
        if nova:
            return self._criar(item)
        self._alterar(
            item,
            [
                "navegacao",
                "pai",
                "atalho",
                "ordem",
                "tipo",
                "rotulo",
                "ativo",
                "coluna",
                "owner",
                "created",
                "projecao_digital",
                "modified",
            ],
        )
        return item

    def _apagar_atalhos_ausentes(self, projecoes, apagar):
        if not apagar:
            return
        presentes = {projecao.origem for projecao in projecoes}
        ausentes = Atalho.objects.filter(
            pk__in=[
                pk
                for pk, papel, origem_id in Atalho.objects.filter(
                    origem_papel__in=self.PAPEIS_DE_ATALHO
                ).values_list("pk", "origem_papel", "origem_id")
                if (papel, origem_id) not in presentes
            ]
        )
        quantos = ausentes.count()
        self.relator.contar("atalhos_excluidos", quantos)
        if quantos and not self.simular:
            self._apagar_atalhos(ausentes)

    def _apagar_atalhos(self, atalhos):
        """Apaga os atalhos, os itens que os usam e os itens abaixo desses."""
        ids = list(atalhos.values_list("pk", flat=True))
        if not ids:
            return
        filhos = {}
        for pk, pai_id in ItemDeNavegacao.objects.values_list("pk", "pai_id"):
            filhos.setdefault(pai_id, []).append(pk)
        fila = list(
            ItemDeNavegacao.objects.filter(atalho_id__in=ids).values_list(
                "pk", flat=True
            )
        )
        itens = set()
        while fila:
            atual = fila.pop()
            if atual not in itens:
                itens.add(atual)
                fila.extend(filhos.get(atual, ()))
        self._apagar_itens(itens)
        Navegacao.objects.filter(raiz_id__in=ids).update(raiz=None)
        self._apagar(Atalho.objects.filter(pk__in=ids))

    def _apagar_itens(self, ids):
        """O registro de trilha que tinha um destes itens como âncora fica sem âncora
        e aparece na tela de conferência (docs/specs/cms/trilhas.md, CMS-TRI-033)."""
        TrilhaDeRota.objects.filter(ancora_id__in=ids).update(ancora=None)
        self._apagar(ItemDeNavegacao.objects.filter(pk__in=ids))

    def _gravar_redirecionamentos(self, projecoes, apagar):
        """O caminho de redirecionamento de cada classe que redireciona, no endereço
        dela. Nunca toma o endereço de outro alvo (CMS-MIG-094)."""
        papel = self.PAPEL_ENDERECO_DE_SECAO
        gravados = {
            caminho.origem_id: caminho
            for caminho in Caminho.objects.filter(origem_papel=papel)
        }
        presentes = set()
        for projecao in projecoes:
            presentes.add(projecao.origem_id)
            atual = gravados.get(projecao.origem_id)
            if (
                atual is not None
                and atual.endereco == projecao.endereco
                and atual.destino == projecao.destino
            ):
                continue
            with self.relator.examinando(papel, projecao.origem_id):
                de_outro = (
                    Caminho.objects.annotate(minusculo=Lower("endereco"))
                    .filter(minusculo=projecao.endereco.lower())
                    .exclude(origem_papel=papel, origem_id=projecao.origem_id)
                    .exists()
                )
                if de_outro:
                    self.relator.divergir(
                        "endereco_em_uso",
                        papel,
                        projecao.origem_id,
                        "O endereço já é de outro alvo.",
                    )
                    continue
            self.relator.contar("redirecionamentos_gravados")
            if self.simular:
                continue
            if atual is None:
                self._criar(
                    Caminho(
                        endereco=projecao.endereco,
                        destino=projecao.destino,
                        canonico=True,
                        origem_papel=papel,
                        origem_id=projecao.origem_id,
                    )
                )
            else:
                atual.endereco, atual.destino = projecao.endereco, projecao.destino
                atual.secao = atual.pagina = atual.midia = None
                atual.modified = self.relogio()
                self._alterar(
                    atual,
                    ["endereco", "destino", "secao", "pagina", "midia", "modified"],
                )
        if not apagar:
            return
        ausentes = [
            caminho.pk
            for origem_id, caminho in gravados.items()
            if caminho.destino and origem_id not in presentes
        ]
        self.relator.contar("redirecionamentos_excluidos", len(ausentes))
        if ausentes and not self.simular:
            self._apagar(Caminho.objects.filter(pk__in=ausentes))

    # --- regras de acesso ----------------------------------------------------------

    def destaques(self, plano):
        """Segunda passada: os destaques das caixas de publicação
        (docs/specs/cms/capa-destaques.md, CMS-CAP-010 a 014)."""
        GravadorDeDestaques(self.relator, self.simular, self.relogio).gravar(plano)

    def regras(self, projecoes):
        """Segunda passada: as regras de acesso de leitor, achadas pela origem. A regra
        cujo alvo não está no cms, ou que repete outra, não é gravada e sai como
        divergência; a que não vem mais da origem é apagada. A regra criada no próprio
        cms nunca é tocada (CMS-MIG-004)."""
        secoes = dict(
            Secao.objects.filter(origem_papel=self.PAPEL_SECAO).values_list(
                "origem_id", "pk"
            )
        )
        paginas = dict(
            Pagina.objects.filter(origem_papel=self.PAPEL_PAGINA).values_list(
                "origem_id", "pk"
            )
        )
        todas = list(RegraDeAcesso.objects.all())
        gravadas = {
            (regra.origem_papel, regra.origem_id): regra
            for regra in todas
            if regra.origem_id is not None
        }
        dono_da_chave = {
            (r.usuario_id, r.secao_id, r.pagina_id, r.papel): (
                r.origem_papel,
                r.origem_id,
            )
            for r in todas
        }
        presentes = set()
        for projecao in projecoes:
            origem = (projecao.origem_papel, projecao.origem_id)
            with self.relator.examinando(*origem):
                secao_id = secoes.get(projecao.classe_id)
                pagina_id = paginas.get(projecao.documento_id)
                if secao_id is None and pagina_id is None:
                    self.relator.divergir(
                        "regra_sem_alvo", *origem, "O alvo da regra não está no cms."
                    )
                    continue
                chave = (projecao.usuario_id, secao_id, pagina_id, self.PAPEL_LEITOR)
                if dono_da_chave.get(chave, origem) != origem:
                    self.relator.divergir(
                        "regra_repetida", *origem, "Já há regra igual para o usuário."
                    )
                    continue
                presentes.add(origem)
                regra = gravadas.get(origem)
                if regra is not None and chave == (
                    regra.usuario_id,
                    regra.secao_id,
                    regra.pagina_id,
                    regra.papel,
                ):
                    continue
                self.relator.contar("regras_gravadas")
                if regra is not None:
                    # a chave antiga fica livre para outra regra desta execução
                    dono_da_chave.pop(
                        (
                            regra.usuario_id,
                            regra.secao_id,
                            regra.pagina_id,
                            regra.papel,
                        ),
                        None,
                    )
                dono_da_chave[chave] = origem
                if not self.simular:
                    self._gravar_regra(regra, projecao, secao_id, pagina_id)
        ausentes = [
            regra.pk for origem, regra in gravadas.items() if origem not in presentes
        ]
        self.relator.contar("regras_excluidas", len(ausentes))
        if ausentes and not self.simular:
            self._apagar(RegraDeAcesso.objects.filter(pk__in=ausentes))

    def _gravar_regra(self, regra, projecao, secao_id, pagina_id):
        nova = regra is None
        regra = regra or RegraDeAcesso(
            origem_papel=projecao.origem_papel, origem_id=projecao.origem_id
        )
        regra.usuario_id = projecao.usuario_id
        regra.secao_id, regra.pagina_id = secao_id, pagina_id
        regra.papel = self.PAPEL_LEITOR
        regra.owner_id, regra.created = projecao.owner_id, projecao.created
        regra.modified = projecao.created if nova else self.relogio()
        if nova:
            self._criar(regra)
        else:
            self._alterar(
                regra,
                ["usuario", "secao", "pagina", "papel", "owner", "created", "modified"],
            )

    def tirar_do_publico(self, origem_id, visibilidade):
        """Quando a transformação falha e a origem deixou de ser pública, a página do
        destino deixa de ser pública mesmo assim (CMS-MIG-123)."""
        publicas = Pagina.objects.filter(
            origem_papel=self.PAPEL_PAGINA, origem_id=origem_id, visibilidade=PUBLICA
        )
        if publicas.exists():
            self.relator.contar("paginas_tiradas_do_publico")
            if not self.simular:
                publicas.update(visibilidade=visibilidade)

    def publicas_sob_secao_restrita(self):
        return list(
            Pagina.objects.filter(origem_papel=self.PAPEL_PAGINA, visibilidade=PUBLICA)
            .exclude(secao__visibilidade_efetiva=PUBLICA)
            .values_list("origem_id", flat=True)
        )
