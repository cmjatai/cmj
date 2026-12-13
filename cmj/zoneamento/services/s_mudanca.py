"""A decisão sobre cada mudança (docs/specs/zoneamento/atualizacao.md, ZON-ATU-025, 031 a
034 e 081).

Este módulo não importa model: os models o importam para declarar o serviço.
"""

from collections import defaultdict

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from cmj.zoneamento.services.s_registros import ServicoDeRegistroDoZoneamento


class ServicoDaMudanca(ServicoDeRegistroDoZoneamento):
    """Aceita e recusa mudanças e cria a zona que falta. Toda ação confere a permissão e
    trava o arquivo: quem decide vê a situação que está no banco."""

    RECUSA = "As mudanças só são decididas pela tela da revisão."
    MAXIMO_DA_LEI = 160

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
        """Cadastra a zona que vai receber uma área. Ela reparte a cidade, como as do
        desenho da Prefeitura, e só aparece no mapa depois de publicada (ZON-ATU-033).
        """
        nome, citacao = " ".join(nome.split()), " ".join(citacao.split())
        zonas = apps.get_model("zoneamento", "Zona")
        tipos = apps.get_model("zoneamento", "TipoDeZona")
        with transaction.atomic():
            arquivo = self.arquivo_aberto(usuario, arquivo_id)
            registro = tipos.objects.filter(sigla=tipo).first()
            erros = {}
            if registro is None:
                erros["tipo"] = "Escolha o tipo da zona."
            if not nome or len(nome) > 160:
                erros["nome"] = "Dê um nome à zona, de até 160 letras."
            elif zonas.objects.filter(nome__iexact=nome).exists():
                erros["nome"] = "Já existe uma zona com este nome."
            if len(citacao) > 120:
                erros["citacao"] = "Escreva só a via ou a área, em até 120 letras."
            opcoes = {opcao["chave"] for opcao in self.dispositivos()}
            if dispositivo_id not in opcoes:
                erros["dispositivo"] = "Escolha o trecho da lei que cria a zona."
            if erros:
                raise ValidationError(erros)
            ultima = zonas.objects.filter(tipo=registro).order_by("-ordem").first()
            return zonas.objects.create(
                tipo=registro,
                nome=nome,
                slug=self.endereco_curto(zonas, nome),
                ordem=ultima.ordem + 1 if ultima else 1,
                faixa=bool(citacao),
                citacao=citacao,
                dispositivo_id=dispositivo_id,
                criada_em=arquivo,
            )

    @classmethod
    def endereco_curto(cls, zonas, nome):
        base = slugify(nome)[:70] or "zona"
        slug, numero = base, 2
        while zonas.objects.filter(slug=slug).exists():
            slug, numero = f"{base}-{numero}", numero + 1
        return slug

    def dispositivos(self):
        """Os trechos vigentes das leis do zoneamento que podem criar uma zona: os irmãos
        dos que já criam, e os itens deles."""
        dispositivos = apps.get_model("compilacao", "Dispositivo")
        zonas = apps.get_model("zoneamento", "Zona")
        # os artigos que criam zonas por parágrafo, como o Art. 5º
        artigos = (
            dispositivos.objects.filter(
                pk__in=zonas.objects.exclude(dispositivo=None).values("dispositivo"),
                rotulo__startswith="§",
            )
            .exclude(dispositivo_pai=None)
            .values("dispositivo_pai")
        )
        abertos = dispositivos.objects.filter(
            fim_vigencia=None, inconstitucionalidade=False
        )
        paragrafos = abertos.filter(dispositivo_pai__in=artigos).exclude(rotulo="")
        # o item vigente pode continuar preso ao parágrafo que foi substituído
        todos = dispositivos.objects.filter(dispositivo_pai__in=artigos)
        itens = abertos.filter(dispositivo_pai__in=todos.values("pk"))
        return [
            {
                "chave": dispositivo.pk,
                "rotulo": self.rotulo(dispositivo),
            }
            for dispositivo in (paragrafos | itens)
            .select_related("ta", "dispositivo_pai")
            .order_by("ta__ano", "ta__numero", "ordem")
        ]

    @classmethod
    def rotulo(cls, dispositivo):
        from cmj.zoneamento.services.s_lei import TextoPuro

        texto = TextoPuro.de(dispositivo.texto)
        resumo = texto if len(texto) <= 90 else f"{texto[:89]}…"
        pai = dispositivo.dispositivo_pai
        onde = dispositivo.rotulo
        if pai is not None and pai.rotulo.startswith("§"):
            onde = f"{pai.rotulo}, item {dispositivo.rotulo}"
        return f"Lei {dispositivo.ta.numero}/{dispositivo.ta.ano}, {onde}: {resumo}"
