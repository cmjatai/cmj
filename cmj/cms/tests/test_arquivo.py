"""Arquivo no texto: bloco de arquivo (docs/specs/cms/arquivo.md)."""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import Bloco, Caminho, Divergencia, Pagina, VersaoDeMidia
from cmj.cms.services.s_arquivo import NomeDoTipoDeArquivo
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.sigad.models import Documento, Midia
from cmj.sigad.models import VersaoDeMidia as VersaoDoSigad
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db

PDF = "application/pdf"


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


class Redacao:
    def __init__(self):
        self.sigad = CenarioDoSigad()
        self.classe = self.sigad.classe("Noticias")

    def noticia(self, titulo, **campos):
        campos.setdefault("tipo", Documento.TD_NEWS)
        return self.sigad.pagina_simples(self.classe, titulo, **campos)

    def arquivo(self, conteiner, arquivo="sigad/2026/ata.pdf", tipo=PDF, **campos):
        """Parte de arquivo com mídia e uma versão, gravada em lote: o sinal de
        leitura de assinaturas abriria o arquivo, que não existe."""
        campos.setdefault("ordem", 5)
        parte = self.sigad.parte(conteiner, Documento.TPD_FILE, **campos)
        if arquivo is not None:
            midia = Midia.objects.create(documento=parte)
            VersaoDoSigad.objects.bulk_create(
                [
                    VersaoDoSigad(
                        midia=midia,
                        owner=self.sigad.dono,
                        content_type=tipo,
                        file=arquivo,
                        created=timezone.now(),
                    )
                ]
            )
        return parte

    def conteiner(self, raiz, tipo=Documento.TPD_CONTAINER_SIMPLES):
        return Documento.objects.filter(raiz=raiz, tipo=tipo).first()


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


def bloco_de(parte):
    return Bloco.objects.filter(
        origem_papel="sigad.documento", origem_id=parte.id
    ).first()


