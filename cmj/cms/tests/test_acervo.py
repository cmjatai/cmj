"""Acervo (docs/specs/cms/acervo.md)."""

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from cmj.cms.migrador.configuracao import LimiteDeExclusao, PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import (
    Album,
    Bloco,
    Caminho,
    Divergencia,
    ItemDeGaleria,
    Midia,
    Pagina,
    RegraDeAcesso,
    Secao,
    VersaoDeMidia,
)
from cmj.cms.services.s_acervo import (
    AlbunsDaSecao,
    ConsultaAoAcervo,
    MontadorDoAcervo,
    MontadorDoAlbum,
)
from cmj.cms.services.s_caminhos import ResolvedorDeCaminhos
from cmj.cms.services.s_listagem import NumeroDaPagina
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_CMS_ACERVO, GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, Documento
from cmj.sigad.models import Midia as MidiaDoSigad
from cmj.sigad.models import ReferenciaEntreDocumentos
from cmj.sigad.models import VersaoDeMidia as VersaoDoSigad
from cmj.v8.services import s_menu, s_portal

pytestmark = pytest.mark.django_db

RESTRITO = Documento.STATUS_RESTRICT
PRIVADO = Documento.STATUS_PRIVATE
ALBUM = Documento.TD_BI


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


def album_de(documento):
    return Album.objects.filter(
        origem_papel="sigad.documento", origem_id=documento.id
    ).first()


