"""Mídia pelo cms (docs/specs/cms/midia.md)."""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.cache.backends.locmem import LocMemCache
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from PIL import Image

from cmj.cms.models import Caminho, ItemDeGaleria, Midia, VersaoDeMidia
from cmj.cms.services.s_caminhos import ResolvedorDeCaminhos
from cmj.cms.services.s_despacho import (
    Alvo,
    Decisao,
    Despacho,
    PedidoDeMiniatura,
    TiposLigados,
)
from cmj.cms.services.s_midia import (
    ArquivoDeMidia,
    CaminhoDeArquivo,
    ConfiguracaoDeMidia,
    EntregaEmFluxo,
    EscolhaDeMiniatura,
    FilaDeMiniaturas,
    GeradorDeMiniatura,
    ImagemSubstituta,
    LargurasDeMiniatura,
    LargurasRegistradas,
    NomeSugerido,
    PoliticaDeCache,
    RespostaDeMidia,
    TiposDeEntrega,
)
from cmj.cms.tests.test_acervo import Banco, Pessoas, migrar
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.sigad.models import Documento
from cmj.sigad.models import Midia as MidiaDoSigad
from cmj.sigad.models import VersaoDeMidia as VersaoDoSigad
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db

LOCAL = ConfiguracaoDeMidia.LOCAL_INTERNO


@pytest.fixture
def banco():
    return Banco()


@pytest.fixture
def pessoas(django_user_model):
    return Pessoas(django_user_model)


@pytest.fixture(autouse=True)
def pedidos(monkeypatch):
    """Nenhum teste fala com a fila de verdade: os pedidos de geração ficam aqui."""
    feitos = []
    memoria = LocMemCache("midia-teste", {})
    memoria.clear()

    def anotar(self, versao, largura):
        if self._enfileirar is not None:
            return self._enfileirar(versao, largura)
        feitos.append((versao, largura))

    monkeypatch.setattr(FilaDeMiniaturas, "enfileirar", anotar)
    original = FilaDeMiniaturas.__init__

    def com_memoria(self, maximo, cache=None, enfileirar=None):
        original(self, maximo, cache or memoria, enfileirar)

    monkeypatch.setattr(FilaDeMiniaturas, "__init__", com_memoria)
    return feitos


def despacho_com_midia():
    # o tipo mídia está fora dos aprovados até a conferência da entrega pelo nginx
    # (CMS-MID-005): os testes o ligam como a conferência em desenvolvimento
    return DespachoDoCms(em_conferencia=(DespachoDoCms.TIPO_MIDIA,)).despacho()


@pytest.fixture
def abrir(django_user_model, monkeypatch):
    superusuario = django_user_model.objects.create_superuser(
        email="s@cms.teste", password="x"
    )
    monkeypatch.setattr(DespachanteDoPortal, "_despacho_padrao", despacho_com_midia())

    def pedir(endereco, usuario=None, metodo="get", **cabecalhos):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
            "value"
        ]
        return getattr(cliente, metodo)(f"/{endereco}", **cabecalhos)

    return pedir


class Cena:
    """Um álbum com três fotos, a primeira citada por uma notícia pública."""

    def __init__(self, banco):
        self.banco = banco
        self.album = banco.album("Sessão", 1, fotos=3)
        self.citada, self.solta, self.outra = banco.fotos_de(self.album)
        self.noticia = banco.noticia_citando("Com foto", [self.citada])
        migrar()

    def versao(self, foto):
        return VersaoDeMidia.objects.get(midia__caminhos__endereco=foto.slug)

    def arquivo(self, foto):
        return self.versao(foto).arquivo


@pytest.fixture
def cena(banco):
    return Cena(banco)


def e_substituta(resposta):
    return (
        resposta.status_code == 200
        and resposta["Content-Type"] == ImagemSubstituta.TIPO
        and resposta.content == ImagemSubstituta.CONTEUDO
        and resposta["Cache-Control"] == "no-store"
        and "X-Accel-Redirect" not in resposta
    )


# --- Despacho ----------------------------------------------------------------------


