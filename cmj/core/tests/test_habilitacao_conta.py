"""Contas criadas e habilitadas no servidor isolado (docs/specs/infra/perfis.md)."""

import logging
from io import StringIO

import pytest
from django.contrib.auth.models import Group, Permission
from django.core.management import CommandError, call_command
from rest_framework.authtoken.models import Token

from cmj.core.management.commands.conta_habilitar import Command, SenhaNoTerminal
from cmj.core.models import AuditLog
from cmj.core.services.s_habilitacao_conta import (
    AcessosDoServidor,
    HabilitacaoDeConta,
    HabilitacaoRecusada,
)
from cmj.core.tests.telas_do_isolado import isolado  # noqa: F401
from cmj.globalrules import GROUP_DRAFT_OPERADOR, GROUP_SOCIAL_USERS

pytestmark = pytest.mark.django_db

DRAFT, SOCIAL = str(GROUP_DRAFT_OPERADOR), str(GROUP_SOCIAL_USERS)
SENHA = "Canoa-azul-71"
EMAIL = "ana@exemplo.invalid"


class Digitada:
    """No lugar do terminal: conta quantas vezes a senha foi pedida."""

    def __init__(self, senha):
        self.senha = senha
        self.pedidos = 0

    def __call__(self):
        return self

    def ler(self):
        self.pedidos += 1
        return self.senha


@pytest.fixture(autouse=True)
def servidor(settings):
    settings.CONTAS_POR_COMANDO = True


@pytest.fixture
def importada(django_user_model):
    """Como a migração a deixa: inativa, sem senha e sem grupo."""
    conta = django_user_model(email=EMAIL, first_name="Ana", is_active=False)
    conta.set_unusable_password()
    conta.save()
    return conta


@pytest.fixture
def digitada(monkeypatch):
    digitada = Digitada(SENHA)
    monkeypatch.setattr(Command, "senha", digitada)
    return digitada


@pytest.fixture
def rodar(digitada):
    def rodar(*argumentos):
        saida = StringIO()
        call_command("conta_habilitar", *argumentos, stdout=saida)
        return saida.getvalue()

    return rodar


def grupos(conta):
    return set(conta.groups.values_list("name", flat=True))


class TestHabilitar:
    @pytest.mark.spec("INFRA-PRF-039", "INFRA-PRF-063")
    def test_a_conta_importada_passa_a_entrar(self, client, rodar, importada):
        saida = rodar(EMAIL, "--acesso", "draft")

        importada.refresh_from_db()
        assert importada.is_active and importada.check_password(SENHA)
        assert importada.pwd_created
        assert grupos(importada) == {DRAFT}
        assert importada.has_perm("draft.add_draft")
        assert (importada.is_staff, importada.is_superuser) == (False, False)
        assert client.login(username=EMAIL, password=SENHA)
        assert f"Conta {importada.pk}, inativa: Ana <{EMAIL}>" in saida
        assert f"Grupos: {DRAFT}. Superusuário: não." in saida

    @pytest.mark.spec("INFRA-PRF-064")
    def test_acha_a_conta_sem_diferenciar_maiusculas(self, rodar, importada):
        rodar("ANA@Exemplo.invalid", "--acesso", "draft")

        importada.refresh_from_db()
        assert importada.is_active
        assert importada.email == EMAIL

    @pytest.mark.spec("INFRA-PRF-064")
    def test_sem_a_opcao_de_criar_nao_cria(self, rodar, digitada, django_user_model):
        with pytest.raises(CommandError, match="Não há conta com esse e-mail"):
            rodar(EMAIL, "--acesso", "draft")

        assert not django_user_model.objects.filter(email=EMAIL).exists()
        assert digitada.pedidos == 0

    @pytest.mark.spec("INFRA-PRF-064")
    def test_contas_que_so_diferem_em_maiusculas_sao_recusadas(
        self, rodar, importada, django_user_model
    ):
        outra = django_user_model.objects.create_user(email="ANA@exemplo.invalid")

        with pytest.raises(CommandError, match=f"ids {importada.pk}, {outra.pk}"):
            rodar(EMAIL, "--acesso", "draft")

    @pytest.mark.spec("INFRA-PRF-066")
    def test_sai_so_do_grupo_de_login_social(self, rodar, importada):
        importada.groups.add(
            Group.objects.get(name=SOCIAL), Group.objects.create(name="Outro")
        )
        permissao = Permission.objects.get(
            content_type__app_label="core", codename="list_user"
        )
        importada.user_permissions.add(permissao)

        saida = rodar(EMAIL, "--acesso", "draft")

        assert grupos(importada) == {DRAFT, "Outro"}
        assert list(importada.user_permissions.all()) == [permissao]
        assert "Outro" in saida and SOCIAL not in saida

    @pytest.mark.spec("INFRA-PRF-073")
    @pytest.mark.parametrize("tinha", [True, False])
    def test_o_token_da_api_e_outro(self, rodar, importada, tinha):
        antes = importada.auth_token.key
        if not tinha:
            Token.objects.filter(user=importada).delete()

        rodar(EMAIL, "--acesso", "draft")

        (token,) = Token.objects.filter(user=importada)
        assert token.key != antes

    @pytest.mark.spec("INFRA-PRF-067")
    def test_o_superusuario_so_vem_com_a_opcao(self, rodar, importada):
        rodar(EMAIL, "--acesso", "draft", "--superusuario")
        importada.refresh_from_db()
        assert (importada.is_staff, importada.is_superuser) == (True, True)

        # habilitar de novo sem ela não tira o poder
        rodar(EMAIL, "--acesso", "draft")
        importada.refresh_from_db()
        assert (importada.is_staff, importada.is_superuser) == (True, True)


