"""Capa do portal no v8: as notícias dos parlamentares
(docs/specs/cms/capa-parlamentares.md)."""

from dataclasses import fields
from pathlib import Path

import pytest
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from cmj.cms.conferencia.capa import ConferidorDaCapa
from cmj.cms.conferencia.conferencia import ResultadoDaConferencia
from cmj.cms.models import Pagina, Visibilidade
from cmj.cms.services.s_capa import (
    BlocoDeNoticiasDosParlamentares,
    BlocoDeNoticiasInstitucionais,
    BlocosDaCapa,
    LegislaturaAtual,
    NoticiasDosParlamentares,
)
from cmj.cms.services.s_noticia import ParlamentarLigado
from cmj.cms.tests.test_capa import abrir, ligada, miolo  # noqa: F401
from cmj.cms.tests.test_parlamentar import (  # noqa: F401
    Gabinetes,
    canonico_de,
    leitor,
    migrar,
    secao_de,
)
from cmj.sigad.models import CaixaPublicacao, CaixaPublicacaoRelationship, Documento
from sapl.parlamentares.models import Legislatura, Mandato, Parlamentar

pytestmark = pytest.mark.django_db

RESTRITA = Documento.STATUS_RESTRICT
CSS = (
    Path(__file__).resolve().parents[3]
    / "_frontend/v8/src/css/temas/oficial/elementos.css"
)


class Plenario:
    """A legislatura atual, a anterior e as notícias dos parlamentares. As notícias são
    contadas em dias a partir de 200 dias atrás; a janela começa 210 dias atrás."""

    def __init__(self):
        g = self.gabinetes = Gabinetes()
        hoje = timezone.localdate()
        dias = timezone.timedelta
        self.anterior = Legislatura.objects.create(
            numero=20,
            data_inicio=hoje - dias(days=1600),
            data_fim=hoje - dias(days=151),
            data_eleicao=hoje - dias(days=1700),
        )
        self.atual = Legislatura.objects.create(
            numero=21,
            data_inicio=hoje - dias(days=150),
            data_fim=hoje + dias(days=1300),
            data_eleicao=hoje - dias(days=240),
        )
        self.ana, self.bia = g.ana, g.bia
        Parlamentar.objects.filter(pk=self.ana.pk).update(
            fotografia="sapl/public/parlamentar/990001/foto.jpg"
        )
        self.ana.refresh_from_db()
        self.caio = self.parlamentar(990003, "Caio")
        self.dani = self.parlamentar(990004, "Dani")
        self.eva = self.parlamentar(990005, "Eva")
        for parlamentar in (self.ana, self.bia, self.caio, self.eva):
            Mandato.objects.create(parlamentar=parlamentar, legislatura=self.atual)
        Mandato.objects.create(parlamentar=self.dani, legislatura=self.anterior)
        self.noticia("Ana antiga", 0, [self.ana])
        self.noticia(
            "Ana nova",
            10,
            [self.ana],
            descricao="<p>Resumo <b>da Ana</b></p><script>alert(1)</script>",
        )
        self.noticia("Ana e Caio", 20, [self.ana, self.caio])
        self.noticia("Bia", 25, [self.bia])
        self.noticia("Caio", 5, [self.caio])
        self.noticia("Caio restrita", 30, [self.caio], visibilidade=RESTRITA)
        self.noticia("Dani", 35, [self.dani])
        self.noticia("Eva fora da janela", -30, [self.eva])
        migrar()

    def parlamentar(self, pk, nome):
        return Parlamentar.objects.create(
            pk=pk,
            nome_completo=f"{nome} Completo",
            nome_parlamentar=nome,
            sexo="F",
            ativo=True,
            email=f"{nome.lower()}@camara.teste",
            cpf="222.222.222-22",
        )

    def noticia(self, titulo, dias, parlamentares, **campos):
        return self.gabinetes.noticia(titulo, dias, parlamentares, **campos)


@pytest.fixture
def plenario():
    return Plenario()


def titulos(usuario=None, **opcoes):
    return [
        pagina.titulo
        for pagina in NoticiasDosParlamentares(**opcoes).de(usuario or AnonymousUser())
    ]


def bloco(html):
    capa = miolo(html)
    if 'data-cms="capa-parlamentares"' not in capa:
        return ""
    inicio = capa.index('data-cms="capa-parlamentares"')
    return capa[inicio : capa.index("</section>", inicio)]


# --- Escolha das notícias ------------------------------------------------------------


