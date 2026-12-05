"""Pacote das fotos da galeria e do álbum do acervo (docs/specs/cms/pacote-galeria.md)."""

import zipfile
from unittest import mock

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

import sapl.api.urls  # noqa: F401  (registra os viewsets)
from cmj.cms.models import Caminho, ItemDeGaleria, Pacote, Pagina, VersaoDeMidia
from cmj.cms.services.s_despacho import Alvo, Despacho
from cmj.cms.services.s_midia import ConfiguracaoDeMidia
from cmj.cms.services.s_pacote import (
    PAGINA,
    CaminhoDePacote,
    ConteudoDoPacote,
    FilaDePacotes,
    GeradorDePacote,
    LimitesDoPacote,
    NomesNoPacote,
)
from cmj.cms.tests.test_galeria import Redacao, migrar
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.cms.views.v_pacote import DisponibilidadeDoPacote
from cmj.sigad.models import Documento
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db

CACHE_REAL = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


class FilaDeTeste(FilaDePacotes):
    """A fila com o cache real de teste, que guarda os pedidos em vez de enfileirar."""

    def __init__(self, maximo=50):
        from django.core.cache import cache

        self.pedidos = []
        super().__init__(maximo, cache=cache, enfileirar=self._guardar)

    def _guardar(self, tipo, alvo_id):
        self.pedidos.append((tipo, alvo_id))


@pytest.fixture
def armazenamento(tmp_path, settings):
    settings.MEDIA_PROTECTED_ROOT = tmp_path
    settings.CACHES = CACHE_REAL
    from django.core.cache import cache

    cache.clear()
    yield tmp_path
    cache.clear()


@pytest.fixture
def com_fotos(armazenamento):
    """Uma notícia com galeria de três fotos, uma citada duas vezes, e outra sem galeria;
    os arquivos das fotos no armazenamento provisório."""
    redacao = Redacao()
    redacao.com_galeria = redacao.noticia("Com fotos")
    redacao.galeria(
        redacao.com_galeria, [*redacao.fotos, redacao.fotos[0]], titulo="Galeria"
    )
    redacao.sem_galeria = redacao.noticia("Sem fotos")
    redacao.restrita = redacao.noticia(
        "Reservada", visibilidade=Documento.STATUS_RESTRICT
    )
    redacao.galeria(redacao.restrita, redacao.fotos[:1])
    migrar()
    for versao in VersaoDeMidia.objects.all():
        destino = armazenamento / versao.arquivo
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(f"imagem {versao.pk} ".encode() * 100)
    redacao.pagina = Pagina.objects.get(origem_id=redacao.com_galeria.id)
    redacao.endereco = Caminho.objects.get(
        canonico=True, pagina=redacao.pagina
    ).endereco
    return redacao


def gerador(armazenamento, **limites):
    return GeradorDePacote(
        configuracao=ConfiguracaoDeMidia(raiz=str(armazenamento)),
        limites=LimitesDoPacote(**limites),
        fila=FilaDeTeste(),
    )


@pytest.fixture
def abrir(django_user_model, monkeypatch):
    superusuario = django_user_model.objects.create_superuser(
        email="s@cms.teste", password="x"
    )
    fila = FilaDeTeste()
    monkeypatch.setattr(
        DespachanteDoPortal,
        "_despacho_padrao",
        DespachoDoCms(em_conferencia=(Alvo.TIPO_PACOTE,)).despacho(),
    )
    monkeypatch.setattr(DisponibilidadeDoPacote, "ligado", lambda self: True)
    monkeypatch.setattr(FilaDePacotes, "from_settings", classmethod(lambda cls: fila))

    def pedir(endereco, usuario=None, **cabecalhos):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
            "value"
        ]
        return cliente.get(f"/{endereco}", **cabecalhos)

    pedir.fila = fila
    return pedir


# --- Conteúdo e geração --------------------------------------------------------------


