"""Galeria na página: bloco de galeria, itens, álbum e mídia do acervo
(docs/specs/cms/galeria.md)."""

import pytest
from django.apps import apps
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.test.utils import CaptureQueriesContext

from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import (
    Album,
    Bloco,
    Caminho,
    Divergencia,
    ItemDeGaleria,
    Midia,
    Pagina,
)
from cmj.cms.services.s_html import CAMPOS_DE_TEXTO
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import map_rules
from cmj.sigad.models import Documento, ReferenciaEntreDocumentos
from cmj.v8.services import s_portal
from sapl import sanitize

pytestmark = pytest.mark.django_db

RESTRITO = Documento.STATUS_RESTRICT


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


class Redacao:
    """Um álbum do Banco de Imagens, restrito, e notícias com galeria que o citam."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        self.noticias = s.classe("Noticias")
        self.banco = s.classe("Banco de Imagens", visibilidade=RESTRITO)
        self.album = s.pagina(
            self.banco, "Sessão solene", tipo=Documento.TD_BI, visibilidade=RESTRITO
        )
        conteiner = s.conteiner(self.album)
        self.fotos = [
            s.imagem(
                conteiner,
                ordem=n,
                arquivo=f"sigad/2026/foto{n}.jpg",
                titulo=f"Foto {n}",
                autor="Fotógrafa",
            )
            for n in (1, 2, 3)
        ]
        self.sem_midia = s.parte(conteiner, Documento.TPD_IMAGE, ordem=9)

    def noticia(self, titulo, **campos):
        campos.setdefault("tipo", Documento.TD_NEWS)
        return self.sigad.pagina_simples(self.noticias, titulo, **campos)

    def galeria(self, raiz, imagens, **campos):
        conteiner = Documento.objects.filter(
            raiz=raiz, tipo=Documento.TPD_CONTAINER_SIMPLES
        ).first()
        parte = self.sigad.parte(conteiner, Documento.TPD_GALLERY, ordem=7, **campos)
        citacoes = [
            self.citar(parte, imagem, ordem) for ordem, imagem in enumerate(imagens, 1)
        ]
        return parte, citacoes

    def citar(self, galeria, imagem, ordem, **campos):
        return ReferenciaEntreDocumentos.objects.create(
            referente=galeria, referenciado=imagem, ordem=ordem, **campos
        )

    def imagem_de(self, raiz):
        return Documento.objects.get(raiz=raiz, tipo=Documento.TPD_IMAGE)


@pytest.fixture
def redacao():
    return Redacao()


@pytest.fixture
def abrir(django_user_model, monkeypatch):
    superusuario = django_user_model.objects.create_superuser(
        email="s@cms.teste", password="x"
    )
    monkeypatch.setattr(
        DespachanteDoPortal, "_despacho_padrao", DespachoDoCms().despacho()
    )

    def pedir(endereco):
        cliente = Client(HTTP_HOST="localhost")
        cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
            "value"
        ]
        return cliente.get(f"/{endereco}")

    return pedir


def pagina_de(documento):
    return Pagina.objects.get(origem_papel="sigad.documento", origem_id=documento.id)


def itens_de(parte):
    return list(
        ItemDeGaleria.objects.filter(bloco__origem_id=parte.id).order_by("ordem")
    )


# --- Registros ---------------------------------------------------------------------


@pytest.mark.spec("CMS-GAL-001")
@pytest.mark.spec("CMS-GAL-002")
@pytest.mark.spec("CMS-GAL-003")
def test_album_item_de_galeria_e_midia_de_album(redacao):
    noticia = redacao.noticia("Com galeria")
    parte, _ = redacao.galeria(noticia, redacao.fotos[:2])
    migrar()
    assert {"secao", "titulo", "descricao", "data"} <= {
        c.name for c in Album._meta.fields
    }
    assert {"bloco", "midia", "ordem", "titulo", "descricao", "autor"} <= {
        c.name for c in ItemDeGaleria._meta.fields
    }
    assert {"album", "ordem"} <= {c.name for c in Midia._meta.fields}
    primeiro, segundo = itens_de(parte)
    with pytest.raises(IntegrityError), transaction.atomic():
        ItemDeGaleria.objects.bulk_create(
            [ItemDeGaleria(bloco=primeiro.bloco, midia=segundo.midia, ordem=1)]
        )
    de_texto = Bloco.objects.filter(pagina=primeiro.bloco.pagina, tipo="texto").first()
    with pytest.raises(ValidationError):
        ItemDeGaleria(bloco=de_texto, midia=primeiro.midia, ordem=5).save()
    for chave in ("cms.Album", "cms.ItemDeGaleria"):
        assert CAMPOS_DE_TEXTO.modo(chave, "descricao") == CAMPOS_DE_TEXTO.HTML
        assert "descricao" in sanitize.RICH_TEXT_FIELDS[chave]
    assert (
        CAMPOS_DE_TEXTO.pendencias(
            apps.get_app_config("cms").get_models(), sanitize.RICH_TEXT_FIELDS
        )
        == []
    )


# --- Cópia -------------------------------------------------------------------------


@pytest.mark.spec("CMS-GAL-010")
@pytest.mark.spec("CMS-GAL-011")
@pytest.mark.spec("CMS-GAL-012")
@pytest.mark.spec("CMS-GAL-013")
@pytest.mark.spec("CMS-GAL-014")
@pytest.mark.spec("CMS-GAL-015")
def test_galeria_vira_bloco_com_itens_que_citam_midias(redacao):
    outra = redacao.noticia("Outra notícia")
    de_outra = redacao.imagem_de(outra)
    noticia = redacao.noticia("Com galeria")
    parte, citacoes = redacao.galeria(
        noticia,
        [redacao.fotos[1], redacao.fotos[0], de_outra, redacao.sem_midia],
        titulo="Fotos <b>da</b> sessão",
        descricao="<p>Registro</p>",
    )
    ReferenciaEntreDocumentos.objects.filter(pk=citacoes[0].pk).update(
        titulo="Mesa <i>diretora</i>", descricao="<p>Abertura</p>", autor="Assessoria"
    )
    vazia = redacao.noticia("Galeria vazia")
    parte_vazia, _ = redacao.galeria(vazia, [])

    resultado = migrar()
    assert resultado.contagens["paginas_adiadas"] == 0
    bloco = Bloco.objects.get(origem_id=parte.id)
    assert (bloco.tipo, bloco.titulo, bloco.descricao) == (
        "galeria",
        "Fotos da sessão",
        "<p>Registro</p>",
    )
    itens = itens_de(parte)
    assert [(i.ordem, i.origem_id) for i in itens] == [
        (1, citacoes[0].id),
        (2, citacoes[1].id),
        (3, citacoes[2].id),
    ]
    assert (itens[0].titulo, itens[0].descricao, itens[0].autor) == (
        "Mesa diretora",
        "<p>Abertura</p>",
        "Assessoria",
    )
    # as imagens do Banco de Imagens viram mídias do álbum, que é criado com a seção
    album = Album.objects.get()
    assert (album.origem_id, album.titulo) == (redacao.album.id, "Sessão solene")
    assert album.secao.origem_id == redacao.banco.id
    assert [(i.midia.album_id, i.midia.ordem, i.midia.titulo) for i in itens[:2]] == [
        (album.pk, 2, "Foto 2"),
        (album.pk, 1, "Foto 1"),
    ]
    # o álbum vem inteiro pelo acervo, citada ou não cada foto
    # (docs/specs/cms/acervo.md, CMS-ACV-001)
    assert Midia.objects.filter(album=album).count() == 3
    # a imagem de outra notícia é a mesma mídia do bloco dela, sem álbum
    assert itens[2].midia.album_id is None
    assert itens[2].midia == Bloco.objects.get(origem_id=de_outra.id).midia
    # o endereço da citação é um caminho da mídia, e o canônico é o da imagem
    da_citacao = Caminho.objects.get(endereco=citacoes[0].slug)
    assert (da_citacao.midia, da_citacao.canonico) == (itens[0].midia, False)
    assert Caminho.objects.get(midia=itens[0].midia, canonico=True).endereco == (
        redacao.fotos[1].slug
    )
    # a citação sem mídia e a galeria vazia saem como divergência; a página é copiada
    assert {
        (d.tipo, d.origem_id)
        for d in Divergencia.objects.filter(
            tipo__in=("citacao_sem_midia", "galeria_vazia")
        )
    } == {("citacao_sem_midia", citacoes[3].id), ("galeria_vazia", parte_vazia.id)}
    assert not Bloco.objects.filter(origem_id=parte_vazia.id).exists()
    assert Pagina.objects.filter(origem_id=vazia.id).exists()
    assert migrar().gravacoes == 0


@pytest.mark.spec("CMS-GAL-016")
@pytest.mark.spec("CMS-GAL-017")
def test_mudanca_na_imagem_citada_e_citacao_retirada(redacao):
    outra = redacao.noticia("Outra notícia")
    solta = redacao.sigad.pagina_simples(redacao.noticias, "Só para ceder a imagem")
    da_solta = redacao.imagem_de(solta)
    noticia = redacao.noticia("Com galeria")
    parte, citacoes = redacao.galeria(noticia, [redacao.fotos[0], da_solta])
    migrar()
    do_album, de_fora = (item.midia for item in itens_de(parte))

    # a mudança na imagem citada é percebida e chega à mídia
    Documento.objects.filter(pk=redacao.fotos[0].pk).update(titulo="Foto renomeada")
    resultado = migrar()
    assert resultado.contagens["paginas_candidatas"] == 1
    do_album.refresh_from_db()
    assert do_album.titulo == "Foto renomeada"

    # as duas citações saem da galeria
    for citacao in citacoes:
        ReferenciaEntreDocumentos.objects.filter(pk=citacao.pk)._raw_delete("default")
    migrar()
    assert not ItemDeGaleria.objects.exists()
    assert not Bloco.objects.filter(tipo="galeria").exists()
    assert not Caminho.objects.filter(endereco__in=[c.slug for c in citacoes]).exists()
    assert Divergencia.objects.filter(tipo="galeria_vazia").exists()
    # a mídia de álbum fica; a da outra página continua, porque um bloco dela a usa
    assert Midia.objects.filter(pk=do_album.pk).exists()
    assert Midia.objects.filter(pk=de_fora.pk).exists()
    # sem a página que a usava e sem citação, a mídia que não é de álbum é apagada
    redacao.sigad.apagar(solta)
    migrar()
    assert not Midia.objects.filter(pk=de_fora.pk).exists()
    assert Midia.objects.filter(pk=do_album.pk).exists() and outra.id


# --- Leitura -----------------------------------------------------------------------


@pytest.mark.spec("CMS-GAL-020")
@pytest.mark.spec("CMS-GAL-021")
@pytest.mark.spec("CMS-GAL-040")
@pytest.mark.spec("CMS-GAL-041")
@pytest.mark.spec("CMS-GAL-045")
def test_imagem_do_acervo_so_chega_por_pagina_que_a_cita(
    redacao, abrir, django_user_model
):
    publica = redacao.noticia("Pública")
    parte, _ = redacao.galeria(publica, [redacao.fotos[0]])
    interna = redacao.noticia("Interna", visibilidade=RESTRITO)
    da_interna, citacoes = redacao.galeria(interna, [redacao.fotos[1]])
    migrar()
    anonimo = AnonymousUser()
    superusuario = django_user_model.objects.get(email="s@cms.teste")
    citada, so_na_interna = itens_de(parte)[0].midia, itens_de(da_interna)[0].midia

    # a imagem restrita do acervo que uma página pública cita é lida por qualquer pessoa
    visiveis = Midia.service.visiveis(anonimo, Midia.objects.all())
    assert citada in visiveis and so_na_interna not in visiveis
    assert so_na_interna in Midia.service.visiveis(superusuario, Midia.objects.all())
    itens = ItemDeGaleria.service.visiveis(anonimo, ItemDeGaleria.objects.all())
    assert [i.bloco.origem_id for i in itens] == [parte.id]
    # o álbum é interno
    assert Album.service.visiveis(anonimo, Album.objects.all()).count() == 0
    assert Album.service.visiveis(superusuario, Album.objects.all()).count() == 1
    assert Album.service.pode(anonimo, "list") is False
    # a galeria da página que o usuário não lê não entrega nem os endereços
    resposta = abrir(interna.slug)
    assert resposta.status_code == 404
    assert citacoes[0].slug not in resposta.content.decode()
    assert not [
        chave
        for chave, publicas in map_rules.rules_patterns_public.items()
        if chave.startswith("cms:") and publicas
    ]


# --- Exibição ----------------------------------------------------------------------


@pytest.mark.spec("CMS-GAL-030")
@pytest.mark.spec("CMS-GAL-031")
@pytest.mark.spec("CMS-GAL-032")
@pytest.mark.spec("CMS-GAL-042")
@pytest.mark.spec("CMS-GAL-043")
def test_galeria_aparece_como_grade_de_miniaturas(redacao, abrir):
    noticia = redacao.noticia("Com galeria")
    parte, citacoes = redacao.galeria(
        noticia,
        redacao.fotos,
        titulo='Fotos "da" sessão',
        descricao="<p>Registro</p>",
    )
    ReferenciaEntreDocumentos.objects.filter(pk=citacoes[0].pk).update(
        titulo="Mesa & plenário", autor="Assessoria"
    )
    migrar()
    # o item cuja mídia fica sem endereço não é exibido
    sem_endereco = itens_de(parte)[2]
    Caminho.objects.filter(midia=sem_endereco.midia)._raw_delete("default")

    html = abrir(noticia.slug).content.decode()
    assert html.count("<li>") >= 2 and 'data-cms="galeria"' in html
    assert "<h2>Fotos &quot;da&quot; sessão</h2>" in html and "<p>Registro</p>" in html
    # miniatura e imagem grande, no endereço da citação, em larguras da lista fechada
    assert (
        f'<a href="/{citacoes[0].slug}.1024"><img src="/{citacoes[0].slug}.256" '
        'alt="Mesa &amp; plenário" loading="lazy" width="256"></a>'
    ) in html
    assert "<small>Mesa &amp; plenário <span>Assessoria</span></small>" in html
    # sem título próprio, vale o da mídia; o crédito vem dela
    assert f'<img src="/{citacoes[1].slug}.256" alt="Foto 2"' in html
    assert "<small>Foto 2 <span>Fotógrafa</span></small>" in html
    assert citacoes[2].slug not in html
    # sem JavaScript e sem o caminho do armazenamento
    assert "data-v8-island" not in html and "sigad/2026/foto" not in html


@pytest.mark.spec("CMS-GAL-044")
def test_pagina_com_galeria_faz_numero_fixo_de_consultas(redacao, abrir):
    uma = redacao.noticia("Uma galeria")
    redacao.galeria(uma, redacao.fotos[:1])
    duas = redacao.noticia("Duas galerias")
    redacao.galeria(duas, redacao.fotos)
    redacao.galeria(duas, redacao.fotos[1:])
    migrar()

    def consultas_de(documento):
        abrir(documento.slug)
        with CaptureQueriesContext(connection) as consultas:
            assert abrir(documento.slug).status_code == 200
        return len([c for c in consultas if '"cms_' in c["sql"]])

    assert consultas_de(uma) == consultas_de(duas)
