"""Gera o rascunho do layout version 3 do CRUD gerado a partir dos layouts do legado.

A regra fica em ``cmj/core/services/s_layout_conversao*.py``; aqui, só os argumentos, a
chamada e a impressão do relatório.
"""

from django.core.management.base import BaseCommand, CommandError

from cmj.core.services.s_layout_conversao_lote import ConversaoDeApp, ErroDeUso


class Command(BaseCommand):
    help = (
        "Converte os layouts do CRUD do legado (_templates/v2018/<app_label>/layouts.yaml) "
        "de um app em rascunhos da version 3 do CRUD gerado, um arquivo por model, em "
        "<saida>/<app_label>/<model_name>_layout.yaml, para revisão humana."
    )

    def add_arguments(self, parser):
        parser.add_argument("--app", required=True, help="app_label do app a converter")
        parser.add_argument(
            "--model",
            help="nome do model; sem ele, todos os models do app com CRUD do legado "
            "ou chave no layouts.yaml",
        )
        parser.add_argument(
            "--saida", required=True, help="pasta em que os rascunhos são gravados"
        )
        parser.add_argument(
            "--sobrescrever",
            action="store_true",
            help="troca o arquivo de rascunho que já existe",
        )
        parser.add_argument(
            "--no-repositorio",
            action="store_true",
            dest="no_repositorio",
            help="aceita gravar nos templates do projeto, e só quando a pasta de saída "
            "é a dos layouts da version 3 (_templates/v8/yamls)",
        )

    def handle(self, *args, **options):
        try:
            conversao = ConversaoDeApp.from_settings(
                options["saida"],
                sobrescrever=options["sobrescrever"],
                no_repositorio=options["no_repositorio"],
            )
            resultado = conversao.executar(options["app"], options["model"])
        except ErroDeUso as erro:
            raise CommandError(str(erro)) from erro
        self.stdout.write(resultado.texto())
        if resultado.com_erro:
            nomes = ", ".join(r.model._meta.label for r in resultado.com_erro)
            raise CommandError(f"{len(resultado.com_erro)} model(s) com erro: {nomes}")
