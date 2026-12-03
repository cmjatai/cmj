"""Navegação e atalhos: registros, cópia das marcações do sigad, leitura por usuário e
conferência (docs/specs/cms/navegacao.md)."""

import pytest
from django.contrib.auth.models import AnonymousUser, Group, Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

import sapl.api.urls  # noqa: F401  (registra os viewsets)
from cmj.cms.conferencia.conferencia import ResultadoDaConferencia
from cmj.cms.conferencia.navegacao import ConferidorDeNavegacao
from cmj.cms.migrador.configuracao import LimiteDeExclusao, PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import (
    Atalho,
    Caminho,
    Divergencia,
    ItemDeNavegacao,
    Navegacao,
    Secao,
)
from cmj.cms.services.s_campos import CamposReservados
from cmj.cms.services.s_html import CAMPOS_DE_TEXTO
from cmj.cms.services.s_navegacao import (
    ATALHO,
    CABECALHO,
    GRUPO,
    SEPARADOR,
    AlvoDeAtalho,
    AlvosDeAtalho,
    ItemPronto,
    MontadorDeNavegacao,
    PodaDeNavegacao,
)
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS, map_rules
from cmj.sigad.models import Classe, RelacionamentoEntreClasses
from sapl import sanitize

pytestmark = pytest.mark.django_db

MODELS = (Navegacao, ItemDeNavegacao, Atalho)
RESTRITA = Classe.STATUS_RESTRICT
REDIRECIONA = Classe.CLASSE_REDIRECT


def migrar(pecas=None, **pedido):
    migrador = MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido))
    for nome, peca in (pecas or {}).items():
        setattr(migrador, nome, peca)
    return migrador.executar()


def apagar_classe(classe):
    classes = Classe.objects.filter(pk=classe.pk)
    classes._raw_delete(classes.db)


def arvore(chave, usuario=None, inteira=False):
    """A navegação como texto: uma linha por item, com o nível, o tipo e o destino."""
    montador = MontadorDeNavegacao()
    usuario = usuario or AnonymousUser()
    pronta = (montador.inteira if inteira else montador.montar)(chave, usuario)

    def linhas(itens, nivel):
        for item in itens:
            marca = "" if item.ativo else " (inativo)"
            yield f"{'  ' * nivel}{item.tipo}:{item.rotulo}>{item.url}{marca}"
            yield from linhas(item.filhos, nivel + 1)

    return list(linhas(pronta.itens, 0))