@pytest.mark.spec("CMS-MID-002")
@pytest.mark.spec("CMS-MID-055")
@pytest.mark.parametrize(
    "endereco, esperado",
    [
        ("a/b/foto.512", ("a/b/foto", 512)),
        ("a/b/foto.1", ("a/b/foto", 1)),
        ("a/b/foto.99999", ("a/b/foto", 99999)),
        ("a/b/foto.123456", None),
        ("a/b/foto.512.midia", None),
        ("a/b/foto.jpg", None),
        ("a/b/foto.5a", None),
        ("a/b/foto.-5", None),
        ("a/b/foto.٥١٢", None),
        ("a/b/foto.", None),
        ("a.b/foto.512", None),
        (".512", None),
    ],
)
def test_pedido_de_miniatura_tem_um_ponto_so_e_so_algarismos(endereco, esperado):
    assert PedidoDeMiniatura().de(endereco) == esperado


@pytest.mark.spec("CMS-MID-001")
@pytest.mark.spec("CMS-MID-002")
@pytest.mark.spec("CMS-MID-004")
@pytest.mark.spec("CMS-MID-005")
def test_enderecos_de_midia_sao_do_cms_e_os_demais_com_ponto_do_portal_atual(
    cena, abrir
):
    canonico = cena.citada.slug
    citacao = Caminho.objects.get(
        origem_papel="sigad.referenciaentredocumentos.slug",
        midia__caminhos__endereco=canonico,
    ).endereco
    arquivo = cena.arquivo(cena.citada)
    # o canônico e o de citação entregam a mesma mídia, sem redirecionar
    for endereco in (canonico, citacao):
        resposta = abrir(endereco)
        assert resposta.status_code == 200, endereco
        assert resposta["X-Accel-Redirect"] == LOCAL + arquivo
    assert "X-Accel-Redirect" in abrir(f"{canonico}.512")

    despacho = despacho_com_midia()
    usuario = AnonymousUser()
    assert despacho.decidir("GET", f"/{canonico}.512", usuario).alvo.largura == 512
    assert despacho.decidir("GET", f"/{canonico}", usuario).alvo.largura is None
    for com_ponto in (
        f"/{canonico}.512.midia",
        f"/{canonico}.page",
        f"/{canonico}.jpg",
        f"/{cena.noticia.slug}.512",
        "/nao/existe.512",
    ):
        decisao = despacho.decidir("GET", com_ponto, usuario)
        assert (decisao.destino, decisao.motivo) == ("legado", Decisao.PONTO)
    # só leitura
    assert despacho.decidir("POST", f"/{canonico}.512", usuario).motivo == "metodo"

    # com o tipo mídia desligado, tudo continua com o portal atual
    sem_midia = TiposLigados().registrar("pagina", lambda *a: None)
    desligado = Despacho(sem_midia, ResolvedorDeCaminhos())
    assert desligado.decidir("GET", f"/{canonico}.512", usuario).motivo == "ponto"
    assert desligado.decidir("GET", f"/{canonico}", usuario).motivo == "tipo_nao_ligado"
    assert Alvo.TIPO_MIDIA == ResolvedorDeCaminhos.TIPO_MIDIA == "midia"


# --- Leitura -----------------------------------------------------------------------


@pytest.mark.spec("CMS-MID-010")
@pytest.mark.spec("CMS-MID-011")
@pytest.mark.spec("CMS-MID-012")
@pytest.mark.spec("CMS-MID-050")
@pytest.mark.spec("CMS-MID-052")
@pytest.mark.spec("CMS-MID-053")
def test_quem_nao_le_a_imagem_recebe_a_substituta_e_nada_e_enfileirado(
    cena, pessoas, abrir, pedidos
):
    citada, solta = cena.citada.slug, cena.solta.slug
    # a citada por página pública abre para todos
    assert "X-Accel-Redirect" in abrir(citada)
    # a do acervo sem citação só abre para quem consulta o acervo
    for quem in (None, pessoas.so_restritos, pessoas.por_regra):
        for endereco in (solta, f"{solta}.512", f"{solta}.768", f"{solta}.7"):
            assert e_substituta(abrir(endereco, quem)), (endereco, quem)
    assert pedidos == []
    do_consultor = abrir(solta, pessoas.consultor)
    assert do_consultor["X-Accel-Redirect"] == LOCAL + cena.arquivo(cena.solta)
    assert do_consultor["Cache-Control"] == "private, no-cache"

    # a leitura é conferida a cada pedido: sem a citação, a imagem deixa de abrir
    ItemDeGaleria.objects.all()._raw_delete("default")
    assert e_substituta(abrir(citada))
    assert e_substituta(abrir(f"{citada}.512"))