@pytest.mark.spec("CMS-PAC-001")
@pytest.mark.spec("CMS-PAC-002")
@pytest.mark.spec("CMS-PAC-010")
@pytest.mark.spec("CMS-PAC-012")
@pytest.mark.spec("CMS-PAC-013")
@pytest.mark.spec("CMS-PAC-014")
@pytest.mark.spec("CMS-PAC-034")
@pytest.mark.spec("CMS-PAC-035")
def test_gerador_monta_o_pacote_com_os_originais_e_os_creditos(
    com_fotos, armazenamento
):
    estado = gerador(armazenamento).gerar(PAGINA, com_fotos.pagina.pk)
    assert estado == Pacote.Estado.PRONTO
    pacote = Pacote.objects.get(pagina=com_fotos.pagina)
    assert (pacote.imagens, pacote.caminho.startswith("cms/pacotes/pagina-")) == (
        3,
        True,
    )
    arquivo = armazenamento / pacote.caminho
    assert pacote.tamanho == arquivo.stat().st_size
    with zipfile.ZipFile(arquivo) as lido:
        nomes = lido.namelist()
        # a foto repetida entra uma vez, na primeira posição; os nomes vêm do título
        assert nomes == [
            "001-foto-1.jpg",
            "002-foto-2.jpg",
            "003-foto-3.jpg",
            "creditos.txt",
        ]
        assert {info.compress_type for info in lido.infolist()} == {zipfile.ZIP_STORED}
        primeira = VersaoDeMidia.objects.filter(
            midia_id=ItemDeGaleria.objects.filter(bloco__pagina=com_fotos.pagina)
            .order_by("ordem")
            .first()
            .midia_id
        ).first()
        assert (
            lido.read("001-foto-1.jpg")
            == (armazenamento / primeira.arquivo).read_bytes()
        )
        creditos = lido.read("creditos.txt").decode()
        assert "Com fotos" in creditos and f"/{com_fotos.endereco}" in creditos
        assert "Foto 1" in creditos
    # nenhum arquivo provisório fica para trás
    assert not list(armazenamento.rglob("*.parcial"))


@pytest.mark.spec("CMS-PAC-011")
def test_so_imagens_com_arquivo_entram_e_o_resto_e_contado(com_fotos):
    VersaoDeMidia.objects.filter(arquivo__endswith="foto3.jpg").update(
        tipo_conteudo="application/pdf"
    )
    conteudo = ConteudoDoPacote().de(PAGINA, com_fotos.pagina.pk)
    assert (conteudo.total, conteudo.fora) == (2, 1)


@pytest.mark.spec("CMS-PAC-031")
@pytest.mark.spec("CMS-PAC-036")
def test_conteudo_novo_gera_pacote_novo_e_apaga_o_anterior(com_fotos, armazenamento):
    gerar = gerador(armazenamento)
    gerar.gerar(PAGINA, com_fotos.pagina.pk)
    anterior = Pacote.objects.get(pagina=com_fotos.pagina).caminho
    # o mesmo conteúdo não gera de novo
    gerar.gerar(PAGINA, com_fotos.pagina.pk)
    assert Pacote.objects.get(pagina=com_fotos.pagina).caminho == anterior
    ItemDeGaleria.objects.filter(bloco__pagina=com_fotos.pagina).order_by(
        "-ordem"
    ).first().delete()
    ItemDeGaleria.objects.filter(bloco__pagina=com_fotos.pagina, ordem=3).delete()
    gerar.gerar(PAGINA, com_fotos.pagina.pk)
    novo = Pacote.objects.get(pagina=com_fotos.pagina)
    assert novo.caminho != anterior and novo.imagens == 2
    assert not (armazenamento / anterior).exists()
    assert (armazenamento / novo.caminho).exists()


@pytest.mark.spec("CMS-PAC-033")
def test_limites_de_imagens_e_de_tamanho(com_fotos, armazenamento):
    assert (
        gerador(armazenamento, imagens_da_pagina=2).gerar(PAGINA, com_fotos.pagina.pk)
        == Pacote.Estado.ACIMA_DO_LIMITE
    )
    pacote = Pacote.objects.get(pagina=com_fotos.pagina)
    assert (pacote.motivo, pacote.caminho) == ("3 imagens", "")
    Pacote.objects.all().delete()
    assert (
        gerador(armazenamento, maximo_de_bytes=10).gerar(PAGINA, com_fotos.pagina.pk)
        == Pacote.Estado.ACIMA_DO_LIMITE
    )
    assert not list(armazenamento.rglob("*.zip"))


@pytest.mark.spec("CMS-PAC-037")
def test_falha_deixa_sem_pacote_e_libera_o_pedido(com_fotos, armazenamento):
    da_galeria = ItemDeGaleria.objects.filter(bloco__pagina=com_fotos.pagina).first()
    (
        armazenamento
        / VersaoDeMidia.objects.filter(midia_id=da_galeria.midia_id).first().arquivo
    ).unlink()
    gerar = gerador(armazenamento)
    assert gerar.gerar(PAGINA, com_fotos.pagina.pk) is None
    assert not Pacote.objects.exists()
    assert not list(armazenamento.rglob("*.parcial"))