class Portal:
    """Classes do sigad com as marcações de menu, de PNTP e de redirecionamento."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        menu = {"list_in_menu": True}
        # menu geral
        self.institucional = s.classe("Institucional", codigo=2, **menu)
        self.grupo = s.classe("Legislativo", codigo=1, url_redirect="__", **menu)
        self.materias = s.classe(
            "Pesquisar matérias",
            pai=self.grupo,
            codigo=1,
            apelido="Matérias",
            perfil=REDIRECIONA,
            url_redirect="/materia/pesquisar-materia?tipo=1",
            **menu,
        )
        self.separador = s.classe(
            "__", pai=self.grupo, codigo=2, url_redirect="__", **menu
        )
        self.cabecalho = s.classe(
            "Outros sistemas", pai=self.grupo, codigo=3, url_redirect="__", **menu
        )
        self.externo = s.classe(
            "Webmail",
            pai=self.grupo,
            codigo=4,
            perfil=REDIRECIONA,
            url_redirect="https://webmail.exemplo.invalid/entrar",
            **menu,
        )
        self.interna = s.classe(
            "Intranet", pai=self.grupo, codigo=5, visibilidade=RESTRITA, **menu
        )
        self.fora = s.classe("Órfã do menu", pai=s.classe("Sem marca"), **menu)
        # transparência
        pntp = {"pntp": True}
        self.transparencia = s.classe("Transparencia", codigo=3, **pntp)
        self.receitas = s.classe(
            "Receitas",
            pai=self.transparencia,
            codigo=2,
            atricon="3.1",
            icon_classe="fa-coins",
            subtitle="Arrecadação",
            descricao="<p>Receitas <script>x()</script>do mês</p>",
            list_in_inf=True,
            col_in_inf=12,
            **pntp,
        )
        self.despesas = s.classe(
            "Despesas", pai=self.transparencia, codigo=1, visibilidade=RESTRITA, **pntp
        )
        self.empenhos = s.classe("Empenhos", pai=self.despesas, codigo=1, **pntp)
        self.de_servico = s.classe(
            "Serviço na transparência",
            pai=self.transparencia,
            codigo=3,
            pntp_servico=True,
            **pntp,
        )
        self.sem_pntp = s.classe("Sem PNTP", pai=self.transparencia, codigo=4)
        # acesso rápido: grupos do ramo de serviço, itens por relação
        self.acesso = s.classe("Acesso Rapido", codigo=4, **pntp)
        self.cidadaos = s.classe(
            "Cidadãos", pai=self.acesso, codigo=1, pntp_servico=True, **pntp
        )
        self.relacoes = [
            RelacionamentoEntreClasses.objects.create(
                referente=self.cidadaos, referenciada=classe, ordem=ordem
            )
            for ordem, classe in ((2, self.receitas), (1, self.materias))
        ]
        # ciclo: a referenciada aponta de volta o grupo
        RelacionamentoEntreClasses.objects.create(
            referente=self.receitas, referenciada=self.cidadaos, ordem=1
        )
        assert (self.transparencia.slug, self.acesso.slug) == (
            "transparencia",
            "acesso-rapido",
        )

    def secao(self, classe):
        return Secao.objects.get(origem_papel="sigad.classe", origem_id=classe.id)

    def atalho(self, classe):
        return Atalho.objects.get(origem_id=classe.id)


@pytest.fixture
def portal():
    portal = Portal()
    migrar()
    return portal


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser(email="s@cms.teste", password="x")


@pytest.fixture
def leitor(django_user_model):
    usuario = django_user_model.objects.create_user(email="l@cms.teste", password="x")
    usuario.groups.add(Group.objects.get(name=GROUP_SIGAD_VIEW_STATUS_RESTRITOS))
    return django_user_model.objects.get(pk=usuario.pk)


# --- Registros ---------------------------------------------------------------------


@pytest.mark.spec("CMS-NAV-001")
@pytest.mark.spec("CMS-NAV-002")
def test_navegacoes_tem_chave_unica_e_so_nascem_com_a_raiz(portal):
    assert list(Navegacao.objects.values_list("chave", "titulo")) == [
        ("menu", "Menu geral"),
        ("transparencia", "Transparência"),
        ("acesso-rapido", "Acesso Rápido"),
    ]
    with pytest.raises(IntegrityError), transaction.atomic():
        Navegacao.objects.bulk_create([Navegacao(chave="menu", titulo="Outro")])
    campos = {campo.name for campo in Atalho._meta.fields}
    assert {
        "rotulo",
        "descricao",
        "icone",
        "codigo_de_transparencia",
        "secao",
        "pagina",
        "caminho",
        "externo",
    } <= campos
    assert {"navegacao", "pai", "ordem", "tipo", "atalho", "ativo", "coluna"} <= {
        campo.name for campo in ItemDeNavegacao._meta.fields
    }


@pytest.mark.spec("CMS-NAV-003")
def test_banco_garante_um_alvo_por_atalho_e_atalho_so_no_item_de_atalho(portal):
    secao = portal.secao(portal.institucional)
    for alvo in (
        {},
        {"secao": secao, "caminho": "/x"},
        {"caminho": "/x", "externo": "https://exemplo.invalid"},
        {"caminho": "sem-barra"},
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            Atalho.objects.bulk_create([Atalho(rotulo="x", **alvo)])
    menu = Navegacao.objects.get(chave="menu")
    atalho = portal.atalho(portal.institucional)
    for campos in ({"tipo": ATALHO}, {"tipo": GRUPO, "atalho": atalho}):
        with pytest.raises(IntegrityError), transaction.atomic():
            ItemDeNavegacao.objects.bulk_create(
                [ItemDeNavegacao(navegacao=menu, **campos)]
            )
    de_outra = ItemDeNavegacao.objects.filter(navegacao__chave="transparencia")[0]
    with pytest.raises(ValidationError):
        ItemDeNavegacao(navegacao=menu, tipo=GRUPO, rotulo="x", pai=de_outra).save()


@pytest.mark.spec("CMS-NAV-005")
@pytest.mark.spec("CMS-NAV-073")
@pytest.mark.parametrize(
    "destino, alvo",
    [
        (
            "/materia/pesquisar?tipo=1#x",
            AlvoDeAtalho(caminho="/materia/pesquisar?tipo=1#x"),
        ),
        (
            "https://www.jatai.go.leg.br/transparencia?a=1",
            AlvoDeAtalho(caminho="/transparencia?a=1"),
        ),
        ("http://www.jatai.go.leg.br", AlvoDeAtalho(caminho="/")),
        (
            "https://exemplo.invalid/a",
            AlvoDeAtalho(externo="https://exemplo.invalid/a"),
        ),
        ("//exemplo.invalid/a", AlvoDeAtalho()),
        ("javascript:alert(1)", AlvoDeAtalho()),
        ("data:text/html,x", AlvoDeAtalho()),
        ("ftp://exemplo.invalid/a", AlvoDeAtalho()),
        ("sem-barra/caminho", AlvoDeAtalho()),
        ("https:///sem-host", AlvoDeAtalho()),
        ("/com\\barra", AlvoDeAtalho()),
        ("/com\nquebra", AlvoDeAtalho()),
        ("", AlvoDeAtalho()),
        (None, AlvoDeAtalho()),
        ("/" + "a" * 2000, AlvoDeAtalho()),
    ],
)
def test_alvo_e_caminho_relativo_ou_endereco_http(destino, alvo):
    assert AlvosDeAtalho().classificar(destino) == alvo
    assert AlvoDeAtalho().valido is False


# --- Atalhos -----------------------------------------------------------------------


@pytest.mark.spec("CMS-NAV-006")
@pytest.mark.spec("CMS-NAV-010")
@pytest.mark.spec("CMS-NAV-011")
@pytest.mark.spec("CMS-NAV-074")
def test_cada_classe_da_um_atalho_so_com_os_textos_saneados(portal):
    atalho = portal.atalho(portal.receitas)
    assert (atalho.rotulo, atalho.subtitulo, atalho.icone) == (
        "Receitas",
        "Arrecadação",
        "fa-coins",
    )
    assert atalho.codigo_de_transparencia == "3.1"
    assert "<script" not in atalho.descricao and "<p>" in atalho.descricao
    assert atalho.secao == portal.secao(portal.receitas)
    assert (atalho.caminho, atalho.externo) == ("", "")
    # a mesma classe está na Transparência e, por relação, no Acesso Rápido
    assert Atalho.objects.filter(origem_id=portal.receitas.id).count() == 1
    assert set(atalho.itens.values_list("navegacao__chave", flat=True)) == {
        "transparencia",
        "acesso-rapido",
    }
    assert portal.atalho(portal.materias).rotulo == "Matérias"
    assert CAMPOS_DE_TEXTO.modo("cms.Atalho", "descricao") == CAMPOS_DE_TEXTO.HTML
    assert "descricao" in sanitize.RICH_TEXT_FIELDS["cms.Atalho"]


@pytest.mark.spec("CMS-NAV-012")
@pytest.mark.spec("CMS-NAV-013")
def test_classe_que_redireciona_vira_atalho_do_destino_e_deixa_o_caminho(portal):
    interno, externo = portal.atalho(portal.materias), portal.atalho(portal.externo)
    assert (interno.secao_id, interno.caminho) == (
        None,
        "/materia/pesquisar-materia?tipo=1",
    )
    assert externo.externo == "https://webmail.exemplo.invalid/entrar"
    assert not Secao.objects.filter(origem_id=portal.materias.id).exists()
    caminho = Caminho.objects.get(endereco=portal.materias.slug)
    assert caminho.destino == "/materia/pesquisar-materia?tipo=1"
    assert (caminho.secao_id, caminho.pagina_id, caminho.midia_id) == (None,) * 3

    # o destino muda; a que não é pública não deixa caminho; a colisão não é gravada
    Classe.objects.filter(pk=portal.materias.pk).update(url_redirect="/outra")
    oculta = portal.sigad.classe(
        "Oculta", perfil=REDIRECIONA, url_redirect="/x", visibilidade=RESTRITA
    )
    colide = portal.sigad.classe("Colide", perfil=REDIRECIONA, url_redirect="/y")
    Caminho.objects.create(
        endereco=colide.slug.upper(),
        secao=portal.secao(portal.institucional),
        canonico=False,
    )
    migrar()
    assert Caminho.objects.get(endereco=portal.materias.slug).destino == "/outra"
    assert not Caminho.objects.filter(endereco=oculta.slug).exists()
    assert not Caminho.objects.filter(endereco=colide.slug).exists()
    assert Divergencia.objects.filter(
        tipo="endereco_em_uso", origem_id=colide.id
    ).exists()
    # a classe some e o caminho de redirecionamento some com ela
    apagar_classe(portal.externo)
    migrar()
    assert not Caminho.objects.filter(origem_id=portal.externo.id).exists()


@pytest.mark.spec("CMS-NAV-014")
@pytest.mark.spec("CMS-NAV-015")
@pytest.mark.spec("CMS-NAV-016")
def test_o_que_nao_vira_alvo_sai_como_divergencia(portal):
    menu = {"list_in_menu": True}
    de_rota = portal.sigad.classe(
        "Resumo",
        perfil=Classe.CLASSE_REDIRECT_VIEWS,
        url_redirect="sapl.sessao:resumo",
        **menu,
    )
    invalida = portal.sigad.classe(
        "Golpe", perfil=REDIRECIONA, url_redirect="javascript:alert(1)", **menu
    )
    com_destino = portal.sigad.classe(
        "Seção que redireciona", url_redirect="/z", **menu
    )
    migrar()
    assert not Atalho.objects.filter(origem_id__in=[de_rota.id, invalida.id]).exists()
    assert not ItemDeNavegacao.objects.filter(
        origem_id__in=[de_rota.id, invalida.id]
    ).exists()
    assert not Caminho.objects.filter(endereco=invalida.slug).exists()
    assert portal.atalho(com_destino).secao == portal.secao(com_destino)
    assert {
        (d.tipo, d.origem_id)
        for d in Divergencia.objects.filter(origem_papel="sigad.classe.navegacao")
    } == {
        ("item_de_rota", de_rota.id),
        ("destino_invalido", invalida.id),
        ("secao_com_redirecionamento", com_destino.id),
        ("fora_da_arvore_do_menu", portal.fora.id),
    }
    assert "javascript" not in "".join(
        Atalho.objects.values_list("caminho", flat=True)
    ) + "".join(Atalho.objects.values_list("externo", flat=True))


# --- Menu geral --------------------------------------------------------------------


@pytest.mark.spec("CMS-NAV-004")
@pytest.mark.spec("CMS-NAV-020")
@pytest.mark.spec("CMS-NAV-021")
@pytest.mark.spec("CMS-NAV-022")
@pytest.mark.spec("CMS-NAV-023")
@pytest.mark.spec("CMS-NAV-053")
@pytest.mark.spec("CMS-NAV-071")
def test_menu_geral_segue_as_marcas_e_as_convencoes_das_classes(
    portal, superusuario, leitor
):
    inteiro = [
        "grupo:Legislativo>",
        "  atalho:Matérias>/materia/pesquisar-materia?tipo=1",
        "  separador:>",
        "  cabecalho:Outros sistemas>",
        "  atalho:Webmail>https://webmail.exemplo.invalid/entrar",
        f"  atalho:Intranet>/{portal.interna.slug} (inativo)",
        f"atalho:Institucional>/{portal.institucional.slug}",
    ]
    assert arvore("menu", superusuario, inteira=True) == inteiro
    # o inativo não sai nem para quem lê restritos; a inteira é só do superusuário
    sem_inativo = inteiro[:5] + inteiro[6:]
    for usuario in (AnonymousUser(), leitor, superusuario):
        assert arvore("menu", usuario) == sem_inativo
    assert arvore("menu", leitor, inteira=True) == sem_inativo
    assert not ItemDeNavegacao.objects.filter(origem_id=portal.fora.id).exists()
    assert Divergencia.objects.filter(
        tipo="fora_da_arvore_do_menu", origem_id=portal.fora.id
    ).exists()
    grupo = ItemDeNavegacao.objects.get(tipo=GRUPO)
    assert (grupo.rotulo, grupo.atalho_id) == ("Legislativo", None)
    assert ItemDeNavegacao.objects.get(tipo=SEPARADOR).rotulo == ""


# --- Árvores PNTP ------------------------------------------------------------------


@pytest.mark.spec("CMS-NAV-030")
@pytest.mark.spec("CMS-NAV-031")
@pytest.mark.spec("CMS-NAV-032")
@pytest.mark.spec("CMS-NAV-033")
@pytest.mark.spec("CMS-NAV-034")
def test_arvores_pntp_seguem_relacoes_filhas_e_ramo(portal, superusuario):
    assert arvore("transparencia", superusuario, inteira=True) == [
        f"atalho:Despesas>/{portal.despesas.slug} (inativo)",
        f"  atalho:Empenhos>/{portal.empenhos.slug}",
        f"atalho:Receitas>/{portal.receitas.slug}",
    ]
    # sem o filtro de ramo: o grupo de serviço entra, com os itens na ordem da relação
    assert arvore("acesso-rapido", superusuario, inteira=True) == [
        f"atalho:Cidadãos>/{portal.cidadaos.slug}",
        "  atalho:Matérias>/materia/pesquisar-materia?tipo=1",
        f"  atalho:Receitas>/{portal.receitas.slug}",
    ]
    itens = ItemDeNavegacao.objects
    assert (
        itens.get(navegacao__chave="transparencia", origem_id=portal.receitas.id).coluna
        == 12
    )
    assert (
        itens.get(navegacao__chave="transparencia", origem_id=portal.despesas.id).coluna
        is None
    )
    por_relacao = itens.get(origem_papel="sigad.relacao:acesso-rapido", ordem=2)
    assert por_relacao.atalho == portal.atalho(portal.receitas)
    assert por_relacao.origem_id == portal.relacoes[0].id
    assert not itens.filter(origem_id=portal.sem_pntp.id).exists()
    assert not Divergencia.objects.filter(tipo="item_repetido").exists()


@pytest.mark.spec("CMS-NAV-035")
def test_navegacao_de_arvore_pntp_tem_atalho_de_raiz(portal, leitor):
    assert dict(Navegacao.objects.values_list("chave", "raiz__origem_id")) == {
        "menu": None,
        "transparencia": portal.transparencia.id,
        "acesso-rapido": portal.acesso.id,
    }
    montador = MontadorDeNavegacao()
    raiz = montador.montar("transparencia", AnonymousUser()).raiz
    assert (raiz.rotulo, raiz.url) == ("Transparencia", f"/{portal.transparencia.slug}")
    assert montador.montar("menu", AnonymousUser()).raiz is None
    assert portal.atalho(portal.transparencia) in Atalho.service.visiveis(
        AnonymousUser(), Atalho.objects.all()
    )
    # a raiz que o usuário não lê não é entregue
    Classe.objects.filter(pk=portal.transparencia.pk).update(visibilidade=RESTRITA)
    migrar()
    assert montador.montar("transparencia", AnonymousUser()).raiz is None
    assert montador.montar("transparencia", leitor).raiz.rotulo == "Transparencia"
    # o atalho de raiz que some deixa a navegação sem raiz, e ela continua
    atalhos = Atalho.objects.filter(origem_id=portal.acesso.id)
    from cmj.cms.migrador.gravacao import GravadorDoDestino
    from cmj.cms.migrador.transformacao import Relator

    GravadorDoDestino(Relator())._apagar_atalhos(atalhos)
    assert Navegacao.objects.get(chave="acesso-rapido").raiz_id is None


# --- Cópia -------------------------------------------------------------------------


@pytest.mark.spec("CMS-NAV-040")
@pytest.mark.spec("CMS-NAV-041")
@pytest.mark.spec("CMS-NAV-044")
@pytest.mark.spec("CMS-NAV-076")
def test_rodar_de_novo_nao_grava_e_a_mudanca_avanca_a_geracao(portal):
    antes = {model: sorted(model.objects.values_list()) for model in MODELS}
    divergencias = set(Divergencia.objects.values_list("tipo", "origem_id"))
    with CaptureQueriesContext(connection) as consultas:
        segunda = migrar()
    assert segunda.gravacoes == 0
    assert antes == {model: sorted(model.objects.values_list()) for model in MODELS}
    assert set(Divergencia.objects.values_list("tipo", "origem_id")) == divergencias
    escritas = {
        c["sql"].split('"')[1]
        for c in consultas
        if c["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
    }
    assert escritas == {"cms_execucaodomigrador", "cms_divergencia"}

    Classe.objects.filter(pk=portal.institucional.pk).update(apelido="A Casa")
    terceira = migrar()
    assert terceira.contagens["atalhos_gravados"] == 1
    assert terceira.geracao == segunda.geracao + 1
    assert portal.atalho(portal.institucional).rotulo == "A Casa"
    # com recorte, as navegações não são copiadas
    Classe.objects.filter(pk=portal.institucional.pk).update(apelido="Outra")
    assert "atalhos_gravados" not in migrar(tipo="secao").contagens
    assert portal.atalho(portal.institucional).rotulo == "A Casa"


@pytest.mark.spec("CMS-NAV-042")
@pytest.mark.spec("CMS-NAV-043")
def test_o_que_some_da_origem_e_apagado_menos_com_a_exclusao_retida(portal):
    proprio = Atalho.objects.create(
        rotulo="Do cms", secao=portal.secao(portal.empenhos)
    )
    item_proprio = ItemDeNavegacao.objects.create(
        navegacao=Navegacao.objects.get(chave="menu"), atalho=proprio
    )
    ItemDeNavegacao.objects.create(
        navegacao=item_proprio.navegacao,
        tipo=CABECALHO,
        rotulo="Abaixo",
        pai=item_proprio,
    )
    Classe.objects.filter(pk=portal.externo.pk).update(list_in_menu=False)
    apagar_classe(portal.empenhos)
    limite = {"limite": LimiteDeExclusao(percentual=0, piso=0)}

    retida = migrar(pecas=limite)
    assert retida.contagens["exclusoes_retidas"] == 1
    assert "itens_excluidos" not in retida.contagens
    assert ItemDeNavegacao.objects.filter(origem_id=portal.externo.id).exists()
    assert Atalho.objects.filter(origem_id=portal.empenhos.id).exists()

    resultado = migrar()
    assert resultado.situacao == "concluida"
    # o item desmarcado e o atalho dele; o item, o atalho e a seção da classe apagada
    assert not ItemDeNavegacao.objects.filter(origem_id=portal.externo.id).exists()
    assert not Atalho.objects.filter(
        origem_id__in=[portal.externo.id, portal.empenhos.id]
    ).exists()
    assert not Secao.objects.filter(origem_id=portal.empenhos.id).exists()
    # o atalho criado no cms que apontava a seção vai junto, com os itens abaixo
    assert not Atalho.objects.filter(pk=proprio.pk).exists()
    assert not ItemDeNavegacao.objects.filter(
        navegacao__chave="menu", rotulo="Abaixo"
    ).exists()
    assert Caminho.objects.filter(origem_id=portal.externo.id).exists()


# --- Leitura -----------------------------------------------------------------------


@pytest.mark.spec("CMS-NAV-050")
@pytest.mark.spec("CMS-NAV-070")
def test_item_de_alvo_que_o_usuario_nao_le_nao_e_entregue(
    portal, leitor, superusuario, django_user_model
):
    Classe.objects.filter(pk=portal.receitas.pk).update(visibilidade=RESTRITA)
    Classe.objects.filter(pk=portal.despesas.pk).update(
        visibilidade=Classe.STATUS_PUBLIC
    )
    migrar()
    # a classe restrita vira item inativo; reativado, quem decide é a leitura do alvo
    ItemDeNavegacao.objects.filter(origem_id=portal.receitas.id).update(ativo=True)
    sem_vinculo = django_user_model.objects.create_user(
        email="c@cms.teste", password="x"
    )
    publico = [
        f"atalho:Despesas>/{portal.despesas.slug}",
        f"  atalho:Empenhos>/{portal.empenhos.slug}",
    ]
    for usuario in (AnonymousUser(), sem_vinculo):
        assert arvore("transparencia", usuario) == publico
        assert "Receitas" not in "".join(arvore("acesso-rapido", usuario))
    for usuario in (leitor, superusuario):
        assert arvore("transparencia", usuario) == publico + [
            f"atalho:Receitas>/{portal.receitas.slug}"
        ]
    assert MontadorDeNavegacao().montar("nao-existe", leitor).itens == ()


@pytest.mark.spec("CMS-NAV-051")
def test_poda_tira_grupo_vazio_cabecalho_solto_e_separador_sobrando():
    def item(tipo, rotulo="", filhos=()):
        return ItemPronto(id=0, tipo=tipo, rotulo=rotulo, filhos=tuple(filhos))

    itens = [
        item(SEPARADOR),
        item(GRUPO, "Vazio"),
        item(
            GRUPO,
            "Cheio",
            [item(CABECALHO, "Solto"), item(SEPARADOR), item(ATALHO, "A")],
        ),
        item(SEPARADOR),
        item(SEPARADOR),
        item(CABECALHO, "Encabeça"),
        item(ATALHO, "B"),
        item(CABECALHO, "No fim"),
        item(SEPARADOR),
    ]
    podada = PodaDeNavegacao().podar(itens)
    assert [(i.tipo, i.rotulo) for i in podada] == [
        (GRUPO, "Cheio"),
        (SEPARADOR, ""),
        (CABECALHO, "Encabeça"),
        (ATALHO, "B"),
    ]
    assert [(i.tipo, i.rotulo) for i in podada[0].filhos] == [(ATALHO, "A")]


@pytest.mark.spec("CMS-NAV-052")
@pytest.mark.spec("CMS-NAV-072")
def test_servicos_e_api_leem_pela_mesma_peca_e_nada_e_publico(
    portal, leitor, superusuario, django_user_model
):
    assert not [
        chave
        for chave, publicas in map_rules.rules_patterns_public.items()
        if chave.startswith("cms:") and publicas
    ]
    sem_vinculo = django_user_model.objects.create_user(
        email="c@cms.teste", password="x"
    )
    inativo = ItemDeNavegacao.objects.get(origem_id=portal.interna.id)
    entregues = MontadorDeNavegacao().prontas(AnonymousUser())
    ids = {item.id for navegacao in entregues.values() for item in navegacao.todos()}
    assert inativo.pk not in ids and len(ids) == ItemDeNavegacao.objects.count() - 3

    for usuario in (AnonymousUser(), sem_vinculo, leitor):
        itens = ItemDeNavegacao.service.visiveis(usuario, ItemDeNavegacao.objects.all())
        assert set(itens.values_list("pk", flat=True)) == ids
        atalhos = Atalho.service.visiveis(usuario, Atalho.objects.all())
        assert portal.atalho(portal.interna) not in atalhos
        assert portal.atalho(portal.institucional) in atalhos
        assert Navegacao.service.visiveis(usuario, Navegacao.objects.all()).count() == 3
        for model in MODELS:
            assert model.service.pode(usuario, "create") is False
    assert (
        ItemDeNavegacao.service.visiveis(
            superusuario, ItemDeNavegacao.objects.all()
        ).count()
        == ItemDeNavegacao.objects.count()
    )

    assert APIClient().get("/api/cms/itemdenavegacao/").status_code == 401
    cliente = APIClient()
    cliente.force_authenticate(user=django_user_model.objects.get(pk=sem_vinculo.pk))
    assert cliente.get("/api/cms/itemdenavegacao/").status_code == 403
    # a permissão de listar os itens é do grupo de estrutura, que lê a navegação inteira
    sem_vinculo.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="cms", codename__regex=r"^(list|detail)_"
        )
    )
    cliente.force_authenticate(user=django_user_model.objects.get(pk=sem_vinculo.pk))
    lista = cliente.get("/api/cms/itemdenavegacao/", {"get_all": "true"}).json()
    assert len(lista) == ItemDeNavegacao.objects.count()
    assert not set(CamposReservados.DE_ORIGEM) & set(lista[0])
    assert cliente.get(f"/api/cms/itemdenavegacao/{inativo.pk}/").status_code == 200


@pytest.mark.spec("CMS-NAV-075")
def test_navegacao_pronta_custa_um_numero_fixo_de_consultas(portal, leitor):
    def medir(usuario):
        with CaptureQueriesContext(connection) as consultas:
            MontadorDeNavegacao().prontas(usuario)
        return len(consultas)

    medir(leitor)
    antes = (medir(AnonymousUser()), medir(leitor))
    for n in range(6):
        portal.sigad.classe(f"Mais {n}", pai=portal.institucional, list_in_menu=True)
    migrar()
    assert (medir(AnonymousUser()), medir(leitor)) == antes
    assert antes[0] <= 8


# --- Conferência -------------------------------------------------------------------


@pytest.mark.spec("CMS-NAV-060")
def test_conferencia_compara_as_arvores_do_cms_com_as_do_portal_atual(portal):
    def conferir():
        resultado = ResultadoDaConferencia()
        ConferidorDeNavegacao().comparar(resultado)
        return resultado

    resultado = conferir()
    assert resultado.diferencas == []
    assert resultado.contagens["navegacoes_comparadas"] == 3
    assert resultado.contagens["navegacao_itens_comparados"] >= 9

    Atalho.objects.filter(origem_id=portal.institucional.id).update(rotulo="Trocado")
    Atalho.objects.filter(origem_id=portal.materias.id).update(caminho="/errado")
    ItemDeNavegacao.objects.filter(
        navegacao__chave="transparencia", origem_id=portal.receitas.id
    ).update(ativo=False)
    diferencas = {(d.endereco, d.campo) for d in conferir().diferencas}
    assert ("menu:2", "rotulo") in diferencas
    assert ("menu:1:1", "endereco") in diferencas
    assert ("transparencia", "itens") in diferencas
