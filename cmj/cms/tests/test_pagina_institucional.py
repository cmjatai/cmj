"""Página institucional: registros, cópia, leitura e tela
(docs/specs/cms/pagina-institucional.md)."""

from io import StringIO

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, models, transaction
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from cmj.cms.migrador.migrador import MigracaoRecusada, MigradorDoSigad
from cmj.cms.migrador.transformacao import Acertos
from cmj.cms.models import (
    Bloco,
    Caminho,
    Midia,
    Pagina,
    Secao,
    VersaoDeMidia,
    Visibilidade,
)
from cmj.cms.services.s_caminhos import ResolvedorDeCaminhos
from cmj.cms.services.s_enderecos import EnderecosDoCms
from cmj.cms.services.s_html import CAMPOS_DE_TEXTO
from cmj.cms.services.s_leitura import (
    PRIVADA,
    PUBLICA,
    RESTRITA,
    LeituraDePaginas,
    Publicacao,
    VisibilidadeEfetiva,
)
from cmj.cms.services.s_pagina_tela import MontadorDaPagina
from cmj.cms.services.s_virada import EstadoDaVirada
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.tests.varredura import ModulosDoPacote
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.sigad.models import Classe, Documento
from cmj.v8.services import s_portal
from sapl import sanitize

pytestmark = pytest.mark.django_db


@pytest.fixture
def sigad():
    return CenarioDoSigad()


@pytest.fixture
def migrar():
    def executar(simular=False):
        return MigradorDoSigad.from_settings(simular=simular).executar()

    return executar


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser(
        email="super@cms.teste", password="x"
    )


@pytest.fixture
def comum(django_user_model):
    return django_user_model.objects.create_user(email="comum@cms.teste", password="x")


@pytest.fixture
def em_conferencia(monkeypatch):
    """Liga a tela da página no despachante, como na conferência."""
    monkeypatch.setattr(
        DespachanteDoPortal,
        "_despacho_padrao",
        DespachoDoCms(em_conferencia=("pagina",)).despacho(),
    )


class Navegador:
    """Cliente HTTP com o cookie da troca de portal."""

    def __init__(self, emissor, usuario=None):
        self.cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            self.cliente.force_login(usuario)
        self.cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(emissor)[
            "value"
        ]

    def abrir(self, endereco):
        return self.cliente.get(f"/{endereco}")


@pytest.fixture
def navegador(superusuario):
    def criar(usuario=None):
        return Navegador(superusuario, usuario)

    return criar


def pagina_de(documento):
    return Pagina.objects.get(origem_papel="sigad.documento", origem_id=documento.id)


def secao_de(classe):
    return Secao.objects.get(origem_papel="sigad.classe", origem_id=classe.id)


# --- Registros ---------------------------------------------------------------------