class TestCriar:
    @pytest.mark.spec("INFRA-PRF-039", "INFRA-PRF-063", "INFRA-PRF-066")
    def test_a_conta_nova_entra_e_fica_fora_do_login_social(
        self, client, rodar, django_user_model
    ):
        rodar(
            *("ana@EXEMPLO.invalid", "--acesso", "draft", "--criar"),
            *("--nome", "Ana", "--sobrenome", "Lima"),
        )

        conta = django_user_model.objects.get(email=EMAIL)
        assert conta.get_full_name() == "Ana Lima"
        assert grupos(conta) == {DRAFT}
        assert (conta.is_staff, conta.is_superuser) == (False, False)
        # a tela de usuários depende do token
        assert conta.auth_token.key
        assert client.login(username=EMAIL, password=SENHA)

    @pytest.mark.spec("INFRA-PRF-064", "INFRA-PRF-069")
    @pytest.mark.parametrize("email", [EMAIL, "ANA@exemplo.invalid"])
    def test_email_repetido_e_recusado(self, rodar, digitada, importada, email):
        with pytest.raises(CommandError, match="Já existe conta com esse e-mail"):
            rodar(email, "--acesso", "draft", "--criar", "--nome", "Ana")

        importada.refresh_from_db()
        assert not importada.is_active
        assert digitada.pedidos == 0

    @pytest.mark.spec("INFRA-PRF-069")
    @pytest.mark.parametrize(
        "email, nome",
        [("ana", "Ana"), ('"<b>"@exemplo.invalid', "Ana"), (EMAIL, "A" * 31)],
    )
    def test_dado_invalido_e_recusado(
        self, rodar, digitada, django_user_model, email, nome
    ):
        antes = django_user_model.objects.count()

        with pytest.raises(CommandError):
            rodar(email, "--acesso", "draft", "--criar", "--nome", nome)

        assert django_user_model.objects.count() == antes
        assert digitada.pedidos == 0

    @pytest.mark.spec("INFRA-PRF-063")
    @pytest.mark.parametrize(
        "opcoes", [("--criar",), ("--nome", "Ana"), ("--sobrenome", "Lima")]
    )
    def test_o_nome_e_so_de_conta_nova(self, rodar, importada, opcoes):
        with pytest.raises(CommandError, match="--criar e --nome juntos"):
            rodar(EMAIL, "--acesso", "draft", *opcoes)


class TestAcessos:
    @pytest.mark.spec("INFRA-PRF-065")
    def test_o_acesso_e_do_servidor(self, rodar, digitada, importada, settings):
        settings.MODULOS_ATIVOS = ()

        with pytest.raises(CommandError, match="acesso deste servidor: draft.$"):
            rodar(EMAIL, "--acesso", "outro")

        assert digitada.pedidos == 0

    @pytest.mark.spec("INFRA-PRF-065")
    def test_o_acesso_e_obrigatorio(self, rodar, importada):
        with pytest.raises(CommandError, match="--acesso"):
            rodar(EMAIL)
        with pytest.raises(HabilitacaoRecusada, match="Informe um acesso"):
            AcessosDoServidor.from_settings().grupos_de([])

    @pytest.mark.spec("INFRA-PRF-065", "INFRA-PRF-069")
    def test_grupo_que_o_banco_nao_tem_e_recusado(self, rodar, importada):
        Group.objects.filter(name=DRAFT).delete()

        with pytest.raises(CommandError, match="Rode o migrate"):
            rodar(EMAIL, "--acesso", "draft")

        assert not Group.objects.filter(name=DRAFT).exists()


