"""Command da coleta (docs/specs/transferegov/coleta.md, TGV-COL-016, 017, 024, 028, 070 e
071)."""

from django.core.exceptions import ValidationError
from django.core.management.base import CommandError

from cmj.core.services.s_saidas_externas import ComandoDeSaidaExterna
from cmj.transferegov.coleta.catalogo import CatalogoDeFontes, Modulo
from cmj.transferegov.coleta.cliente import ClienteTransferegov, FalhaDaFonte
from cmj.transferegov.coleta.configuracao import ConfiguracaoDaColeta, UnidadesDoTed
from cmj.transferegov.coleta.contrato import ConferenciaDoOpenApi, ContratoOpenApi
from cmj.transferegov.coleta.relatorio import RelatorioDaColeta
from cmj.transferegov.models import ExecucaoDaColeta
from cmj.transferegov.services.s_abrangencia import ServicoDeAbrangencia
from cmj.transferegov.services.s_coleta import PedidoDaColeta, ServicoDeColeta
from cmj.transferegov.services.s_unificado import ServicoDoRegistroUnificado


class Command(ComandoDeSaidaExterna):
    help = (
        "Coleta do Transferegov as fontes principais dos cinco módulos para os municípios "
        "da abrangência (docs/specs/transferegov/coleta.md). Sem opção, faz a mesma "
        "execução da task: nada é baixado sem plano dentro dos tetos das settings."
    )

    # opções que não coletam, na ordem em que são atendidas
    ACOES = (
        ("monitorar", "acao_monitorar"),
        ("deixar_de_monitorar", "acao_deixar_de_monitorar"),
        ("abrangencia", "acao_abrangencia"),
        ("relatorio", "acao_relatorio"),
        ("conferir_openapi", "acao_conferir_openapi"),
        ("planejar", "acao_planejar"),
        ("refazer_unificado", "acao_refazer_unificado"),
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--modulo", choices=Modulo.values, help="Limita a execução a um módulo."
        )
        parser.add_argument(
            "--municipio",
            type=int,
            help="Limita a execução a um município da abrangência, pelo código IBGE.",
        )
        parser.add_argument(
            "--forcar",
            action="store_true",
            help="Coleta mesmo a unidade cuja fonte não teve carga nova.",
        )
        parser.add_argument(
            "--ausencias-acima-do-limite",
            action="store_true",
            help="Marca as ausências mesmo quando passam do limite.",
        )
        parser.add_argument(
            "--simular",
            action="store_true",
            help="Faz a execução inteira e desfaz tudo no fim, inclusive o registro dela.",
        )
        parser.add_argument(
            "--planejar",
            action="store_true",
            help="Só sonda as consultas e mostra o plano: não baixa páginas nem grava.",
        )
        parser.add_argument(
            "--relatorio",
            action="store_true",
            help="Não coleta: mostra as últimas execuções e as capturas.",
        )
        parser.add_argument(
            "--conferir-openapi",
            action="store_true",
            help="Compara o OpenAPI publicado de cada módulo com a cópia versionada.",
        )
        parser.add_argument(
            "--abrangencia", action="store_true", help="Lista a abrangência."
        )
        parser.add_argument(
            "--refazer-unificado",
            action="store_true",
            help=(
                "Não coleta: refaz as transferências, os eventos e o histórico a partir "
                "das capturas, sem chamar a API."
            ),
        )
        parser.add_argument(
            "--monitorar",
            type=int,
            metavar="CODIGO",
            help="Monitora ou reativa um município, pelo código IBGE.",
        )
        parser.add_argument(
            "--unidades-ted",
            metavar="A,B",
            help="Com --monitorar: as siglas das unidades do TED com sede no município.",
        )
        parser.add_argument(
            "--deixar-de-monitorar",
            type=int,
            metavar="CODIGO",
            help="Desativa um município da abrangência, sem apagar.",
        )

    def handle(self, *args, **options):
        if options["unidades_ted"] is not None and options["monitorar"] is None:
            raise CommandError("--unidades-ted só vale com --monitorar.")
        for opcao, acao in self.ACOES:
            if options[opcao]:
                return getattr(self, acao)(options)
        return self.acao_executar(options)

    def pedido(self, options):
        return PedidoDaColeta(
            pedida_por=ExecucaoDaColeta.PedidaPor.COMMAND,
            modulo=options["modulo"],
            municipio=options["municipio"],
            forcar=options["forcar"],
            simular=options["simular"],
            ausencias_acima_do_limite=options["ausencias_acima_do_limite"],
        )

    def acao_executar(self, options):
        try:
            relato = ServicoDeColeta.from_settings().executar(self.pedido(options))
        except ValidationError as erro:
            raise CommandError("; ".join(erro.messages)) from None
        if relato.situacao == relato.SEM_TRAVA:
            raise CommandError(f"Nada feito: {relato.mensagem}.")
        for resultado in relato.resultados:
            self.stdout.write(
                f"{resultado.modulo} {resultado.municipio}: {resultado.situacao}, "
                f"{resultado.lidos} lidos, {resultado.novos} novos, "
                f"{resultado.alterados} alterados, {resultado.ausentes} ausentes, "
                f"{resultado.descartados} descartados, {resultado.repetidos} repetidos, "
                f"{resultado.transferencias_criadas} transferências criadas, "
                f"{resultado.transferencias_alteradas} refeitas, "
                f"{resultado.chamadas} chamadas"
                + (f": {resultado.mensagem}" if resultado.mensagem else "")
            )
        simulada = " (simulada: nada foi gravado)" if relato.simulada else ""
        resumo = f"Execução {relato.situacao}{simulada}, {relato.chamadas} chamadas"
        if relato.mensagem:
            resumo += f": {relato.mensagem}"
        if not relato.concluida:
            raise CommandError(resumo)
        self.stdout.write(self.style.SUCCESS(resumo))

    def acao_planejar(self, options):
        try:
            plano = ServicoDeColeta.from_settings().planejar(self.pedido(options))
        except ValidationError as erro:
            raise CommandError("; ".join(erro.messages)) from None
        for linha in plano.linhas:
            if linha.consulta is None:
                self.stdout.write(
                    f"{linha.municipio} {linha.fonte}: {linha.nota or 'sem consulta'}"
                )
                continue
            if linha.total is None:
                self.stdout.write(f"{linha.municipio} {linha.consulta}: {linha.nota}")
                continue
            teto = " ACIMA DO TETO" if linha.acima_do_teto else ""
            self.stdout.write(
                f"{linha.municipio} {linha.consulta}: {linha.total} registros, "
                f"{linha.paginas} páginas{teto}"
            )
        interrompido = (
            " (sondagem interrompida pelo orçamento)" if plano.interrompido else ""
        )
        self.stdout.write(
            f"Sondas: {plano.chamadas} chamadas; previstas com as páginas: "
            f"{plano.chamadas_previstas} de {plano.teto_de_chamadas}{interrompido}."
        )

    def acao_refazer_unificado(self, options):
        contagem = ServicoDoRegistroUnificado.from_settings().refazer()
        if contagem is None:
            raise CommandError("Nada feito: a coleta está em andamento.")
        criadas, refeitas = contagem
        self.stdout.write(
            self.style.SUCCESS(
                f"Registro unificado refeito: {criadas} transferências criadas, "
                f"{refeitas} refeitas."
            )
        )

    def acao_relatorio(self, options):
        for linha in RelatorioDaColeta().linhas():
            self.stdout.write(linha)

    def acao_conferir_openapi(self, options):
        configuracao = ConfiguracaoDaColeta.from_settings()
        catalogo = CatalogoDeFontes.padrao()
        conferencia = ConferenciaDoOpenApi(
            catalogo,
            ContratoOpenApi.versionado(catalogo.modulos()),
            ClienteTransferegov.from_configuracao(configuracao),
        )
        try:
            divergencias, mudancas = conferencia.conferir()
        except FalhaDaFonte as erro:
            raise CommandError(erro.mensagem) from None
        for frase in mudancas:
            self.stdout.write(f"mudou: {frase}")
        for frase in divergencias:
            self.stdout.write(f"falta: {frase}")
        if divergencias:
            raise CommandError(
                f"O catálogo usa {len(divergencias)} itens que o OpenAPI publicado não tem."
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"O OpenAPI publicado tem tudo o que o catálogo usa; "
                f"{len(mudancas)} mudanças em relação à cópia versionada."
            )
        )

    def acao_abrangencia(self, options):
        servico = ServicoDeAbrangencia.from_settings()
        registros = list(servico.registros())
        if not registros:
            inicial = ", ".join(str(m) for m in servico.inicial()) or "nenhum"
            self.stdout.write(
                f"Abrangência vazia: a primeira execução grava a inicial ({inicial})."
            )
            return
        for registro in registros:
            valor = servico.valor(registro)
            unidades = ", ".join(valor.unidades_ted) or "nenhuma"
            estado = "ativo" if registro.ativo else "inativo"
            self.stdout.write(f"{valor}: {estado}; unidades do TED: {unidades}")
        self.stdout.write(
            f"Teto de municípios: {servico.configuracao.teto_de_municipios}."
        )

    def acao_monitorar(self, options):
        unidades = options["unidades_ted"]
        if unidades is not None:
            unidades = UnidadesDoTed.ler(unidades)
        try:
            registro = ServicoDeAbrangencia.from_settings().monitorar(
                options["monitorar"], unidades
            )
        except ValidationError as erro:
            raise CommandError("; ".join(erro.messages)) from None
        self.stdout.write(
            self.style.SUCCESS(f"{ServicoDeAbrangencia.valor(registro)} monitorado.")
        )

    def acao_deixar_de_monitorar(self, options):
        try:
            registro = ServicoDeAbrangencia.from_settings().deixar_de_monitorar(
                options["deixar_de_monitorar"]
            )
        except ValidationError as erro:
            raise CommandError("; ".join(erro.messages)) from None
        self.stdout.write(
            self.style.SUCCESS(
                f"{ServicoDeAbrangencia.valor(registro)} deixou de ser monitorado."
            )
        )
