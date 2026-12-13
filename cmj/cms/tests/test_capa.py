"""Capa do portal no v8 com os destaques (docs/specs/cms/capa-destaques.md)."""

import re
from pathlib import Path

import pytest
from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import resolve
from rest_framework.test import APIClient

import sapl.api.urls  # noqa: F401  (registra os viewsets)
from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import Destaque, Divergencia, ItemDeDestaque, Pagina
from cmj.cms.services.s_acesso_rapido import BlocoDeAcessoRapido
from cmj.cms.services.s_capa import (
    BlocoDeDestaquesPrincipais,
    BlocoDeNoticiasDosParlamentares,
    BlocoDeNoticiasInstitucionais,
    BlocosDaCapa,
    ItensDoDestaque,
    MontadorDaCapa,
)
from cmj.cms.services.s_capa_sessoes import BlocoDeSessoes
from cmj.cms.services.s_capa_solucoes import (
    BlocoDeSolucoesDaCamara,
    BlocoDeSolucoesDeTerceiros,
)
from cmj.cms.services.s_capa_videos import BlocoDaTransmissaoAoVivo, BlocoDaTvCamara
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.tests.test_acesso_rapido import Acessos
from cmj.cms.views.v_capa import CapaDoCmsView, DisponibilidadeDaCapa
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.sigad.models import CaixaPublicacao, CaixaPublicacaoRelationship, Documento
from cmj.v8.services import s_portal

CSS_DA_CAPA = (
    Path(__file__).resolve().parents[3] / "_frontend/v8/src/css/temas/oficial/capa.css"
)

pytestmark = pytest.mark.django_db

RESTRITO = Documento.STATUS_RESTRICT


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


