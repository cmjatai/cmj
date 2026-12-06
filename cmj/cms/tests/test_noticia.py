"""Página de notícia: cópia, ligações, tela, anterior, próxima e relacionadas
(docs/specs/cms/noticia.md)."""

from io import StringIO

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.core.management import call_command
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from model_bakery import baker

from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import Bloco, Caminho, Divergencia, Midia, Pagina, Secao
from cmj.cms.services.s_noticia import (
    LigacoesDaPagina,
    MontadorDaNoticia,
    VizinhasDaNoticia,
)
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, Documento
from cmj.v8.services import s_portal
from sapl.materia.models import MateriaLegislativa, TipoMateriaLegislativa
from sapl.parlamentares.models import Parlamentar

pytestmark = pytest.mark.django_db

NOTICIA = Documento.TD_NEWS
RESTRITA = Documento.STATUS_RESTRICT


def migrar(**pedido):
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido)).executar()


def pagina_de(documento):
    return Pagina.objects.get(origem_papel="sigad.documento", origem_id=documento.id)


class Redacao:
    """Notícias do sigad, com parlamentares, matéria e datas em sequência."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        self.noticias = s.classe("Noticias")
        self.outra_secao = s.classe("Institucional")
        self.ana, self.bia = (
            Parlamentar.objects.create(
                pk=pk, nome_completo=f"{nome} da Silva", nome_parlamentar=nome, sexo="F"
            )
            for pk, nome in ((990001, "Ana"), (990002, "Bia"))
        )
        self.da_ana = s.classe("Ana", pai=s.classe("Parlamentar"), parlamentar=self.ana)
        self.materia = baker.make(
            MateriaLegislativa,
            tipo=baker.make(
                TipoMateriaLegislativa, sigla="PL", descricao="Projeto de Lei"
            ),
            numero=7,
            ano=2026,
            ementa="Dispõe sobre <b>praças</b>.",
        )
        self.dia = timezone.now() - timezone.timedelta(days=60)

    def noticia(self, titulo, dias, classe=None, parlamentares=(), **campos):
        campos.setdefault("public_date", self.dia + timezone.timedelta(days=dias))
        raiz = self.sigad.pagina_simples(
            classe or self.noticias, titulo, tipo=NOTICIA, **campos
        )
        raiz.parlamentares.set(parlamentares)
        return raiz


@pytest.fixture
def redacao():
    return Redacao()


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser(email="s@cms.teste", password="x")


@pytest.fixture
def leitor(django_user_model):
    usuario = django_user_model.objects.create_user(email="l@cms.teste", password="x")
    usuario.groups.add(Group.objects.get(name=GROUP_SIGAD_VIEW_STATUS_RESTRITOS))
    return django_user_model.objects.get(pk=usuario.pk)


@pytest.fixture
def abrir(superusuario, monkeypatch):
    """Abre um endereço no v8, com a tela da notícia ligada como na conferência."""
    monkeypatch.setattr(
        DespachanteDoPortal,
        "_despacho_padrao",
        DespachoDoCms(em_conferencia=(DespachoDoCms.TIPO_NOTICIA,)).despacho(),
    )

    def pedir(endereco, usuario=None, metodo="get"):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(superusuario)[
            "value"
        ]
        return getattr(cliente, metodo)(f"/{endereco}")

    return pedir


# --- Cópia -------------------------------------------------------------------------


@pytest.mark.spec("CMS-NOT-001")
@pytest.mark.spec("CMS-NOT-002")
@pytest.mark.spec("CMS-NOT-036")
def test_noticia_de_texto_e_imagem_e_copiada_como_pagina_do_tipo_noticia(redacao):
    simples = redacao.noticia("Sessão aprova projeto", 1)
    # a parte de texto só com espaços não vira bloco
    redacao.sigad.texto(
        Documento.objects.get(raiz=simples, tipo=Documento.TPD_CONTAINER_SIMPLES),
        " ",
        ordem=9,
    )
    com_galeria = redacao.noticia("Com parte desconhecida", 2)
    redacao.sigad.parte_desconhecida(com_galeria)
    redacao.sigad.parte(
        redacao.sigad.conteiner(com_galeria, ordem=2), Documento.TPD_GALLERY
    )

    resultado = migrar()
    pagina = Pagina.objects.get()
    assert (pagina.origem_id, pagina.tipo) == (simples.id, "noticia")
    assert (pagina.titulo, pagina.inicio) == (
        "Sessão aprova projeto",
        simples.public_date,
    )
    assert [b.tipo for b in pagina.blocos.order_by("ordem")] == ["texto", "imagem"]
    assert resultado.contagens["paginas_adiadas"] == 1
    for adiada in (com_galeria,):
        assert not Caminho.objects.filter(endereco=adiada.slug).exists()

    # só a que mudou é lida e transformada de novo
    segunda = migrar()
    assert (segunda.contagens["paginas_candidatas"], segunda.gravacoes) == (0, 0)
    sigad_apagar = redacao.sigad.apagar
    sigad_apagar(simples)
    assert migrar().contagens["paginas_excluidas"] == 1
    assert Pagina.objects.count() == 0


@pytest.mark.spec("CMS-NOT-003")
@pytest.mark.spec("CMS-NOT-004")
def test_ligacoes_com_parlamentares_materias_e_secoes_sao_copiadas(redacao):
    noticia = redacao.noticia("Ana propõe praça", 1, parlamentares=[redacao.ana])
    noticia.materias.add(redacao.materia)
    noticia.classes_relacionadas.add(redacao.outra_secao)
    institucional = redacao.sigad.pagina_simples(redacao.outra_secao, "Homenagem")
    institucional.parlamentares.add(redacao.bia)
    migrar()
    pagina = pagina_de(noticia)
    assert list(pagina.parlamentares.all()) == [redacao.ana]
    assert list(pagina.materias.all()) == [redacao.materia]
    assert [s.origem_id for s in pagina.secoes_relacionadas.all()] == [
        redacao.outra_secao.id
    ]
    # a página institucional ligada a parlamentar deixou de esperar
    da_casa = pagina_de(institucional)
    assert (da_casa.tipo, list(da_casa.parlamentares.all())) == (
        "pagina",
        [redacao.bia],
    )

    noticia.parlamentares.set([redacao.bia])
    resultado = migrar()
    assert resultado.contagens["paginas_candidatas"] == 1
    assert list(pagina_de(noticia).parlamentares.all()) == [redacao.bia]


@pytest.mark.spec("CMS-NOT-005")
def test_endereco_do_portal_anterior_vira_apelido(redacao):
    noticia = redacao.noticia("Antiga", 1, old_path="/portal/Vereadores/ana/antiga")
    imagem = Documento.objects.get(raiz=noticia, tipo=Documento.TPD_IMAGE)
    Documento.objects.filter(pk=imagem.pk).update(
        old_path="/fotografia/midia.do?action=midia_view&idImage=9"
    )
    colide = redacao.noticia("Colide", 2, old_path=f"/{redacao.outra_secao.slug}/")
    migrar()
    pagina = pagina_de(noticia)
    caminhos = dict(pagina.caminhos.values_list("canonico", "endereco"))
    assert caminhos == {True: noticia.slug, False: "portal/Vereadores/ana/antiga"}
    apelido = pagina.caminhos.get(canonico=False)
    assert apelido.origem_papel == "sigad.documento.old_path"
    # o endereço com ponto ou parâmetros não vira apelido: segue no portal atual
    midia = Midia.objects.get(blocos__pagina=pagina)
    assert list(midia.caminhos.values_list("canonico", flat=True)) == [True]
    # o apelido que é de outro alvo não é gravado e sai como divergência
    assert pagina_de(colide).caminhos.count() == 1
    assert Divergencia.objects.filter(
        tipo="endereco_em_uso",
        origem_papel="sigad.documento.old_path",
        origem_id=colide.id,
    ).exists()

    Documento.objects.filter(pk=noticia.pk).update(old_path="")
    migrar()
    assert list(pagina.caminhos.values_list("canonico", flat=True)) == [True]


@pytest.mark.spec("CMS-NOT-006")
def test_command_faz_a_carga_sem_teto(redacao, settings):
    settings.CMS_MIGRADOR_TETO = "1"
    for n in range(3):
        redacao.noticia(f"Notícia {n}", n)
    saida = StringIO()
    call_command("cms_migrar", stdout=saida)
    assert "paginas_gravadas: 3" in saida.getvalue()
    assert "paginas_pendentes: 0" in saida.getvalue()
    assert Pagina.objects.filter(tipo="noticia").count() == 3


# --- Tela --------------------------------------------------------------------------


@pytest.mark.spec("CMS-NOT-010")
@pytest.mark.spec("CMS-NOT-011")
@pytest.mark.spec("CMS-NOT-012")
@pytest.mark.spec("CMS-NOT-013")
@pytest.mark.spec("CMS-NOT-014")
@pytest.mark.spec("CMS-NOT-015")
@pytest.mark.spec("CMS-NOT-033")
@pytest.mark.spec("CMS-NOT-034")
def test_pagina_de_noticia_mostra_o_conteudo_e_as_ligacoes(redacao, abrir):
    noticia = redacao.noticia(
        'Ana propõe "praça" & jardim',
        5,
        parlamentares=[redacao.ana, redacao.bia],
        descricao="Linha fina da notícia",
        autor="Redação & CMJ",
    )
    noticia.materias.add(redacao.materia)
    redacao.noticia("Mais antiga", 1)
    migrar()
    # o tipo foi aprovado pelo responsável em 2026-11-29 e está ligado no despachante
    assert DespachoDoCms.TIPO_NOTICIA == "pagina:noticia"
    assert DespachoDoCms.TIPO_NOTICIA in DespachoDoCms.TELAS
    assert DespachoDoCms.TIPO_NOTICIA in DespachoDoCms.APROVADOS

    resposta = abrir(noticia.slug)
    assert resposta.status_code == 200
    html = resposta.content.decode()
    assert 'data-cms-tipo="noticia"' in html and "data-v8-island" not in html
    # a ordem: parlamentares, título, descrição, autor e data, blocos, matérias
    marcas = [
        'data-cms="parlamentares"',
        "<h1>",
        'data-cms="descricao"',
        'data-cms="datas"',
        'data-cms-bloco="texto"',
        'data-cms-bloco="imagem"',
        'data-cms="materias"',
    ]
    posicoes = [html.index(marca) for marca in marcas]
    assert posicoes == sorted(posicoes)
    # textos com escape
    assert "<h1>Ana propõe &quot;praça&quot; &amp; jardim</h1>" in html
    assert "Redação &amp; CMJ" in html
    assert "Dispõe sobre &lt;b&gt;praças&lt;/b&gt;." in html
    # do parlamentar, só o nome parlamentar; o que tem seção leva à página dele
    assert f'<a href="/{redacao.da_ana.slug}">' in html
    assert "<span>Ana</span>" in html and "<span>Bia</span>" in html
    assert "da Silva" not in html
    # a matéria leva à tela dela
    assert "PL 7/2026 - Projeto de Lei" in html
    assert f"/materia/{redacao.materia.pk}" in html
    assert '<meta name="description" content="Linha fina da notícia">' in html
    assert resposta.context["v8"]["trilha"] == [
        ("Início", "/"),
        ("Noticias", f"/{redacao.noticias.slug}"),
        ('Ana propõe "praça" & jardim', None),
    ]
    assert "private" in resposta["Cache-Control"]


@pytest.mark.spec("CMS-NOT-016")
def test_pagina_institucional_mostra_as_ligacoes_com_as_mesmas_pecas(redacao, abrir):
    institucional = redacao.sigad.pagina_simples(redacao.outra_secao, "Homenagem")
    institucional.parlamentares.add(redacao.ana)
    institucional.materias.add(redacao.materia)
    migrar()
    html = abrir(institucional.slug).content.decode()
    assert 'data-cms-tipo="noticia"' not in html
    assert 'data-cms="parlamentares"' in html and "<span>Ana</span>" in html
    assert "PL 7/2026 - Projeto de Lei" in html
    assert 'data-cms="vizinhas"' not in html


@pytest.mark.spec("CMS-NOT-030")
@pytest.mark.spec("CMS-NOT-032")
def test_noticia_que_o_usuario_nao_le_responde_como_inexistente(redacao, abrir, leitor):
    publica = redacao.noticia("Pública", 1)
    restrita = redacao.noticia("Só interna", 2, visibilidade=RESTRITA)
    futura = redacao.noticia("Embargada", 400)
    interna = redacao.sigad.classe("Interna", visibilidade=Classe.STATUS_RESTRICT)
    sob_restrita = redacao.noticia("Na seção interna", 3, classe=interna)
    migrar()
    for documento in (restrita, futura, sob_restrita):
        resposta = abrir(documento.slug)
        assert resposta.status_code == 404
        assert documento.titulo not in resposta.content.decode()
    assert abrir(restrita.slug, leitor).status_code == 200
    assert abrir(sob_restrita.slug, leitor).status_code == 200
    assert abrir(futura.slug, leitor).status_code == 404

    antes = {m: m.objects.count() for m in (Pagina, Caminho, Bloco, Midia, Divergencia)}
    assert abrir(publica.slug).status_code == 200
    assert abrir(publica.slug, metodo="head").status_code == 200
    # outros métodos não chegam à tela do cms: quem responde é o portal atual
    assert "data-cms" not in abrir(publica.slug, metodo="post").content.decode()
    assert antes == {m: m.objects.count() for m in antes}


# --- Anterior, próxima e relacionadas ----------------------------------------------


@pytest.mark.spec("CMS-NOT-020")
@pytest.mark.spec("CMS-NOT-021")
@pytest.mark.spec("CMS-NOT-022")
@pytest.mark.spec("CMS-NOT-023")
@pytest.mark.spec("CMS-NOT-024")
@pytest.mark.spec("CMS-NOT-031")
def test_vizinhas_seguem_a_secao_os_parlamentares_e_a_leitura(redacao, leitor):
    ana, bia = [redacao.ana], [redacao.bia]
    gerais = [redacao.noticia(f"Geral {n}", n) for n in range(1, 7)]
    da_ana = [redacao.noticia(f"Ana {n}", n, parlamentares=ana) for n in (1, 3, 5)]
    redacao.noticia("Bia 4", 4, parlamentares=bia)
    de_outra = redacao.noticia(
        "Ana na outra seção", 4, classe=redacao.outra_secao, parlamentares=ana
    )
    restrita = redacao.noticia("Geral restrita", 4.5, visibilidade=RESTRITA)
    fora = redacao.noticia("Fora das listas", 3.5, listar=False)
    institucional = redacao.sigad.pagina_simples(redacao.noticias, "Página comum")
    sem_data = redacao.noticia("Rascunho", 0, visibilidade=RESTRITA, public_date=None)
    migrar()
    vizinhas = VizinhasDaNoticia()

    def titulos(documento, usuario=None):
        anterior, proxima, relacionadas = vizinhas.de(
            pagina_de(documento), usuario or AnonymousUser()
        )
        return (
            anterior.titulo if anterior else None,
            proxima.titulo if proxima else None,
            [r.titulo for r in relacionadas],
        )

    # sem parlamentar: só as sem parlamentar, da mesma seção, que o usuário lê
    assert titulos(gerais[3]) == (
        "Geral 3",
        "Geral 5",
        ["Geral 6", "Geral 5", "Geral 3", "Geral 2"],
    )
    assert titulos(gerais[3], leitor)[1] == "Geral restrita"
    assert "Geral restrita" in titulos(gerais[0], leitor)[2]
    assert titulos(gerais[0])[0] is None and titulos(gerais[5])[1] is None
    # com parlamentar: as dele; a de outra seção entra só nas relacionadas
    assert titulos(da_ana[1]) == (
        "Ana 1",
        "Ana 5",
        ["Ana 5", "Ana na outra seção", "Ana 1"],
    )
    assert titulos(de_outra)[:2] == (None, None)
    # a fora das listagens abre, mas nunca aparece entre as vizinhas
    todas = [t for d in gerais + da_ana for t in titulos(d, leitor)[2]]
    assert "Fora das listas" not in todas and "Página comum" not in todas
    assert titulos(fora)[2][0] == "Geral 6"
    assert titulos(sem_data, leitor)[:2] == (None, None)
    assert institucional.id and restrita.id

    anterior, _proxima, relacionadas = vizinhas.de(
        pagina_de(gerais[3]), AnonymousUser()
    )
    assert anterior.url == f"/{gerais[2].slug}"
    assert anterior.publicada_em == gerais[2].public_date
    imagem = Documento.objects.get(raiz=gerais[2], tipo=Documento.TPD_IMAGE)
    assert anterior.imagem == f"/{imagem.slug}.512"
    assert len(relacionadas) == 4


@pytest.mark.spec("CMS-NOT-023")
@pytest.mark.spec("CMS-NOT-031")
def test_tela_mostra_anterior_proxima_e_relacionadas(redacao, abrir, leitor):
    noticias = [redacao.noticia(f"Geral {n}", n) for n in range(1, 4)]
    redacao.noticia("Geral restrita", 2.5, visibilidade=RESTRITA)
    migrar()
    html = abrir(noticias[1].slug).content.decode()
    assert f'<a href="/{noticias[0].slug}" rel="prev">' in html
    assert f'<a href="/{noticias[2].slug}" rel="next">' in html
    assert 'data-cms="relacionadas"' in html
    assert "Geral restrita" not in html
    assert "Geral restrita" in abrir(noticias[1].slug, leitor).content.decode()


@pytest.mark.spec("CMS-NOT-035")
def test_tela_da_noticia_faz_numero_fixo_de_consultas(redacao, abrir):
    pequena = redacao.noticia("Pequena", 1)
    grande = redacao.noticia("Grande", 2, parlamentares=[redacao.ana, redacao.bia])
    grande.materias.add(redacao.materia)
    conteiner = redacao.sigad.conteiner(grande, ordem=2)
    for n in range(6):
        redacao.sigad.texto(conteiner, f"<p>Parágrafo {n}</p>", ordem=n + 1)
        redacao.sigad.imagem(conteiner, ordem=n + 10)
    # já há vizinhas com os parlamentares da grande e sem parlamentar, como a pequena
    for n in range(3):
        redacao.noticia(f"Da Ana {n}", 3 + n, parlamentares=[redacao.ana])
        redacao.noticia(f"Geral {n}", 3 + n)
    migrar()

    def consultas_de(documento):
        abrir(documento.slug)
        with CaptureQueriesContext(connection) as consultas:
            assert abrir(documento.slug).status_code == 200
        return [c["sql"] for c in consultas if '"cms_' in c["sql"]]

    antes = len(consultas_de(grande))
    for n in range(8):
        redacao.noticia(f"Mais {n}", 10 + n, parlamentares=[redacao.ana])
    migrar()
    # sem cache, como nos testes, o menu do site soma as consultas dele (CMS-MEN-034)
    # mais as dos metadados: a leitura pública e a primeira imagem
    # (docs/specs/cms/apelidos-erros.md, CMS-APE-055)
    assert len(consultas_de(grande)) == antes <= 27
    assert len(consultas_de(pequena)) <= antes


@pytest.mark.spec("CMS-NOT-012")
@pytest.mark.spec("CMS-NOT-013")
def test_ligacoes_prontas_sem_fotografia_e_sem_secao(redacao, leitor):
    noticia = redacao.noticia(
        "Com as duas", 1, parlamentares=[redacao.ana, redacao.bia]
    )
    noticia.materias.add(redacao.materia)
    migrar()
    pagina = pagina_de(noticia)
    ligacoes = LigacoesDaPagina()
    ana, bia = ligacoes.parlamentares(pagina, AnonymousUser())
    assert (ana.nome, ana.foto, ana.url) == ("Ana", "", f"/{redacao.da_ana.slug}")
    assert (bia.nome, bia.foto, bia.url) == ("Bia", "", "")
    (materia,) = ligacoes.materias(pagina)
    assert (materia.rotulo, materia.texto_original) == (
        "PL 7/2026 - Projeto de Lei",
        "",
    )
    assert materia.url.endswith(f"/materia/{redacao.materia.pk}")
    # a seção do parlamentar que o usuário não lê não vira link
    Secao.objects.filter(origem_id=redacao.da_ana.id).update(visibilidade_efetiva=1)
    assert ligacoes.parlamentares(pagina, AnonymousUser())[0].url == ""
    assert ligacoes.parlamentares(pagina, leitor)[0].url == f"/{redacao.da_ana.slug}"
    pronta = MontadorDaNoticia().montar(pagina, AnonymousUser())
    assert (pronta.pagina.titulo, len(pronta.parlamentares)) == ("Com as duas", 2)
