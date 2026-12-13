"""O cadastro de tipos e de zonas (docs/specs/zoneamento/atualizacao.md, ZON-ATU-054 e 063 a
070): as regras valem no CRUD gerado e na zona criada durante a revisão de um arquivo.

Este módulo não importa model: os models o importam para declarar o serviço.
"""

import re

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max, Q
from django.utils.text import slugify

from cmj.zoneamento.services.s_fila import FilaDoZoneamento
from cmj.zoneamento.services.s_registros import ServicoDoZoneamento
from cmj.zoneamento.services.s_trava import TravaDoMapa
from cmj.zoneamento.services.s_trechos import CatalogoDeTrechos


class PaletaDeCores:
    """As cores do mapa: cada uma é um token do design system, com o nome que a pessoa lê
    (ZON-ATU-064). As seis últimas estão livres para os tipos que uma lei vier a criar.
    """

    CORES = {
        "zoneamento-zr-01": "Roxo",
        "zoneamento-zr-02": "Azul-petróleo",
        "zoneamento-zr-03": "Terracota",
        "zoneamento-zr-04": "Verde",
        "zoneamento-ze": "Laranja",
        "zoneamento-zi": "Marrom",
        "zoneamento-zia": "Magenta",
        "zoneamento-zeia": "Vinho",
        "zoneamento-zes": "Verde-escuro",
        "zoneamento-ziup": "Amarelo",
        "zoneamento-zeu": "Oliva",
        "zoneamento-zit": "Verde-água",
        "zoneamento-zipq": "Violeta",
        "zoneamento-azul": "Azul",
        "zoneamento-vermelho": "Vermelho",
        "zoneamento-cinza": "Cinza",
        "zoneamento-limao": "Limão",
        "zoneamento-marinho": "Azul-marinho",
        "zoneamento-rosa": "Rosa",
    }

    def nome(self, cor):
        return self.CORES.get(cor, "")


class ServicoDeCadastro(ServicoDoZoneamento):
    """Template Method: confere a permissão e as regras e grava. Alterar e excluir esperam a
    vez do mapa: a publicação em curso pode estar dando à zona o primeiro desenho dela.
    """

    # as ações do contrato pelo nome das permissões do Django
    PERMISSOES = {"create": "add", "update": "change"}
    OCUPADO = (
        "O mapa está sendo atualizado agora. Espere um instante e tente de novo: nada foi "
        "gravado."
    )

    EXCLUIDO = "Este registro já foi excluído."

    def __init__(self, trava=None, fila=None):
        self.trava = trava or TravaDoMapa()
        self.fila = fila or FilaDoZoneamento()

    def pode(self, usuario, acao, obj=None):
        return self.autorizado(usuario, self.PERMISSOES.get(acao, acao))

    def validar(self, usuario, obj, relacoes, criando):
        self.arrumar(obj, criando)
        erros = self.erros(obj, criando)
        if erros:
            raise ValidationError(erros)

    def salvar(self, usuario, obj, relacoes, criando):
        self.exigir(usuario, "add" if criando else "change")
        with transaction.atomic():
            antes = None
            if not criando:
                self.travar()
                antes = self.gravado(obj)
            obj = super().salvar(usuario, obj, relacoes, criando)
            if antes is not None:
                self.depois_de_alterar(antes, obj)
        return obj

    def excluir(self, usuario, obj):
        self.exigir(usuario, "delete")
        with transaction.atomic():
            self.travar()
            if not self.model.objects.filter(pk=obj.pk).exists():
                # o segundo clique no mesmo botão
                return
            motivo = self.por_que_fica(obj)
            if motivo:
                raise ValidationError(motivo)
            self.antes_de_excluir(obj)
            super().excluir(usuario, obj)

    def travar(self):
        if not self.trava.tentar(self.trava.NA_TELA):
            raise ValidationError(self.OCUPADO)

    def gravado(self, obj):
        """O registro como está no banco, que outra pessoa pode ter acabado de excluir."""
        registro = self.model.objects.filter(pk=obj.pk).first()
        if registro is None:
            raise ValidationError(self.EXCLUIDO)
        return registro

    def arrumar(self, obj, criando):
        """Normaliza os textos e preenche o que a pessoa deixou em branco."""

    def erros(self, obj, criando):
        """``{campo: mensagem}`` do que não pode ser gravado."""
        raise NotImplementedError

    def por_que_fica(self, obj):
        """O motivo de o registro não poder ser excluído, ou vazio."""
        raise NotImplementedError

    def antes_de_excluir(self, obj):
        """Solta o que ainda aponta para o registro e já não vale."""

    def depois_de_alterar(self, antes, obj):
        """O que a alteração muda fora do registro."""

    @classmethod
    def em_linha(cls, texto):
        return " ".join((texto or "").split())

    @classmethod
    def no_fim(cls, registros):
        ultima = registros.aggregate(ultima=Max("ordem"))["ultima"]
        return (ultima or 0) + 1