@pytest.mark.spec("CMS-CPL-001")
def test_legislatura_atual_e_a_que_contem_hoje(plenario):
    assert LegislaturaAtual().de_hoje()["id"] == plenario.atual.pk
    depois = timezone.now() + timezone.timedelta(days=2000)
    assert LegislaturaAtual(relogio=lambda: depois).de_hoje() is None
    # sem legislatura atual, nenhuma notícia
    sem = NoticiasDosParlamentares(legislatura=LegislaturaAtual(relogio=lambda: depois))
    assert sem.de(AnonymousUser()) == []


@pytest.mark.spec("CMS-CPL-002")
@pytest.mark.spec("CMS-CPL-003")
@pytest.mark.spec("CMS-CPL-004")
@pytest.mark.spec("CMS-CPL-040")
def test_uma_noticia_por_parlamentar_em_exercicio_a_mais_nova(plenario, leitor):
    # Ana: a de dois parlamentares não entra (D1), vale a mais nova dela só; Bia está
    # inativa; Caio: a restrita só para quem a lê (D4); Dani não tem mandato na atual;
    # Eva só tem notícia antes da janela (D6)
    assert titulos() == ["Ana nova", "Caio"]
    assert titulos(leitor) == ["Caio restrita", "Ana nova"]
    assert titulos(teto=1) == ["Ana nova"]
    # a notícia sem a marca de listagem não entra; a que saiu do prazo some sem cópia
    plenario.noticia("Ana fora das listas", 40, [plenario.ana], listar=False)
    migrar()
    assert titulos() == ["Ana nova", "Caio"]
    Pagina.objects.filter(titulo="Ana nova").update(
        fim=timezone.now() - timezone.timedelta(days=1)
    )
    assert titulos() == ["Caio", "Ana antiga"]
    # o parlamentar que deixa de estar ativo sai, lido do cadastro a cada vez
    Parlamentar.objects.filter(pk=plenario.caio.pk).update(ativo=False)
    assert titulos() == ["Ana antiga"]


@pytest.mark.spec("CMS-CPL-005")
def test_bloco_sem_noticia_nao_aparece(plenario, abrir, ligada):
    assert 'data-cms="capa-parlamentares"' in miolo(abrir().content.decode())
    Legislatura.objects.filter(pk=plenario.atual.pk).update(
        data_fim=timezone.localdate() - timezone.timedelta(days=1)
    )
    assert not BlocoDeNoticiasDosParlamentares().dados(AnonymousUser())
    assert 'data-cms="capa-parlamentares"' not in miolo(abrir().content.decode())


# --- Bloco na capa -------------------------------------------------------------------


@pytest.mark.spec("CMS-CPL-010")
@pytest.mark.spec("CMS-CPL-011")
@pytest.mark.spec("CMS-CPL-043")
def test_cartao_com_parlamentar_data_titulo_e_descricao(plenario, abrir, ligada):
    # o título que chega ao cms com marcação sai com escape
    Pagina.objects.filter(titulo="Ana nova").update(titulo="Ana <b>nova</b>")
    html = bloco(abrir().content.decode())
    assert '<h2 id="cms-capa-parlamentares">Notícias Parlamentares</h2>' in html
    assert html.count('data-cms="cartao"') == 2
    noticia = Pagina.objects.get(titulo="Ana <b>nova</b>")
    # o título leva ao endereço canônico (D3)
    assert (
        f'<h3><a href="/{canonico_de(Documento.objects.get(pk=noticia.origem_id))}">'
        in html
    )
    assert "Ana &lt;b&gt;nova&lt;/b&gt;" in html
    # a fotografia e o nome levam à página do parlamentar, que o anônimo lê
    secao = secao_de(plenario.gabinetes.da_ana)
    endereco = secao.caminhos.get(canonico=True).endereco
    assert f'<a href="/{endereco}">' in html
    # a fotografia é o avatar do v8, a variação recortada de 256 px (V8-AVT-011)
    assert (
        f'src="/api/parlamentares/parlamentar/{plenario.ana.pk}/fotografia.c256.jpg"'
        in html
    )
    # Caio não tem fotografia nem página: as iniciais e o nome, sem link
    (do_caio,) = [c for c in html.split("<article")[1:] if "<span>Caio</span>" in c]
    assert "<img" not in do_caio and '<a href="/parlamentar' not in do_caio
    assert 'aria-hidden="true">C</span>' in do_caio
    # sem a imagem da notícia (D2): a única imagem é a fotografia da Ana
    assert html.count("<img") == 1
    assert "<time datetime=" in html
    # a descrição sai como texto, sem marcação
    assert "Resumo da Ana" in html
    assert "<b>da Ana" not in html and "<script" not in html and "alert" not in html


