"""Aplicação dos registros lidos às capturas (docs/specs/transferegov/coleta.md,
TGV-COL-040 a 044, 052 a 054).

Grava em lote e por atualização de queryset, sem os sinais globais. Quem abre a
transação da unidade é ``ColetaDaUnidade``.
"""

from cmj.transferegov.coleta.conteudo import ConteudoDaFonte
from cmj.transferegov.models import Captura, VersaoDaCaptura


class LimiteDeAusencia:
    """Specification: as ausências de uma fonte cabem no limite quando não passam do
    maior entre 5% das capturas presentes e 10 registros (TGV-COL-053)."""

    PERCENTUAL = 5
    PISO = 10

    def maximo(self, presentes):
        return max(presentes * self.PERCENTUAL // 100, self.PISO)

    def cabe(self, ausentes, presentes):
        return ausentes <= self.maximo(presentes)


class AplicadorDeCapturas:
    """Unit of Work: compara os hashes, cria capturas e versões, marca vistas e
    ausências de uma fonte num município."""

    CAMPOS_ALTERADOS = (
        "conteudo",
        "hash",
        "vista_por_ultimo_em",
        "execucao",
        "ausente_desde",
    )

    def __init__(self, limite, agora, ausencias_acima_do_limite=False):
        self.limite = limite
        self.agora = agora
        self.ausencias_acima_do_limite = ausencias_acima_do_limite

    def aplicar(self, fonte, municipio, registros, execucao_id, resultado):
        agora = self.agora()
        conteudos = {}
        for registro in registros:
            conteudo = ConteudoDaFonte(registro, fonte.descartados, fonte.mascarados)
            conteudos[conteudo.chave(fonte.chave, fonte)] = conteudo

        existentes = {
            captura.chave: captura
            for captura in Captura.objects.filter(
                fonte=fonte.identificador, chave__in=list(conteudos)
            )
        }
        novas, alteradas, vistas = [], [], []
        for chave, conteudo in conteudos.items():
            captura = existentes.get(chave)
            if captura is None:
                novas.append(
                    Captura(
                        fonte=fonte.identificador,
                        modulo=fonte.modulo,
                        chave=chave,
                        municipio_id=municipio.ibge,
                        conteudo=conteudo.dados,
                        hash=conteudo.hash,
                        vista_primeiro_em=agora,
                        vista_por_ultimo_em=agora,
                        execucao_id=execucao_id,
                    )
                )
            elif captura.municipio_id != municipio.ibge:
                # a captura é de outro município e não muda (TGV-COL-044)
                resultado.repetidos += 1
            elif captura.hash != conteudo.hash:
                captura.conteudo = conteudo.dados
                captura.hash = conteudo.hash
                captura.vista_por_ultimo_em = agora
                captura.execucao_id = execucao_id
                captura.ausente_desde = None
                alteradas.append(captura)
            else:
                vistas.append(captura.pk)

        ausentes = self.ausentes(fonte, municipio, conteudos, resultado)

        Captura.objects.bulk_create(novas)
        Captura.objects.bulk_update(alteradas, self.CAMPOS_ALTERADOS)
        VersaoDaCaptura.objects.bulk_create(
            VersaoDaCaptura(
                captura=captura,
                conteudo=captura.conteudo,
                hash=captura.hash,
                capturada_em=agora,
                execucao_id=execucao_id,
            )
            for captura in (*novas, *alteradas)
        )
        if vistas:
            Captura.objects.filter(pk__in=vistas).update(
                vista_por_ultimo_em=agora, execucao_id=execucao_id, ausente_desde=None
            )
        if ausentes:
            Captura.objects.filter(
                fonte=fonte.identificador,
                municipio_id=municipio.ibge,
                chave__in=ausentes,
            ).update(ausente_desde=agora)

        resultado.novos += len(novas)
        resultado.alterados += len(alteradas)
        resultado.ausentes += len(ausentes)

    def ausentes(self, fonte, municipio, conteudos, resultado):
        """As chaves a marcar como ausentes, depois das duas travas (TGV-COL-052 e
        053)."""
        presentes = set(
            Captura.objects.filter(
                fonte=fonte.identificador,
                municipio_id=municipio.ibge,
                ausente_desde__isnull=True,
            ).values_list("chave", flat=True)
        )
        faltantes = sorted(presentes - set(conteudos))
        if not faltantes:
            return []
        if not conteudos:
            resultado.anotar(
                f"{fonte}: leitura vazia; {len(faltantes)} ausências não marcadas"
            )
            return []
        if not self.ausencias_acima_do_limite and not self.limite.cabe(
            len(faltantes), len(presentes)
        ):
            resultado.ausencia_retida = True
            resultado.anotar(
                f"{fonte}: {len(faltantes)} ausências passam do limite de "
                f"{self.limite.maximo(len(presentes))}; nenhuma marcada"
            )
            return []
        return faltantes