class ServicoDoTipo(ServicoDeCadastro):
    """A sigla da lei e a cor do mapa."""

    # como a leitura reconhece na legenda (``importacao/legenda.py``)
    SIGLA = re.compile(r"Z[A-Z]{1,4}(-\d{2})?")

    def __init__(self, trava=None, fila=None, paleta=None):
        super().__init__(trava, fila)
        self.paleta = paleta or PaletaDeCores()

    def arrumar(self, obj, criando):
        obj.sigla = self.em_linha(obj.sigla).upper()
        obj.nome = self.em_linha(obj.nome)
        if obj.ordem is None:
            obj.ordem = self.no_fim(self.model.objects)

    def erros(self, obj, criando):
        erros, outros = {}, self.model.objects.exclude(pk=obj.pk)
        if not self.SIGLA.fullmatch(obj.sigla):
            erros["sigla"] = "Escreva a sigla como na lei: ZR-01, ZE, ZIPQ."
        elif outros.filter(sigla=obj.sigla).exists():
            erros["sigla"] = "Já existe um tipo com esta sigla."
        elif not criando and self.gravado(obj).sigla != obj.sigla:
            erros["sigla"] = "A sigla não muda: os desenhos já lidos a citam."
        if not obj.nome:
            erros["nome"] = "Dê um nome ao tipo."
        usa = outros.filter(cor=obj.cor).first()
        if obj.cor not in self.paleta.CORES:
            erros["cor"] = "Escolha uma cor da lista."
        elif usa is not None:
            erros["cor"] = f"Esta cor já é de {usa}."
        return erros

    def por_que_fica(self, obj):
        zonas = obj.zonas.count()
        if zonas:
            return (
                f"{obj.sigla} tem {zonas} zona{'s' if zonas > 1 else ''} e não pode ser "
                "excluído."
            )
        arquivo = self.arquivo_que_cita(obj.sigla)
        if arquivo is not None:
            return (
                f"“{arquivo}” tem mudanças para {obj.sigla} que ainda não foram publicadas. "
                "Recuse-as ou descarte o arquivo antes de excluir o tipo."
            )
        return ""

    def arquivo_que_cita(self, sigla):
        """O arquivo que ainda pode publicar uma mudança para este tipo. O que foi superado
        por um mais novo já não publica."""
        arquivos = apps.get_model("zoneamento", "ArquivoDeZoneamento")
        s = arquivos.Situacao
        em_aberto = (
            apps.get_model("zoneamento", "MudancaDoArquivo")
            .objects.filter(para=sigla, publicacao=None)
            .exclude(decisao="recusada")
        )
        for arquivo in arquivos.objects.filter(
            pk__in=em_aberto.order_by().values("arquivo"),
            situacao__in=(s.EM_REVISAO, s.PUBLICANDO),
        ).defer("desenho", "leitura"):
            if arquivos.service.mais_novo(arquivo) is None:
                return arquivo
        return None