class Redacao:
    """Notícias nas caixas de publicação, como a redação as deixa hoje."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        self.noticias = s.classe("Noticias")
        self.primeira = self.noticia("Primeira", credito="Fotos: Ana")
        self.sem_imagem = s.pagina(
            self.noticias, "Sem imagem", tipo=Documento.TD_NEWS, descricao="Só texto"
        )
        self.restrita = self.noticia("Restrita", visibilidade=RESTRITO)
        self.fora_das_listas = self.noticia("Fora das listas", listar=False)
        self.segunda = self.noticia("Segunda", credito="Foto: Bia")
        # documento que não é página: a imagem de uma notícia
        self.parte = Documento.objects.get(raiz=self.primeira, tipo=Documento.TPD_IMAGE)
        self.institucionais = [self.noticia(f"Institucional {n}") for n in (1, 2, 3)]
        self.principal = self.caixa(
            "noticias_destaque",
            "Caixa Principal de Notícias",
            [
                self.primeira,
                self.sem_imagem,
                self.parte,
                self.restrita,
                self.fora_das_listas,
                self.segunda,
            ],
        )
        self.secundaria = self.caixa(
            "noticias_secundarias", "Caixa Secundária de Notícias", self.institucionais
        )
        self.popup = self.caixa("popup_destaque", "Popups de destaques", [])
        self.pasta = self.caixa(
            "folder_noticias", "Caixa da pasta", self.institucionais[:1]
        )
        self.videos = self.caixa("video_destaque", "Caixa Principal de Vídeos", [])

    def noticia(self, titulo, credito="", **campos):
        campos.setdefault("descricao", f"<p>Resumo de <b>{titulo}</b></p>")
        raiz = self.sigad.pagina(
            self.noticias, titulo, tipo=Documento.TD_NEWS, **campos
        )
        conteiner = self.sigad.conteiner(raiz)
        self.sigad.texto(conteiner, "<p>Texto.</p>", ordem=1)
        self.sigad.imagem(conteiner, ordem=2, autor=credito)
        return raiz

    def caixa(self, chave, nome, documentos):
        caixa = CaixaPublicacao.objects.create(key=chave, nome=nome)
        for ordem, documento in enumerate(documentos, 1):
            CaixaPublicacaoRelationship.objects.create(
                caixapublicacao=caixa, documento=documento, ordem=ordem * 1000
            )
        return caixa

    def pagina(self, documento):
        return Pagina.objects.get(origem_id=documento.pk)


@pytest.fixture
def redacao():
    redacao = Redacao()
    migrar()
    return redacao


@pytest.fixture
def ligada(monkeypatch):
    monkeypatch.setattr(DisponibilidadeDaCapa, "ligada", lambda self: True)


@pytest.fixture
def abrir(django_user_model):
    superusuario = django_user_model.objects.create_superuser(
        email="s@cms.teste", password="x"
    )

    def pedir(endereco="", usuario=None, **cabecalhos):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
            "value"
        ]
        return cliente.get(f"/{endereco}", **cabecalhos)

    pedir.superusuario = superusuario
    return pedir


def itens(chave):
    return list(
        ItemDeDestaque.objects.filter(destaque__chave=chave)
        .order_by("ordem")
        .values_list("pagina__origem_id", "ordem")
    )


def miolo(html):
    """O conteúdo da capa, sem o cabeçalho, que repete o endereço pedido."""
    if '<div data-cms="capa">' not in html:
        return ""
    inicio = html.index('<div data-cms="capa">')
    return html[inicio : html.index("</main>", inicio)]


# --- Model ---------------------------------------------------------------------------


@pytest.mark.spec("CMS-CAP-001")
@pytest.mark.spec("CMS-CAP-002")
@pytest.mark.spec("CMS-CAP-003")
@pytest.mark.spec("CMS-MOD-080")
@pytest.mark.spec("CMS-MOD-081")
def test_banco_garante_chave_pagina_e_ordem_unicas_e_a_exclusao_em_cascata(redacao):
    destaque = Destaque.objects.get(chave="noticias_destaque")
    primeira = redacao.pagina(redacao.primeira)
    with pytest.raises(IntegrityError), transaction.atomic():
        Destaque.objects.create(chave="noticias_destaque", titulo="Outro")
    with pytest.raises(IntegrityError), transaction.atomic():
        ItemDeDestaque.objects.create(destaque=destaque, pagina=primeira, ordem=99)
    with pytest.raises(IntegrityError), transaction.atomic():
        ItemDeDestaque.objects.create(
            destaque=destaque, pagina=redacao.pagina(redacao.institucionais[0]), ordem=1
        )
    # apagar a página apaga os itens dela; apagar o destaque apaga os itens e nenhuma
    # página
    primeira.delete()
    assert not ItemDeDestaque.objects.filter(pagina_id=primeira.pk).exists()
    paginas = Pagina.objects.count()
    destaque.delete()
    assert not ItemDeDestaque.objects.filter(destaque_id=destaque.pk).exists()
    assert Pagina.objects.count() == paginas


# --- Cópia ---------------------------------------------------------------------------


@pytest.mark.spec("CMS-CAP-010")
@pytest.mark.spec("CMS-CAP-011")
@pytest.mark.spec("CMS-CAP-012")
@pytest.mark.spec("CMS-MIG-100")
def test_caixas_lidas_viram_destaques_com_os_itens_na_ordem(redacao):
    assert dict(Destaque.objects.values_list("chave", "titulo")) == {
        "noticias_destaque": "Caixa Principal de Notícias",
        "noticias_secundarias": "Caixa Secundária de Notícias",
    }
    # a parte que não é página fica de fora, com divergência, e a ordem é refeita;
    # a restrita entra: quem decide se aparece é a leitura da página
    assert itens("noticias_destaque") == [
        (redacao.primeira.pk, 1),
        (redacao.sem_imagem.pk, 2),
        (redacao.restrita.pk, 3),
        (redacao.fora_das_listas.pk, 4),
        (redacao.segunda.pk, 5),
    ]
    assert Divergencia.objects.filter(
        tipo="item_de_destaque_sem_pagina", origem_papel=PAPEL_ITEM
    ).exists()
    assert [pk for pk, _ in itens("noticias_secundarias")] == [
        documento.pk for documento in redacao.institucionais
    ]
    # a caixa de popups não migra: o popup não será migrado (D7)
    assert not Destaque.objects.filter(chave="popup_destaque").exists()


PAPEL_ITEM = "sigad.caixapublicacaorelationship"


@pytest.mark.spec("CMS-CAP-013")
@pytest.mark.spec("CMS-CAP-014")
def test_segunda_execucao_nao_grava_e_a_origem_manda_nos_itens(redacao):
    resultado = migrar()
    chaves = ("destaques_gravados", "itens_de_destaque_gravados")
    assert all(resultado.contagens.get(chave, 0) == 0 for chave in chaves)
    # o item que saiu da caixa é apagado, e a ordem é refeita
    CaixaPublicacaoRelationship.objects.filter(
        caixapublicacao=redacao.principal, documento=redacao.sem_imagem
    ).delete()
    migrar()
    assert [ordem for _, ordem in itens("noticias_destaque")] == [1, 2, 3, 4]
    assert redacao.sem_imagem.pk not in [pk for pk, _ in itens("noticias_destaque")]
    # a caixa que sumiu deixa o destaque vazio, com divergência
    redacao.secundaria.delete()
    migrar()
    assert Destaque.objects.filter(chave="noticias_secundarias").exists()
    assert itens("noticias_secundarias") == []
    assert Divergencia.objects.filter(tipo="destaque_sem_caixa").exists()


@pytest.mark.spec("CMS-CAP-013")
def test_exclusao_retida_nao_toca_nos_destaques(redacao):
    antes = itens("noticias_destaque")
    CaixaPublicacaoRelationship.objects.filter(
        caixapublicacao=redacao.principal
    ).delete()
    migrador = MigradorDoSigad.from_settings()
    migrador.relator.contar("exclusoes_retidas")
    migrador._destaques()
    assert itens("noticias_destaque") == antes


@pytest.mark.spec("CMS-MIG-100")
def test_caixa_repetida_vale_a_que_tem_documento(redacao):
    redacao.caixa("noticias_destaque", "Repetida", [])
    resultado = migrar()
    assert any(d.tipo == "caixa_repetida" for d in resultado.divergencias)
    assert len(itens("noticias_destaque")) == 5


@pytest.mark.spec("CMS-CAP-015")
@pytest.mark.spec("CMS-MIG-100")
def test_destaque_de_chave_que_saiu_da_lista_e_apagado(redacao):
    # o destaque copiado quando a chave ainda migrava, com um item
    antigo = Destaque._base_manager.create(
        chave="popup_destaque",
        titulo="Popups de destaques",
        origem_papel="sigad.caixapublicacao",
        origem_id=redacao.popup.pk,
    )
    ItemDeDestaque._base_manager.create(
        destaque=antigo, pagina=redacao.pagina(redacao.primeira), ordem=1
    )
    # simulando, só conta
    simulado = migrar(simular=True)
    assert simulado.contagens["destaques_excluidos"] == 1
    assert Destaque.objects.filter(pk=antigo.pk).exists()
    resultado = migrar()
    assert resultado.contagens["destaques_excluidos"] == 1
    assert resultado.contagens["itens_de_destaque_excluidos"] == 1
    assert not Destaque.objects.filter(pk=antigo.pk).exists()
    assert not ItemDeDestaque.objects.filter(destaque_id=antigo.pk).exists()
    # sem divergência de caixa sumida, e os outros destaques ficam
    assert not any(d.tipo == "destaque_sem_caixa" for d in resultado.divergencias)
    assert set(Destaque.objects.values_list("chave", flat=True)) == {
        "noticias_destaque",
        "noticias_secundarias",
    }
    # o destaque criado no cms, sem origem no sigad, não é tocado
    proprio = Destaque.objects.create(chave="da-redacao", titulo="Da redação")
    migrar()
    assert Destaque.objects.filter(pk=proprio.pk).exists()


# --- Leitura -------------------------------------------------------------------------


@pytest.mark.spec("CMS-CAP-020")
@pytest.mark.spec("CMS-CAP-021")
@pytest.mark.spec("CMS-CAP-040")
@pytest.mark.spec("CMS-SRV-039")
def test_destaque_entrega_so_o_que_o_usuario_le_na_ordem_com_teto(redacao, abrir):
    anonimo = [p.titulo for p in ItensDoDestaque().de("noticias_destaque", None)]
    # a restrita some; a página fora das listagens entra: o destaque é da redação
    assert anonimo == ["Primeira", "Sem imagem", "Fora das listas", "Segunda"]
    todos = ItensDoDestaque().de("noticias_destaque", abrir.superusuario)
    assert "Restrita" in [p.titulo for p in todos]
    assert len(ItensDoDestaque(teto=2).de("noticias_destaque", None)) == 2
    assert ItensDoDestaque().de("nao-existe", None) == []
    # a página que saiu do prazo de publicação some, sem nova cópia
    Pagina.objects.filter(origem_id=redacao.segunda.pk).update(
        inicio="1999-01-01T00:00:00Z", fim="2000-01-01T00:00:00Z"
    )
    assert "Segunda" not in [
        p.titulo for p in ItensDoDestaque().de("noticias_destaque", None)
    ]


@pytest.mark.spec("CMS-CAP-041")
def test_destaque_e_item_seguem_a_leitura_e_nao_sao_publicos_na_api(redacao, abrir):
    assert Destaque.service.visiveis(None, Destaque.objects.all()).count() == 2
    do_anonimo = ItemDeDestaque.service.visiveis(None, ItemDeDestaque.objects.all())
    assert redacao.restrita.pk not in do_anonimo.values_list(
        "pagina__origem_id", flat=True
    )
    for rota in ("/api/cms/destaque/", "/api/cms/itemdedestaque/"):
        assert APIClient().get(rota).status_code in (401, 403)


# --- Tela da capa --------------------------------------------------------------------


@pytest.mark.spec("CMS-CAP-030")
def test_raiz_abre_a_capa_com_o_tipo_ligado_e_a_inicio_sem_ele(
    redacao, abrir, monkeypatch
):
    # aprovada, a capa está ligada (D1)
    assert DespachoDoCms().liga("capa")
    resposta = abrir()
    assert resposta.status_code == 200
    assert 'data-cms="capa"' in resposta.content.decode()
    assert resolve("/", urlconf="cmj.v8.urls_raiz").url_name == "portal_inicio"
    # sem a troca de portal, a raiz continua a capa do portal atual
    raiz_atual = resolve("/", urlconf="cmj.urls").func
    assert getattr(raiz_atual, "view_class", raiz_atual) is not CapaDoCmsView
    # se a capa falhar, responde a "Início"
    monkeypatch.setattr(
        MontadorDaCapa, "montar", lambda self, usuario: 1 / 0, raising=True
    )
    resposta = abrir()
    assert resposta.status_code == 200
    assert 'data-cms="capa"' not in resposta.content.decode()
    # sem o tipo ligado, que é a volta atrás, a raiz é a "Início"
    monkeypatch.undo()
    monkeypatch.setattr(
        DespachoDoCms,
        "APROVADOS",
        tuple(t for t in DespachoDoCms.APROVADOS if t != DespachoDoCms.TIPO_CAPA),
    )
    assert 'data-cms="capa"' not in abrir().content.decode()


@pytest.mark.spec("CMS-CAP-031")
@pytest.mark.spec("CMS-CAP-033")
@pytest.mark.spec("CMS-CAP-044")
def test_destaques_principais_com_imagem_grande_credito_titulo_e_descricao(
    redacao, abrir, ligada
):
    html = abrir().content.decode()
    bloco = html[html.index('data-cms="capa-destaques"') :]
    bloco = bloco[: bloco.index("</section>")]
    assert bloco.count('data-cms="destaque"') == 4
    titulos = re.findall(r"<h3><a href=\"[^\"]+\">([^<]+)</a></h3>", bloco)
    assert titulos == ["Primeira", "Sem imagem", "Fora das listas", "Segunda"]
    assert re.search(r'<img src="/[^"]+\.1024"', bloco)
    assert "Fotos: Ana" in bloco and "Foto: Bia" in bloco
    # a descrição sai como texto, sem marcação
    assert "Resumo de Primeira" in bloco and "<b>" not in bloco
    # a página sem imagem aparece só com o texto
    (sem_imagem,) = [a for a in bloco.split("<article")[1:] if "Sem imagem" in a]
    assert "<img" not in sem_imagem and "Só texto" in sem_imagem


@pytest.mark.spec("CMS-CAP-032")
@pytest.mark.spec("CMS-CAP-034")
@pytest.mark.spec("CMS-CAP-035")
def test_blocos_na_ordem_da_capa_com_titulos_e_sem_bloco_vazio(
    redacao, abrir, ligada, monkeypatch
):
    # o bloco desativado fica fora da capa, sem sair do registro (D17)
    assert 'data-cms="capa-institucionais"' not in abrir().content.decode()
    ativos = [bloco.NOME for bloco in BlocosDaCapa.padrao().blocos]
    todos = [bloco.NOME for bloco in BlocosDaCapa.todos().blocos]
    assert BlocoDeNoticiasInstitucionais.NOME in todos
    assert [n for n in todos if n != BlocoDeNoticiasInstitucionais.NOME] == ativos
    monkeypatch.setattr(BlocoDeNoticiasInstitucionais, "ATIVO", True)
    html = abrir().content.decode()
    assert 'data-v8-layout="landing"' in html
    (titulo,) = re.findall(r"<h1[^>]*>([^<]+)</h1>", html)
    assert titulo.startswith("Acompanhe o que a Câmara decide")
    capa = miolo(html)
    assert '<h2 id="cms-capa-destaques">Destaques</h2>' in capa
    # o link para todas as notícias, na linha do título (D18)
    assert (
        '<p data-cms="veja-mais"><a href="/noticias">Veja mais notícias</a></p>' in capa
    )
    assert capa.index('data-cms="capa-destaques"') < capa.index(
        'data-cms="capa-institucionais"'
    )
    assert '<h2 id="cms-capa-institucionais">Notícias Institucionais</h2>' in capa
    institucionais = capa[capa.index('data-cms="capa-institucionais"') :]
    assert institucionais.count('data-cms="cartao"') == 3
    # sem data nem parlamentares, como hoje
    assert "<time" not in institucionais and 'data-cms="parlamentares"' not in capa
    # o bloco sem item não aparece, nem como espaço vazio
    ItemDeDestaque.objects.filter(destaque__chave="noticias_secundarias").delete()
    assert 'data-cms="capa-institucionais"' not in abrir().content.decode()
    # a ordem do registro: primeiro o que a pessoa vem buscar (D11) e, emendada aos
    # destaques, a transmissão ao vivo (D14)
    assert [bloco.NOME for bloco in BlocosDaCapa.padrao().blocos] == [
        BlocoDeAcessoRapido.NOME,
        BlocoDaTransmissaoAoVivo.NOME,
        BlocoDeDestaquesPrincipais.NOME,
        BlocoDeSessoes.NOME,
        BlocoDaTvCamara.NOME,
        BlocoDeNoticiasDosParlamentares.NOME,
        BlocoDeNoticiasInstitucionais.NOME,
        BlocoDeSolucoesDaCamara.NOME,
        BlocoDeSolucoesDeTerceiros.NOME,
    ]


def css_da_capa():
    return re.sub(r"/\*.*?\*/", "", CSS_DA_CAPA.read_text("utf-8"), flags=re.S)


@pytest.mark.spec("CMS-CAP-031")
def test_fileira_dos_destaques_ocupa_a_largura_toda_com_tres_quatro_ou_cinco():
    css = css_da_capa()
    inicio = css.index("--v8-colunas: 5;")
    larga = css[css.rindex("@media", 0, inicio) : css.index("\n  }\n", inicio)]
    # só em tela larga
    assert larga.startswith("@media (width >= 64rem) {")
    # colunas iguais, que dividem a largura toda; a conta inclui a notícia principal
    assert "repeat(var(--v8-colunas), minmax(0, 1fr));" in larga
    menos = re.findall(
        r"&:not\(:has\(> li:nth-child\((\d)\)\)\) \{\s*--v8-colunas: (\d);", larga
    )
    assert menos == [("6", "4"), ("5", "3")]
    # a principal vai de ponta a ponta, com o texto à esquerda e a foto à direita
    principal = larga[larga.index("> li:first-child {") :]
    principal = principal[: principal.index("> li:not(:first-child)")]
    for declaracao in (
        "grid-column: 1 / -1;",
        "grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);",
        "order: 1;",
        "aspect-ratio: 2 / 1;",
    ):
        assert declaracao in principal, declaracao
    # o espaço entre as colunas é o mesmo que entre as fileiras, em toda largura
    faixas = re.findall(r'\[data-cms="faixa-de-destaques"\] \{([^{}]*)', css)
    espacos = re.findall(r"(?:^|\s)([a-z-]*gap): ([^;]+);", " ".join(faixas))
    assert espacos == [("gap", "2rem"), ("gap", "1.5rem")]


@pytest.mark.spec("CMS-CAP-048")
def test_desenho_da_capa_responde_tambem_a_letra_aumentada():
    css = css_da_capa()
    assert "container: capa / inline-size;" in css
    # toda grade de tela larga confere também a capa medida em letras; a abertura, que
    # fica fora do contêiner, é a única que só olha a tela
    largas = [css[m.end() :] for m in re.finditer(r"@media \(width >= 64rem\) \{", css)]
    com_conteiner = [
        bloco.lstrip().startswith("@container capa (width >= 54rem)")
        for bloco in largas
    ]
    assert com_conteiner == [False] + [True] * (len(largas) - 1)
    assert ".v8-abertura" in largas[0][:200] and len(largas) >= 4


@pytest.mark.spec("CMS-CAP-031")
def test_zona_azul_vai_de_ponta_a_ponta_e_emenda_a_transmissao_aos_destaques():
    css = css_da_capa()
    zona = re.search(
        r':is\(\[data-cms="capa-ao-vivo"\], \[data-cms="capa-destaques"\]\) \{([^}]*)',
        css,
    ).group(1)
    assert "conic-gradient(var(--cor-zona) 0 0) fill 0 / / 0 100vmax;" in zona
    assert "color: var(--cor-sobre-zona);" in zona
    # o v8-main corta o que passa dele, sem virar uma área que rola
    assert re.search(
        r'\.v8-main:has\(> \.v8-conteudo > \[data-cms="capa"\]\) \{\s*overflow-x: clip;',
        css,
    )
    emenda = re.search(
        r'\[data-cms="capa-ao-vivo"\] \+ \[data-cms="capa-destaques"\] \{([^}]*)\}', css
    ).group(1)
    assert "margin-top: calc(-1 * var(--v8-entre-blocos));" in emenda
    elementos = CSS_DA_CAPA.with_name("elementos.css").read_text("utf-8")
    assert "--v8-entre-blocos: 3.5rem;" in elementos
    assert "gap: var(--v8-entre-blocos);" in elementos


@pytest.mark.spec("CMS-CAP-036")
@pytest.mark.spec("CMS-CAP-034")
def test_capa_registra_o_bloco_de_acesso_rapido(abrir, ligada):
    Acessos()
    migrar()
    capa = miolo(abrir().content.decode())
    assert 'data-cms="acesso-rapido"' in capa
    assert '<h2 id="cms-acesso-rapido-titulo">' in capa
    assert 'data-vue-island="cms-acesso-rapido"' in capa


@pytest.mark.spec("CMS-CAP-038")
@pytest.mark.spec("CMS-CAP-039")
def test_abertura_tem_a_pesquisa_sem_javascript_e_a_foto_da_camara(
    redacao, abrir, ligada
):
    html = abrir().content.decode()
    abertura = html[html.index('data-cms="abertura"') : html.index('data-cms="capa"')]
    # fora do miolo, na largura da página
    assert html.index('data-cms="abertura"') < html.index('<div class="v8-conteudo">')
    assert (
        '<form class="v8-pesquisa" role="search" method="get" action="/pesquisar/">'
        in abertura
    )
    assert '<label class="v8-pesquisa-rotulo" for="cms-capa-pesquisa">' in abertura
    campo = re.search(r"<input[^>]*>", abertura).group(0)
    assert 'id="cms-capa-pesquisa"' in campo and 'name="q"' in campo
    # nada da requisição volta ao campo (CMS-CAP-043)
    assert "value=" not in campo and "<script" not in abertura
    foto = re.search(r"<img[^>]*>", abertura).group(0)
    assert re.search(r'alt="[^"]{20,}"', foto)
    assert 'width="1280" height="563"' in foto and "loading=" not in foto
    assert "http" not in foto


@pytest.mark.spec("CMS-CAP-049")
def test_abertura_em_tela_larga_contem_a_foto_e_a_continua_desfocada():
    css = css_da_capa()
    assert "container: abertura / inline-size;" in css
    # a primeira consulta de tela larga é a da abertura
    inicio = css.index("@media (width >= 64rem) {")
    grande = css[inicio : css.index("\n  }\n", inicio)]
    # a foto para na margem do conteúdo, e o ladrilho fica alinhado a ela
    assert "padding-inline: var(--v8-margem);" in grande
    assert (
        'url("/imgs/capa/fachada-fundo.webp") right var(--v8-margem) top'
        " / calc(2 * var(--v8-foto)) 100% repeat-x" in grande
    )
    assert "mask-image: linear-gradient(" in grande
    # sobre a foto, o rótulo da pesquisa usa a cor do texto
    assert re.search(r"\.v8-pesquisa-rotulo \{\s*color: var\(--cor-texto\);", grande)
    # sem foto atrás do texto para quem precisa de contraste
    lisos = re.findall(
        r"v8-abertura-miolo \{\s*background: var\(--cor-superficie\);", grande
    )
    assert len(lisos) == 2
    assert ':root[data-tema="contraste"] .v8-abertura-miolo' in grande
    for preferencia in (
        "prefers-reduced-transparency: reduce",
        "prefers-contrast: more",
        "forced-colors: active",
    ):
        assert preferencia in grande, preferencia
    # em tela estreita, a foto fica inteira, sem ladrilho
    assert css.count("fachada-fundo.webp") == 1


@pytest.mark.spec("CMS-CAP-037")
def test_capa_emite_os_metadados_da_capa_de_hoje(redacao, abrir, ligada, settings):
    settings.BASE_URL = "https://portal.exemplo.invalid"
    html = abrir().content.decode()
    assert '<link rel="canonical" href="https://portal.exemplo.invalid/">' in html
    assert '<meta property="og:type" content="website">' in html
    assert (
        '<meta property="og:title" content="Portal CMJ - Câmara Municipal de Jataí">'
        in html
    )
    assert "atos do poder legislativo do município de Jataí" in html
    assert 'name="robots"' not in html


@pytest.mark.spec("CMS-CAP-042")
@pytest.mark.spec("CMS-CAP-045")
def test_capa_nao_mostra_chave_autor_nem_caminho_e_e_privada(redacao, abrir, ligada):
    resposta = abrir()
    capa = miolo(resposta.content.decode())
    assert "noticias_destaque" not in capa and "Caixa Principal" not in capa
    assert "sigad/2026" not in capa
    assert redacao.sigad.dono.email not in capa
    assert "private" in resposta["Cache-Control"]


@pytest.mark.spec("CMS-CAP-043")
@pytest.mark.spec("CMS-CAP-046")
def test_capa_ignora_parametros_e_faz_consultas_fixas(
    redacao, abrir, ligada, monkeypatch
):
    # com as institucionais, que hoje estão desativadas, a capa tem o maior número de itens
    monkeypatch.setattr(BlocoDeNoticiasInstitucionais, "ATIVO", True)

    def consultas(endereco=""):
        with CaptureQueriesContext(connection) as capturadas:
            resposta = abrir(endereco)
        return miolo(resposta.content.decode()), len(capturadas)

    consultas()
    sem, n_sem = consultas()
    com, n_com = consultas("?destaque=x&teto=99&chave=popup_destaque")
    assert sem == com and n_sem == n_com
    # mais itens nos destaques não mudam o número de consultas
    for n in range(4, 9):
        redacao.institucionais.append(redacao.noticia(f"Institucional {n}"))
    CaixaPublicacaoRelationship.objects.filter(
        caixapublicacao=redacao.secundaria
    ).delete()
    for ordem, documento in enumerate(redacao.institucionais, 1):
        CaixaPublicacaoRelationship.objects.create(
            caixapublicacao=redacao.secundaria, documento=documento, ordem=ordem
        )
    migrar()
    consultas()
    mais, n_mais = consultas()
    assert mais.count('data-cms="cartao"') == 8
    assert n_mais == n_sem


@pytest.mark.spec("CMS-CAP-034")
def test_bloco_que_falha_fica_de_fora_e_nao_derruba_a_capa(redacao, abrir):
    class Quebrado:
        NOME = "quebrado"
        ORDEM = 1

        def dados(self, usuario):
            raise RuntimeError("falhou")

    montador = MontadorDaCapa(
        BlocosDaCapa((Quebrado(), BlocoDeNoticiasInstitucionais()))
    )
    capa = montador.montar(AnonymousUser())
    assert [bloco.nome for bloco in capa.blocos] == ["noticias-institucionais"]
    assert capa.blocos[0].parcial == "v8/partials/cms/capa/noticias-institucionais.html"


@pytest.mark.spec("CMS-CAP-011")
def test_conferencia_compara_a_ordem_das_caixas_e_a_tela(redacao, abrir, ligada):
    from cmj.cms.conferencia.capa import ConferidorDaCapa
    from cmj.cms.conferencia.conferencia import ResultadoDaConferencia

    class Coletor:
        def pedir(self, endereco, v8):
            return abrir(endereco)

    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert resultado.contagens["capa_destaques_conferidos"] == 2
    assert resultado.contagens["capa_telas_conferidas"] == 1
    assert resultado.diferencas == []
    # a ordem do cms que não é a da caixa é diferença
    ItemDeDestaque.objects.filter(destaque__chave="noticias_secundarias").delete()
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert [d.endereco for d in resultado.diferencas] == ["noticias_secundarias"]
