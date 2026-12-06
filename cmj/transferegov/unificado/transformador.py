"""Transformação das capturas em transferências
(docs/specs/transferegov/registro-unificado.md, TGV-UNI-001, 004, 005, 032, 040 a 042, 050
a 053; docs/specs/transferegov/instrumento.md, TGV-INS-025 a 027;
docs/specs/transferegov/metas.md, TGV-MET-020 e 024; docs/specs/transferegov/emendas.md,
TGV-EME-020 e 025; docs/specs/transferegov/justificativas.md, TGV-JUS-020 a 023;
docs/specs/transferegov/programas.md, TGV-PRO-022 e 024;
docs/specs/transferegov/execucao-financeira.md, TGV-FIN-020 a 022).

Grava em lote e apaga os derivados (eventos, mudanças, metas, etapas, emendas, textos e
análises) sem os sinais globais.
"""

from dataclasses import dataclass

from django.db.models import Exists, F, OuterRef, Prefetch, Q
from django.db.models.fields.json import KeyTextTransform
from django.utils import timezone

from cmj.transferegov.models import (
    AnaliseDaTransferencia,
    Captura,
    EmendaDaTransferencia,
    EtapaDaTransferencia,
    EventoDaTransferencia,
    LancamentoDaTransferencia,
    MetaDaTransferencia,
    MudancaDaTransferencia,
    TextoDaTransferencia,
    Transferencia,
    VersaoDaCaptura,
)
from cmj.transferegov.unificado.conversao import CamposNormalizados
from cmj.transferegov.unificado.cronograma import RegistroDeCronogramas
from cmj.transferegov.unificado.emendas import RegistroDeEmendas
from cmj.transferegov.unificado.eventos import MontadorDeEventos
from cmj.transferegov.unificado.execucao import ExecucaoLida, RegistroDeExecucoes
from cmj.transferegov.unificado.historico import ComparadorDeCampos
from cmj.transferegov.unificado.normalizadores import (
    ContextoDaNormalizacao,
    RegistroDeNormalizadores,
)
from cmj.transferegov.unificado.textos import RegistroDeTextos
from cmj.transferegov.unificado.textos import TextoNormalizado as TextoDaJustificativa
from cmj.utils import normalize


@dataclass
class DerivadosDaTransferencia:
    """Value Object: o que a transformação monta de uma transferência além dos campos
    dela, para gravar em lote depois."""

    transferencia: object
    campos: object
    mudancas: list
    metas: tuple = ()
    emendas: tuple = ()
    textos: tuple = ()
    analises: tuple = ()
    lancamentos: tuple = ()


