"""Operação do migrador: task, trava, teto, limite de exclusão e registros
(docs/specs/cms/operacao-migrador.md)."""

import inspect
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest import mock

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from cmj.celery import app as celery_app
from cmj.cms.migrador import migrador as modulo_do_migrador
from cmj.cms.migrador.configuracao import (
    AgendaDoMigrador,
    ConfiguracaoDoMigrador,
    LimiteDeExclusao,
    PedidoDeExecucao,
)
from cmj.cms.migrador.diario import DiarioDeExecucao
from cmj.cms.migrador.gravacao import GravadorDoDestino
from cmj.cms.migrador.migrador import MigradorDoSigad, Resultado
from cmj.cms.migrador.projecao import VERSAO_DO_TRANSFORMADOR
from cmj.cms.migrador.selecao import SelecaoDeCandidatas
from cmj.cms.migrador.transformacao import TransformadorDePagina
from cmj.cms.migrador.trava import TravaDeExecucao
from cmj.cms.models import (
    Divergencia,
    ExecucaoDoMigrador,
    Pagina,
    RegistroDoCms,
    Secao,
)
from cmj.cms.services.s_leitura import PUBLICA, RESTRITA
from cmj.cms.services.s_migrador import GeracaoDoConteudo
from cmj.cms.services.s_virada import EstadoDaVirada
from cmj.cms.tasks import task_cms_migrar
from cmj.cms.tasks.t_migrador import ExecucaoPelaTask
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.tests.varredura import ModulosDoPacote
from cmj.sigad.models import Classe, Documento

pytestmark = pytest.mark.django_db

CONCLUIDA = ExecucaoDoMigrador.Resultado.CONCLUIDA
RAIZ = ModulosDoPacote.RAIZ


@pytest.fixture
def sigad():
    return CenarioDoSigad()


@pytest.fixture
def migrar():
    def executar(pecas=None, **pedido):
        migrador = MigradorDoSigad.from_settings(pedido=PedidoDeExecucao(**pedido))
        for nome, peca in (pecas or {}).items():
            setattr(migrador, nome, peca)
        return migrador.executar()

    return executar


@pytest.fixture
def outra_sessao_com_a_trava():
    """Outra conexão com o banco segurando a trava do migrador."""
    outra = connection.copy()
    try:
        with outra.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s)", [TravaDeExecucao.CHAVE])
        yield outra
    finally:
        outra.close()


