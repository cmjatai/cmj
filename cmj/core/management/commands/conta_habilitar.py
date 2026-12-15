import sys
from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from cmj.core.services.s_habilitacao_conta import (
    HabilitacaoDeConta,
    HabilitacaoRecusada,
)


class SenhaNoTerminal:
    """Lê a senha sem mostrá-la. Sem terminal, recusa: ela apareceria na tela ou viria de um
    arquivo ou de outro processo."""

    def __init__(self, entrada=None, perguntar=getpass):
        self.entrada = entrada or sys.stdin
        self.perguntar = perguntar

    def ler(self):
        if not self.entrada.isatty():
            raise HabilitacaoRecusada(
                "A senha é digitada no terminal, e não há um. No docker, use exec -it."
            )
        senha = self.perguntar("Senha: ")
        if senha != self.perguntar("Repita a senha: "):
            raise HabilitacaoRecusada("As senhas informadas são diferentes.")
        return senha


class Command(BaseCommand):
    help = (
        "Habilita ou cria uma conta no servidor isolado, com a senha digitada no terminal "
        "(docs/specs/infra/perfis.md, INFRA-PRF-063 a 070)."
    )

    senha = SenhaNoTerminal

    def add_arguments(self, parser):
        parser.add_argument("email", help="E-mail da conta, que é o login.")
        parser.add_argument(
            "--acesso",
            action="append",
            required=True,
            help="O que a conta usa: draft ou um módulo do servidor, como o arq, que já "
            "inclui o Draft. Pode ser repetida.",
        )
        parser.add_argument(
            "--criar",
            action="store_true",
            help="Cria a conta. Sem a opção, ela precisa existir.",
        )
        parser.add_argument("--nome", default="", help="Nome, com --criar.")
        parser.add_argument("--sobrenome", default="", help="Sobrenome, com --criar.")
        parser.add_argument(
            "--superusuario",
            action="store_true",
            help="Dá todas as permissões e o admin do Django.",
        )

    def handle(self, *args, **options):
        try:
            self.habilitar(HabilitacaoDeConta.from_settings(), **options)
        except HabilitacaoRecusada as recusa:
            raise CommandError(str(recusa)) from recusa

    def habilitar(
        self, servico, *, email, acesso, criar, nome, sobrenome, superusuario, **_
    ):
        if criar != bool(nome.strip()) or (sobrenome and not criar):
            raise CommandError("Use --criar e --nome juntos, só para conta nova.")
        servico.exigir_servidor()
        servico.acessos.grupos_de(acesso)
        if criar:
            conta = servico.nova(email, nome, sobrenome)
            self.stdout.write(f"Conta nova: {conta} <{conta.email}>.")
        else:
            conta = servico.localizar(email)
            estado = "ativa" if conta.is_active else "inativa"
            self.stdout.write(
                f"Conta {conta.pk}, {estado}: {conta} <{conta.email}>. A senha e o "
                "token da API atuais, se houver, deixam de valer."
            )
        servico.habilitar(conta, self.senha().ler(), acesso, superusuario)
        grupos = ", ".join(conta.groups.order_by("name").values_list("name", flat=True))
        self.stdout.write(
            self.style.SUCCESS(
                f"Conta {conta.pk} habilitada. Grupos: {grupos}. Superusuário: "
                f"{'sim' if conta.is_superuser else 'não'}."
            )
        )
