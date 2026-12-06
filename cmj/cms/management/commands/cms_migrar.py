from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.diario import DiarioDeExecucao
from cmj.cms.migrador.migrador import MigracaoRecusada, MigradorDoSigad, Resultado
from cmj.cms.migrador.trilhas import CargaInicialDeTrilhas


class Command(BaseCommand):
    help = (
        "Copia do sigad para o cms as seções e as páginas institucionais "
        "(docs/specs/cms/migrador.md e operacao-migrador.md). Sem opção, faz a cópia "
        "incremental, sem teto. Roda quantas vezes for preciso: sem mudança na "
        "origem, não grava nada no conteúdo."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--simular",
            action="store_true",
            help="Só relata o que gravaria; não grava nada nem pede a trava.",
        )
        parser.add_argument(
            "--completa",
            action="store_true",
            help="Transforma todas as páginas, mesmo as que não mudaram na origem.",
        )
        parser.add_argument(
            "--teto",
            type=int,
            help="Máximo de páginas candidatas transformadas nesta execução.",
        )
        parser.add_argument(
            "--tipo",
            choices=PedidoDeExecucao.TIPOS,
            help="Limita a execução a um tipo de registro.",
        )
        parser.add_argument(
            "--pagina",
            type=int,
            help="Limita a execução a uma página, pelo id do documento no sigad.",
        )
        parser.add_argument(
            "--excluir-acima-do-limite",
            action="store_true",
            help="Faz a exclusão por ausência mesmo acima do limite de exclusão.",
        )
        parser.add_argument(
            "--carga-de-trilhas",
            action="store_true",
            help=(
                "Não copia: cria os registros de trilha de rota que faltam, a partir "
                "das classes do sigad. Roda só por pedido."
            ),
        )
        parser.add_argument(
            "--relatorio",
            action="store_true",
            help="Não executa: mostra as últimas execuções e as divergências.",
        )

    def handle(self, *args, **options):
        if options["relatorio"]:
            return self.relatorio()
        if options["carga_de_trilhas"]:
            return self.carga_de_trilhas(options["simular"])
        teto = options["teto"]
        if teto is not None and teto < 1:
            raise CommandError("--teto precisa ser 1 ou mais.")
        pedido = PedidoDeExecucao(
            pedido_por=PedidoDeExecucao.COMMAND,
            completa=options["completa"],
            teto=teto,
            tipo=options["tipo"],
            pagina=options["pagina"],
            simular=options["simular"],
            excluir_acima_do_limite=options["excluir_acima_do_limite"],
        )
        try:
            resultado = MigradorDoSigad.from_settings(pedido=pedido).executar()
        except MigracaoRecusada as recusa:
            raise CommandError(str(recusa)) from recusa
        if resultado.situacao == Resultado.OCUPADA:
            self.stdout.write("cms_migrar: há outra execução em andamento; nada feito")
            return
        if resultado.situacao == Resultado.FALHOU:
            raise CommandError(f"A execução falhou ({resultado.erro}).")
        if resultado.situacao == Resultado.VERSAO_ANTIGA:
            raise CommandError(
                "A versão do transformador deste código é menor que a em vigor: "
                "nada foi gravado."
            )
        modo = "simulação" if resultado.simulado else "execução"
        self.stdout.write(f"cms_migrar: {modo}")
        for chave, valor in sorted(resultado.contagens.items()):
            self.stdout.write(f"  {chave}: {valor}")
        if resultado.geracao is not None:
            self.stdout.write(f"  geracao: {resultado.geracao}")
        self.stdout.write(f"  divergencias: {len(resultado.divergencias)}")
        for divergencia in resultado.divergencias:
            self.stdout.write(
                f"    {divergencia.tipo} {divergencia.origem_papel} "
                f"{divergencia.origem_id}: {divergencia.frase}"
            )

    def carga_de_trilhas(self, simular):
        resultado = CargaInicialDeTrilhas.from_settings().executar(simular=simular)
        modo = "simulação" if resultado.simulado else "execução"
        self.stdout.write(f"cms_migrar: carga inicial das trilhas ({modo})")
        for chave, valor in sorted(resultado.contagens.items()):
            self.stdout.write(f"  {chave}: {valor}")

    def relatorio(self):
        relatorio = DiarioDeExecucao.from_settings().relatorio()
        self.stdout.write(
            f"cms_migrar: relatório (geração {relatorio.geracao}, versão do "
            f"transformador em vigor {relatorio.versao_em_vigor})"
        )
        self.stdout.write("  últimas execuções:")
        for e in relatorio.execucoes:
            self.stdout.write(
                f"    {timezone.localtime(e.inicio):%Y-%m-%d %H:%M:%S} "
                f"{e.pedido_por} {e.resultado}"
                f"{' ' + e.erro if e.erro else ''} v{e.versao_do_transformador} "
                f"lidos={e.lidos} candidatos={e.candidatos} gravados={e.gravados} "
                f"excluidos={e.excluidos} falhas={e.falhas} pendentes={e.pendentes} "
                f"retida={'sim' if e.exclusao_retida else 'nao'} geracao={e.geracao}"
            )
        self.stdout.write(f"  divergências: {len(relatorio.divergencias)}")
        for tipo, quantas in relatorio.divergencias_por_tipo:
            self.stdout.write(f"    {tipo}: {quantas}")
        for tipo, papel, origem_id, frase in relatorio.divergencias:
            self.stdout.write(f"      {tipo} {papel} {origem_id}: {frase}")