@pytest.mark.spec("CMS-PAC-073")
@pytest.mark.spec("CMS-PAC-075")
def test_nomes_saneados_e_caminho_so_no_prefixo_de_pacotes(com_fotos):
    from cmj.cms.services.s_pacote import ItemDoPacote

    caminho = CaminhoDePacote.de("cms/pacotes/pagina-1-abc.zip")
    item = ItemDoPacote(1, 1, caminho, "image/jpeg", titulo="../../etc/passwd Ção")
    repetido = ItemDoPacote(2, 2, caminho, "image/jpeg", titulo="../../etc/passwd Ção")
    nomes = NomesNoPacote().de([item, repetido])
    assert nomes[0] == "001-etc-passwd-cao.jpg"
    assert len(set(nomes)) == 2
    assert all("/" not in nome and ".." not in nome for nome in nomes)
    assert CaminhoDePacote.de("sigad/2026/foto.jpg") is None
    assert CaminhoDePacote.de("cms/pacotes/../x.zip") is None


# --- Endereço, espera e entrega ------------------------------------------------------


@pytest.mark.spec("CMS-PAC-020")
@pytest.mark.spec("CMS-PAC-030")
@pytest.mark.spec("CMS-PAC-032")
@pytest.mark.spec("CMS-PAC-043")
def test_primeiro_pedido_responde_a_espera_e_pede_uma_geracao(com_fotos, abrir):
    resposta = abrir(f"{com_fotos.endereco}.zip")
    assert resposta.status_code == 202
    assert resposta["Retry-After"] == "10"
    assert resposta["Cache-Control"] == "no-store"
    html = resposta.content.decode()
    assert 'data-cms="pacote-espera"' in html
    # a ilha confere sem recarregar: nada de atualização automática da página
    assert 'data-vue-island="cms-pacote-espera"' in html
    assert 'http-equiv="refresh"' not in html
    assert "Tente de novo" not in html
    # o título vale também depois que a ilha diz que as fotos estão prontas
    assert '<h1 class="v8-pagina-titulo">Baixar as fotos</h1>' in html
    assert abrir(f"{com_fotos.endereco}.zip").status_code == 202
    # uma geração por alvo e conteúdo enquanto houver uma pendente
    assert abrir.fila.pedidos == [(PAGINA, com_fotos.pagina.pk)]
    # a requisição não gravou nada no banco
    assert not Pacote.objects.exists()


@pytest.mark.spec("CMS-PAC-040")
@pytest.mark.spec("CMS-PAC-041")
@pytest.mark.spec("CMS-PAC-042")
def test_pacote_pronto_sai_pelo_servidor_web(com_fotos, abrir, armazenamento):
    gerador(armazenamento).gerar(PAGINA, com_fotos.pagina.pk)
    pacote = Pacote.objects.get(pagina=com_fotos.pagina)
    resposta = abrir(f"{com_fotos.endereco}.zip")
    assert resposta.status_code == 200
    assert resposta["X-Accel-Redirect"] == f"/midiaprotegida/{pacote.caminho}"
    assert resposta["Content-Type"] == "application/zip"
    assert resposta["X-Content-Type-Options"] == "nosniff"
    nome = com_fotos.endereco.rsplit("/", 1)[-1]
    assert resposta["Content-Disposition"] == f'attachment; filename="{nome}.zip"'
    assert resposta["Cache-Control"].startswith("public")
    validador = resposta["ETag"]
    assert (
        abrir(f"{com_fotos.endereco}.zip", HTTP_IF_NONE_MATCH=validador).status_code
        == 304
    )


@pytest.mark.spec("CMS-PAC-021")
@pytest.mark.spec("CMS-PAC-070")
@pytest.mark.spec("CMS-PAC-074")
def test_pedido_sem_galeria_de_secao_ou_restrito_e_inexistente(com_fotos, abrir):
    sem = Caminho.objects.get(
        canonico=True, pagina__origem_id=com_fotos.sem_galeria.id
    ).endereco
    restrita = Caminho.objects.get(
        canonico=True, pagina__origem_id=com_fotos.restrita.id
    ).endereco
    secao = Caminho.objects.filter(canonico=True, secao__isnull=False).first().endereco
    for endereco in (sem, restrita, secao, "nao-existe-nada"):
        assert abrir(f"{endereco}.zip").status_code == 404, endereco
    assert abrir.fila.pedidos == []