def escritas_por_tabela(consultas):
    return [
        c["sql"].split('"')[1]
        for c in consultas
        if c["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
    ]


def apagar_classe(classe):
    classes = Classe.objects.filter(pk=classe.pk)
    classes._raw_delete(classes.db)


def ultima():
    return ExecucaoDoMigrador.objects.order_by("-id").first()


def execucao_antiga(dias, **campos):
    quando = timezone.now() - timedelta(days=dias)
    campos.setdefault("versao_do_transformador", VERSAO_DO_TRANSFORMADOR)
    campos.setdefault("resultado", CONCLUIDA)
    campos.setdefault("pedido_por", "task")
    return ExecucaoDoMigrador.objects.bulk_create(
        [ExecucaoDoMigrador(inicio=quando, fim=quando, **campos)]
    )[0]


# --- Registros ---------------------------------------------------------------------


@pytest.mark.spec("CMS-OPE-001")
def test_registros_do_migrador_nao_tem_dono_nem_origem():
    for model in (ExecucaoDoMigrador, Divergencia):
        assert not issubclass(model, RegistroDoCms)
        campos = {campo.name for campo in model._meta.fields}
        assert not campos & {"owner", "modifier", "origem_digital", "projecao_digital"}
    assert {
        "inicio",
        "fim",
        "versao_do_transformador",
        "lidos",
        "candidatos",
        "gravados",
        "excluidos",
        "resultado",
        "geracao",
    } <= {campo.name for campo in ExecucaoDoMigrador._meta.fields}
    assert {"tipo", "origem_papel", "origem_id", "frase", "execucao"} <= {
        campo.name for campo in Divergencia._meta.fields
    }


@pytest.mark.spec("CMS-OPE-002")
@pytest.mark.spec("CMS-OPE-003")
@pytest.mark.spec("CMS-OPE-010")
def test_execucao_deixa_registro_e_a_simulacao_nao_grava_nada(sigad, migrar):
    sigad.pagina_simples(sigad.classe("Institucional"), "Sobre")
    sigad.classe("Rascunhos", visibilidade=Classe.STATUS_PRIVATE)

    migrar(simular=True)
    assert (ExecucaoDoMigrador.objects.count(), Divergencia.objects.count()) == (0, 0)
    assert Pagina.objects.count() == 0

    resultado = migrar()
    execucao = ExecucaoDoMigrador.objects.get()
    assert resultado.situacao == Resultado.CONCLUIDA
    assert execucao.resultado == CONCLUIDA and execucao.pedido_por == "command"
    assert execucao.versao_do_transformador == VERSAO_DO_TRANSFORMADOR
    assert (execucao.lidos, execucao.candidatos) == (3, 1)
    # duas seções, a página e a navegação do menu, que nasce na primeira execução
    assert (execucao.gravados, execucao.excluidos, execucao.falhas) == (4, 0, 0)
    assert (execucao.pendentes, execucao.exclusao_retida) == (0, False)
    assert execucao.inicio <= execucao.fim
    assert set(ExecucaoDoMigrador.Resultado.values) == {
        "concluida",
        "falhou",
        "versao_antiga",
    }

    # a que não tinha nada a gravar também deixa registro
    migrar()
    assert ExecucaoDoMigrador.objects.count() == 2
    assert (ultima().gravados, ultima().candidatos) == (0, 0)


@pytest.mark.spec("CMS-OPE-004")
def test_divergencia_guarda_a_raiz_e_e_unica_por_tipo_e_origem(sigad, migrar):
    raiz = sigad.pagina(sigad.classe("Institucional"), "Sobre")
    parte = sigad.parte(sigad.conteiner(raiz), Documento.TPD_IMAGE)
    migrar()
    divergencia = Divergencia.objects.get(tipo="imagem_sem_midia")
    assert (divergencia.origem_papel, divergencia.origem_id) == (
        "sigad.documento",
        parte.id,
    )
    assert (divergencia.raiz_papel, divergencia.raiz_id) == ("sigad.documento", raiz.id)
    with pytest.raises(IntegrityError), transaction.atomic():
        Divergencia.objects.bulk_create(
            [
                Divergencia(
                    tipo="imagem_sem_midia",
                    origem_papel="sigad.documento",
                    origem_id=parte.id,
                    frase="de novo",
                    execucao=divergencia.execucao,
                )
            ]
        )


@pytest.mark.spec("CMS-OPE-005")
@pytest.mark.parametrize("somente_leitura", [True, False])
def test_so_o_migrador_grava_os_registros_dele(
    sigad, migrar, django_user_model, settings, somente_leitura
):
    sigad.classe("Rascunhos", visibilidade=Classe.STATUS_PRIVATE)
    migrar()
    settings.CMS_SOMENTE_LEITURA = somente_leitura
    superusuario = django_user_model.objects.create_superuser(
        email="super@cms.teste", password="x"
    )
    comum = django_user_model.objects.create_user(email="c@cms.teste", password="x")
    for model in (ExecucaoDoMigrador, Divergencia):
        registro = model.objects.first()
        for usuario in (superusuario, comum, AnonymousUser()):
            for acao in ("create", "update", "delete"):
                assert model.service.pode(usuario, acao, registro) is False
            with pytest.raises(ValidationError):
                model.service.salvar(usuario, registro, {}, False)
            with pytest.raises(ValidationError):
                model.service.excluir(usuario, registro)
        todos = model.objects.all()
        assert model.service.visiveis(superusuario, todos).count() == 1
        assert model.service.pode(superusuario, "list") is True
        for usuario in (comum, AnonymousUser()):
            assert model.service.visiveis(usuario, todos).count() == 0
            assert model.service.pode(usuario, "detail", registro) is False
        assert model.objects.count() == 1


# --- Execução ----------------------------------------------------------------------


@pytest.mark.spec("CMS-OPE-011")
@pytest.mark.spec("CMS-OPE-092")
def test_falha_da_execucao_desfaz_o_conteudo_e_registra_so_a_classe_do_erro(
    sigad, migrar, monkeypatch
):
    sigad.pagina_simples(sigad.classe("Institucional"), "Sobre")

    def defeito(self, capas):
        raise RuntimeError("segredo do conteúdo")

    monkeypatch.setattr(GravadorDoDestino, "capas", defeito)
    with mock.patch.object(modulo_do_migrador.logger, "error") as log:
        resultado = migrar()
    assert (resultado.situacao, resultado.erro) == (Resultado.FALHOU, "RuntimeError")
    assert (Secao.objects.count(), Pagina.objects.count()) == (0, 0)
    execucao = ExecucaoDoMigrador.objects.get()
    assert (execucao.resultado, execucao.erro) == ("falhou", "RuntimeError")
    assert (execucao.gravados, execucao.geracao) == (0, 0)
    assert Divergencia.objects.count() == 0
    assert "segredo" not in repr(log.call_args_list)
    assert "RuntimeError" in repr(log.call_args_list)
    with pytest.raises(CommandError) as recusa:
        call_command("cms_migrar", stdout=StringIO())
    assert "segredo" not in str(recusa.value)


@pytest.mark.spec("CMS-OPE-012")
def test_falha_de_uma_pagina_nao_muda_o_resultado_da_execucao(
    sigad, migrar, monkeypatch
):
    classe = sigad.classe("Institucional")
    ruim = sigad.pagina_simples(classe, "Ruim")
    boa = sigad.pagina_simples(classe, "Boa")
    original = TransformadorDePagina.projetar

    def falha_na_ruim(self, agregado, secao_de, *resto):
        if agregado.raiz.id == ruim.id:
            raise RuntimeError("defeito")
        return original(self, agregado, secao_de, *resto)

    monkeypatch.setattr(TransformadorDePagina, "projetar", falha_na_ruim)
    resultado = migrar()
    assert resultado.situacao == Resultado.CONCLUIDA
    assert [p.origem_id for p in Pagina.objects.all()] == [boa.id]
    assert (ultima().resultado, ultima().falhas) == (CONCLUIDA, 1)
    falha = Divergencia.objects.get(tipo="falha")
    assert (falha.origem_id, falha.frase) == (ruim.id, "RuntimeError")


@pytest.mark.spec("CMS-OPE-013")
@pytest.mark.spec("CMS-OPE-014")
def test_geracao_so_avanca_quando_a_execucao_grava_conteudo(sigad, migrar):
    geracao = GeracaoDoConteudo.from_settings()
    assert geracao.atual() == 0
    classe = sigad.classe("Institucional")
    raiz = sigad.pagina_simples(classe, "Sobre")
    sigad.classe("Rascunhos", visibilidade=Classe.STATUS_PRIVATE)

    assert migrar().geracao == 1 and geracao.atual() == 1
    # só registro de execução e divergência: a geração fica
    assert migrar().geracao == 1 and geracao.atual() == 1
    Documento.objects.filter(pk=raiz.pk).update(titulo="Outro título")
    assert migrar().geracao == 2
    sigad.apagar(raiz)
    assert migrar().geracao == 3 and geracao.atual() == 3
    assert migrar(simular=True).geracao is None and geracao.atual() == 3


@pytest.mark.spec("CMS-OPE-015")
def test_codigo_de_versao_menor_nao_grava(sigad, migrar):
    sigad.pagina_simples(sigad.classe("Institucional"), "Sobre")
    execucao_antiga(0, versao_do_transformador=VERSAO_DO_TRANSFORMADOR + 1, geracao=7)
    leitor = mock.Mock()
    resultado = migrar(pecas={"leitor": leitor})
    assert resultado.situacao == Resultado.VERSAO_ANTIGA
    assert leitor.mock_calls == []
    assert (Secao.objects.count(), Pagina.objects.count()) == (0, 0)
    assert (
        ultima().resultado,
        ultima().versao_do_transformador,
        ultima().geracao,
    ) == ("versao_antiga", VERSAO_DO_TRANSFORMADOR, 7)
    assert DiarioDeExecucao.from_settings().versao_em_vigor() == (
        VERSAO_DO_TRANSFORMADOR + 1
    )
    with pytest.raises(CommandError):
        call_command("cms_migrar", stdout=StringIO())


# --- Trava -------------------------------------------------------------------------


@pytest.mark.spec("CMS-OPE-020")
@pytest.mark.spec("CMS-OPE-093")
def test_trava_e_a_consultiva_do_banco_presa_a_transacao_com_chave_fixa(migrar):
    with CaptureQueriesContext(connection) as consultas:
        migrar()
    travas = [c["sql"] for c in consultas if "advisory" in c["sql"]]
    assert travas == [f"SELECT pg_try_advisory_xact_lock({TravaDeExecucao.CHAVE})"]
    assert isinstance(TravaDeExecucao.CHAVE, int)
    assert list(inspect.signature(TravaDeExecucao.pegar).parameters) == ["self"]


@pytest.mark.spec("CMS-OPE-021")
@pytest.mark.spec("CMS-OPE-022")
def test_quem_nao_consegue_a_trava_termina_sem_ler_nem_gravar(
    sigad, migrar, outra_sessao_com_a_trava
):
    sigad.pagina_simples(sigad.classe("Institucional"), "Sobre")
    leitor = mock.Mock()
    for pedido_por in ("command", "task"):
        resultado = migrar(pecas={"leitor": leitor}, pedido_por=pedido_por)
        assert resultado.situacao == Resultado.OCUPADA
    assert leitor.mock_calls == []
    assert (ExecucaoDoMigrador.objects.count(), Secao.objects.count()) == (0, 0)

    saida = StringIO()
    call_command("cms_migrar", stdout=saida)
    assert "outra execução em andamento" in saida.getvalue()
    assert task_cms_migrar() == Resultado.OCUPADA
    assert ExecucaoDoMigrador.objects.count() == 0

    outra_sessao_com_a_trava.close()
    assert migrar().situacao == Resultado.CONCLUIDA


# --- Teto --------------------------------------------------------------------------


@pytest.mark.spec("CMS-OPE-030")
@pytest.mark.spec("CMS-OPE-031")
def test_teto_deixa_paginas_pendentes_para_a_execucao_seguinte(sigad, migrar):
    classe = sigad.classe("Institucional")
    filha = sigad.classe("Atas", pai=classe)
    paginas = [sigad.pagina_simples(classe, f"Página {n}") for n in range(3)]
    classe.capa = paginas[0]
    classe.save()

    primeira = migrar(teto=2)
    assert primeira.contagens["paginas_candidatas"] == 3
    assert primeira.contagens["paginas_gravadas"] == 2
    assert (ultima().pendentes, ultima().candidatos) == (1, 3)
    assert [p.origem_id for p in Pagina.objects.order_by("origem_id")] == [
        paginas[0].id,
        paginas[1].id,
    ]
    # seções e capa não dependem do teto
    assert Secao.objects.count() == 2
    assert Secao.objects.get(origem_id=classe.id).capa.origem_id == paginas[0].id

    # a exclusão por ausência também não
    Classe.objects.filter(pk=classe.pk).update(capa=None)
    sigad.apagar(paginas[0])
    apagar_classe(filha)
    segunda = migrar(teto=1)
    assert segunda.contagens["paginas_excluidas"] == 1
    assert segunda.contagens["secoes_excluidas"] == 1
    assert segunda.contagens["paginas_gravadas"] == 1
    assert ultima().pendentes == 0
    assert Pagina.objects.filter(origem_id=paginas[2].id).exists()


@pytest.mark.spec("CMS-OPE-032")
@pytest.mark.spec("CMS-OPE-091")
def test_o_que_sai_do_publico_nao_espera_o_teto(sigad, migrar):
    classe = sigad.classe("Institucional")
    paginas = [sigad.pagina_simples(classe, f"Página {n}") for n in range(4)]
    restrita = sigad.classe("Interna")
    migrar()
    ids = [p.id for p in paginas]
    Documento.objects.filter(pk__in=ids).update(titulo="Alterada")
    Documento.objects.filter(pk__in=ids[2:]).update(
        visibilidade=Documento.STATUS_RESTRICT
    )
    Classe.objects.filter(pk=restrita.pk).update(visibilidade=Classe.STATUS_RESTRICT)

    resultado = migrar(teto=1)
    # as duas que deixaram de ser públicas e mais uma, a do teto
    assert resultado.contagens["paginas_gravadas"] == 3
    assert resultado.contagens["paginas_pendentes"] == 1
    assert [
        Pagina.objects.get(origem_id=origem_id).visibilidade for origem_id in ids
    ] == [PUBLICA, PUBLICA, RESTRITA, RESTRITA]
    assert Pagina.objects.get(origem_id=ids[0]).titulo == "Alterada"
    assert Pagina.objects.get(origem_id=ids[1]).titulo == "Página 1"
    assert Secao.objects.get(origem_id=restrita.id).visibilidade_efetiva == RESTRITA


@pytest.mark.spec("CMS-OPE-033")
def test_selecao_poe_a_que_falhou_no_fim_e_a_urgente_fora_do_teto():
    selecao = SelecaoDeCandidatas()
    visibilidades = {1: 0, 2: 0, 3: 0, 4: 1, 5: 1}
    escolhidas, pendentes = selecao.escolher(
        {1, 2, 3, 4, 5},
        visibilidades,
        publicas_no_destino={1, 5},
        falharam={1},
        teto=2,
    )
    # 5 é urgente; 4 é restrita mas nunca foi pública no destino; 1 falhou antes
    assert (escolhidas, pendentes) == ([5, 2, 3], 2)
    assert selecao.escolher({3, 1, 2}, visibilidades, set(), {1}, None) == (
        [2, 3, 1],
        0,
    )


# --- Limite de exclusão ------------------------------------------------------------


@pytest.mark.spec("CMS-OPE-040")
def test_limite_e_o_maior_entre_o_percentual_e_o_piso(settings):
    limite = LimiteDeExclusao.from_settings()
    assert (limite.percentual, limite.piso) == (5, 10)
    assert limite.maximo(29) == 10
    assert limite.maximo(1000) == 50
    assert limite.cabe(10, 29) and not limite.cabe(11, 29)
    assert limite.cabe(50, 1000) and not limite.cabe(51, 1000)
    settings.CMS_MIGRADOR_LIMITE_DE_EXCLUSAO = "50"
    assert LimiteDeExclusao.from_settings().maximo(1000) == 500


@pytest.mark.spec("CMS-OPE-041")
@pytest.mark.spec("CMS-OPE-043")
def test_exclusao_acima_do_limite_e_retida_ate_o_command_liberar(sigad, migrar):
    classe = sigad.classe("Institucional")
    vazia = sigad.classe("Vazia")
    paginas = [sigad.pagina(classe, f"Página {n}") for n in range(3)]
    limite = {"limite": LimiteDeExclusao(percentual=5, piso=1)}
    migrar()
    for raiz in paginas[:2]:
        sigad.apagar(raiz)
    apagar_classe(vazia)
    Documento.objects.filter(pk=paginas[2].pk).update(titulo="Alterada")

    resultado = migrar(pecas=limite, pedido_por="task")
    # nenhuma página nem seção excluída; as demais mudanças seguem
    assert (Pagina.objects.count(), Secao.objects.count()) == (3, 2)
    assert resultado.contagens["exclusoes_retidas"] == 2
    assert Pagina.objects.get(origem_id=paginas[2].id).titulo == "Alterada"
    assert (ultima().exclusao_retida, ultima().excluidos) == (True, 0)
    retida = Divergencia.objects.get(tipo="exclusao_retida")
    assert (retida.origem_papel, retida.origem_id, retida.raiz_id) == (
        "cms.pagina",
        0,
        None,
    )

    # a simulação diz o mesmo e não grava
    assert migrar(pecas=limite, simular=True).contagens["exclusoes_retidas"] == 2

    saida = StringIO()
    with mock.patch.object(
        LimiteDeExclusao, "from_settings", return_value=limite["limite"]
    ):
        call_command("cms_migrar", "--excluir-acima-do-limite", stdout=saida)
    assert (Pagina.objects.count(), Secao.objects.count()) == (1, 1)
    assert (ultima().exclusao_retida, ultima().excluidos) == (False, 3)
    assert not Divergencia.objects.filter(tipo="exclusao_retida").exists()


@pytest.mark.spec("CMS-OPE-042")
def test_limite_vale_tambem_para_as_secoes(sigad, migrar):
    sigad.classe("Fica")
    saem = [sigad.classe(f"Sai {n}") for n in range(2)]
    migrar()
    for classe in saem:
        apagar_classe(classe)
    resultado = migrar(pecas={"limite": LimiteDeExclusao(percentual=5, piso=1)})
    assert Secao.objects.count() == 3
    assert resultado.contagens["exclusoes_retidas"] == 2
    assert Divergencia.objects.get(tipo="exclusao_retida").origem_papel == "cms.secao"
    assert ultima().exclusao_retida is True
    # dentro do piso padrão, de 10, a exclusão acontece
    assert migrar().contagens["secoes_excluidas"] == 2
    assert Secao.objects.count() == 1


# --- Divergências ------------------------------------------------------------------


@pytest.mark.spec("CMS-OPE-050")
@pytest.mark.spec("CMS-OPE-054")
def test_divergencia_nao_se_repete_e_aponta_a_ultima_execucao(sigad, migrar):
    privada = sigad.classe("Rascunhos", visibilidade=Classe.STATUS_PRIVATE)
    migrar()
    primeira = Divergencia.objects.get()
    assert (primeira.tipo, primeira.origem_id) == ("secao_privada", privada.id)
    assert (primeira.raiz_papel, primeira.raiz_id) == ("sigad.classe", privada.id)

    # a seção não mudou, e a divergência dela é vista de novo
    migrar()
    segunda = Divergencia.objects.get()
    assert segunda.pk == primeira.pk
    assert segunda.execucao_id == ultima().pk != primeira.execucao_id

    Classe.objects.filter(pk=privada.pk).update(visibilidade=Classe.STATUS_PUBLIC)
    migrar()
    assert Divergencia.objects.count() == 0


@pytest.mark.spec("CMS-OPE-051")
@pytest.mark.spec("CMS-OPE-052")
def test_divergencia_de_pagina_so_e_refeita_quando_a_pagina_e_examinada(sigad, migrar):
    classe = sigad.classe("Institucional")
    fica = sigad.pagina(classe, "Fica")
    parte = sigad.parte(sigad.conteiner(fica), Documento.TPD_IMAGE)
    some = sigad.pagina(classe, "Some")
    sigad.parte(sigad.conteiner(some), Documento.TPD_IMAGE)
    migrar()
    assert Divergencia.objects.filter(tipo="imagem_sem_midia").count() == 2
    vista_em = Divergencia.objects.get(origem_id=parte.id).execucao_id

    # nenhuma das duas páginas é candidata: as divergências ficam como estão
    segunda = migrar()
    assert segunda.contagens["paginas_candidatas"] == 0
    assert Divergencia.objects.get(origem_id=parte.id).execucao_id == vista_em

    # a origem de uma some; a outra é corrigida e examinada de novo
    sigad.apagar(some)
    partes = Documento.objects.filter(pk=parte.pk)
    partes._raw_delete(partes.db)
    migrar()
    assert Divergencia.objects.count() == 0


@pytest.mark.spec("CMS-OPE-053")
def test_divergencias_gerais_sao_recalculadas_a_cada_execucao(sigad, migrar):
    restrita = sigad.classe("Interna", visibilidade=Classe.STATUS_RESTRICT)
    raiz = sigad.pagina_simples(restrita, "Pública na restrita")
    migrar()
    geral = Divergencia.objects.get(tipo="pagina_publica_sob_secao_restrita")
    assert (geral.origem_id, geral.raiz_papel, geral.raiz_id) == (raiz.id, "", None)
    migrar()
    assert Divergencia.objects.filter(tipo=geral.tipo).count() == 1
    Classe.objects.filter(pk=restrita.pk).update(visibilidade=Classe.STATUS_PUBLIC)
    migrar()
    assert not Divergencia.objects.filter(tipo=geral.tipo).exists()


# --- Command -----------------------------------------------------------------------


def contagem(saida, chave):
    for linha in saida.splitlines():
        if linha.strip().startswith(f"{chave}:"):
            return int(linha.split(":")[1])
    return 0


def command(*opcoes):
    saida = StringIO()
    call_command("cms_migrar", *opcoes, stdout=saida)
    return saida.getvalue()


@pytest.mark.spec("CMS-OPE-060")
@pytest.mark.spec("CMS-OPE-061")
def test_command_e_incremental_sem_teto_e_a_completa_transforma_tudo(sigad, settings):
    settings.CMS_MIGRADOR_TETO = "1"
    classe = sigad.classe("Institucional")
    for n in range(3):
        sigad.pagina_simples(classe, f"Página {n}")
    primeira = command()
    assert contagem(primeira, "paginas_gravadas") == 3
    assert contagem(primeira, "paginas_pendentes") == 0
    assert contagem(command(), "paginas_candidatas") == 0
    completa = command("--completa")
    assert contagem(completa, "paginas_candidatas") == 3
    # a gravação continua decidida pela digital da projeção
    assert contagem(completa, "paginas_gravadas") == 0
    assert ultima().pedido_por == "command"


@pytest.mark.spec("CMS-OPE-062")
@pytest.mark.spec("CMS-OPE-063")
def test_command_limita_por_teto_tipo_e_pagina_e_o_recorte_nao_exclui(sigad):
    classe = sigad.classe("Institucional")
    paginas = [sigad.pagina_simples(classe, f"Página {n}") for n in range(3)]
    restrita = sigad.classe("Interna", visibilidade=Classe.STATUS_RESTRICT)
    sigad.pagina_simples(restrita, "Pública na restrita")

    so_secoes = command("--tipo", "secao")
    assert contagem(so_secoes, "secoes_gravadas") == 2
    assert Pagina.objects.count() == 0

    uma = command("--pagina", str(paginas[1].id))
    assert contagem(uma, "paginas_candidatas") == 1
    assert [p.origem_id for p in Pagina.objects.all()] == [paginas[1].id]

    com_teto = command("--tipo", "pagina", "--teto", "1")
    assert contagem(com_teto, "paginas_gravadas") == 1
    assert contagem(com_teto, "paginas_pendentes") == 2
    command()
    assert Pagina.objects.count() == 4
    geral = Divergencia.objects.filter(tipo="pagina_publica_sob_secao_restrita")
    assert geral.count() == 1

    # com recorte: não exclui por ausência nem recalcula as divergências gerais
    sigad.apagar(paginas[0])
    vazia = sigad.classe("Vazia")
    command("--tipo", "secao")
    apagar_classe(vazia)
    Classe.objects.filter(pk=restrita.pk).update(visibilidade=Classe.STATUS_PUBLIC)
    for opcoes in (
        ("--tipo", "secao"),
        ("--tipo", "pagina"),
        ("--pagina", str(paginas[2].id)),
    ):
        saida = command(*opcoes)
        assert contagem(saida, "paginas_excluidas") == 0
        assert contagem(saida, "secoes_excluidas") == 0
    assert (Pagina.objects.count(), Secao.objects.count()) == (4, 3)
    assert geral.count() == 1
    saida = command()
    assert contagem(saida, "paginas_excluidas") == 1
    assert contagem(saida, "secoes_excluidas") == 1
    assert geral.count() == 0

    with pytest.raises(CommandError):
        command("--teto", "0")
    with pytest.raises(CommandError):
        command("--tipo", "outro")


@pytest.mark.spec("CMS-OPE-064")
def test_simulacao_relata_com_as_mesmas_opcoes_e_nao_pede_a_trava(
    sigad, outra_sessao_com_a_trava
):
    classe = sigad.classe("Institucional")
    for n in range(3):
        sigad.pagina_simples(classe, f"Página {n}")
    saida = command("--simular", "--teto", "2")
    assert "cms_migrar: simulação" in saida
    assert contagem(saida, "paginas_gravadas") == 2
    assert contagem(saida, "paginas_pendentes") == 1
    assert (
        Pagina.objects.count(),
        Secao.objects.count(),
        ExecucaoDoMigrador.objects.count(),
    ) == (0, 0, 0)


@pytest.mark.spec("CMS-OPE-065")
@pytest.mark.spec("CMS-OPE-092")
def test_relatorio_mostra_execucoes_e_divergencias_sem_conteudo(sigad):
    classe = sigad.classe("Rascunhos", visibilidade=Classe.STATUS_PRIVATE)
    sigad.pagina_simples(classe, "Título reservado")
    saida_da_execucao = command()
    antes = ExecucaoDoMigrador.objects.count()
    saida = command("--relatorio")
    assert ExecucaoDoMigrador.objects.count() == antes
    assert "geração 1" in saida
    assert f"versão do transformador em vigor {VERSAO_DO_TRANSFORMADOR}" in saida
    assert "command concluida" in saida and "gravados=3" in saida
    assert "secao_privada: 1" in saida
    assert f"secao_privada sigad.classe {classe.id}" in saida
    for texto in (saida, saida_da_execucao):
        assert "Título reservado" not in texto
        assert "Rascunhos" not in texto
        assert sigad.dono.email not in texto
    for divergencia in Divergencia.objects.all():
        assert "Rascunhos" not in divergencia.frase


@pytest.mark.spec("CMS-OPE-066")
def test_command_termina_com_erro_fora_do_estado_de_somente_leitura(settings):
    settings.CMS_SOMENTE_LEITURA = False
    with pytest.raises(CommandError):
        command()
    assert ExecucaoDoMigrador.objects.count() == 0


# --- Task --------------------------------------------------------------------------


@pytest.mark.spec("CMS-OPE-070")
@pytest.mark.spec("CMS-OPE-090")
def test_task_roda_na_fila_do_cms_sem_argumento_e_com_o_teto(sigad, settings):
    assert task_cms_migrar.queue == "cq_cms"
    assert task_cms_migrar.name == AgendaDoMigrador.TASK
    assert list(inspect.signature(task_cms_migrar.run).parameters) == []
    assert not (ModulosDoPacote("cmj/cms").pasta / "urls.py").exists()

    settings.CMS_MIGRADOR_TETO = "2"
    classe = sigad.classe("Institucional")
    for n in range(3):
        sigad.pagina_simples(classe, f"Página {n}")
    assert task_cms_migrar() == Resultado.CONCLUIDA
    # a seção, duas páginas e a navegação do menu
    assert (ultima().pedido_por, ultima().gravados, ultima().pendentes) == (
        "task",
        4,
        1,
    )
    assert task_cms_migrar() == Resultado.CONCLUIDA
    assert (Pagina.objects.count(), ultima().pendentes) == (3, 0)


@pytest.mark.spec("CMS-OPE-071")
@pytest.mark.spec("CMS-OPE-072")
def test_agendamento_vem_da_configuracao_e_a_chamada_expira(settings):
    entrada = AgendaDoMigrador.from_settings().entradas()[AgendaDoMigrador.NOME]
    assert entrada == {
        "task": "cmj.cms.tasks.t_migrador.task_cms_migrar",
        "schedule": 60.0,
        "options": {"expires": 60},
    }
    assert celery_app.conf.beat_schedule[AgendaDoMigrador.NOME] == entrada
    settings.CMS_MIGRADOR_INTERVALO = "15"
    entrada = AgendaDoMigrador.from_settings().entradas()[AgendaDoMigrador.NOME]
    assert (entrada["schedule"], entrada["options"]) == (15.0, {"expires": 15})

    settings.CMS_MIGRADOR_INTERVALO = "0"
    assert AgendaDoMigrador.from_settings().entradas() == {}
    # chamada por um agendamento antigo, a task desligada não faz nada
    assert task_cms_migrar() == ExecucaoPelaTask.DESLIGADA
    assert ExecucaoDoMigrador.objects.count() == 0


@pytest.mark.spec("CMS-OPE-073")
@pytest.mark.spec("CMS-OPE-094")
@pytest.mark.spec("CMS-OPE-097")
def test_execucao_da_task_so_grava_em_tabelas_do_cms(sigad):
    assert task_cms_migrar.ignore_result is True
    classe = sigad.classe("Institucional")
    raiz = sigad.pagina_simples(classe, "Sobre")
    sigad.classe("Rascunhos", visibilidade=Classe.STATUS_PRIVATE)
    task_cms_migrar()
    Documento.objects.filter(pk=raiz.pk).update(titulo="Novo título")
    execucao_antiga(30)
    with CaptureQueriesContext(connection) as consultas:
        task_cms_migrar()
        task_cms_migrar()
    tabelas = escritas_por_tabela(consultas)
    assert {"cms_execucaodomigrador", "cms_divergencia", "cms_pagina"} <= set(tabelas)
    assert [tabela for tabela in tabelas if not tabela.startswith("cms_")] == []


@pytest.mark.spec("CMS-OPE-074")
def test_task_fora_do_estado_de_somente_leitura_termina_sem_erro(sigad):
    sigad.pagina_simples(sigad.classe("Institucional"), "Sobre")
    fabrica = mock.Mock()
    execucao = ExecucaoPelaTask(
        ConfiguracaoDoMigrador(), EstadoDaVirada(somente_leitura=False), fabrica
    )
    assert execucao.executar() == ExecucaoPelaTask.RECUSADA
    assert fabrica.mock_calls == []
    assert ExecucaoDoMigrador.objects.count() == 0


@pytest.mark.spec("CMS-OPE-075")
@pytest.mark.parametrize(
    "script, linha, total",
    [
        (
            "docker/start.sh",
            "    -Q:longas cq_videos,cq_cms -c:longas 4 \\",
            "    longas@longas.cmjredis base@base.cmjredis ia@ia.cmjredis ocr@ocr.cmjredis \\",
        ),
        ("docker/start-dev.sh", "    -Q:7 cq_cms -c 1 \\", "celery multi start 8 "),
    ],
)
def test_fila_do_cms_tem_trabalhador_nos_scripts(script, linha, total):
    texto = (Path(RAIZ) / script).read_text(encoding="utf-8")
    assert linha in texto.splitlines()
    assert total in texto
    for fila in ("cq_arq", "cq_core", "cq_videos", "cq_base", "cq_painelset", "cq_ia"):
        assert fila in texto


# --- Retenção ----------------------------------------------------------------------


@pytest.mark.spec("CMS-OPE-080")
@pytest.mark.spec("CMS-OPE-081")
@pytest.mark.spec("CMS-OPE-082")
def test_execucao_antiga_que_nao_fez_nada_e_apagada(sigad, migrar):
    sigad.classe("Rascunhos", visibilidade=Classe.STATUS_PRIVATE)
    sem_nada = execucao_antiga(8)
    de_versao_antiga = execucao_antiga(8, resultado="versao_antiga")
    recente = execucao_antiga(6)
    ficam = [
        execucao_antiga(8, gravados=1),
        execucao_antiga(8, excluidos=1),
        execucao_antiga(8, falhas=1),
        execucao_antiga(8, exclusao_retida=True),
        execucao_antiga(8, resultado="falhou", erro="RuntimeError"),
        recente,
    ]
    migrar()
    restantes = set(ExecucaoDoMigrador.objects.values_list("pk", flat=True))
    assert not restantes & {sem_nada.pk, de_versao_antiga.pk}
    assert {e.pk for e in ficam} <= restantes

    # nunca a mais recente, nem a mais recente da maior versão, nem a que uma
    # divergência aponta
    ExecucaoDoMigrador.objects.exclude(pk=ultima().pk).delete()
    com_divergencia = ultima()
    ExecucaoDoMigrador.objects.update(
        fim=timezone.now() - timedelta(days=30), gravados=0
    )
    maior_versao = execucao_antiga(
        20, versao_do_transformador=VERSAO_DO_TRANSFORMADOR + 1
    )
    mais_recente = execucao_antiga(10, versao_do_transformador=0)
    assert DiarioDeExecucao.from_settings().limpar() == 0
    assert set(ExecucaoDoMigrador.objects.values_list("pk", flat=True)) == {
        com_divergencia.pk,
        maior_versao.pk,
        mais_recente.pk,
    }


# --- Segurança ---------------------------------------------------------------------


@pytest.mark.spec("CMS-OPE-095")
@pytest.mark.parametrize(
    "valor, intervalo, teto, percentual, retencao",
    [
        ("", 60, 200, 5, 7),
        ("abc", 60, 200, 5, 7),
        ("-3", 60, 200, 5, 7),
        (None, 60, 200, 5, 7),
        ("0", 0, 1, 0, 0),
        (" 30 ", 30, 30, 30, 30),
        ("500", 500, 500, 100, 500),
    ],
)
def test_configuracao_tem_padrao_seguro(
    settings, valor, intervalo, teto, percentual, retencao
):
    for nome in (
        "CMS_MIGRADOR_INTERVALO",
        "CMS_MIGRADOR_TETO",
        "CMS_MIGRADOR_LIMITE_DE_EXCLUSAO",
        "CMS_MIGRADOR_RETENCAO_EM_DIAS",
    ):
        setattr(settings, nome, valor)
    configuracao = ConfiguracaoDoMigrador.from_settings()
    assert (
        configuracao.intervalo,
        configuracao.teto,
        configuracao.percentual_de_exclusao,
        configuracao.retencao_em_dias,
    ) == (intervalo, teto, percentual, retencao)


@pytest.mark.spec("CMS-OPE-096")
def test_execucao_da_task_tem_custo_limitado():
    assert task_cms_migrar.soft_time_limit == ConfiguracaoDoMigrador.LIMITE_DE_TEMPO
    assert task_cms_migrar.time_limit > task_cms_migrar.soft_time_limit
    assert ConfiguracaoDoMigrador().teto == 200
    entrada = AgendaDoMigrador.from_settings().entradas()[AgendaDoMigrador.NOME]
    assert entrada["options"]["expires"] == entrada["schedule"]