@pytest.mark.spec("CMS-CPL-012")
@pytest.mark.spec("CMS-CPL-044")
def test_restrita_marcada_para_quem_le_e_resposta_privada(
    plenario, abrir, ligada, leitor
):
    do_anonimo = bloco(abrir().content.decode())
    assert "Caio restrita" not in do_anonimo and "Restrita" not in do_anonimo
    resposta = abrir(usuario=leitor)
    html = bloco(resposta.content.decode())
    (restrita,) = [c for c in html.split("<article")[1:] if "Caio restrita" in c]
    assert (
        "data-restrita" in restrita
        and '<span data-cms="restrita">Restrita</span>' in restrita
    )
    assert "private" in resposta["Cache-Control"]


@pytest.mark.spec("CMS-CPL-013")
@pytest.mark.spec("CMS-CPL-010")
def test_institucionais_e_parlamentares_vizinhas_em_duas_colunas(
    plenario, abrir, ligada
):
    caixa = CaixaPublicacao.objects.create(
        key="noticias_secundarias", nome="Caixa Secundária de Notícias"
    )
    CaixaPublicacaoRelationship.objects.create(
        caixapublicacao=caixa,
        documento=plenario.noticia("Institucional", 45, []),
        ordem=1000,
    )
    migrar()
    capa = miolo(abrir().content.decode())
    fim = capa.index("</section>", capa.index('data-cms="capa-institucionais"'))
    # as duas seções são vizinhas: o CSS as põe lado a lado quando cabem
    assert (
        capa[fim + len("</section>") :]
        .lstrip()
        .startswith('<section data-cms="capa-parlamentares"')
    )
    css = CSS.read_text()
    assert (
        '[data-cms="capa-institucionais"]:has(+ [data-cms="capa-parlamentares"])' in css
    )
    assert "calc((100% - 2rem) / 2)" in css
    # a ordem do registro: as dos parlamentares logo depois das institucionais
    nomes = [bloco.NOME for bloco in BlocosDaCapa.padrao().blocos]
    assert nomes[-2:] == [
        BlocoDeNoticiasInstitucionais.NOME,
        BlocoDeNoticiasDosParlamentares.NOME,
    ]


# --- Segurança -----------------------------------------------------------------------


@pytest.mark.spec("CMS-CPL-041")
def test_do_cadastro_so_saem_nome_e_fotografia(plenario, abrir, ligada):
    assert [campo.name for campo in fields(ParlamentarLigado)] == [
        "nome",
        "foto",
        "url",
    ]
    html = bloco(abrir().content.decode())
    for reservado in ("ana@camara.teste", "222.222.222-22", "Completo", "Silva"):
        assert reservado not in html


@pytest.mark.spec("CMS-CPL-042")
@pytest.mark.spec("CMS-CPL-045")
def test_bloco_ignora_parametros_e_faz_consultas_fixas(plenario, abrir, ligada):
    sem = bloco(abrir().content.decode())
    com = bloco(abrir("?legislatura=1&teto=99&parlamentar=990002").content.decode())
    assert sem == com

    def consultas():
        with CaptureQueriesContext(connection) as capturadas:
            dados = BlocoDeNoticiasDosParlamentares().dados(AnonymousUser())
        return len(dados.cartoes), len(capturadas)

    poucos, n_poucos = consultas()
    for n in range(6, 12):
        parlamentar = plenario.parlamentar(990000 + n, f"Novo {n}")
        Mandato.objects.create(parlamentar=parlamentar, legislatura=plenario.atual)
        plenario.noticia(f"Notícia {n}", 50 + n, [parlamentar])
    migrar()
    muitos, n_muitos = consultas()
    assert (poucos, muitos) == (2, 8)
    assert n_muitos == n_poucos
    assert len(NoticiasDosParlamentares(teto=3).de(AnonymousUser())) == 3


# --- Conferência ---------------------------------------------------------------------


@pytest.mark.spec("CMS-CPL-020")
def test_conferencia_compara_com_o_quadro_do_portal_atual(plenario, abrir, ligada):
    class Coletor:
        def pedir(self, endereco, v8):
            return abrir(endereco)

    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert resultado.contagens["capa_parlamentares_conferidos"] == 2
    assert resultado.diferencas == []
    # a notícia fora das listagens fica de fora nos dois portais
    plenario.noticia("Ana fora das listas", 40, [plenario.ana], listar=False)
    migrar()
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert resultado.diferencas == []
    # a página do cms que deixou de ser pública antes da cópia seguinte é diferença
    Pagina.objects.filter(titulo="Caio").update(visibilidade=Visibilidade.PRIVADA)
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert [d.campo for d in resultado.diferencas] == ["noticias_dos_parlamentares"]