class TestSenha:
    @pytest.mark.spec("INFRA-PRF-068", "INFRA-PRF-069")
    @pytest.mark.parametrize("senha", ["", "a1", "12345678901", "password", EMAIL])
    @pytest.mark.parametrize("criar", [False, True])
    def test_a_que_as_regras_recusam_nao_grava_nada(
        self, rodar, digitada, django_user_model, request, senha, criar
    ):
        opcoes = ("--criar", "--nome", "Ana") if criar else ()
        importada = None if criar else request.getfixturevalue("importada")
        digitada.senha = senha

        with pytest.raises(CommandError) as erro:
            rodar(EMAIL, "--acesso", "draft", "--superusuario", *opcoes)

        assert not senha or senha not in str(erro.value)
        if criar:
            assert not django_user_model.objects.filter(email=EMAIL).exists()
        else:
            importada.refresh_from_db()
            assert not importada.is_active and not importada.has_usable_password()
            assert not importada.is_superuser
            assert grupos(importada) == set()
            assert Token.objects.get(user=importada) == importada.auth_token

    @pytest.mark.spec("INFRA-PRF-069")
    def test_a_falha_nos_grupos_desfaz_a_conta(
        self, importada, monkeypatch, django_user_model
    ):
        servico = HabilitacaoDeConta.from_settings()
        sem_gravar = Group(name="x")
        monkeypatch.setattr(servico.acessos, "grupos_de", lambda nomes: [sem_gravar])

        with pytest.raises(ValueError):
            servico.habilitar(importada, SENHA, ["draft"])

        assert not django_user_model.objects.get(pk=importada.pk).is_active

    @pytest.mark.spec("INFRA-PRF-068")
    def test_nao_aparece_na_saida_no_log_nem_na_auditoria(
        self, rodar, importada, caplog, monkeypatch
    ):
        # os loggers do projeto não propagam
        monkeypatch.setattr(logging.getLogger("cmj"), "propagate", True)
        with caplog.at_level(logging.DEBUG, logger="cmj"):
            saida = rodar(EMAIL, "--acesso", "draft")

        assert f"Conta {importada.pk} habilitada por comando" in caplog.text
        importada.refresh_from_db()
        guardado = str(list(AuditLog.objects.values_list("obj", flat=True)))
        for texto in (saida, caplog.text, guardado):
            assert SENHA not in texto
            assert importada.password not in texto

    @pytest.mark.spec("INFRA-PRF-068")
    def test_nao_ha_opcao_para_ela(self):
        opcoes = Command().create_parser("manage.py", "conta_habilitar").format_help()

        assert "--superusuario" in opcoes
        assert "--senha" not in opcoes and "--password" not in opcoes

    class Entrada(StringIO):
        def __init__(self, terminal):
            super().__init__()
            self.terminal = terminal

        def isatty(self):
            return self.terminal

    @pytest.mark.spec("INFRA-PRF-068")
    def test_e_digitada_duas_vezes(self):
        def respostas(*senhas):
            fila = iter(senhas)
            return SenhaNoTerminal(self.Entrada(True), lambda _pergunta: next(fila))

        assert respostas(SENHA, SENHA).ler() == SENHA
        with pytest.raises(HabilitacaoRecusada, match="diferentes"):
            respostas(SENHA, f"{SENHA} ").ler()

    @pytest.mark.spec("INFRA-PRF-068")
    def test_sem_terminal_nem_e_pedida(self):
        def perguntar(_pergunta):
            raise AssertionError("a senha apareceria")

        with pytest.raises(HabilitacaoRecusada, match="exec -it"):
            SenhaNoTerminal(self.Entrada(False), perguntar).ler()


class TestOutroServidor:
    @pytest.mark.spec("INFRA-PRF-070")
    @pytest.mark.parametrize("email", [EMAIL, "ninguem@exemplo.invalid"])
    def test_recusa_antes_de_procurar_a_conta(
        self, rodar, digitada, importada, settings, email
    ):
        settings.CONTAS_POR_COMANDO = False

        with pytest.raises(CommandError, match="administradas pela tela de usuários"):
            rodar(email, "--acesso", "draft")

        importada.refresh_from_db()
        assert not importada.is_active
        assert digitada.pedidos == 0

    @pytest.mark.spec("INFRA-PRF-070")
    def test_o_servico_tambem_recusa(self, importada, settings):
        settings.CONTAS_POR_COMANDO = False

        with pytest.raises(HabilitacaoRecusada):
            HabilitacaoDeConta.from_settings().habilitar(importada, SENHA, ["draft"])


class TestTelaDeUsuarios:
    @pytest.mark.spec("INFRA-PRF-039")
    @pytest.mark.usefixtures("isolado")
    def test_a_conta_criada_na_tela_fica_fora_do_login_social(
        self, admin_client, client, django_user_model
    ):
        resposta = admin_client.post(
            "/sistema/usuario/create",
            {
                "email": EMAIL,
                "first_name": "Ana",
                "last_name": "Lima",
                "is_active": "True",
                "new_password1": SENHA,
                "new_password2": SENHA,
                "groups": [Group.objects.get(name=DRAFT).pk],
            },
        )

        assert resposta.status_code == 302
        conta = django_user_model.objects.get(email=EMAIL)
        assert grupos(conta) == {DRAFT}
        entrou = client.post("/login/", {"username": EMAIL, "password": SENHA})
        assert (entrou.status_code, entrou.url) == (302, "/")