class TransformadorDeCapturas:
    """Unit of Work: monta ou refaz as transferências de um conjunto de capturas, com os
    eventos e o histórico. O histórico é reconstruído a partir de todas as versões da
    captura e das capturas de detalhe presentes dela, em ordem (TGV-UNI-042,
    TGV-INS-025)."""

    CAMPOS_GRAVADOS = (
        *CamposNormalizados.nomes(),
        "uf",
        "municipio",
        "search",
        "ausente_desde",
        "hash_da_captura",
        "hash_dos_detalhes",
        "versao_do_normalizador",
        "atualizada_em",
        # execução financeira, fora do histórico (TGV-FIN-021)
        "valor_empenhado",
        "valor_desembolsado",
        "valor_executado",
        "saldo_em_conta",
    )

    def __init__(
        self,
        registro,
        montador_de_eventos,
        comparador,
        fabrica_de_contexto=ContextoDaNormalizacao.do_banco,
        agora=timezone.now,
        cronogramas=None,
        emendas=None,
        textos=None,
        execucoes=None,
    ):
        self.registro = registro
        self.montador_de_eventos = montador_de_eventos
        self.comparador = comparador
        self.fabrica_de_contexto = fabrica_de_contexto
        self.agora = agora
        self.cronogramas = cronogramas or RegistroDeCronogramas.padrao()
        self.emendas = emendas or RegistroDeEmendas.padrao()
        self.textos = textos or RegistroDeTextos.padrao()
        self.execucoes = execucoes or RegistroDeExecucoes.padrao()

    @classmethod
    def padrao(cls):
        return cls(
            RegistroDeNormalizadores.padrao(), MontadorDeEventos(), ComparadorDeCampos()
        )

    def com_os_detalhes(self, capturas):
        """As capturas com as versões, os detalhes presentes e os detalhes deles. Dos
        detalhes, só vêm as versões das fontes que o histórico percorre (TGV-MET-024).
        """
        presentes = Captura.objects.filter(ausente_desde__isnull=True)
        return capturas.select_related("municipio").prefetch_related(
            Prefetch("versoes", queryset=VersaoDaCaptura.objects.order_by("id")),
            Prefetch(
                "detalhes",
                queryset=presentes.prefetch_related(
                    Prefetch(
                        "versoes",
                        queryset=VersaoDaCaptura.objects.filter(
                            captura__fonte__in=self.registro.fontes_do_historico()
                        ).order_by("id"),
                    ),
                    Prefetch("detalhes", queryset=presentes),
                ),
            ),
        )

    @classmethod
    def descendentes(cls, captura):
        """Os detalhes presentes e os detalhes deles, em tuplas ``(fonte, chave,
        conteúdo)``."""
        for detalhe in captura.detalhes.all():
            yield (detalhe.fonte, detalhe.chave, detalhe.conteudo)
            for neto in detalhe.detalhes.all():
                yield (neto.fonte, neto.chave, neto.conteudo)

    def capturas(self):
        """As capturas das fontes de transferência."""
        return Captura.objects.filter(fonte__in=self.registro.fontes())

    def pendentes(self):
        """As capturas sem transferência, ou cuja transferência ficou para trás: outro
        hash, outro hash dos detalhes, outra versão do normalizador, outro estado de
        ausência ou um programa com versão posterior a ela (TGV-UNI-051, TGV-INS-026,
        TGV-PRO-024)."""
        condicao = (
            Q(transferencia__isnull=True)
            | ~Q(transferencia__hash_da_captura=F("hash"))
            | ~Q(transferencia__hash_dos_detalhes=F("hash_dos_detalhes"))
            | ~Q(transferencia__versao_do_normalizador=self.registro.versao)
            | Q(ausente_desde__isnull=True, transferencia__ausente_desde__isnull=False)
            | Q(ausente_desde__isnull=False, transferencia__ausente_desde__isnull=True)
        )
        anotacoes = {}
        for fonte, fonte_do_programa, campo in self.registro.programas_de_referencia():
            nome = f"tgv_programa_{campo}"
            anotacoes[nome] = KeyTextTransform(campo, "conteudo")
            condicao |= Q(fonte=fonte) & Exists(
                VersaoDaCaptura.objects.filter(
                    captura__fonte=fonte_do_programa,
                    captura__chave=OuterRef(nome),
                    capturada_em__gt=OuterRef("transferencia__atualizada_em"),
                )
            )
        return self.capturas().annotate(**anotacoes).filter(condicao)

    def transformar(self, capturas):
        """Devolve quantas transferências foram criadas e quantas foram refeitas."""
        capturas = list(self.com_os_detalhes(capturas))
        if not capturas:
            return 0, 0
        contexto = self.fabrica_de_contexto()
        existentes = {
            t.captura_id: t
            for t in Transferencia.objects.filter(captura__in=[c.pk for c in capturas])
        }
        agora = self.agora()
        novas, refeitas, derivados = [], [], []
        for captura in capturas:
            normalizador = self.registro.do(captura.fonte)
            if normalizador is None:
                continue
            campos, mudancas = self.historico(captura, normalizador, contexto)
            transferencia = existentes.get(captura.pk)
            if transferencia is None:
                transferencia = Transferencia(
                    captura=captura,
                    modulo=captura.modulo,
                    fonte=captura.fonte,
                    chave=captura.chave,
                )
                novas.append(transferencia)
            else:
                refeitas.append(transferencia)
            descendentes = list(self.descendentes(captura))
            emendas = self.emendas.do(captura.fonte).emendas(
                captura.conteudo, descendentes
            )
            execucao = self.execucoes.do(captura.fonte).ler(
                captura.conteudo, descendentes
            )
            self.preencher(transferencia, captura, campos, agora, emendas, execucao)
            derivados.append(
                DerivadosDaTransferencia(
                    transferencia,
                    campos,
                    mudancas,
                    metas=self.cronogramas.do(captura.fonte).metas(descendentes),
                    emendas=emendas,
                    textos=self.textos_com_o_programa(
                        captura, normalizador, descendentes, contexto
                    ),
                    analises=self.textos.analises_de(captura.fonte).analises(
                        captura.conteudo, descendentes
                    ),
                    lancamentos=execucao.lancamentos,
                )
            )

        Transferencia.objects.bulk_create(novas)
        Transferencia.objects.bulk_update(refeitas, self.CAMPOS_GRAVADOS)
        self.refazer_derivados(derivados)
        return len(novas), len(refeitas)

    def textos_com_o_programa(self, captura, normalizador, descendentes, contexto):
        """Os textos da justificativa e, depois deles, o objetivo do programa
        (TGV-PRO-022)."""
        textos = self.textos.textos_de(captura.fonte).textos(
            captura.conteudo, descendentes
        )
        objetivo = normalizador.programa.ler(captura.conteudo, (), contexto).objetivo
        if objetivo:
            textos = (
                *textos,
                TextoDaJustificativa(
                    TextoDaTransferencia.Tipo.OBJETIVO_DO_PROGRAMA, objetivo
                ),
            )
        return textos

    def historico(self, captura, normalizador, contexto):
        """Os campos atuais e as mudanças entre estados consecutivos. As versões da
        captura e as dos detalhes presentes são percorridas juntas, em ordem de captura
        e de id. A primeira versão da captura não gera mudança (TGV-UNI-041), nem a
        primeira de um detalhe, que completa o registro (TGV-INS-025). Só entram os
        detalhes das fontes que mudam os campos da transferência (TGV-MET-024)."""
        lidas = normalizador.fontes_de_detalhe()
        detalhes = {
            detalhe.pk: detalhe
            for detalhe in captura.detalhes.all()
            if detalhe.fonte in lidas
        }
        linha = sorted(
            [(v.capturada_em, v.pk, 0, v) for v in captura.versoes.all()]
            + [
                (v.capturada_em, v.pk, detalhe.pk, v)
                for detalhe in detalhes.values()
                for v in detalhe.versoes.all()
            ]
        )
        principal = None
        estado = {}
        anterior = None
        mudancas = []
        for _, _, detalhe_pk, versao in linha:
            nasce = False
            if detalhe_pk:
                detalhe = detalhes[detalhe_pk]
                nasce = detalhe_pk not in estado
                estado[detalhe_pk] = (detalhe.fonte, detalhe.chave, versao.conteudo)
            else:
                principal = versao.conteudo
            if principal is None:
                continue
            campos = normalizador.normalizar(
                principal, contexto, tuple(estado.values())
            )
            if anterior is not None and not nasce:
                mudancas.extend(
                    (campo, antes, depois, versao)
                    for campo, antes, depois in self.comparador.diferencas(
                        anterior, campos
                    )
                )
            anterior = campos
        # o estado atual lê todos os detalhes presentes, como as metas, de que sai o
        # programa das discricionárias (TGV-PRO-021); o histórico, só os que o percorrem
        atuais = tuple(
            (detalhe.fonte, detalhe.chave, detalhe.conteudo)
            for detalhe in captura.detalhes.all()
        )
        return normalizador.normalizar(captura.conteudo, contexto, atuais), mudancas

    def preencher(
        self, transferencia, captura, campos, agora, emendas=(), execucao=None
    ):
        execucao = execucao or ExecucaoLida()
        transferencia.valor_empenhado = execucao.empenhado
        transferencia.valor_desembolsado = execucao.desembolsado
        transferencia.valor_executado = execucao.executado
        transferencia.saldo_em_conta = execucao.saldo
        for nome in CamposNormalizados.nomes():
            valor = getattr(campos, nome)
            setattr(
                transferencia, nome, list(valor) if nome == "nao_convertidos" else valor
            )
        transferencia.search = self.texto_de_busca(campos, emendas)
        transferencia.uf = captura.municipio.uf
        transferencia.municipio = captura.municipio
        transferencia.ausente_desde = captura.ausente_desde
        transferencia.hash_da_captura = captura.hash
        transferencia.hash_dos_detalhes = captura.hash_dos_detalhes
        transferencia.versao_do_normalizador = self.registro.versao
        transferencia.atualizada_em = agora

    CAMPOS_DE_BUSCA = (
        "numero",
        "numero_do_instrumento",
        "objeto",
        "recebedor",
        "orgao",
        "programa",
        # o link dos programas abertos busca pelo código (TGV-PAB-007)
        "codigo_do_programa",
        "parlamentar",
        "emenda",
    )

    @classmethod
    def texto_de_busca(cls, campos, emendas=()):
        """O texto que a busca textual lê, sem acento, como o ``CmjSearchMixin`` grava
        (docs/specs/transferegov/telas.md, TGV-TEL-015), com o parlamentar e o número de
        todas as emendas (TGV-EME-025)."""
        partes = [str(getattr(campos, nome) or "") for nome in cls.CAMPOS_DE_BUSCA]
        for emenda in emendas:
            partes.extend((emenda.parlamentar, emenda.numero))
        return normalize(" ".join(parte for parte in partes if parte))

    def refazer_derivados(self, derivados):
        """Eventos, mudanças, metas, etapas, emendas, textos e análises são derivados:
        apagados e refeitos inteiros (TGV-UNI-032, TGV-MET-020, TGV-EME-020,
        TGV-JUS-020). As etapas saem antes das metas."""
        ids = [item.transferencia.pk for item in derivados]
        metas_antigas = list(
            MetaDaTransferencia._base_manager.filter(
                transferencia_id__in=ids
            ).values_list("pk", flat=True)
        )
        for antigos in (
            LancamentoDaTransferencia._base_manager.filter(transferencia_id__in=ids),
            TextoDaTransferencia._base_manager.filter(transferencia_id__in=ids),
            AnaliseDaTransferencia._base_manager.filter(transferencia_id__in=ids),
            EmendaDaTransferencia._base_manager.filter(transferencia_id__in=ids),
            EtapaDaTransferencia._base_manager.filter(meta_id__in=metas_antigas),
            MetaDaTransferencia._base_manager.filter(pk__in=metas_antigas),
            EventoDaTransferencia._base_manager.filter(transferencia_id__in=ids),
            MudancaDaTransferencia._base_manager.filter(transferencia_id__in=ids),
        ):
            antigos._raw_delete(antigos.db)
        eventos, mudancas = [], []
        for item in derivados:
            eventos.extend(
                self.montador_de_eventos.eventos(item.transferencia, item.campos)
            )
            mudancas.extend(
                MudancaDaTransferencia(
                    transferencia=item.transferencia,
                    campo=campo,
                    antes=antes,
                    depois=depois,
                    em=versao.capturada_em,
                    versao=versao,
                )
                for campo, antes, depois, versao in item.mudancas
            )
        EventoDaTransferencia.objects.bulk_create(eventos)
        MudancaDaTransferencia.objects.bulk_create(mudancas)
        self.gravar_metas(derivados)
        self.gravar_emendas(derivados)
        self.gravar_textos(derivados)
        self.gravar_lancamentos(derivados)

    @classmethod
    def gravar_lancamentos(cls, derivados):
        LancamentoDaTransferencia.objects.bulk_create(
            LancamentoDaTransferencia(
                transferencia=item.transferencia,
                ordem=ordem,
                tipo=lancamento.tipo,
                data=lancamento.data,
                numero=lancamento.numero,
                situacao=lancamento.situacao,
                valor=lancamento.valor,
            )
            for item in derivados
            for ordem, lancamento in enumerate(item.lancamentos, start=1)
        )

    @classmethod
    def gravar_textos(cls, derivados):
        TextoDaTransferencia.objects.bulk_create(
            TextoDaTransferencia(
                transferencia=item.transferencia,
                ordem=ordem,
                tipo=texto.tipo,
                texto=texto.texto,
            )
            for item in derivados
            for ordem, texto in enumerate(item.textos, start=1)
        )
        AnaliseDaTransferencia.objects.bulk_create(
            AnaliseDaTransferencia(
                transferencia=item.transferencia,
                ordem=ordem,
                data=analise.data,
                tipo=analise.tipo,
                resultado=analise.resultado,
                parecer=analise.parecer,
            )
            for item in derivados
            for ordem, analise in enumerate(item.analises, start=1)
        )

    @classmethod
    def gravar_emendas(cls, derivados):
        EmendaDaTransferencia.objects.bulk_create(
            EmendaDaTransferencia(
                transferencia=item.transferencia,
                ordem=ordem,
                numero=emenda.numero,
                ano=emenda.ano,
                parlamentar=emenda.parlamentar,
                chave_do_parlamentar=emenda.chave_do_parlamentar[:200],
                tipo=emenda.tipo,
                tipo_na_fonte=emenda.tipo_na_fonte,
                impositiva=emenda.impositiva,
                valor=emenda.valor,
                apoiadores="; ".join(emenda.apoiadores),
            )
            for item in derivados
            for ordem, emenda in enumerate(item.emendas, start=1)
        )

    @classmethod
    def gravar_metas(cls, derivados):
        metas, etapas_por_meta = [], []
        for item in derivados:
            for ordem, meta in enumerate(item.metas, start=1):
                metas.append(
                    MetaDaTransferencia(
                        transferencia=item.transferencia,
                        ordem=ordem,
                        **cls.campos_do_cronograma(meta),
                    )
                )
                etapas_por_meta.append(meta.etapas)
        MetaDaTransferencia.objects.bulk_create(metas)
        EtapaDaTransferencia.objects.bulk_create(
            EtapaDaTransferencia(
                meta=meta, ordem=ordem, **cls.campos_do_cronograma(etapa)
            )
            for meta, etapas in zip(metas, etapas_por_meta)
            for ordem, etapa in enumerate(etapas, start=1)
        )

    @classmethod
    def campos_do_cronograma(cls, item):
        return {
            "numero": item.numero,
            "descricao": item.descricao,
            "inicio": item.inicio,
            "fim": item.fim,
            "valor": item.valor,
        }
