"""Contas criadas e habilitadas no próprio servidor (docs/specs/infra/perfis.md)."""

import logging
from importlib import import_module

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction

from cmj.core.services.s_token_api import TokenDaApi
from cmj.globalrules import GROUP_DRAFT_OPERADOR, GROUP_SOCIAL_USERS

logger = logging.getLogger(__name__)


class HabilitacaoRecusada(Exception):
    """O pedido não pode ser atendido, e nada foi gravado."""


class AcessosDoServidor:
    """Registry: o nome de cada acesso e os grupos que ele dá. São o Draft e os módulos
    opcionais do servidor, cada um com os grupos das próprias regras."""

    def __init__(self, acessos, grupos=Group.objects):
        self.acessos = acessos
        self.grupos = grupos

    @classmethod
    def from_settings(cls):
        return cls(
            {
                "draft": (str(GROUP_DRAFT_OPERADOR),),
                **{
                    modulo.nome: tuple(
                        str(regra["group"])
                        for regra in import_module(modulo.regras).rules_patterns
                    )
                    for modulo in settings.MODULOS_ATIVOS
                },
            }
        )

    @property
    def nomes(self):
        return tuple(self.acessos)

    def grupos_de(self, nomes):
        """Os grupos já criados pelo ``migrate``, que é quem lhes dá as permissões."""
        desconhecidos = [nome for nome in nomes if nome not in self.acessos]
        if desconhecidos or not nomes:
            raise HabilitacaoRecusada(
                f"Informe um acesso deste servidor: {', '.join(self.nomes)}."
            )
        pedidos = {grupo for nome in nomes for grupo in self.acessos[nome]}
        grupos = list(self.grupos.filter(name__in=pedidos))
        ausentes = pedidos - {grupo.name for grupo in grupos}
        if ausentes:
            raise HabilitacaoRecusada(
                f"O banco não tem o grupo {', '.join(sorted(ausentes))}. Rode o migrate."
            )
        return grupos


class HabilitacaoDeConta:
    """Serviço: cria ou localiza a conta e a habilita, com senha, grupos e, se pedido, o
    poder de superusuário. Não confere quem pede: só o command o chama, e quem o roda já
    administra o servidor."""

    def __init__(self, acessos, ligada, token=TokenDaApi()):
        self.acessos = acessos
        self.ligada = ligada
        self.token = token
        self.model = get_user_model()

    @classmethod
    def from_settings(cls):
        return cls(AcessosDoServidor.from_settings(), settings.CONTAS_POR_COMANDO)

    def exigir_servidor(self):
        if not self.ligada:
            raise HabilitacaoRecusada(
                f"No perfil de implantação {settings.NOME_DO_PERFIL!r}, as contas são "
                "administradas pela tela de usuários."
            )

    def localizar(self, email):
        """A conta que já existe."""
        self.exigir_servidor()
        contas = self._com_email(email)
        if not contas:
            raise HabilitacaoRecusada(
                "Não há conta com esse e-mail. Para criar uma, use --criar e --nome."
            )
        if len(contas) > 1:
            raise HabilitacaoRecusada(
                "Mais de uma conta tem esse e-mail, com maiúsculas diferentes: ids "
                f"{', '.join(str(conta.pk) for conta in contas)}."
            )
        return contas[0]

    def nova(self, email, nome, sobrenome=""):
        """Uma conta ainda não gravada. Não usa o ``create_user``, que põe toda conta no
        grupo de login social."""
        self.exigir_servidor()
        if self._com_email(email):
            raise HabilitacaoRecusada(
                "Já existe conta com esse e-mail. Para habilitá-la, não use --criar."
            )
        conta = self.model(
            email=self.model.objects.normalize_email(email),
            first_name=nome,
            last_name=sobrenome,
        )
        self._conferir(conta.full_clean, exclude=("password",))
        return conta

    def habilitar(self, conta, senha, acessos, superusuario=False):
        self.exigir_servidor()
        grupos = self.acessos.grupos_de(acessos)
        self._conferir(validate_password, senha, conta)

        conta.set_password(senha)
        conta.pwd_created = True
        conta.is_active = True
        campos = ["password", "pwd_created", "is_active"]
        if superusuario:
            conta.is_staff = conta.is_superuser = True
            campos += ["is_staff", "is_superuser"]

        with transaction.atomic():
            # na que já existe, só o que muda
            conta.save(update_fields=campos if conta.pk else None)
            conta.groups.add(*grupos)
            conta.groups.remove(*Group.objects.filter(name=str(GROUP_SOCIAL_USERS)))
            # o token vale pela senha: o de antes cai com ela
            self.token.trocar(conta)
        logger.info(
            "Conta %s habilitada por comando, com os acessos %s%s.",
            conta.pk,
            ", ".join(acessos),
            " e o de superusuário" if superusuario else "",
        )
        return conta

    def _com_email(self, email):
        return list(self.model.objects.filter(email__iexact=email).order_by("pk"))

    @staticmethod
    def _conferir(validacao, *args, **kwargs):
        try:
            validacao(*args, **kwargs)
        except ValidationError as erro:
            raise HabilitacaoRecusada(" ".join(erro.messages)) from erro