@pytest.mark.spec("CMS-ARQ-001")
@pytest.mark.spec("CMS-ARQ-002")
@pytest.mark.spec("CMS-ARQ-003")
@pytest.mark.spec("CMS-ARQ-004")
@pytest.mark.spec("CMS-ARQ-021")
def test_parte_de_arquivo_vira_bloco_que_aponta_a_midia(redacao):
    noticia = redacao.noticia("Com ata")
    parte = redacao.arquivo(
        redacao.conteiner(noticia),
        titulo="Ata <b>da</b> sessão",
        descricao="<p>Íntegra</p>",
        autor="Secretaria",
    )
    sem_midia = redacao.arquivo(redacao.conteiner(noticia), arquivo=None, ordem=6)
    sem_arquivo = redacao.arquivo(redacao.conteiner(noticia), arquivo="", ordem=7)
    com_galeria = redacao.noticia("Com parte desconhecida")
    redacao.sigad.parte_desconhecida(com_galeria)
    redacao.sigad.parte(redacao.conteiner(com_galeria), Documento.TPD_GALLERY, ordem=5)
    redacao.arquivo(redacao.conteiner(com_galeria), ordem=6)

    with CaptureQueriesContext(connection) as consultas:
        resultado = migrar()
    assert resultado.contagens["paginas_adiadas"] == 1
    assert not Pagina.objects.filter(origem_id=com_galeria.id).exists()
    bloco = bloco_de(parte)
    assert (bloco.tipo, bloco.titulo, bloco.autor) == (
        "arquivo",
        "Ata da sessão",
        "Secretaria",
    )
    assert (bloco.descricao, bloco.texto, bloco.endereco) == ("<p>Íntegra</p>", "", "")
    versao = VersaoDeMidia.objects.get(midia=bloco.midia)
    assert (versao.arquivo, versao.tipo_conteudo) == ("sigad/2026/ata.pdf", PDF)
    # o endereço da parte é o caminho canônico da mídia
    assert Caminho.objects.get(midia=bloco.midia, canonico=True).endereco == parte.slug
    # sem mídia, ou sem arquivo na versão, a parte não vira bloco e sai como divergência
    assert bloco_de(sem_midia) is None and bloco_de(sem_arquivo) is None
    assert set(
        Divergencia.objects.filter(tipo="arquivo_sem_midia").values_list(
            "origem_id", flat=True
        )
    ) == {sem_midia.id, sem_arquivo.id}
    # a cópia grava só em tabelas do cms: não abre, não mede e não move arquivo
    escritas = {
        c["sql"].split('"')[1]
        for c in consultas
        if c["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
    }
    assert all(tabela.startswith("cms_") for tabela in escritas)
    assert migrar().gravacoes == 0


@pytest.mark.spec("CMS-ARQ-005")
def test_conteiner_de_arquivos_e_tratado_como_conteiner_comum(redacao):
    noticia = redacao.noticia("Com cartilha")
    de_arquivos = redacao.sigad.conteiner(
        noticia, ordem=2, tipo=Documento.TPD_CONTAINER_FILE
    )
    primeiro = redacao.arquivo(de_arquivos, "sigad/2026/a.pdf", ordem=1, titulo="A")
    segundo = redacao.arquivo(de_arquivos, "sigad/2026/b.pdf", ordem=2, titulo="B")
    resultado = migrar()
    assert resultado.contagens["paginas_adiadas"] == 0
    pagina = Pagina.objects.get(origem_id=noticia.id)
    assert list(pagina.blocos.order_by("ordem").values_list("tipo", "origem_id")) == [
        ("texto", pagina.blocos.get(tipo="texto").origem_id),
        ("imagem", pagina.blocos.get(tipo="imagem").origem_id),
        ("arquivo", primeiro.id),
        ("arquivo", segundo.id),
    ]


@pytest.mark.spec("CMS-ARQ-010")
@pytest.mark.spec("CMS-ARQ-011")
@pytest.mark.spec("CMS-ARQ-012")
@pytest.mark.spec("CMS-ARQ-020")
@pytest.mark.spec("CMS-ARQ-022")
@pytest.mark.spec("CMS-ARQ-023")
def test_cartao_do_arquivo_mostra_titulo_tipo_e_link_para_a_midia(redacao, abrir):
    noticia = redacao.noticia("Com arquivos")
    conteiner = redacao.conteiner(noticia)
    ata = redacao.arquivo(
        conteiner,
        titulo='Ata "final"',
        descricao="<p>Íntegra</p>",
        autor="Secretaria & Cia",
    )
    sem_titulo = redacao.arquivo(
        conteiner,
        "sigad/2026/lista.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ordem=6,
    )
    sem_endereco = redacao.arquivo(
        conteiner, "sigad/2026/c.pdf", ordem=7, titulo="Sem endereço"
    )
    migrar()
    Caminho.objects.filter(midia=bloco_de(sem_endereco).midia)._raw_delete("default")

    resposta = abrir(noticia.slug)
    html = resposta.content.decode()
    assert html.count('data-cms="arquivo"') == 2 and "Sem endereço" not in html
    assert (
        f'<a href="/{ata.slug}" target="_blank" rel="noopener noreferrer">'
        "<strong>Ata &quot;final&quot;</strong></a>"
    ) in html
    assert '<small data-cms="tipo-de-arquivo">PDF</small>' in html
    assert "<p>Íntegra</p>" in html and "<small>Secretaria &amp; Cia</small>" in html
    assert (
        f'<a href="/{sem_titulo.slug}" target="_blank" rel="noopener noreferrer"><strong>Arquivo</strong></a>'
        in html
    )
    assert '<small data-cms="tipo-de-arquivo">Documento</small>' in html
    # nem o caminho do armazenamento, nem quem enviou, nem data de revisão
    assert "sigad/2026/" not in html and redacao.sigad.dono.email not in html
    assert "por:" not in html

    nomes = NomeDoTipoDeArquivo()
    assert nomes.de(PDF) == "PDF" and nomes.de(" Application/PDF ") == "PDF"
    assert nomes.de("image/png") == "Imagem" and nomes.de("text/csv") == "Planilha"
    assert nomes.de("application/zip") == "Arquivo" and nomes.de(None) == "Arquivo"


@pytest.mark.spec("CMS-ARQ-022")
def test_bloco_de_arquivo_segue_a_leitura_da_pagina(redacao, abrir):
    restrita = redacao.noticia("Interna", visibilidade=Documento.STATUS_RESTRICT)
    redacao.arquivo(redacao.conteiner(restrita), titulo="Reservado")
    migrar()
    resposta = abrir(restrita.slug)
    assert resposta.status_code == 404 and "Reservado" not in resposta.content.decode()
    assert Bloco.service.visiveis(AnonymousUser(), Bloco.objects.all()).count() == 0