class Banco:
    """O Banco de Imagens: a seção de entrada e a de um ano, restritas, e os álbuns."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        self.entrada = s.classe("Banco de Imagens", visibilidade=Classe.STATUS_RESTRICT)
        self.ano = s.classe(
            "2026",
            pai=self.entrada,
            template_classe=5,
            visibilidade=Classe.STATUS_RESTRICT,
        )
        self.noticias = s.classe("Noticias")
        self.dia = timezone.now() - timezone.timedelta(days=300)

    def album(self, titulo, dias=0, fotos=3, visibilidade=RESTRITO, **campos):
        """Álbum com as fotos num contêiner, como o editor do portal atual grava."""
        campos.setdefault("public_date", self.dia + timezone.timedelta(days=dias))
        raiz = self.sigad.pagina(
            self.ano, titulo, tipo=ALBUM, visibilidade=visibilidade, **campos
        )
        conteiner = self.sigad.conteiner(raiz)
        for n in range(1, fotos + 1):
            self.sigad.imagem(
                conteiner,
                ordem=n,
                arquivo=f"sigad/2026/album{raiz.id}-foto{n}.jpg",
                titulo=f"Foto {n}",
                descricao=f"<p>Plenário {n}</p>",
                autor="Fotógrafa",
            )
        return raiz

    def fotos_de(self, raiz):
        return list(
            Documento.objects.filter(raiz=raiz, tipo=Documento.TPD_IMAGE).order_by(
                "ordem"
            )
        )

    def noticia_citando(self, titulo, imagens):
        raiz = self.sigad.pagina_simples(self.noticias, titulo, tipo=Documento.TD_NEWS)
        conteiner = Documento.objects.filter(
            raiz=raiz, tipo=Documento.TPD_CONTAINER_SIMPLES
        ).first()
        galeria = self.sigad.parte(conteiner, Documento.TPD_GALLERY, ordem=7)
        for ordem, imagem in enumerate(imagens, 1):
            ReferenciaEntreDocumentos.objects.create(
                referente=galeria, referenciado=imagem, ordem=ordem
            )
        return raiz


class Pessoas:
    """Quem consulta o acervo e lê restritos, quem só tem um dos dois e quem lê a seção
    por regra de acesso."""

    def __init__(self, modelo):
        self.modelo = modelo
        self.consultor = self.criar(
            "consultor", GROUP_SIGAD_VIEW_STATUS_RESTRITOS, GROUP_CMS_ACERVO
        )
        self.so_restritos = self.criar("restritos", GROUP_SIGAD_VIEW_STATUS_RESTRITOS)
        self.so_acervo = self.criar("acervo", GROUP_CMS_ACERVO)
        self.por_regra = self.criar("regra")

    def criar(self, nome, *grupos):
        usuario = self.modelo.objects.create_user(
            email=f"{nome}@cms.teste", password="x"
        )
        for grupo in grupos:
            usuario.groups.add(Group.objects.get(name=grupo))
        return self.modelo.objects.get(pk=usuario.pk)

    def reler(self, usuario):
        """A conta relida do banco: o Django guarda as permissões no objeto."""
        return self.modelo.objects.get(pk=usuario.pk)


@pytest.fixture
def banco():
    return Banco()


@pytest.fixture
def pessoas(django_user_model):
    return Pessoas(django_user_model)


@pytest.fixture
def abrir(django_user_model, monkeypatch):
    superusuario = django_user_model.objects.create_superuser(
        email="s@cms.teste", password="x"
    )
    monkeypatch.setattr(
        DespachanteDoPortal, "_despacho_padrao", DespachoDoCms().despacho()
    )

    def pedir(endereco, usuario=None):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
            "value"
        ]
        return cliente.get(f"/{endereco}")

    return pedir


# --- Cópia -------------------------------------------------------------------------


@pytest.mark.spec("CMS-ACV-001")
@pytest.mark.spec("CMS-ACV-002")
@pytest.mark.spec("CMS-ACV-003")
@pytest.mark.spec("CMS-ACV-007")
def test_album_sem_citacao_e_copiado_inteiro_com_o_caminho(banco):
    raiz = banco.album(
        "Sessão <b>solene</b>", 5, descricao="<p>Fotos da sessão</p>", fotos=3
    )
    conteiner = Documento.objects.get(raiz=raiz, tipo=Documento.TPD_CONTAINER_SIMPLES)
    sem_midia = banco.sigad.parte(conteiner, Documento.TPD_IMAGE, ordem=9)
    publico = banco.album("Aberto", 6, fotos=1, visibilidade=Documento.STATUS_PUBLIC)
    resultado = migrar()

    assert resultado.contagens["albuns_lidos"] == 2
    assert resultado.contagens["albuns_copiados"] == 2
    album = album_de(raiz)
    assert (album.titulo, album.data, album.secao) == (
        "Sessão solene",
        raiz.public_date,
        Secao.objects.get(origem_id=banco.ano.id),
    )
    assert "Fotos da sessão" in album.descricao
    midias = list(album.midias.order_by("ordem"))
    assert [(m.titulo, m.credito, m.ordem) for m in midias] == [
        ("Foto 1", "Fotógrafa", 1),
        ("Foto 2", "Fotógrafa", 2),
        ("Foto 3", "Fotógrafa", 3),
    ]
    # da versão: o caminho, o tipo, quem enviou e a data; nenhum arquivo é aberto
    versao = VersaoDeMidia.objects.get(midia=midias[0])
    assert (versao.arquivo, versao.tipo_conteudo, versao.owner) == (
        f"sigad/2026/album{raiz.id}-foto1.jpg",
        "image/jpeg",
        banco.sigad.dono,
    )
    fotos = banco.fotos_de(raiz)
    assert Caminho.objects.get(midia=midias[0], canonico=True).endereco == fotos[0].slug
    # o endereço de hoje é o caminho canônico do álbum
    caminho = Caminho.objects.get(album=album)
    assert (caminho.endereco, caminho.canonico) == (raiz.slug, True)
    assert ResolvedorDeCaminhos().resolver(raiz.slug, None).tipo == "album"
    assert ResolvedorDeCaminhos().resolver(banco.ano.slug, None).tipo == "secao:acervo"
    # a imagem sem versão com arquivo sai como divergência
    divergencia = Divergencia.objects.get(tipo="imagem_do_acervo_sem_midia")
    assert (divergencia.origem_id, divergencia.raiz_id) == (sem_midia.id, raiz.id)
    # o álbum que era público também é copiado, e nenhum vira página
    assert album_de(publico).midias.count() == 1
    assert not Pagina.objects.filter(origem_id__in=[raiz.id, publico.id]).exists()

    # sem mudança na origem, nada é candidato nem gravado
    de_novo = migrar()
    assert de_novo.contagens["albuns_candidatos"] == 0
    assert de_novo.contagens.get("albuns_copiados", 0) == 0
    assert de_novo.gravacoes == 0


@pytest.mark.spec("CMS-ACV-004")
@pytest.mark.spec("CMS-ACV-044")
def test_album_privado_nao_e_copiado_e_a_imagem_citada_vem_sem_album(banco):
    privado = banco.album("Rascunho sigiloso", 1, visibilidade=PRIVADO)
    foto = banco.fotos_de(privado)[0]
    noticia = banco.noticia_citando("Com foto", [foto])
    migrar()

    assert album_de(privado) is None and not Caminho.objects.filter(
        endereco=privado.slug
    )
    divergencia = Divergencia.objects.get(tipo="album_privado")
    assert divergencia.origem_id == privado.id
    assert "Rascunho" not in divergencia.frase and "sigiloso" not in divergencia.frase
    # a imagem citada continua vindo pela citação, sem álbum
    item = ItemDeGaleria.objects.get(bloco__pagina__origem_id=noticia.id)
    assert item.midia.album is None
    assert Midia.objects.count() == 2  # a da notícia e a citada


@pytest.mark.spec("CMS-ACV-005")
def test_album_e_unidade_de_copia_com_digital_propria_e_teto(banco):
    primeiro = banco.album("Primeiro", 1, fotos=2)
    segundo = banco.album("Segundo", 2, fotos=2)
    citada = banco.fotos_de(primeiro)[0]
    banco.noticia_citando("Com foto", [citada])
    # a task tem teto: cada álbum pesa como dez páginas
    parcial = migrar(teto=10)
    assert parcial.contagens["albuns_candidatos"] == 2
    assert parcial.contagens["albuns_copiados"] == 1
    assert parcial.contagens["albuns_pendentes"] == 1 and parcial.pendentes >= 1
    assert album_de(primeiro).midias.count() == 2 and album_de(segundo) is None
    migrar(teto=10)
    assert album_de(segundo).midias.count() == 2

    # a citação e o álbum gravam o mesmo registro: nada em dobro, nada regravado
    assert (
        Midia.objects.filter(origem_id__isnull=False, album__isnull=False).count() == 4
    )
    assert Album.objects.count() == 2
    assert migrar().gravacoes == 0

    # só o álbum que mudou é candidato
    Documento.objects.filter(pk=banco.fotos_de(segundo)[1].pk).update(titulo="Outra")
    resultado = migrar()
    assert resultado.contagens["albuns_candidatos"] == 1
    assert resultado.contagens["albuns_copiados"] == 1
    assert album_de(segundo).midias.order_by("ordem").last().titulo == "Outra"
    # a simulação relata e não grava
    Documento.objects.filter(pk=segundo.pk).update(titulo="Segundo, revisto")
    simulada = migrar(simular=True)
    assert simulada.contagens["albuns_copiados"] == 1
    assert album_de(segundo).titulo == "Segundo"


@pytest.mark.spec("CMS-ACV-006")
def test_album_que_some_e_apagado_e_a_midia_citada_fica_sem_album(banco, monkeypatch):
    fica = banco.album("Fica", 1, fotos=2)
    sai = banco.album("Sai", 2, fotos=3)
    citada, solta, _outra = banco.fotos_de(sai)
    noticia = banco.noticia_citando("Com foto", [citada])
    migrar()
    assert album_de(sai).midias.count() == 3

    # a imagem que some de um álbum: a que ninguém cita é apagada
    for conjunto in (
        VersaoDoSigad.objects.filter(midia__documento_id=solta.pk),
        MidiaDoSigad.objects.filter(documento_id=solta.pk),
        Documento.objects.filter(pk=solta.pk),
    ):
        conjunto._raw_delete(conjunto.db)
    migrar()
    assert album_de(sai).midias.count() == 2
    assert not Midia.objects.filter(titulo="Foto 2", album=album_de(sai)).exists()

    # acima do limite de exclusão, o álbum ausente fica, e o caso é relatado
    Documento.objects.filter(pk=sai.pk).update(visibilidade=PRIVADO)
    monkeypatch.setattr(LimiteDeExclusao, "cabe", lambda self, a, b: False)
    retida = migrar()
    assert retida.exclusao_retida and album_de(sai) is not None
    monkeypatch.undo()

    # dentro do limite: o álbum sai, a mídia citada fica sem álbum, as demais são apagadas
    resultado = migrar()
    assert resultado.contagens["albuns_excluidos"] == 1
    assert album_de(sai) is None and album_de(fica) is not None
    assert not Caminho.objects.filter(endereco=sai.slug).exists()
    item = ItemDeGaleria.objects.get(bloco__pagina__origem_id=noticia.id)
    assert item.midia.album is None and item.midia.titulo == "Foto 1"
    assert not Midia.objects.filter(titulo="Foto 3").exists()
    assert album_de(fica).midias.count() == 2


# --- Acesso ------------------------------------------------------------------------


@pytest.mark.spec("CMS-ACV-010")
@pytest.mark.spec("CMS-ACV-042")
def test_grupo_do_acervo_so_tem_leitura_e_e_separado_do_de_restritos(pessoas):
    do_acervo = {
        f"{p.content_type.app_label}.{p.codename}"
        for p in Group.objects.get(name=GROUP_CMS_ACERVO).permissions.all()
    }
    assert do_acervo == {
        "cms.list_album",
        "cms.detail_album",
        "cms.list_midia",
        "cms.detail_midia",
    }
    de_restritos = {
        p.codename
        for p in Group.objects.get(
            name=GROUP_SIGAD_VIEW_STATUS_RESTRITOS
        ).permissions.filter(content_type__app_label="cms")
    }
    assert de_restritos == {"ler_conteudo_restrito"}
    # o grupo nasce vazio
    assert Group.objects.get(name=GROUP_CMS_ACERVO).user_set.count() == 2  # os do teste
    consulta = ConsultaAoAcervo()
    assert consulta.permite(pessoas.consultor) and consulta.permite(pessoas.so_acervo)
    assert not consulta.permite(pessoas.so_restritos)
    assert not consulta.permite(AnonymousUser()) and not consulta.permite(None)
    # consultar o acervo não dá leitura de conteúdo restrito
    assert not pessoas.so_acervo.has_perm("cms.ler_conteudo_restrito")


@pytest.mark.spec("CMS-ACV-011")
@pytest.mark.spec("CMS-ACV-012")
@pytest.mark.spec("CMS-ACV-040")
@pytest.mark.spec("CMS-ACV-041")
@pytest.mark.spec("CMS-ACV-042")
@pytest.mark.spec("CMS-ACV-048")
def test_telas_so_abrem_para_quem_le_a_secao_e_consulta_o_acervo(banco, pessoas, abrir):
    restrito = banco.album("Sessão reservada", 1)
    publico = banco.album("Aberto ao público", 2, visibilidade=Documento.STATUS_PUBLIC)
    migrar()
    RegraDeAcesso.objects.create(
        usuario=pessoas.por_regra, secao=Secao.objects.get(origem_id=banco.ano.id)
    )
    por_regra = pessoas.reler(pessoas.por_regra)

    for endereco in (banco.ano.slug, restrito.slug, publico.slug):
        for quem in (None, pessoas.so_restritos, pessoas.so_acervo, por_regra):
            resposta = abrir(endereco, quem)
            assert resposta.status_code == 404, (endereco, quem)
            assert "Location" not in resposta
            corpo = resposta.content.decode()
            assert "Sessão reservada" not in corpo and "Aberto ao público" not in corpo
        resposta = abrir(endereco, pessoas.consultor)
        assert resposta.status_code == 200
        assert "private" in resposta["Cache-Control"]

    # os serviços dizem o mesmo: sem a permissão, nenhum álbum
    secao = Secao.objects.get(origem_id=banco.ano.id)
    albuns = AlbunsDaSecao()
    assert albuns.da(secao, pessoas.consultor).count() == 2
    for quem in (AnonymousUser(), pessoas.so_restritos, por_regra):
        assert albuns.da(secao, quem).count() == 0

    antes = {m: m.objects.count() for m in (Album, Midia, Caminho, Divergencia)}
    assert abrir(restrito.slug, pessoas.consultor).status_code == 200
    assert antes == {m: m.objects.count() for m in antes}


@pytest.mark.spec("CMS-ACV-013")
def test_menu_do_usuario_tem_o_acervo_so_para_quem_o_consulta(banco, pessoas):
    def do_acervo(usuario):
        itens = s_menu.menu_para(usuario, contexto=s_menu.CONTEXTO_USUARIO)
        return [item["url"] for item in itens if item["id"] == "acervo"]

    # sem seção de acervo copiada, o item não existe para ninguém
    assert do_acervo(pessoas.consultor) == []
    banco.album("Sessão", 1, fotos=1)
    migrar()
    # leva à seção de entrada, acima das seções de ano
    assert do_acervo(pessoas.consultor) == [f"/{banco.entrada.slug}"]
    for quem in (pessoas.so_restritos, pessoas.so_acervo, AnonymousUser()):
        assert do_acervo(quem) == []


@pytest.mark.spec("CMS-ACV-043")
def test_api_so_entrega_album_e_midia_sem_citacao_a_quem_consulta_o_acervo(
    banco, pessoas
):
    raiz = banco.album("Sessão reservada", 1, fotos=2)
    citada, solta = banco.fotos_de(raiz)
    banco.noticia_citando("Com foto", [citada])
    migrar()
    album = album_de(raiz)
    da_citada = Midia.objects.get(titulo="Foto 1", album=album)
    da_solta = Midia.objects.get(titulo="Foto 2", album=album)

    def api(usuario):
        cliente = APIClient()
        if usuario is not None:
            cliente.force_login(usuario)
        return cliente

    consultor = api(pessoas.consultor)
    assert consultor.get("/api/cms/album/").status_code == 200
    assert consultor.get(f"/api/cms/album/{album.pk}/").status_code == 200
    assert consultor.get(f"/api/cms/midia/{da_solta.pk}/").status_code == 200
    for quem in (None, pessoas.so_restritos, pessoas.por_regra):
        cliente = api(quem)
        assert cliente.get("/api/cms/album/").status_code in (401, 403)
        assert cliente.get(f"/api/cms/album/{album.pk}/").status_code in (401, 403, 404)
        assert cliente.get(f"/api/cms/midia/{da_solta.pk}/").status_code in (
            401,
            403,
            404,
        )
    # pelos serviços: a mídia citada sai para quem lê a página, sem o álbum
    anonimo = AnonymousUser()
    assert list(Midia.service.visiveis(anonimo, Midia.objects.filter(album=album))) == [
        da_citada
    ]
    assert not Album.service.visiveis(anonimo, Album.objects.all()).exists()
    assert not Album.service.visiveis(
        pessoas.so_restritos, Album.objects.all()
    ).exists()
    assert (
        Midia.service.visiveis(
            pessoas.consultor, Midia.objects.filter(album=album)
        ).count()
        == 2
    )


# --- Lista de álbuns ---------------------------------------------------------------


@pytest.mark.spec("CMS-ACV-020")
@pytest.mark.spec("CMS-ACV-021")
@pytest.mark.spec("CMS-ACV-022")
@pytest.mark.spec("CMS-ACV-045")
@pytest.mark.spec("CMS-ACV-046")
def test_lista_mostra_os_albuns_da_secao_paginados(banco, pessoas, abrir):
    mais_novo = banco.album(
        "Posse & festa", 50, descricao="<p>Fotos da <i>posse</i></p>", fotos=3
    )
    vazio = banco.album("Sem fotos", 49, fotos=0)
    for n in range(24):
        banco.album(f"Álbum {n:02d}", n, fotos=1)
    migrar()
    endereco = banco.ano.slug

    resposta = abrir(endereco, pessoas.consultor)
    html = resposta.content.decode()
    inicio = html.index('<section data-cms="acervo">')
    lista = html[inicio : html.index("</section>", inicio)]
    assert "<h1>2026</h1>" in lista
    assert lista.count('data-cms="cartao-de-album"') == 24
    assert lista.index("Posse &amp; festa") < lista.index("Sem fotos")
    assert lista.index("Sem fotos") < lista.index("Álbum 23")
    assert f'<a href="/{mais_novo.slug}">Posse &amp; festa</a>' in lista
    assert "Fotos da posse" in lista and "<i>posse</i>" not in lista
    assert '<span data-cms="fotos">3 fotos</span>' in lista
    assert '<span data-cms="fotos">0 fotos</span>' in lista
    primeira = banco.fotos_de(mais_novo)[0]
    assert f'src="/{primeira.slug}.512"' in lista
    assert f'<a href="/{vazio.slug}">Sem fotos</a>' in lista
    assert f'href="/{endereco}?page=2" rel="next"' in lista
    for sobra in (banco.sigad.dono.email, "sigad/2026/album"):
        assert sobra not in html
    # trilha: a seção de entrada, acima, com link
    assert f'href="/{banco.entrada.slug}"' in html

    segunda = abrir(f"{endereco}?page=2&x=%3Cy%3E", pessoas.consultor).content.decode()
    assert segunda.count('data-cms="cartao-de-album"') == 2 and "<y>" not in segunda
    for invalida in ("3", "0", "abc"):
        assert (
            abrir(f"{endereco}?page={invalida}", pessoas.consultor).status_code == 404
        )
    # a seção de entrada, que é de lista, mostra o link do ano
    entrada = abrir(banco.entrada.slug, pessoas.consultor)
    assert entrada.status_code == 200
    assert f'<a href="/{endereco}">2026</a>' in entrada.content.decode()


# --- Página do álbum ---------------------------------------------------------------


@pytest.mark.spec("CMS-ACV-030")
@pytest.mark.spec("CMS-ACV-031")
@pytest.mark.spec("CMS-ACV-032")
@pytest.mark.spec("CMS-ACV-033")
@pytest.mark.spec("CMS-ACV-045")
@pytest.mark.spec("CMS-ACV-046")
@pytest.mark.spec("CMS-ACV-047")
def test_pagina_do_album_mostra_a_grade_paginada(banco, pessoas, abrir):
    raiz = banco.album(
        "Sessão & posse",
        5,
        descricao="<p>Fotos <script>alert(1)</script>da sessão</p>",
        fotos=50,
    )
    fotos = banco.fotos_de(raiz)
    Documento.objects.filter(pk=fotos[0].pk).update(
        titulo='Mesa "diretora"',
        descricao="<p>Abertura <script>alert(2)</script></p>",
        autor="Ana <b>Lima</b>",
    )
    migrar()

    resposta = abrir(raiz.slug, pessoas.consultor)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    inicio = html.index('<article data-cms="album">')
    artigo = html[inicio : html.index("</article>", inicio)]
    assert "<h1>Sessão &amp; posse</h1>" in artigo
    assert "da sessão" in artigo and "alert(" not in artigo
    assert '<span data-cms="fotos">50 fotos</span>' in artigo
    assert artigo.count("<img") == 48
    # a miniatura abre a imagem grande, em outra aba, sem dar acesso à página do portal
    assert (
        f'<a href="/{fotos[0].slug}.1024" target="_blank" rel="noopener noreferrer">'
        f'<img src="/{fotos[0].slug}.256" alt="Mesa &quot;diretora&quot;"' in artigo
    )
    assert "Abertura" in artigo and "Ana Lima" in artigo and "<b>Lima" not in artigo
    assert artigo.index(f"/{fotos[0].slug}.256") < artigo.index(f"/{fotos[1].slug}.256")
    assert f'href="/{raiz.slug}?page=2" rel="next"' in artigo
    for sobra in (banco.sigad.dono.email, "sigad/2026/album"):
        assert sobra not in html
    # trilha: as seções acima, com link, e o álbum por último
    assert (
        f'href="/{banco.ano.slug}"' in html and f'href="/{banco.entrada.slug}"' in html
    )

    segunda = abrir(f"{raiz.slug}?page=2&x=%3Cy%3E", pessoas.consultor).content.decode()
    assert segunda.count(".256") == 2 and "<y>" not in segunda
    for invalida in ("3", "0", "abc"):
        assert (
            abrir(f"{raiz.slug}?page={invalida}", pessoas.consultor).status_code == 404
        )
    # não há página própria de imagem no cms: o endereço dela entrega o arquivo
    # (docs/specs/cms/midia.md)
    assert ResolvedorDeCaminhos().resolver(fotos[0].slug, None).tipo == "midia"


@pytest.mark.spec("CMS-ACV-049")
def test_telas_fazem_numero_fixo_de_consultas(banco, pessoas):
    grande = banco.album("Grande", 90, fotos=10)
    for n in range(26):
        banco.album(f"Álbum {n:02d}", n, fotos=2)
    migrar()
    secao = Secao.objects.get(origem_id=banco.ano.id)
    da_lista, do_album = MontadorDoAcervo(), MontadorDoAlbum()
    usuario = pessoas.consultor

    def consultas():
        with CaptureQueriesContext(connection) as lista:
            pronto = da_lista.montar(secao, usuario, NumeroDaPagina())
        with CaptureQueriesContext(connection) as album:
            aberto = do_album.montar(album_de(grande), usuario, NumeroDaPagina())
        return len(lista), len(album) - 1, pronto, aberto

    consultas()  # a primeira chamada carrega as permissões da conta
    lista_antes, album_antes, _, _ = consultas()
    conteiner = Documento.objects.get(raiz=grande, tipo=Documento.TPD_CONTAINER_SIMPLES)
    for n in range(11, 71):
        banco.sigad.imagem(
            conteiner, ordem=n, arquivo=f"sigad/2026/mais{n}.jpg", titulo=f"Foto {n}"
        )
    for n in range(30):
        banco.album(f"Mais {n:02d}", 100 + n, fotos=2)
    migrar()
    lista_depois, album_depois, pronto, aberto = consultas()
    assert lista_depois == lista_antes <= 10
    assert album_depois == album_antes <= 6
    assert len(pronto.cartoes) == 24 and len(aberto.imagens) == 48
    assert aberto.fotos == 70
    assert MontadorDoAcervo.POR_PAGINA == 24 and MontadorDoAlbum.POR_PAGINA == 48
    assert Bloco.objects.count() == 0
