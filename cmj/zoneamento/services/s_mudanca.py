"""A decisão sobre cada mudança (docs/specs/zoneamento/atualizacao.md, ZON-ATU-025, 031 a
034 e 081).

Este módulo não importa model: os models o importam para declarar o serviço.
"""

from collections import defaultdict

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from cmj.zoneamento.services.s_registros import ServicoDeRegistroDoZoneamento
from cmj.zoneamento.services.s_trechos import CatalogoDeTrechos


class ServicoDaMudanca(ServicoDeRegistroDoZoneamento):
    """Aceita e recusa mudanças e cria a zona que falta. Toda ação confere a permissão e
    trava o arquivo: quem decide vê a situação que está no banco."""

    RECUSA = "As mudanças só são decididas pela tela da revisão."
    MAXIMO_DA_LEI = 160

    def __init__(self, trechos=None):
        self.trechos = trechos or CatalogoDeTrechos()

    # --- permissão e situação

    def arquivo_aberto(self, usuario, arquivo_id):
        """O arquivo travado, se quem pede opera o zoneamento e ele aceita decisão."""
        arquivos = apps.get_model("zoneamento", "ArquivoDeZoneamento")
        arquivos.service.exigir(usuario, "change")
        arquivo = arquivos.objects.select_for_update().get(pk=arquivo_id)
        if not arquivos.service.aceita_decisao(arquivo):
            raise ValidationError(
                "Este arquivo não está mais em revisão. Recarregue a página."
            )
        return arquivo

    # --- decisões

    def decidir(
        self, usuario, arquivo_id, mudanca_id, decisao, destino_id=None, lei=""
    ):
        """Uma mudança. Só alcança a do próprio arquivo, ainda não publicada."""
        with transaction.atomic():
            arquivo = self.arquivo_aberto(usuario, arquivo_id)
            mudanca = (
                arquivo.mudancas.filter(pk=mudanca_id).select_related("destino").first()
            )
            if mudanca is None:
                raise self.model.DoesNotExist
            if mudanca.publicacao_id is not None:
                raise ValidationError("Esta mudança já está no mapa.")
            destino, deixada = (
                self.destino(decisao, mudanca.para, destino_id),
                mudanca.destino,
            )
            if destino is not None and self.ja_e_dela(mudanca, destino):
                raise ValidationError(
                    {"destino": "A área já é desta zona. Escolha outra ou recuse."}
                )
            self.gravar(usuario, [mudanca], decisao, destino, lei)
            if deixada is not None and deixada != mudanca.destino:
                # só a que esta mudança deixou: outra pessoa pode ter acabado de criar uma
                arquivo.service.apagar_zonas_sem_uso(arquivo, deixada)
        return mudanca

    def decidir_grupo(
        self, usuario, arquivo_id, de, para, decisao, destino_id=None, lei=""
    ):
        """Todas as mudanças de um tipo para outro que ainda estão sem decisão, menos as de
        onde o mapa segue lei posterior (ZON-ATU-026 e 031). Aceita, a que o arquivo já diz de
        que zona é vai para ela, e ``destino_id`` só vale para as outras."""
        if decisao not in (self.model.Decisao.ACEITA, self.model.Decisao.RECUSADA):
            raise ValidationError("Escolha aceitar ou recusar o grupo.")
        with transaction.atomic():
            arquivo = self.arquivo_aberto(usuario, arquivo_id)
            mudancas = list(
                arquivo.mudancas.filter(
                    de=de,
                    para=para,
                    diverge=False,
                    publicacao=None,
                    decisao=self.model.Decisao.PENDENTE,
                ).select_related("indicada")
            )
            por_indicada = defaultdict(list)
            for mudanca in mudancas:
                por_indicada[mudanca.indicada].append(mudanca)
            aceita = decisao == self.model.Decisao.ACEITA
            for indicada, grupo in por_indicada.items():
                destino = indicada if aceita else None
                if destino is None:
                    destino = self.destino(decisao, para, destino_id)
                self.gravar(usuario, grupo, decisao, destino, lei)
        return len(mudancas)

    # em hectares: os dois lados são arredondados
    FOLGA = 0.02

    def ja_e_dela(self, mudanca, zona):
        """Dar a área inteira à única zona que a tem não muda nada no mapa."""
        if [atingida["zona"] for atingida in mudanca.atingidas] != [zona.pk]:
            return False
        return float(mudanca.hectares) - mudanca.atingidas[0]["hectares"] <= self.FOLGA

    def destino(self, decisao, tipo, destino_id):
        """A zona que recebe a área: obrigatória para aceitar, e do tipo da mudança. A área
        que ficou sem tipo no arquivo não tem destino (ZON-ATU-032)."""
        if decisao not in self.model.Decisao.values:
            raise ValidationError("Decisão desconhecida.")
        if decisao != self.model.Decisao.ACEITA or not tipo:
            return None
        zonas = apps.get_model("zoneamento", "Zona")
        zona = zonas.objects.filter(pk=destino_id).select_related("tipo").first()
        if zona is None:
            raise ValidationError({"destino": "Escolha a zona que recebe a área."})
        if zona.tipo.sigla != tipo:
            raise ValidationError({"destino": f"A zona de destino tem de ser {tipo}."})
        return zona

    def gravar(self, usuario, mudancas, decisao, destino, lei):
        aceita = decisao == self.model.Decisao.ACEITA
        pendente = decisao == self.model.Decisao.PENDENTE
        for mudanca in mudancas:
            mudanca.decisao = decisao
            # sem decisão, volta a valer o que o arquivo indica (ZON-ATU-022)
            mudanca.destino = mudanca.indicada if pendente else destino
            mudanca.lei = " ".join(lei.split())[: self.MAXIMO_DA_LEI] if aceita else ""
            mudanca.decidido_por = None if pendente else usuario
            mudanca.decidido_em = None if pendente else timezone.now()
            mudanca.save(
                update_fields=[
                    "decisao",
                    "destino",
                    "lei",
                    "decidido_por",
                    "decidido_em",
                ]
            )

    # --- a zona que falta

    def criar_zona(self, usuario, arquivo_id, tipo, nome, dispositivo_id, citacao=""):
        """Cadastra a zona que vai receber uma área, pelas regras do cadastro. Ela reparte a
        cidade, como as do desenho da Prefeitura, e só aparece no mapa depois de publicada
        (ZON-ATU-033 e 065)."""
        zonas = apps.get_model("zoneamento", "Zona")
        tipos = apps.get_model("zoneamento", "TipoDeZona")
        with transaction.atomic():
            arquivo = self.arquivo_aberto(usuario, arquivo_id)
            registro = tipos.objects.filter(sigla=tipo).first()
            if registro is None:
                raise ValidationError({"tipo": "Escolha o tipo da zona."})
            zona = zonas(
                tipo=registro,
                nome=nome,
                faixa=bool(citacao.strip()),
                citacao=citacao,
                dispositivo_id=dispositivo_id,
                criada_em=arquivo,
                ordem=None,
            )
            return zonas.service.salvar(usuario, zona, {}, True)

    def dispositivos(self):
        """Os trechos que podem criar uma zona."""
        return self.trechos.opcoes()