@pytest.mark.spec("CMS-PIN-001")
def test_banco_garante_endereco_unico_e_um_alvo_so(superusuario):
    secao = Secao.objects.create(titulo="Institucional")
    pagina = Pagina.objects.create(secao=secao, titulo="Sobre")
    Caminho.objects.create(endereco="institucional/sobre", pagina=pagina)
    for campos in (
        {"endereco": "Institucional/SOBRE", "secao": secao},
        {"endereco": "outro", "secao": secao, "pagina": pagina},
        {"endereco": "sem-alvo"},
        {"endereco": "segundo-canonico", "pagina": pagina},
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            Caminho.objects.create(**campos)
    Caminho.objects.create(endereco="apelido", pagina=pagina, canonico=False)
    Caminho.objects.create(endereco="antigo", destino="/institucional/sobre")


@pytest.mark.spec("CMS-PIN-001")
def test_banco_garante_a_ordem_e_os_dados_de_cada_tipo_de_bloco():
    secao = Secao.objects.create(titulo="Institucional")
    pagina = Pagina.objects.create(secao=secao, titulo="Sobre")
    midia = Midia.objects.create(titulo="Fachada")
    Bloco.objects.create(pagina=pagina, ordem=1, tipo="texto", texto="<p>a</p>")
    Bloco.objects.create(pagina=pagina, ordem=2, tipo="imagem", midia=midia)
    for campos in (
        {"ordem": 1, "tipo": "texto"},
        {"ordem": 3, "tipo": "texto", "midia": midia},
        {"ordem": 3, "tipo": "imagem"},
        {"ordem": 3, "tipo": "imagem", "midia": midia, "texto": "<p>a</p>"},
        {"ordem": 3, "tipo": "incorporacao"},
        {"ordem": 3, "tipo": "galeria", "midia": midia},
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            Bloco.objects.create(pagina=pagina, **campos)
    with pytest.raises(IntegrityError), transaction.atomic():
        Secao.objects.filter(pk=secao.pk).update(pai=secao)
    with pytest.raises(IntegrityError), transaction.atomic():
        Pagina.objects.filter(pk=pagina.pk).update(
            inicio=timezone.now(), fim=timezone.now() - timezone.timedelta(days=1)
        )


@pytest.mark.spec("CMS-PIN-002")
@pytest.mark.spec("CMS-PIN-003")
def test_registros_nascem_com_os_campos_e_os_tipos_do_modelo():
    def campos(model):
        return {campo.name for campo in model._meta.get_fields()}

    assert {"parlamentares", "materias", "secoes_relacionadas", "video", "envio"} <= (
        campos(Pagina)
    )
    assert {"capa", "parlamentar", "visibilidade_efetiva", "chave", "tema"} <= campos(
        Secao
    )
    # o que aponta para registro que ainda não existe entra com ele: o álbum da mídia
    # entrou com a parte da galeria (CMS-GAL-001)
    assert "album" in campos(Midia)
    assert "item" not in campos(Caminho)
    assert set(Pagina.Tipo.values) == {"noticia", "pagina", "galeria", "video", "audio"}
    assert set(Bloco.Tipo.values) == {
        "texto",
        "imagem",
        "galeria",
        "incorporacao",
        "arquivo",
    }
    assert [valor for valor, _ in Secao.VISIBILIDADES] == [PUBLICA, RESTRITA]
    assert set(Visibilidade.values) == {PUBLICA, RESTRITA, PRIVADA}
    for model in (Secao, Caminho, Pagina, Bloco, Midia, VersaoDeMidia):
        assert {"created", "modified", "owner", "origem_papel", "origem_id"} <= (
            campos(model)
        )


@pytest.mark.spec("CMS-PIN-004")
def test_versao_guarda_o_caminho_do_arquivo_como_texto():
    campo = VersaoDeMidia._meta.get_field("arquivo")
    assert type(campo) is models.CharField
    for model in (Midia, VersaoDeMidia):
        assert not hasattr(model, "FIELDFILE_NAME")
        assert not any(
            isinstance(f, (models.FileField, models.JSONField))
            for f in model._meta.fields
        )


@pytest.mark.spec("CMS-PIN-005")
def test_campos_de_html_estao_declarados_e_no_saneamento_global():
    modelos = [Secao, Caminho, Pagina, Bloco, Midia, VersaoDeMidia]
    assert CAMPOS_DE_TEXTO.pendencias(modelos, sanitize.RICH_TEXT_FIELDS) == []
    assert CAMPOS_DE_TEXTO.modo("cms.Bloco", "texto") == "html"
    assert sanitize.sanitize_scope(Bloco, "texto") == "rich"


# --- Cópia -------------------------------------------------------------------------


@pytest.mark.spec("CMS-PIN-010")
def test_secoes_sao_copiadas_com_pai_ordem_e_visibilidade_efetiva(sigad, migrar):
    raiz = sigad.classe("Institucional", codigo=3)
    restrita = sigad.classe("Interno", pai=raiz, visibilidade=Classe.STATUS_RESTRICT)
    filha = sigad.classe("Atas", pai=restrita)
    redireciona = sigad.classe(
        "Portal externo", pai=raiz, perfil=Classe.CLASSE_REDIRECT, url_redirect="/x"
    )
    separador = sigad.classe("__", pai=raiz)
    migrar()

    assert Secao.objects.count() == 3
    assert not Secao.objects.filter(
        origem_id__in=[redireciona.id, separador.id]
    ).exists()
    s_raiz, s_restrita, s_filha = (secao_de(c) for c in (raiz, restrita, filha))
    assert (s_raiz.pai_id, s_raiz.ordem, s_raiz.owner_id) == (None, 3, sigad.dono.id)
    assert s_restrita.pai_id == s_raiz.pk and s_filha.pai_id == s_restrita.pk
    assert (s_raiz.visibilidade, s_raiz.visibilidade_efetiva) == (PUBLICA, PUBLICA)
    assert (s_filha.visibilidade, s_filha.visibilidade_efetiva) == (PUBLICA, RESTRITA)
    assert Caminho.objects.get(secao=s_filha).endereco == filha.slug


@pytest.mark.spec("CMS-PIN-010")
def test_acertos_decididos_tornam_publicas_as_secoes_que_so_agrupam(sigad, migrar):
    assert Acertos.SECOES_PUBLICAS == {
        "galerias",
        "old",
        "old/sessoes",
        "old/sessoes/sessoes-plenarias",
        # a seção da rádio (docs/specs/cms/audios.md, CMS-AUD-003)
        "radio-cmj",
    }
    galerias = sigad.classe("Galerias", visibilidade=Classe.STATUS_PRIVATE)
    outra = sigad.classe("Rascunhos", visibilidade=Classe.STATUS_PRIVATE)
    resultado = migrar()
    assert secao_de(galerias).visibilidade == PUBLICA
    assert secao_de(outra).visibilidade == RESTRITA
    assert [d.tipo for d in resultado.divergencias] == ["secao_privada"]


@pytest.mark.spec("CMS-PIN-011")
def test_so_a_pagina_com_partes_que_o_cms_tem_e_copiada(sigad, migrar):
    classe = sigad.classe("Institucional")
    simples = sigad.pagina_simples(classe, "Sobre")
    adiada = sigad.pagina(classe, "Fotos")
    sigad.parte_desconhecida(adiada)
    # a capa de subsite é copiada desde a parte dela (CMS-SUB-001)
    de_subsite = sigad.pagina(classe, "Capa", template_doc=501)
    noticia = sigad.pagina(classe, "Notícia", tipo=Documento.TD_NEWS)

    resultado = migrar()
    # a notícia de texto e imagem é copiada desde a parte dela (CMS-NOT-001)
    assert {p.origem_id for p in Pagina.objects.filter(tipo="pagina")} == {
        simples.id,
        de_subsite.id,
    }
    assert [p.origem_id for p in Pagina.objects.filter(tipo="noticia")] == [noticia.id]
    assert resultado.contagens["paginas_lidas"] == 3
    assert resultado.contagens["paginas_adiadas"] == 1
    assert not Caminho.objects.filter(endereco=adiada.slug).exists()


@pytest.mark.spec("CMS-PIN-012")
@pytest.mark.spec("CMS-PIN-013")
def test_pagina_vem_com_blocos_midias_versoes_e_caminhos(sigad, migrar):
    classe = sigad.classe("Institucional")
    raiz = sigad.pagina(
        classe, "<b>Sobre</b> a casa", texto="Texto <em>do documento</em>."
    )
    primeiro = sigad.conteiner(raiz, ordem=1, titulo="História")
    sigad.texto(
        primeiro,
        '<p class="western" style="text-align:center;font-size:30px">Fundada.</p>',
        ordem=1,
    )
    imagem = sigad.imagem(
        primeiro,
        ordem=2,
        titulo="Fachada",
        descricao="<p>Fachada</p>",
        alinhamento=Documento.ALINHAMENTO_RIGHT,
    )
    segundo = sigad.conteiner(
        raiz, ordem=2, titulo="Missão", tipo=Documento.TPD_CONTAINER_EXTENDIDO
    )
    sigad.texto(segundo, "<p>Servir.</p>", ordem=1, titulo="Nossa missão")
    sigad.texto(segundo, "", ordem=2)
    migrar()

    pagina = pagina_de(raiz)
    assert pagina.titulo == "Sobre a casa"
    assert (pagina.tipo, pagina.visibilidade) == ("pagina", PUBLICA)
    assert (pagina.owner_id, pagina.modifier_id) == (sigad.dono.id, None)
    assert (pagina.inicio, pagina.created) == (raiz.public_date, raiz.created)
    assert pagina.modified == raiz.public_date
    assert Caminho.objects.get(pagina=pagina).endereco == raiz.slug

    blocos = list(pagina.blocos.order_by("ordem"))
    assert [(b.ordem, b.tipo, b.largura, b.titulo) for b in blocos] == [
        (1, "texto", "normal", ""),
        (2, "texto", "normal", "História"),
        (3, "imagem", "normal", "Fachada"),
        (4, "texto", "estendida", "Missão"),
        (5, "texto", "estendida", "Nossa missão"),
    ]
    assert blocos[0].texto == "Texto <em>do documento</em>."
    assert blocos[1].texto == '<p style="text-align:center">Fundada.</p>'
    assert (blocos[2].alinhamento, blocos[2].descricao) == ("direita", "<p>Fachada</p>")

    midia = blocos[2].midia
    assert (midia.origem_papel, midia.titulo) == ("sigad.midia", "Fachada")
    assert [v.arquivo for v in midia.versoes.all()] == ["sigad/2026/midia.jpg"]
    assert Caminho.objects.get(midia=midia).endereco == imagem.slug


@pytest.mark.spec("CMS-PIN-013")
def test_titulo_do_conteiner_que_nao_cabe_vira_bloco_so_de_titulo(sigad, migrar):
    raiz = sigad.pagina(sigad.classe("Institucional"), "Sobre")
    ocupado = sigad.conteiner(raiz, ordem=1, titulo="Do contêiner")
    sigad.texto(ocupado, "<p>a</p>", titulo="Do bloco")
    vazio = sigad.conteiner(raiz, ordem=2, titulo="Sem bloco")
    resultado = migrar()
    blocos = list(pagina_de(raiz).blocos.order_by("ordem"))
    assert [(b.titulo, b.texto, b.origem_papel, b.origem_id) for b in blocos] == [
        ("Do contêiner", "", "sigad.documento.titulo", ocupado.id),
        ("Do bloco", "<p>a</p>", "sigad.documento", blocos[1].origem_id),
        ("Sem bloco", "", "sigad.documento.titulo", vazio.id),
    ]
    assert resultado.divergencias == ()


@pytest.mark.spec("CMS-PIN-013")
def test_pagina_alterada_e_regravada_e_a_ausente_e_excluida(sigad, migrar):
    classe = sigad.classe("Institucional")
    fica = sigad.pagina_simples(classe, "Fica")
    sai = sigad.pagina_simples(classe, "Sai")
    migrar()
    antes = pagina_de(fica)
    midia_que_sai = pagina_de(sai).blocos.get(tipo="imagem").midia_id

    Documento.objects.filter(pk=fica.pk).update(titulo="Fica, com título novo")
    sigad.apagar(sai)
    resultado = migrar()

    depois = pagina_de(fica)
    assert depois.pk == antes.pk
    assert depois.titulo == "Fica, com título novo"
    assert depois.modified > antes.modified
    assert resultado.contagens["paginas_gravadas"] == 1
    assert resultado.contagens["paginas_excluidas"] == 1
    assert not Pagina.objects.filter(origem_id=sai.id).exists()
    assert not Midia.objects.filter(pk=midia_que_sai).exists()
    assert not Caminho.objects.filter(endereco=sai.slug).exists()


@pytest.mark.spec("CMS-PIN-014")
def test_command_escreve_contagens_e_divergencias_e_tem_modo_que_so_relata(sigad):
    sigad.pagina(sigad.classe("Institucional"), "Sobre")
    sigad.classe("Rascunhos", visibilidade=Classe.STATUS_PRIVATE)
    saida = StringIO()
    call_command("cms_migrar", "--simular", stdout=saida)
    texto = saida.getvalue()
    assert "cms_migrar: simulação" in texto
    assert "paginas_gravadas: 1" in texto and "secoes_gravadas: 2" in texto
    assert "secao_privada sigad.classe" in texto
    assert (Secao.objects.count(), Pagina.objects.count(), Caminho.objects.count()) == (
        0,
        0,
        0,
    )
    saida = StringIO()
    call_command("cms_migrar", stdout=saida)
    assert "cms_migrar: execução" in saida.getvalue()
    assert Pagina.objects.count() == 1
    # o relato leva só tipo e id: nada do conteúdo
    assert "Sobre" not in texto and sigad.dono.email not in texto


@pytest.mark.spec("CMS-PIN-015")
def test_rodar_de_novo_sem_mudanca_nao_grava_nada(sigad, migrar):
    classe = sigad.classe("Institucional")
    capa = sigad.pagina_simples(classe, "Sobre")
    classe.capa = capa
    classe.save()
    sigad.pagina_simples(sigad.classe("Atas", pai=classe), "Ata")
    assert migrar().gravacoes > 0

    with CaptureQueriesContext(connection) as consultas:
        segunda = migrar()
    assert segunda.gravacoes == 0
    assert segunda.contagens["paginas_candidatas"] == 0
    escritas = [
        c["sql"]
        for c in consultas
        if c["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
    ]
    # no conteúdo, nada; a execução deixa só o registro dela (CMS-OPE-010)
    assert [sql.split('"')[1] for sql in escritas] == ["cms_execucaodomigrador"]
    assert migrar(simular=True).gravacoes == 0


@pytest.mark.spec("CMS-PIN-016")
def test_migrador_recusa_rodar_fora_do_estado_de_somente_leitura(sigad, settings):
    sigad.pagina_simples(sigad.classe("Institucional"))
    settings.CMS_SOMENTE_LEITURA = False
    with pytest.raises(MigracaoRecusada):
        MigradorDoSigad.from_settings().executar()
    with pytest.raises(CommandError):
        call_command("cms_migrar", stdout=StringIO())
    assert Pagina.objects.count() == 0


@pytest.mark.spec("CMS-PIN-056")
def test_copia_grava_so_em_tabelas_do_cms_e_nao_copia_metadata(sigad, migrar):
    classe = sigad.classe("Institucional")
    raiz = sigad.pagina_simples(classe, "Sobre")
    migrar()
    Documento.objects.filter(pk=raiz.pk).update(titulo="Novo título")
    Documento.objects.filter(raiz=raiz, tipo=Documento.TPD_TEXTO).delete()
    with CaptureQueriesContext(connection) as consultas:
        migrar()
    escritas = [
        c["sql"]
        for c in consultas
        if c["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
    ]
    assert escritas
    for sql in escritas:
        tabela = sql.split('"')[1]
        assert tabela.startswith("cms_"), sql[:80]
    assert not any(
        campo.name == "metadata"
        for model in (Midia, VersaoDeMidia)
        for campo in model._meta.fields
    )


@pytest.mark.spec("CMS-PIN-056")
def test_falha_na_copia_tira_do_publico_o_que_deixou_de_ser_publico(
    sigad, migrar, monkeypatch
):
    classe = sigad.classe("Institucional")
    raiz = sigad.pagina_simples(classe, "Sobre")
    outra = sigad.pagina_simples(classe, "Outra")
    migrar()
    assert pagina_de(raiz).visibilidade == PUBLICA

    Documento.objects.filter(pk=raiz.pk).update(visibilidade=Documento.STATUS_RESTRICT)
    Documento.objects.filter(pk=outra.pk).update(titulo="Outra, alterada")
    from cmj.cms.migrador.transformacao import TransformadorDePagina

    original = TransformadorDePagina.projetar

    def falha_na_restrita(self, agregado, secao_de, *resto):
        if agregado.raiz.id == raiz.id:
            raise RuntimeError("defeito no transformador")
        return original(self, agregado, secao_de, *resto)

    monkeypatch.setattr(TransformadorDePagina, "projetar", falha_na_restrita)
    resultado = migrar()
    assert pagina_de(raiz).visibilidade == RESTRITA
    assert pagina_de(outra).titulo == "Outra, alterada"
    assert resultado.contagens["falhas"] == 1
    assert ("falha", raiz.id, "RuntimeError") in [
        (d.tipo, d.origem_id, d.frase) for d in resultado.divergencias
    ]


# --- Leitura -----------------------------------------------------------------------


class Leitores:
    """Os perfis de quem lê, e o que cada um alcança num conjunto de páginas."""

    def __init__(self, comum, superusuario, dono):
        self.perfis = {
            "anônimo": AnonymousUser(),
            "sem vínculo": comum,
            "dono": dono,
            "superusuário": superusuario,
        }

    def titulos(self, perfil):
        return set(
            Pagina.service.visiveis(
                self.perfis[perfil], Pagina.objects.all()
            ).values_list("titulo", flat=True)
        )


@pytest.fixture
def acervo(sigad, migrar, comum, superusuario):
    """Uma página de cada situação de leitura."""
    publica = sigad.classe("Institucional")
    restrita = sigad.classe("Interno", visibilidade=Classe.STATUS_RESTRICT)
    sigad.pagina_simples(publica, "Publicada")
    sigad.pagina_simples(publica, "Restrita", visibilidade=Documento.STATUS_RESTRICT)
    sigad.pagina_simples(publica, "Privada", visibilidade=Documento.STATUS_PRIVATE)
    sigad.pagina_simples(restrita, "Pública sob seção restrita")
    sigad.pagina_simples(
        publica,
        "Agendada",
        public_date=timezone.now() + timezone.timedelta(days=3),
    )
    sigad.pagina_simples(
        publica,
        "Vencida",
        public_end_date=timezone.now() - timezone.timedelta(days=1),
    )
    sigad.pagina_simples(publica, "Sem data", public_date=None)
    migrar()
    return Leitores(comum, superusuario, sigad.dono)


@pytest.mark.spec("CMS-PIN-020")
@pytest.mark.spec("CMS-PIN-050")
def test_quem_le_cada_pagina_por_perfil(acervo):
    todas = set(Pagina.objects.values_list("titulo", flat=True))
    assert len(todas) == 7
    assert acervo.titulos("anônimo") == {"Publicada"}
    assert acervo.titulos("sem vínculo") == {"Publicada"}
    assert acervo.titulos("dono") == {"Publicada", "Privada"}
    assert acervo.titulos("superusuário") == todas


@pytest.mark.spec("CMS-PIN-020")
def test_regra_de_publicada_e_uma_so_sobre_o_registro_e_como_filtro(acervo):
    agora = timezone.now()
    publicacao = Publicacao()
    pelo_filtro = set(Pagina.objects.filter(publicacao.filtro(agora)))
    pelo_registro = {p for p in Pagina.objects.all() if publicacao.vale(p, agora)}
    assert pelo_filtro == pelo_registro
    assert {p.titulo for p in pelo_filtro} == {
        "Publicada",
        "Pública sob seção restrita",
    }
    efetiva = VisibilidadeEfetiva()
    assert efetiva.da_secao(PUBLICA, RESTRITA) == RESTRITA
    assert efetiva.mais_restrita(PUBLICA, PRIVADA, RESTRITA) == PRIVADA
    assert LeituraDePaginas().le_tudo(AnonymousUser()) is False


@pytest.mark.spec("CMS-PIN-021")
def test_secao_bloco_midia_e_caminho_seguem_a_leitura_da_pagina(acervo):
    anonimo, superusuario = acervo.perfis["anônimo"], acervo.perfis["superusuário"]
    publicada = Pagina.objects.get(titulo="Publicada")

    def lidos(model, usuario):
        return set(model.service.visiveis(usuario, model.objects.all()))

    assert lidos(Bloco, anonimo) == set(publicada.blocos.all())
    assert lidos(Midia, anonimo) == {publicada.blocos.get(tipo="imagem").midia}
    assert {v.midia for v in lidos(VersaoDeMidia, anonimo)} == lidos(Midia, anonimo)
    assert {s.titulo for s in lidos(Secao, anonimo)} == {"Institucional"}
    enderecos = {c.endereco for c in lidos(Caminho, anonimo)}
    assert enderecos == {
        Caminho.objects.get(pagina=publicada).endereco,
        Caminho.objects.get(midia__blocos__pagina=publicada).endereco,
        Caminho.objects.get(secao__titulo="Institucional").endereco,
    }
    for model in (Secao, Pagina, Bloco, Midia, VersaoDeMidia, Caminho):
        assert lidos(model, superusuario) == set(model.objects.all())
        assert model.service.pode(superusuario, "update") is False
        assert model.service.pode(anonimo, "detail") is True


@pytest.mark.spec("CMS-PIN-022")
def test_resolvedor_acha_o_alvo_sem_conferir_a_leitura(acervo):
    resolvedor = ResolvedorDeCaminhos()
    restrita = Pagina.objects.get(titulo="Restrita")
    endereco = Caminho.objects.get(pagina=restrita).endereco
    with CaptureQueriesContext(connection) as consultas:
        alvo = resolvedor.resolver(endereco.upper(), AnonymousUser())
    assert len(consultas) == 1
    assert (alvo.tipo, alvo.registro.pagina_id) == ("pagina", restrita.pk)
    assert resolvedor.resolver("nao/existe", None) is None
    secao = Caminho.objects.get(secao__titulo="Institucional")
    assert resolvedor.resolver(secao.endereco, None).tipo == "secao:lista"
    midia = Caminho.objects.filter(midia__isnull=False).first()
    assert resolvedor.resolver(midia.endereco, None).tipo == "midia"
    assert EnderecosDoCms().valido("institucional/sobre")
    for recusado in ("", "api/x", "j1Ab", "a.png", "/a", "a/"):
        assert not EnderecosDoCms().valido(recusado)


# --- Endereços e tela --------------------------------------------------------------


@pytest.fixture
def site(sigad, migrar):
    """Uma seção com capa, uma página comum e uma página restrita."""
    institucional = sigad.classe("Institucional")
    sobre = sigad.classe("Sobre o portal", pai=institucional)
    capa = sigad.pagina_simples(sobre, "Sobre o portal")
    sobre.capa = capa
    sobre.save()
    comum = sigad.pagina_simples(institucional, "Regimento")
    restrita = sigad.pagina_simples(
        institucional, "Rascunho", visibilidade=Documento.STATUS_RESTRICT
    )
    sem_capa = sigad.classe("Atas", pai=institucional)
    migrar()
    return {
        "capa": capa,
        "secao_com_capa": sobre,
        "comum": comum,
        "restrita": restrita,
        "secao_sem_capa": sem_capa,
        "raiz": institucional,
    }


@pytest.mark.spec("CMS-PIN-030")
@pytest.mark.spec("CMS-PIN-040")
@pytest.mark.spec("CMS-PIN-041")
@pytest.mark.spec("CMS-PIN-044")
def test_endereco_da_pagina_abre_a_pagina_no_v8(site, navegador, em_conferencia):
    resposta = navegador().abrir(site["comum"].slug)
    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert "v8/cms/pagina.html" in [t.name for t in resposta.templates]
    assert 'data-v8-layout="app_topbar"' in html
    assert "<title>Regimento · PortalCMJ</title>" in html
    assert "<h1>Regimento</h1>" in html
    assert "<p>Primeiro <strong>parágrafo</strong>.</p>" in html
    assert "Publicada em" in html
    assert "data-vue-island" not in html and "data-vue-zone" not in html
    assert html.index('data-cms-bloco="texto"') < html.index('data-cms-bloco="imagem"')


@pytest.mark.spec("CMS-PIN-042")
@pytest.mark.spec("CMS-PIN-054")
def test_bloco_de_imagem_usa_o_caminho_da_midia_e_larguras_de_lista_fechada(
    site, navegador, em_conferencia
):
    pagina = pagina_de(site["comum"])
    endereco = Caminho.objects.get(midia__blocos__pagina=pagina).endereco
    html = navegador().abrir(site["comum"].slug + "?largura=9999").content.decode()
    assert f'src="/{endereco}.1024"' in html
    assert f"/{endereco}.512 512w, /{endereco}.1024 1024w" in html
    assert 'data-alinhamento="centro"' in html
    assert "<figcaption><strong>Fachada</strong> Fachada da casa</figcaption>" in html
    assert "9999" not in html[html.index("<article") : html.index("</article>")]
    assert MontadorDaPagina.LARGURAS == (512, 1024)


@pytest.mark.spec("CMS-PIN-031")
@pytest.mark.spec("CMS-PIN-032")
def test_secao_com_capa_abre_a_capa_e_a_capa_redireciona_para_a_secao(
    site, navegador, em_conferencia
):
    pela_secao = navegador().abrir(site["secao_com_capa"].slug)
    assert pela_secao.status_code == 200
    assert "<h1>Sobre o portal</h1>" in pela_secao.content.decode()

    pela_pagina = navegador().abrir(site["capa"].slug)
    assert pela_pagina.status_code == 301
    assert pela_pagina["Location"] == "/" + site["secao_com_capa"].slug

    sem_capa = navegador().abrir(site["secao_sem_capa"].slug)
    assert "v8/cms/pagina.html" not in [t.name for t in sem_capa.templates]
    # a seção de lista sem capa abre a listagem dela (docs/specs/cms/listagem.md)
    assert "v8/cms/listagem.html" in [t.name for t in sem_capa.templates]


@pytest.mark.spec("CMS-PIN-033")
@pytest.mark.spec("CMS-PIN-050")
@pytest.mark.spec("CMS-PIN-051")
def test_pagina_que_o_usuario_nao_le_responde_como_inexistente(
    site, navegador, comum, superusuario, em_conferencia
):
    endereco = site["restrita"].slug
    for usuario in (None, comum):
        resposta = navegador(usuario).abrir(endereco)
        assert resposta.status_code == 404
        assert "v8/erros/404.html" in [t.name for t in resposta.templates]
        assert "Rascunho" not in resposta.content.decode()
        assert "path/path_documento.html" not in [t.name for t in resposta.templates]
    assert navegador(superusuario).abrir(endereco).status_code == 200

    # a capa que o usuário não lê não entrega o endereço da seção
    Pagina.objects.filter(pk=pagina_de(site["capa"]).pk).update(
        visibilidade=Visibilidade.RESTRITA
    )
    resposta = navegador().abrir(site["capa"].slug)
    assert resposta.status_code == 404 and "Location" not in resposta
    assert navegador().abrir(site["secao_com_capa"].slug).status_code == 404


@pytest.mark.spec("CMS-PIN-034")
def test_tipo_aprovado_esta_ligado_e_o_de_conferencia_so_vale_em_desenvolvimento(
    site, navegador, settings
):
    # página, notícia e listagem de seção foram aprovadas pelo responsável
    assert DespachoDoCms.APROVADOS == (
        "pagina",
        "pagina:noticia",
        "secao:lista",
        "secao:subsite",
        "secao:mapa",
        "secao:galerias",
        "pagina:galeria",
        "secao:videos",
        "pagina:video",
        "secao:audios",
        "pagina:audio",
        "secao:acervo",
        "album",
        "secao:parlamentar",
        "parlamentar:noticia",
        "secao:transparencia",
        "redirecionamento",
        "midia",
        "pacote",
        "capa",
    )
    # a mídia (D23) e o pacote (D24), ligados depois da conferência pelo nginx
    assert DespachoDoCms().tipos().tela_de("midia") is not None
    assert DespachoDoCms().tipos().tela_de("pacote") is not None
    assert DespachoDoCms().tipos().tela_de("pagina") is not None
    assert DespachoDoCms().tipos().tela_de("pagina:noticia") is not None
    # o tipo que ainda não tem tela aprovada não é ligado
    assert DespachoDoCms().tipos().tela_de("secao:parlamentares") is None
    assert (
        not DespachoDoCms(em_conferencia=("nao-existe",)).tipos().tela_de("nao-existe")
    )
    settings.CMS_TIPOS_EM_CONFERENCIA = ("nao-existe",)
    settings.DEBUG = False
    assert DespachoDoCms.from_settings().em_conferencia == ()
    settings.DEBUG = True
    assert DespachoDoCms.from_settings().em_conferencia == ("nao-existe",)

    DespachanteDoPortal._despacho_padrao = None
    try:
        resposta = navegador().abrir(site["comum"].slug)
    finally:
        DespachanteDoPortal._despacho_padrao = None
    assert "v8/cms/pagina.html" in [t.name for t in resposta.templates]


@pytest.mark.spec("CMS-PIN-043")
def test_trilha_e_o_inicio_as_secoes_acima_e_a_pagina(site, navegador, em_conferencia):
    resposta = navegador().abrir(site["comum"].slug)
    assert resposta.context["v8"]["trilha"] == [
        ("Início", "/"),
        ("Institucional", "/" + site["raiz"].slug),
        ("Regimento", None),
    ]
    Secao.objects.filter(origem_id=site["raiz"].id).update(
        visibilidade_efetiva=RESTRITA
    )
    capa = pagina_de(site["capa"])
    niveis = MontadorDaPagina().montar(capa, AnonymousUser()).trilha
    assert "Institucional" not in [rotulo for rotulo, _ in niveis]


@pytest.mark.spec("CMS-PIN-052")
def test_tela_so_responde_a_leitura_e_com_cache_privado(
    site, navegador, em_conferencia
):
    cliente = navegador()
    resposta = cliente.abrir(site["comum"].slug)
    assert "private" in resposta["Cache-Control"]
    redireciona = cliente.abrir(site["capa"].slug)
    # o 301 para a seção pública pode ir a cache compartilhado
    # (docs/specs/cms/apelidos-erros.md, CMS-APE-052)
    assert redireciona.status_code == 301
    assert "private" not in redireciona.get("Cache-Control", "")
    antes = (Pagina.objects.count(), Caminho.objects.count(), Bloco.objects.count())
    assert cliente.cliente.head("/" + site["comum"].slug).status_code == 200
    # a escrita nem chega ao cms: o despachante a entrega ao portal atual
    postada = cliente.cliente.post("/" + site["comum"].slug)
    assert "v8/cms/pagina.html" not in [t.name for t in postada.templates]
    assert antes == (
        Pagina.objects.count(),
        Caminho.objects.count(),
        Bloco.objects.count(),
    )


@pytest.mark.spec("CMS-PIN-053")
def test_titulo_e_legenda_saem_com_escape_e_o_html_so_pela_tag(
    site, navegador, em_conferencia
):
    pagina = pagina_de(site["comum"])
    Pagina.objects.filter(pk=pagina.pk).update(titulo="<script>alert(1)</script>Ata")
    Bloco.objects.filter(pagina=pagina, tipo="texto").update(
        titulo="<img src=x onerror=alert(2)>",
        texto='<p onclick="alert(3)">ok</p><script>alert(4)</script>',
    )
    Bloco.objects.filter(pagina=pagina, tipo="imagem").update(
        titulo='"><svg onload=alert(5)>', descricao="<iframe src=//x></iframe>legenda"
    )
    html = navegador().abrir(site["comum"].slug).content.decode()
    miolo = html[html.index("<article") : html.index("</article>")]
    for vetor in ("<script", "<img src=x", "onclick", "<svg", "<iframe", "alert(4)"):
        assert vetor not in miolo, vetor
    assert "&lt;img src=x onerror=alert(2)&gt;" in miolo
    assert "&lt;script&gt;alert(1)&lt;/script&gt;Ata" in miolo
    assert "<p>ok</p>" in miolo
    template = (
        ModulosDoPacote.RAIZ / "_templates" / "v8" / "v8" / "cms" / "pagina.html"
    ).read_text(encoding="utf-8")
    assert "|safe" not in template and "autoescape" not in template


@pytest.mark.spec("CMS-PIN-055")
def test_tela_faz_numero_fixo_de_consultas(sigad, migrar, navegador, em_conferencia):
    raiz = sigad.classe("Institucional")
    pequena = sigad.pagina_simples(raiz, "Pequena")
    funda = raiz
    for nivel in range(4):
        funda = sigad.classe(f"Nível {nivel}", pai=funda)
    grande = sigad.pagina(funda, "Grande")
    conteiner = sigad.conteiner(grande)
    for ordem in range(1, 13):
        sigad.texto(conteiner, f"<p>Parágrafo {ordem}</p>", ordem=ordem)
        sigad.imagem(conteiner, ordem=ordem + 20)
    migrar()

    def consultas_de(documento):
        cliente = navegador()
        cliente.abrir(documento.slug)
        with CaptureQueriesContext(connection) as consultas:
            assert cliente.abrir(documento.slug).status_code == 200
        return [
            c["sql"] for c in consultas if '"cms_' in c["sql"] and "SELECT" in c["sql"]
        ]

    da_pequena, da_grande = consultas_de(pequena), consultas_de(grande)
    assert len(da_pequena) == len(da_grande)
    # duas a mais desde a parte da notícia: os parlamentares e as matérias ligados
    # e, sem cache, como nos testes, as do menu do site (CMS-MEN-034) e as do painel de
    # Acesso à Informação (docs/specs/cms/acesso-informacao.md, CMS-AIN-052), e as dos
    # metadados, a leitura pública e a primeira imagem (apelidos-erros.md, CMS-APE-055)
    assert len(da_grande) <= 19
    assert pagina_de(grande).blocos.count() == 24


# --- Cópia: conversões e data de alteração ----------------------------------------


@pytest.mark.spec("CMS-PIN-017")
def test_texto_e_convertido_como_a_tela_do_portal_atual_o_exibe(sigad, migrar):
    classe = sigad.classe("Institucional")
    com_link = sigad.pagina(classe, "Contato", texto="Veja em https://exemplo.org/a.")
    sigad.texto(sigad.conteiner(com_link), "<p>Site: www.exemplo.org</p>")
    em_markdown = sigad.pagina(
        classe,
        "Lista",
        texto='<div class="markdown">[[[[\n### Título\n\n* item\n]]]]</div>',
    )
    migrar()
    blocos = [b.texto for b in pagina_de(com_link).blocos.order_by("ordem")]
    assert '<a href="https://exemplo.org/a"' in blocos[0]
    assert '<a href="http://www.exemplo.org"' in blocos[1]
    convertido = pagina_de(em_markdown).blocos.get().texto
    assert "<h3" in convertido and "<li>item</li>" in convertido
    assert "[[[[" not in convertido and "###" not in convertido


@pytest.mark.spec("CMS-PIN-018")
def test_data_de_alteracao_so_anda_quando_a_origem_muda(sigad, migrar):
    from cmj.cms.migrador import projecao

    raiz = sigad.pagina_simples(sigad.classe("Institucional"), "Sobre")
    migrar()
    assert pagina_de(raiz).modified == raiz.public_date

    # mudou só o transformador: a página é reprocessada, e a data não anda
    versao = projecao.VERSAO_DO_TRANSFORMADOR
    projecao.VERSAO_DO_TRANSFORMADOR = versao + 1
    try:
        resultado = migrar()
        assert resultado.contagens["paginas_candidatas"] == 1
        assert pagina_de(raiz).modified == raiz.public_date
        assert migrar().contagens["paginas_candidatas"] == 0

        # a versão em vigor passou a ser a nova: a origem muda ainda com ela
        Documento.objects.filter(pk=raiz.pk).update(titulo="Sobre a casa")
        migrar()
        assert pagina_de(raiz).modified > raiz.public_date
    finally:
        projecao.VERSAO_DO_TRANSFORMADOR = versao


# --- Conferência -------------------------------------------------------------------


@pytest.mark.spec("CMS-PIN-060")
def test_conferencia_so_roda_em_desenvolvimento_e_so_pede_ao_servidor_local(settings):
    from cmj.cms.conferencia.conferencia import (
        ColetorDePagina,
        Conferencia,
        ConferenciaRecusada,
    )

    settings.DEBUG = False
    with pytest.raises(ConferenciaRecusada):
        Conferencia.from_settings("http://localhost:9098")
    with pytest.raises(ConferenciaRecusada):
        ColetorDePagina("https://www.exemplo.org", "cookie")
    assert (
        ColetorDePagina("http://localhost:9098/", "c").base == "http://localhost:9098"
    )


@pytest.mark.spec("CMS-PIN-060")
def test_extracao_compara_o_conteudo_e_nao_a_marcacao():
    from cmj.cms.conferencia.conferencia import (
        Diferenca,
        DiferencaEsperada,
        DiferencasEsperadas,
        ExtratorDeConteudo,
    )

    atual = ExtratorDeConteudo.do_portal_atual().extrair(
        '<div class="container-path"><h1 class="path-title">Sobre</h1>'
        '<div class="path-description">Resumo <a href="/compartilhar">x</a></div>'
        '<div class="container container-simples"><p>Texto   do&nbsp;bloco</p>'
        '<a href="/a"><img src="/sec/pag/1/2.512.jpg"></a></div>'
        '<div class="container text-center">ShortLink</div></div>'
    )
    v8 = ExtratorDeConteudo.do_v8().extrair(
        '<article data-cms="pagina"><header><h1>Sobre</h1><p>Publicada em</p></header>'
        '<section data-cms-bloco="texto"><p>Texto do bloco</p></section>'
        '<section data-cms-bloco="imagem"><a href="/a"><img src="/sec/pag/1/2.1024">'
        "</a></section></article>"
    )
    assert atual.titulo == v8.titulo == "Sobre"
    assert atual.palavras == v8.palavras == ("Texto", "do", "bloco")
    assert atual.imagens == v8.imagens == frozenset({"/sec/pag/1/2"})
    assert atual.links == v8.links == frozenset({"/a"})
    assert ExtratorDeConteudo.do_v8().extrair("<html></html>") is None

    aceitas = DiferencasEsperadas()
    aceitas.aceitar("a", DiferencaEsperada("conteudo", "texto", "CMS-MIG-065", "x"))
    assert aceitas.regra_de(Diferenca("conteudo", "a", "texto")).regra == "CMS-MIG-065"
    assert aceitas.regra_de(Diferenca("conteudo", "a", "links")) is None
    assert aceitas.regra_de(Diferenca("conteudo", "b", "texto")) is None