@pytest.mark.spec("CMS-PAC-022")
def test_apelido_leva_ao_pacote_no_canonico(com_fotos, abrir):
    Caminho.objects.create(
        endereco="portal/antigo/com-fotos", canonico=False, pagina=com_fotos.pagina
    )
    resposta = abrir("portal/antigo/com-fotos.zip")
    assert (resposta.status_code, resposta["Location"]) == (
        301,
        f"/{com_fotos.endereco}.zip",
    )


@pytest.mark.spec("CMS-PAC-003")
@pytest.mark.spec("CMS-PAC-023")
def test_outros_sufixos_e_o_zipfile_continuam_com_o_portal_atual(
    com_fotos, monkeypatch
):
    despacho = DespachoDoCms().despacho()
    for endereco in (f"{com_fotos.endereco}.pdf", f"{com_fotos.endereco}.zip.zip"):
        assert not despacho.decidir("GET", endereco, None).e_do_cms, endereco
    # sem o tipo ligado, que é a volta atrás, o .zip também fica com o portal atual
    monkeypatch.setattr(
        DespachoDoCms,
        "APROVADOS",
        tuple(t for t in DespachoDoCms.APROVADOS if t != Alvo.TIPO_PACOTE),
    )
    assert (
        not DespachoDoCms()
        .despacho()
        .decidir("GET", f"{com_fotos.endereco}.zip", None)
        .e_do_cms
    )
    assert isinstance(despacho, Despacho)


@pytest.mark.spec("CMS-PAC-072")
@pytest.mark.spec("CMS-PAC-076")
def test_parametros_nao_mudam_nada_e_as_consultas_sao_fixas(com_fotos, abrir):
    def consultas(endereco):
        with CaptureQueriesContext(connection) as capturadas:
            resposta = abrir(endereco)
        return resposta, len([c for c in capturadas if '"cms_' in c["sql"]])

    consultas(f"{com_fotos.endereco}.zip")
    com, n_com = consultas(f"{com_fotos.endereco}.zip?imagens=1&largura=10&nome=x")
    sem, n_sem = consultas(f"{com_fotos.endereco}.zip")
    assert com.status_code == sem.status_code == 202
    assert n_com == n_sem


@pytest.mark.spec("CMS-PAC-071")
def test_pacote_nao_e_publico_na_api(com_fotos):
    from cmj.cms.services.s_campos import CAMPOS_RESERVADOS

    assert APIClient().get("/api/cms/pacote/").status_code in (401, 403)
    assert "caminho" in CAMPOS_RESERVADOS.de_ninguem["cms.Pacote"]


# --- Botão ---------------------------------------------------------------------------


@pytest.mark.spec("CMS-PAC-050")
@pytest.mark.spec("CMS-PAC-051")
@pytest.mark.spec("CMS-PAC-052")
def test_botao_depois_da_galeria_com_numero_e_tamanho(com_fotos, abrir, armazenamento):
    html = abrir(com_fotos.endereco).content.decode()
    assert html.count('data-cms="pacote"') == 1
    assert html.index('data-cms="galeria"') < html.index('data-cms="pacote"')
    assert f'href="/{com_fotos.endereco}.zip"' in html
    # link comum: com o atributo download, o navegador salvaria a página de espera
    assert f'href="/{com_fotos.endereco}.zip">' in html
    assert "Baixar as fotos (3 imagens)" in html
    # pronto, o botão diz o tamanho
    gerador(armazenamento).gerar(PAGINA, com_fotos.pagina.pk)
    html = abrir(com_fotos.endereco).content.decode()
    assert "Baixar as fotos (3 imagens, " in html
    # acima do limite, não aparece
    Pacote.objects.update(estado=Pacote.Estado.ACIMA_DO_LIMITE)
    assert 'data-cms="pacote"' not in abrir(com_fotos.endereco).content.decode()
    # sem galeria, não aparece; sem o tipo ligado, também não
    sem = Caminho.objects.get(
        canonico=True, pagina__origem_id=com_fotos.sem_galeria.id
    ).endereco
    assert 'data-cms="pacote"' not in abrir(sem).content.decode()
    with mock.patch.object(DisponibilidadeDoPacote, "ligado", lambda self: False):
        Pacote.objects.all().delete()
        assert 'data-cms="pacote"' not in abrir(com_fotos.endereco).content.decode()