@pytest.mark.spec("CMS-MID-011")
@pytest.mark.spec("CMS-MID-013")
@pytest.mark.spec("CMS-MID-014")
def test_versao_em_uso_e_a_mais_recente_e_arquivo_que_nao_e_imagem_responde_404(
    cena, pessoas, abrir
):
    versao = cena.versao(cena.citada)
    nova = VersaoDeMidia.objects.create(
        midia=versao.midia,
        arquivo="sigad/2026/nova.jpg",
        tipo_conteudo="image/jpeg",
        created=versao.created.replace(year=versao.created.year + 1),
    )
    assert abrir(cena.citada.slug)["X-Accel-Redirect"] == LOCAL + nova.arquivo

    # documento em PDF do acervo: quem não lê recebe a resposta de inexistente
    VersaoDeMidia.objects.filter(midia=cena.versao(cena.solta).midia).update(
        tipo_conteudo="application/pdf"
    )
    assert abrir(cena.solta.slug).status_code == 404
    em_pdf = abrir(cena.solta.slug, pessoas.consultor)
    assert em_pdf["Content-Type"] == "application/pdf"
    assert em_pdf["Content-Disposition"].startswith("inline;")
    # largura pedida de arquivo que não é imagem: inexistente para quem lê
    assert abrir(f"{cena.solta.slug}.512", pessoas.consultor).status_code == 404

    # a mídia sem versão com arquivo
    VersaoDeMidia.objects.filter(midia=cena.versao(cena.outra).midia).update(arquivo="")
    assert abrir(cena.outra.slug, pessoas.consultor).status_code == 404
    assert e_substituta(abrir(f"{cena.outra.slug}.512", pessoas.consultor))


# --- Entrega -----------------------------------------------------------------------