class ServicoDaZona(ServicoDeCadastro):
    """A zona e o trecho da lei que a cria."""

    SEM_TRECHO = "Escolha o trecho da lei que cria a zona."
    TRAVADO = (
        "Não muda mais: a zona já está no mapa ou é destino de uma mudança. O tipo de uma "
        "área muda por arquivo, que tem prévia e volta."
    )

    def __init__(self, trava=None, fila=None, trechos=None):
        super().__init__(trava, fila)
        self.trechos = trechos or CatalogoDeTrechos()

    @property
    def desenhos(self):
        return apps.get_model("zoneamento", "DesenhoDaZona")

    def opcoes(self, usuario, campo, queryset):
        """Os trechos que alguma zona pode ter: a tabela inteira da compilação não cabe num
        campo de escolha. Quais valem para esta zona, quem diz é o ``erros``."""
        return self.trechos.para_escolher() if campo == "dispositivo" else queryset

    def arrumar(self, obj, criando):
        obj.nome = self.em_linha(obj.nome)
        obj.citacao = self.em_linha(obj.citacao)
        if criando:
            # o que já veio preenchido só é normalizado: as regras rodam duas vezes
            obj.slug = slugify(obj.slug) or self.endereco_curto(obj.nome)
        antes = None if criando else self.gravado(obj)
        trocou_de_tipo = antes is not None and antes.tipo_id != obj.tipo_id
        if obj.ordem is None or (trocou_de_tipo and antes.ordem == obj.ordem):
            # no fim do tipo dela
            obj.ordem = self.no_fim(self.model.objects.filter(tipo=obj.tipo_id))

    def endereco_curto(self, nome):
        """Do nome da zona, sem repetir."""
        # sem separador na ponta do corte: as regras normalizam de novo e o tirariam
        base = slugify(nome)[:70].strip("-_") or "zona"
        slug, numero = base, 2
        while self.model.objects.filter(slug=slug).exists():
            slug, numero = f"{base}-{numero}", numero + 1
        return slug

    def erros(self, obj, criando):
        erros, outras = {}, self.model.objects.exclude(pk=obj.pk)
        if not obj.nome or len(obj.nome) > 160:
            erros["nome"] = "Dê um nome à zona, de até 160 letras."
        elif outras.filter(nome__iexact=obj.nome).exists():
            erros["nome"] = "Já existe uma zona com este nome."
        if len(obj.citacao) > 120:
            erros["citacao"] = "Escreva só a via ou a área, em até 120 letras."
        if len(obj.slug) > 80:
            erros["slug"] = "Escreva um endereço curto, de até 80 letras."
        elif outras.filter(slug=obj.slug).exists():
            erros["slug"] = "Este endereço curto já é de outra zona."
        if criando:
            if not self.trechos.vigente(obj.dispositivo_id):
                erros["dispositivo"] = self.SEM_TRECHO
            return erros
        antes = self.gravado(obj)
        if antes.slug != obj.slug:
            erros["slug"] = "O endereço curto não muda: há links para ele."
        if obj.dispositivo_id != antes.dispositivo_id and not self.trechos.vigente(
            obj.dispositivo_id
        ):
            erros["dispositivo"] = self.SEM_TRECHO
        for campo in ("tipo_id", "recortavel"):
            if getattr(antes, campo) != getattr(obj, campo) and self.travada(obj):
                erros[campo.removesuffix("_id")] = self.TRAVADO
        return erros

    def travada(self, zona):
        """Já teve desenho, mesmo que tenha saído do mapa, ou vai receber uma área: o tipo e
        a marca de repartir a cidade não mudam mais (ZON-ATU-066)."""
        return zona.desenhos.exists() or self.mudanca_que_usa(zona) is not None

    @classmethod
    def mudancas_para(cls, zona):
        return (
            apps.get_model("zoneamento", "MudancaDoArquivo")
            .objects.filter(Q(destino=zona) | Q(indicada=zona))
            .select_related("arquivo")
            .defer("geometria", "arquivo__desenho", "arquivo__leitura")
        )

    def mudanca_que_usa(self, zona):
        """Uma mudança que ainda pode dar área à zona. A do arquivo descartado, ou superado
        por um mais novo, já não pode."""
        for mudanca in self.mudancas_para(zona):
            arquivo = mudanca.arquivo
            if mudanca.publicacao_id is not None or (
                arquivo.situacao != arquivo.Situacao.DESCARTADO
                and arquivo.service.mais_novo(arquivo) is None
            ):
                return mudanca
        return None

    def antes_de_excluir(self, obj):
        """As mudanças que sobraram em arquivo superado voltam a ficar sem decisão."""
        self.mudancas_para(obj).filter(destino=obj).update(
            destino=None,
            decisao="pendente",
            lei="",
            decidido_por=None,
            decidido_em=None,
        )

    def por_que_fica(self, obj):
        if obj.desenhos.exists():
            return (
                f"{obj} já teve desenho no mapa, e o histórico dele fica guardado: não pode "
                "ser excluída."
            )
        mudanca = self.mudanca_que_usa(obj)
        if mudanca is not None:
            return (
                f"{obj} é o destino de uma mudança de “{mudanca.arquivo}”. Troque o destino "
                "lá antes de excluir."
            )
        return ""

    def depois_de_alterar(self, antes, obj):
        """A ordem em que as zonas pintam sai da lei e do cadastro (ZON-ATU-068)."""
        desenhos = self.desenhos.service
        if (antes.dispositivo_id, antes.citacao) != (obj.dispositivo_id, obj.citacao):
            # vale também para a que saiu do mapa: a volta de uma publicação a traz
            desenhos.trocar_de_texto(antes, obj)
        if desenhos.publicado(obj) is not None:
            self.fila.pintar()