# --- Conferência ---------------------------------------------------------------------


class ColetorDeTeste:
    def __init__(self, abrir):
        self.abrir = abrir

    def pedir(self, endereco, v8):
        resposta = self.abrir(endereco)
        resposta.text = resposta.content.decode(errors="ignore")
        return resposta


@pytest.mark.spec("CMS-PAC-060")
@pytest.mark.spec("CMS-PAC-061")
@pytest.mark.spec("CMS-PAC-062")
def test_conferencia_compara_as_imagens_com_as_citacoes_do_portal_atual(
    com_fotos, abrir
):
    from cmj.cms.conferencia.conferencia import ResultadoDaConferencia
    from cmj.cms.conferencia.pacote import ConferidorDePacotes

    resultado = ResultadoDaConferencia()
    ConferidorDePacotes(ColetorDeTeste(abrir)).comparar(resultado)
    assert resultado.diferencas == []
    assert resultado.contagens["pacote_paginas_conferidas"] == 1
    assert resultado.contagens["pacote_telas_conferidas"] == 1
    # o item que some do cms é apontado
    ItemDeGaleria.objects.filter(bloco__pagina=com_fotos.pagina, ordem=2).delete()
    resultado = ResultadoDaConferencia()
    ConferidorDePacotes(ColetorDeTeste(abrir)).comparar(resultado)
    assert [d.campo for d in resultado.diferencas] == ["imagens"]


@pytest.mark.spec("CMS-PAC-032")
@pytest.mark.spec("CMS-PAC-033")
def test_limites_vem_do_ambiente_com_os_padroes(settings):
    from cmj.settings import cms as settings_do_cms

    nomes = (
        "CMS_PACOTE_IMAGENS_DA_PAGINA",
        "CMS_PACOTE_IMAGENS_DO_ALBUM",
        "CMS_PACOTE_MAXIMO_DE_BYTES",
        "CMS_PACOTE_MAXIMO_DE_PENDENTES",
    )
    # declaradas nas settings do cms, que as leem do ambiente: sem isso o .env não vale
    assert all(hasattr(settings_do_cms, nome) for nome in nomes)
    for nome in nomes:
        setattr(settings, nome, "")
    assert LimitesDoPacote.from_settings() == LimitesDoPacote()
    settings.CMS_PACOTE_IMAGENS_DA_PAGINA = "10"
    settings.CMS_PACOTE_MAXIMO_DE_PENDENTES = "-3"
    limites = LimitesDoPacote.from_settings()
    assert (limites.imagens_da_pagina, limites.maximo_de_pendentes) == (
        10,
        LimitesDoPacote.PENDENTES,
    )


@pytest.mark.spec("CMS-PAC-044")
@pytest.mark.spec("CMS-PAC-045")
@pytest.mark.spec("CMS-PAC-072")
def test_cliente_do_v8_recebe_so_o_estado_e_nunca_o_arquivo(
    com_fotos, abrir, armazenamento
):
    endereco = f"{com_fotos.endereco}.zip"
    html = abrir(endereco).content.decode()
    # a ilha recebe o endereço canônico do pacote e o número de imagens
    assert f'"endereco": "/{endereco}"' in html and '"imagens": 3' in html
    do_cliente = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
    resposta = abrir(endereco, **do_cliente)
    assert resposta.status_code == 200
    assert resposta["Content-Type"] == "application/json"
    assert resposta["Cache-Control"] == "no-store"
    assert resposta.json() == {"estado": "espera", "imagens": 3}
    # a conferência pede a geração como a página, uma vez só
    assert abrir.fila.pedidos == [(PAGINA, com_fotos.pagina.pk)]
    gerador(armazenamento).gerar(PAGINA, com_fotos.pagina.pk)
    resposta = abrir(endereco, **do_cliente)
    assert resposta.json() == {"estado": "pronto", "imagens": 3}
    assert "X-Accel-Redirect" not in resposta
    assert "Content-Disposition" not in resposta
    # a navegação comum continua recebendo o arquivo
    assert "X-Accel-Redirect" in abrir(endereco)
    Pacote.objects.update(estado=Pacote.Estado.ACIMA_DO_LIMITE)
    assert abrir(endereco, **do_cliente).json()["estado"] == "limite"