@pytest.mark.spec("CMS-MID-020")
@pytest.mark.spec("CMS-MID-022")
@pytest.mark.spec("CMS-MID-023")
@pytest.mark.spec("CMS-MID-024")
@pytest.mark.spec("CMS-MID-025")
@pytest.mark.spec("CMS-MID-054")
@pytest.mark.spec("CMS-MID-057")
@pytest.mark.spec("CMS-MID-058")
@pytest.mark.spec("CMS-MID-060")
def test_resposta_indica_o_local_interno_e_nao_leva_o_conteudo(cena, abrir, caplog):
    versao = cena.versao(cena.citada)
    resposta = abrir(cena.citada.slug)
    assert resposta.content == b""
    assert resposta["X-Accel-Redirect"] == LOCAL + versao.arquivo
    assert resposta["Content-Type"] == "image/jpeg"
    assert resposta["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in resposta["Content-Security-Policy"]
    nome = cena.citada.slug.rsplit("/", 1)[-1]
    assert resposta["Content-Disposition"] == f'inline; filename="{nome}.jpg"'
    # nenhum outro cabeçalho mostra o caminho, a origem ou quem enviou
    for chave, valor in resposta.items():
        if chave != "X-Accel-Redirect":
            assert "sigad/" not in valor and cena.banco.sigad.dono.email not in valor
    # só os cabeçalhos: mesmo caminho, mesma conferência
    so_cabecalhos = abrir(cena.citada.slug, metodo="head")
    assert so_cabecalhos["X-Accel-Redirect"] == resposta["X-Accel-Redirect"]

    # tipo que o navegador executa ou monta como página sai para baixar, como genérico
    for perigoso in ("image/svg+xml", "text/html", "application/x-msdownload", ""):
        VersaoDeMidia.objects.filter(pk=versao.pk).update(tipo_conteudo=perigoso)
        baixado = abrir(cena.citada.slug)
        assert baixado["Content-Type"] == "application/octet-stream", perigoso
        assert baixado["Content-Disposition"].startswith("attachment;")
        assert baixado["X-Content-Type-Options"] == "nosniff"

    nomes = NomeSugerido()
    assert nomes.de('a/b/fo"to\r\nx', ".jpg") == "fo-to-x.jpg"
    assert nomes.de("a/b/../..", ".png") == "arquivo.png"
    assert nomes.de("a/relatorio.pdf", ".pdf") == "relatorio.pdf"
    tipos = TiposDeEntrega()
    assert tipos.tipo("IMAGE/JPEG ") == "image/jpeg" and tipos.e_imagem("image/png")
    assert not tipos.e_imagem("application/pdf")


@pytest.mark.spec("CMS-MID-021")
@pytest.mark.spec("CMS-MID-056")
@pytest.mark.parametrize(
    "texto",
    [
        "/etc/passwd",
        "sigad/../../etc/passwd",
        "sigad/a/../b.jpg",
        "sigad/./b.jpg",
        "sigad//b.jpg",
        "outro/b.jpg",
        "sigad/a\r\nX-Accel-Redirect: /x",
        "sigad/a\x00.jpg",
        "sigad\\a.jpg",
        "sigad/",
        "",
        None,
        "sigad/" + "a" * 500,
    ],
)
def test_caminho_que_nao_passa_na_conferencia_e_recusado(texto):
    assert CaminhoDeArquivo.de(texto) is None


@pytest.mark.spec("CMS-MID-021")
@pytest.mark.spec("CMS-MID-031")
@pytest.mark.spec("CMS-MID-056")
def test_caminho_vem_do_registro_e_o_ruim_nao_e_entregue(cena, abrir):
    bom = CaminhoDeArquivo.de("sigad/documento/2026/á b/foto 1.jpg")
    assert bom.miniatura(512).relativo == "sigad/documento/2026/á b/512.foto 1.jpg"
    versao = cena.versao(cena.citada)
    VersaoDeMidia.objects.filter(pk=versao.pk).update(arquivo="sigad/á b/foto 1.jpg")
    # codificado para o cabeçalho
    assert (
        abrir(cena.citada.slug)["X-Accel-Redirect"]
        == LOCAL + "sigad/%C3%A1%20b/foto%201.jpg"
    )
    VersaoDeMidia.objects.filter(pk=versao.pk).update(arquivo="sigad/../segredo.jpg")
    assert e_substituta(abrir(cena.citada.slug))
    # nenhum parâmetro escolhe arquivo, versão, tipo ou nome
    VersaoDeMidia.objects.filter(pk=versao.pk).update(arquivo="sigad/2026/certa.jpg")
    com_parametros = abrir(
        f"{cena.citada.slug}?arquivo=sigad/outra.jpg&versao=1&tipo=text/html&nome=x"
    )
    assert com_parametros["X-Accel-Redirect"] == LOCAL + "sigad/2026/certa.jpg"
    assert com_parametros["Content-Type"] == "image/jpeg"


@pytest.mark.spec("CMS-MID-026")
def test_entrega_em_fluxo_so_no_modo_de_desenvolvimento(tmp_path, settings):
    settings.MEDIA_PROTECTED_ROOT = tmp_path
    settings.DEBUG = False
    assert ConfiguracaoDeMidia.from_settings().em_fluxo is False
    settings.DEBUG = True
    assert ConfiguracaoDeMidia.from_settings().em_fluxo is True

    (tmp_path / "sigad").mkdir()
    (tmp_path / "sigad" / "foto.jpg").write_bytes(b"conteudo")
    arquivo = ArquivoDeMidia(
        caminho=CaminhoDeArquivo.de("sigad/foto.jpg"),
        tipo="image/jpeg",
        nome="foto.jpg",
        no_navegador=True,
        cache="no-cache",
        validador='"1-0-o"',
    )
    resposta = EntregaEmFluxo(tmp_path).responder(arquivo)
    assert b"".join(resposta.streaming_content) == b"conteudo"
    assert resposta["Content-Type"] == "image/jpeg" and resposta["ETag"] == '"1-0-o"'
    assert "X-Accel-Redirect" not in resposta
    faltando = ArquivoDeMidia(
        CaminhoDeArquivo.de("sigad/nao.jpg"), "image/jpeg", "n.jpg", True, "no-cache"
    )
    assert EntregaEmFluxo(tmp_path).responder(faltando) is None


# --- Miniaturas --------------------------------------------------------------------


@pytest.mark.spec("CMS-MID-003")
@pytest.mark.spec("CMS-MID-030")
@pytest.mark.spec("CMS-MID-032")
@pytest.mark.spec("CMS-MID-036")
@pytest.mark.spec("CMS-MID-059")
def test_largura_registrada_recebe_a_miniatura_e_a_que_falta_o_original(
    cena, abrir, pedidos
):
    larguras = LargurasDeMiniatura()
    assert larguras.LISTA == (256, 512, 1024)
    assert [larguras.mais_proxima(n) for n in (24, 96, 128, 300, 768, 5000)] == [
        256,
        256,
        256,
        256,
        1024,
        1024,
    ]
    endereco, versao = cena.citada.slug, cena.versao(cena.citada)
    pasta, nome = versao.arquivo.rsplit("/", 1)

    # largura numérica fora da lista: redireciona para a mais próxima
    fora = abrir(f"{endereco}.768")
    assert (fora.status_code, fora["Location"]) == (302, f"/{endereco}.1024")
    assert abrir(f"{endereco}.96")["Location"] == f"/{endereco}.256"
    assert pedidos == []

    # ainda não examinada: o original, sem cache, e um pedido de geração só
    antes = VersaoDeMidia.objects.get(pk=versao.pk).miniaturas
    with CaptureQueriesContext(connection) as feitas:
        primeira = abrir(f"{endereco}.512")
    assert primeira["X-Accel-Redirect"] == LOCAL + versao.arquivo
    assert primeira["Cache-Control"] == "no-cache"
    abrir(f"{endereco}.512")
    assert pedidos == [(versao.pk, 512)]
    # a requisição não grava no banco
    assert not [
        c["sql"]
        for c in feitas
        if c["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
        and "cms_" in c["sql"]
    ]
    assert VersaoDeMidia.objects.get(pk=versao.pk).miniaturas == antes == ""

    # registrada: a miniatura, com o nome que o portal atual já usa
    VersaoDeMidia.objects.filter(pk=versao.pk).update(
        miniaturas="256=original;512=ok;1024=sem"
    )
    com_miniatura = abrir(f"{endereco}.512")
    assert com_miniatura["X-Accel-Redirect"] == f"{LOCAL}{pasta}/512.{nome}"
    assert com_miniatura["Cache-Control"] == "public, max-age=86400"
    for largura in (256, 1024):
        assert abrir(f"{endereco}.{largura}")["X-Accel-Redirect"] == LOCAL + (
            versao.arquivo
        )
    assert pedidos == [(versao.pk, 512)]


def imagem_em(caminho, largura, altura, formato="JPEG"):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (largura, altura), (10, 80, 160)).save(caminho, format=formato)


@pytest.mark.spec("CMS-MID-031")
@pytest.mark.spec("CMS-MID-033")
@pytest.mark.spec("CMS-MID-034")
@pytest.mark.spec("CMS-MID-035")
def test_gerador_confere_aplica_os_limites_gera_e_registra(cena, tmp_path, pedidos):
    configuracao = ConfiguracaoDeMidia(raiz=str(tmp_path), maximo_de_pontos=3_000_000)
    gerador = GeradorDeMiniatura(configuracao)
    grande, pequena, enorme = (
        cena.versao(foto) for foto in (cena.citada, cena.solta, cena.outra)
    )
    imagem_em(tmp_path / grande.arquivo, 1600, 1200)
    imagem_em(tmp_path / pequena.arquivo, 300, 200)
    imagem_em(tmp_path / enorme.arquivo, 2000, 2000)

    # gera num arquivo provisório e troca o nome: a miniatura fica ao lado do original
    assert gerador.gerar(grande.pk, 512) == "ok"
    destino = tmp_path / CaminhoDeArquivo.de(grande.arquivo).miniatura(512).relativo
    with Image.open(destino) as gerada:
        assert gerada.size == (512, 384)
    assert [p.name for p in destino.parent.iterdir() if "parcial" in p.name] == []
    # a que já existe é só registrada
    marca = destino.stat().st_mtime_ns
    VersaoDeMidia.objects.filter(pk=grande.pk).update(miniaturas="")
    assert gerador.gerar(grande.pk, 512) == "ok"
    assert destino.stat().st_mtime_ns == marca
    # já registrada: nada a fazer; largura fora da lista: nada é gerado
    assert gerador.gerar(grande.pk, 512) is None
    assert gerador.gerar(grande.pk, 768) is None
    assert not (destino.parent / f"768.{destino.name[4:]}").exists()

    # a imagem menor que a largura não ganha miniatura
    assert gerador.gerar(pequena.pk, 512) == "original"
    # pontos demais: recusada pelo cabeçalho, sem gerar
    assert gerador.gerar(enorme.pk, 512) == "sem"
    # arquivo grande demais em bytes
    apertado = GeradorDeMiniatura(
        ConfiguracaoDeMidia(str(tmp_path), maximo_de_bytes=10)
    )
    assert apertado.gerar(grande.pk, 256) == "sem"
    # o que não é JPEG nem PNG, o arquivo que falta e o caminho ruim
    VersaoDeMidia.objects.filter(pk=pequena.pk).update(tipo_conteudo="image/tiff")
    assert gerador.gerar(pequena.pk, 256) == "sem"
    VersaoDeMidia.objects.filter(pk=enorme.pk).update(arquivo="sigad/nao/existe.jpg")
    assert gerador.gerar(enorme.pk, 256) == "sem"
    assert gerador.gerar(999999, 256) is None

    registradas = {
        v.pk: v.miniaturas
        for v in VersaoDeMidia.objects.filter(pk__in=[grande.pk, pequena.pk, enorme.pk])
    }
    assert registradas == {
        grande.pk: "256=sem;512=ok",
        pequena.pk: "256=sem;512=original",
        enorme.pk: "256=sem;512=sem",
    }
    # o texto fora do formato é ignorado, e estado desconhecido não é gravado
    lidas = LargurasRegistradas.de("512=ok;x=1;768=;256=<b>;1024=apagar;;")
    assert lidas.estados == {512: "ok"} and lidas.com(256, "sem").texto() == (
        "256=sem;512=ok"
    )
    with pytest.raises(ValueError):
        lidas.com(256, "qualquer")
    assert len(list(tmp_path.rglob("*.jpg"))) == 4  # três originais e uma miniatura


@pytest.mark.spec("CMS-MID-061")
def test_fila_nao_repete_pedido_pendente_e_tem_teto():
    feitos = []
    memoria = LocMemCache("fila-teste", {})
    memoria.clear()
    fila = FilaDeMiniaturas(2, memoria, lambda v, l: feitos.append((v, l)))
    assert fila.pedir(1, 512) is True
    assert fila.pedir(1, 512) is False  # já pendente
    assert fila.pedir(1, 256) is True
    assert fila.pedir(2, 512) is False  # acima do teto: não é enfileirado
    assert feitos == [(1, 512), (1, 256)]
    fila.concluir(1, 512)
    assert fila.pedir(2, 512) is True
    # a falha ao enfileirar não derruba o pedido nem deixa a trava presa

    def quebrada(versao, largura):
        raise RuntimeError("sem fila")

    com_falha = FilaDeMiniaturas(5, LocMemCache("fila-falha", {}), quebrada)
    assert com_falha.pedir(7, 512) is False
    assert com_falha.pedir(7, 512) is False
    escolha = EscolhaDeMiniatura(fila)
    assert EscolhaDeMiniatura.COM_MINIATURA == "ok" and escolha.fila is fila


# --- Cache -------------------------------------------------------------------------


@pytest.mark.spec("CMS-MID-040")
@pytest.mark.spec("CMS-MID-041")
@pytest.mark.spec("CMS-MID-042")
def test_cache_publico_so_para_o_anonimo_e_nao_alterado_so_para_quem_le(
    cena, pessoas, abrir
):
    endereco = cena.citada.slug
    versao = cena.versao(cena.citada)
    do_anonimo = abrir(endereco)
    assert do_anonimo["Cache-Control"] == "public, max-age=86400"
    validador = do_anonimo["ETag"]
    assert validador == f'"{versao.pk}-0-o"'
    assert abrir(endereco, pessoas.consultor)["Cache-Control"] == "private, no-cache"

    nao_alterada = abrir(endereco, HTTP_IF_NONE_MATCH=validador)
    assert nao_alterada.status_code == 304 and "X-Accel-Redirect" not in nao_alterada
    assert abrir(endereco, HTTP_IF_NONE_MATCH='"outro"').status_code == 200
    # a miniatura tem validador próprio
    VersaoDeMidia.objects.filter(pk=versao.pk).update(miniaturas="512=ok")
    assert abrir(f"{endereco}.512")["ETag"] == f'"{versao.pk}-512-m"'

    # quem não lê não recebe "não alterado": recebe a substituta, sem cache
    solta = cena.versao(cena.solta)
    assert e_substituta(abrir(cena.solta.slug, HTTP_IF_NONE_MATCH=f'"{solta.pk}-0-o"'))
    politica = PoliticaDeCache()
    assert politica.confere('"1-0-o"', 'W/"1-0-o", "x"')
    assert not politica.confere('"1-0-o"', "")


@pytest.mark.spec("CMS-MID-062")
def test_pedido_de_midia_faz_numero_fixo_de_consultas(cena, banco, pessoas):
    resposta = RespostaDeMidia()
    caminho = Caminho.objects.get(endereco=cena.citada.slug)

    def consultas(usuario):
        with CaptureQueriesContext(connection) as feitas:
            resposta.montar(caminho, usuario, largura=512)
        return len(feitas)

    consultas(pessoas.consultor)  # a primeira chamada carrega as permissões da conta
    antes = consultas(AnonymousUser()), consultas(pessoas.consultor)
    for n in range(3):
        banco.noticia_citando(f"Mais {n}", [cena.citada, cena.solta])
    banco.album("Outro", 5, fotos=20)
    migrar()
    caminho = Caminho.objects.get(endereco=cena.citada.slug)
    depois = consultas(AnonymousUser()), consultas(pessoas.consultor)
    assert depois == antes and max(antes) <= 6
    assert Midia.objects.count() > 20 and MidiaDoSigad and VersaoDoSigad and Documento


@pytest.mark.spec("CMS-MID-051")
def test_local_interno_do_servidor_web_so_responde_a_aplicacao():
    """O armazenamento protegido só aparece num bloco do servidor web, e esse bloco é
    interno: de fora, o endereço não existe."""
    import re
    from pathlib import Path

    conf = Path("docker/nginx/cmj_docker.conf").read_text(encoding="utf-8")
    blocos = re.findall(r"location\s+([^\s{]+)\s*\{([^}]*)\}", conf)
    protegidos = [(alvo, corpo) for alvo, corpo in blocos if "media_protected" in corpo]
    assert [alvo for alvo, _ in protegidos] == [LOCAL]
    corpo = protegidos[0][1]
    assert re.search(r"^\s*internal;", corpo, re.M)
    assert "alias /var/cmjatai/cmj_media/media_protected/;" in corpo
    # não redefine o cabeçalho do IP do cliente nem os de cache
    assert "X-Real-IP" not in corpo and "add_header" not in corpo
    # um bloco de servidor só: não há outro por onde o local pudesse abrir
    assert len(re.findall(r"^server\s*\{", conf, re.M)) == 1
