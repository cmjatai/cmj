"""O envio do arquivo e as situações dele (docs/specs/zoneamento/atualizacao.md, ZON-ATU-001
a 008, 084 a 086).

Este módulo não importa model nem a leitura do desenho: os models o importam para declarar
o serviço, e os processos do site não carregam a biblioteca de geometria.
"""

import hashlib
import re
import shutil
import uuid
from datetime import timedelta
from pathlib import PurePosixPath

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from cmj.utils import media_protected_storage
from cmj.zoneamento.services.s_dados import DadosVersionados
from cmj.zoneamento.services.s_fila import FilaDoZoneamento
from cmj.zoneamento.services.s_registros import ServicoDeRegistroDoZoneamento


class ArquivoRepetido(ValidationError):
    """O mesmo conteúdo já foi enviado: ``chave`` é a do envio que existe."""

    def __init__(self, chave):
        self.chave = chave
        super().__init__({"arquivo": "Este arquivo já foi enviado."})


class FormatoDoArquivo:
    """Reconhece o formato pelos primeiros bytes e confere o tamanho (ZON-ATU-002 e 085).
    A extensão não é olhada."""

    MEGA = 1024 * 1024
    LIMITES = {"dwg": 60 * MEGA, "dxf": 150 * MEGA, "geojson": 20 * MEGA}
    DWG = b"AC10"
    # comentários (código 999) e a primeira seção. Cada trecho casa de um jeito só, para o
    # tempo não crescer com a quantidade de comentários
    DXF = re.compile(
        rb"\A\s*(?:999[ \t\r]*\n[^\n]*\n[ \t]*)*0[ \t\r]*\n[ \t]*SECTION\s*\r?\n"
    )
    COMECO = 64 * 1024
    DXF_BINARIO = b"AutoCAD Binary DXF"
    MARCA_DE_ORDEM = b"\xef\xbb\xbf"

    def reconhecer(self, upload):
        upload.seek(0)
        comeco = upload.read(self.COMECO)
        upload.seek(0)
        formato = self.pelo_comeco(comeco)
        limite = self.LIMITES[formato]
        if upload.size > limite:
            raise ValidationError(
                {
                    "arquivo": f"O arquivo passa de {limite // self.MEGA} MB, o limite "
                    f"para {formato.upper()}."
                }
            )
        return formato

    def pelo_comeco(self, comeco):
        if comeco.startswith(self.DWG):
            return "dwg"
        if comeco.startswith(self.DXF_BINARIO):
            raise ValidationError(
                {"arquivo": "O DXF está em formato binário. Salve como DXF de texto."}
            )
        if comeco.startswith(self.MARCA_DE_ORDEM):
            comeco = comeco[len(self.MARCA_DE_ORDEM) :]
        if self.DXF.match(comeco):
            return "dxf"
        if comeco.lstrip()[:1] == b"{":
            return "geojson"
        raise ValidationError({"arquivo": "Envie um arquivo DWG, DXF ou GeoJSON."})


class CofreDeArquivos:
    """Gateway do armazenamento protegido: o nome no disco é do servidor (ZON-ATU-084)."""

    PASTA = "zoneamento/arquivos"

    def __init__(self, armazenamento=None):
        self.armazenamento = armazenamento or media_protected_storage

    def resumo(self, upload):
        resumo = hashlib.sha256()
        for pedaco in upload.chunks():
            resumo.update(pedaco)
        upload.seek(0)
        return resumo.hexdigest()

    def guardar(self, upload, formato):
        nome = f"{self.PASTA}/{uuid.uuid4().hex}.{formato}"
        return self.armazenamento.save(nome, upload)

    def apagar(self, caminho):
        self.armazenamento.delete(caminho)

    def local(self, caminho):
        return self.armazenamento.path(caminho)


class ConversorInstalado:
    """Diz se o programa que lê DWG existe neste servidor (D6)."""

    PROGRAMA = "dwg2dxf"

    def __bool__(self):
        return shutil.which(self.PROGRAMA) is not None


class ServicoDoArquivo(ServicoDeRegistroDoZoneamento):
    """Recebe o arquivo e muda a situação dele. Cada ação diz de que situações parte
    (ZON-ATU-004)."""

    RECUSA = "Os arquivos do zoneamento só são gravados pelas telas próprias."
    # acima do tempo máximo das tarefas: quem está parado há mais que isto se perdeu
    PRAZO = timedelta(minutes=20)

    def __init__(
        self, formatos=None, cofre=None, fila=None, conversor=None, dados=None
    ):
        self.formatos = formatos or FormatoDoArquivo()
        self.cofre = cofre or CofreDeArquivos()
        self.fila = fila or FilaDoZoneamento()
        self.conversor = ConversorInstalado() if conversor is None else conversor
        self.dados = dados or DadosVersionados.from_settings()

    # --- consultas

    @property
    def lidas(self):
        """As situações de um arquivo que já foi lido e não foi descartado."""
        s = self.model.Situacao
        return (
            s.EM_REVISAO,
            s.PUBLICANDO,
            s.PUBLICADO,
            s.SEM_MUDANCAS,
            s.REFERENCIA,
        )

    def completos_lidos(self):
        return self.model.objects.exclude(formato=self.model.Formato.GEOJSON).filter(
            situacao__in=self.lidas
        )

    def anterior(self, arquivo):
        """O arquivo com que este é comparado."""
        return (
            self.completos_lidos().filter(pk__lt=arquivo.pk).order_by("-pk").first()
            if arquivo.completo
            else None
        )

    def mais_novo(self, arquivo):
        """O arquivo completo, já lido, que tomou o lugar deste; ou nada (ZON-ATU-027)."""
        if not arquivo.completo:
            return None
        return self.completos_lidos().filter(pk__gt=arquivo.pk).order_by("-pk").first()

    @classmethod
    def lido_em(cls, arquivo):
        """A hora da última leitura que terminou."""
        hora = (arquivo.leitura or {}).get("lido_em")
        return parse_datetime(hora) if hora else arquivo.enviado_em

    def por_ler(self):
        """Os completos que ainda não foram comparados nem descartados."""
        s = self.model.Situacao
        return self.model.objects.exclude(formato=self.model.Formato.GEOJSON).filter(
            situacao__in=(s.RECEBIDO, s.LENDO, s.A_COMPLETAR, s.FALHOU)
        )

    def aceita_decisao(self, arquivo):
        """Em revisão, sem outro que tomou o lugar dele e com a comparação em dia: a volta de
        uma publicação anterior a vence (ZON-ATU-045)."""
        return (
            arquivo.situacao == self.model.Situacao.EM_REVISAO
            and not arquivo.leitura.get("vencida")
            and self.mais_novo(arquivo) is None
        )

    def publicacao_em_vigor(self, arquivo):
        return arquivo.publicacoes.filter(desfeita_em=None).exists()

    def parado(self, arquivo):
        s = self.model.Situacao
        return (
            arquivo.situacao in (s.RECEBIDO, s.LENDO, s.PUBLICANDO)
            and arquivo.situacao_desde < timezone.now() - self.PRAZO
        )

    def pode_ler_de_novo(self, arquivo):
        s = self.model.Situacao
        if arquivo.situacao == s.PUBLICANDO or self.mais_novo(arquivo) is not None:
            return False
        if self.parado(arquivo):
            return True
        refeitas = (
            s.FALHOU,
            s.DESCARTADO,
            s.A_COMPLETAR,
            s.SEM_MUDANCAS,
            s.EM_REVISAO,
            s.REFERENCIA,
        )
        return arquivo.situacao in refeitas and not self.publicacao_em_vigor(arquivo)

    def pode_descartar(self, arquivo):
        s = self.model.Situacao
        abertas = (s.A_COMPLETAR, s.EM_REVISAO, s.SEM_MUDANCAS, s.FALHOU, s.REFERENCIA)
        interrompido = arquivo.situacao != s.PUBLICANDO and self.parado(arquivo)
        return (
            (arquivo.situacao in abertas or interrompido)
            and self.mais_novo(arquivo) is None
            and not self.publicacao_em_vigor(arquivo)
        )

    def pode_corrigir(self, arquivo):
        """Título e data: só enquanto nada deste arquivo está no mapa nem foi comparado com
        um mais novo."""
        ocupado = arquivo.situacao in (
            self.model.Situacao.RECEBIDO,
            self.model.Situacao.LENDO,
            self.model.Situacao.PUBLICANDO,
        )
        return (
            not ocupado
            and self.mais_novo(arquivo) is None
            and not self.publicacao_em_vigor(arquivo)
        )

    # --- mudança de situação

    def mudar(self, arquivo, para, de, **campos):
        """Muda a situação se ela ainda for uma das esperadas, e diz se mudou. Por
        ``update``: a auditoria não guarda de novo o desenho inteiro."""
        campos = {"situacao": para, "situacao_desde": timezone.now(), **campos}
        mudou = self.model.objects.filter(pk=arquivo.pk, situacao__in=de).update(
            **campos
        )
        if mudou:
            for campo, valor in campos.items():
                setattr(arquivo, campo, valor)
        return bool(mudou)

    # --- ações de quem opera

    def receber(self, usuario, upload, titulo, data, confirma=False):
        """Guarda o arquivo e pede a leitura."""
        self.exigir(usuario, "add")
        formato = self.formatos.reconhecer(upload)
        sha256 = self.cofre.resumo(upload)
        igual = self.model.objects.filter(sha256=sha256).values_list("pk", flat=True)
        if igual:
            raise ArquivoRepetido(igual[0])
        self.conferir_formato(formato)
        self.conferir_data(data)
        if formato != self.model.Formato.GEOJSON:
            self.conferir_ordem(data, sha256, confirma)
        caminho = self.cofre.guardar(upload, formato)
        try:
            with transaction.atomic():
                arquivo = self.model.objects.create(
                    titulo=titulo,
                    data=data,
                    formato=formato,
                    nome=PurePosixPath(upload.name.replace("\\", "/")).name[:255],
                    caminho=caminho,
                    tamanho=upload.size,
                    sha256=sha256,
                    situacao_desde=timezone.now(),
                    enviado_por=usuario,
                )
                self.fila.ler(arquivo.pk)
        except IntegrityError:
            # o mesmo conteúdo, enviado duas vezes ao mesmo tempo
            self.cofre.apagar(caminho)
            igual = self.model.objects.filter(sha256=sha256).first()
            if igual is None:
                raise
            raise ArquivoRepetido(igual.pk) from None
        return arquivo

    def conferir_formato(self, formato):
        if formato == self.model.Formato.DWG and not self.conversor:
            raise ValidationError(
                {
                    "arquivo": "Este servidor ainda não lê DWG. Peça o desenho em DXF, "
                    "que é aceito."
                }
            )

    def conferir_data(self, data, ultimo=None):
        if data > timezone.localdate():
            raise ValidationError({"data": "A data do desenho não pode ser futura."})
        if ultimo is not None and data < ultimo.data:
            raise ValidationError(
                {
                    "data": f"O último desenho é de {ultimo.data:%d/%m/%Y}. Um mais "
                    "antigo desfaria o que veio depois. Se a data dele estiver errada, "
                    "corrija na página dele."
                }
            )

    def conferir_ordem(self, data, sha256, confirma):
        """O primeiro completo é o desenho da base, e os seguintes vêm em ordem de data
        (ZON-ATU-007)."""
        ultimo = self.completos_lidos().order_by("-pk").first()
        por_ler = self.por_ler().filter(data__gt=data)
        if ultimo is not None:
            # o que já foi superado não disputa mais a ordem
            por_ler = por_ler.filter(pk__gt=ultimo.pk)
        adiante = por_ler.order_by("-data").first()
        if adiante is not None:
            # lido antes dele, este tomaria o lugar de um mais novo
            raise ValidationError(
                {
                    "data": f"“{adiante.titulo}”, de {adiante.data:%d/%m/%Y}, é mais novo "
                    "e ainda não foi comparado. Termine a leitura dele ou o descarte antes "
                    "de enviar este."
                }
            )
        if ultimo is not None:
            self.conferir_data(data, ultimo)
            return
        if sha256 != self.dados.fontes["base"]["sha256"] and not confirma:
            raise ValidationError(
                {
                    "confirma": "O primeiro arquivo serve só de ponto de partida e tem de "
                    "ser o desenho de 2018, o da base. Se este for outro, marque a "
                    "confirmação: o que ele mudou desde 2018 não será mostrado."
                }
            )

    def corrigir(self, usuario, arquivo, titulo, data):
        """Acerta o título e a data digitados no envio (ZON-ATU-008)."""
        self.exigir(usuario, "change")
        # o banco não guarda o caractere nulo
        titulo = " ".join(titulo.replace("\0", "").split())
        if not titulo or len(titulo) > 160:
            raise ValidationError({"titulo": "Dê um título, de até 160 letras."})
        self.conferir_data(data, self.anterior(arquivo))
        if not self.pode_corrigir(arquivo):
            raise ValidationError("Este arquivo não pode mais ser corrigido.")
        self.model.objects.filter(pk=arquivo.pk).update(titulo=titulo, data=data)
        arquivo.titulo, arquivo.data = titulo, data
        return arquivo

    def escolher(self, usuario, arquivo, camadas, tipos, confirma=False):
        """Guarda as camadas e os tipos escolhidos e pede a leitura de novo (ZON-ATU-011 a
        013)."""
        self.exigir(usuario, "change")
        leitura = arquivo.leitura or {}
        existentes = leitura.get("camadas", {})
        conhecidas = {c["combinacao"] for c in leitura.get("combinacoes", [])}
        siglas = {c for c in self.siglas()}
        if camadas and not set(camadas) <= set(existentes):
            raise ValidationError({"camadas": "Escolha camadas do próprio desenho."})
        if not set(tipos) <= conhecidas or not set(tipos.values()) - {None} <= siglas:
            raise ValidationError({"tipos": "Há um tipo que o sistema não conhece."})
        escolhas = dict(arquivo.escolhas or {})
        if camadas and set(camadas) != set(leitura.get("usadas", [])):
            # o que foi lido e dito das hachuras de outra camada não vale para esta, nem se
            # a leitura dela falhar
            return self.refazer(
                arquivo,
                escolhas={"camadas": list(camadas)},
                leitura={"camadas": existentes, "usadas": list(camadas)},
            )
        escolhas["tipos"] = {**escolhas.get("tipos", {}), **tipos}
        escolhas["confirmado"] = bool(confirma or escolhas.get("confirmado"))
        return self.refazer(arquivo, escolhas=escolhas)

    def siglas(self):
        from django.apps import apps

        tipos = apps.get_model("zoneamento", "TipoDeZona")
        return list(tipos.objects.values_list("sigla", flat=True))

    def ler_de_novo(self, usuario, arquivo):
        self.exigir(usuario, "change")
        s = self.model.Situacao
        if arquivo.situacao == s.PUBLICANDO and self.parado(arquivo):
            # a publicação é uma transação só: interrompida, não mudou nada
            if self.mudar(arquivo, s.EM_REVISAO, (s.PUBLICANDO,), mensagem=""):
                arquivo.publicacoes.filter(desfeita_em=None).update(
                    volta_pedida_por=None
                )
                return arquivo
        return self.refazer(arquivo)

    def refazer(self, arquivo, **campos):
        with transaction.atomic():
            if not self.pode_ler_de_novo(arquivo) or not self.mudar(
                arquivo,
                self.model.Situacao.RECEBIDO,
                (arquivo.situacao,),
                mensagem="",
                **campos,
            ):
                raise ValidationError(
                    "Este arquivo não pode ser lido de novo na situação em que está."
                )
            self.fila.ler(arquivo.pk)
        return arquivo

    def interromper(self, arquivo_id):
        """A tarefa morreu sem responder, no limite de tempo ou com o processo: o arquivo não
        fica esperando por ela (ZON-ATU-086)."""
        s = self.model.Situacao
        arquivo = self.model.objects.filter(pk=arquivo_id).first()
        if arquivo is None:
            return
        self.mudar(
            arquivo,
            s.FALHOU,
            (s.RECEBIDO, s.LENDO),
            mensagem="A leitura foi interrompida antes de terminar, por tempo, por memória ou "
            "porque o servidor reiniciou. Leia de novo. Se acontecer outra vez, peça um "
            "desenho só com o zoneamento.",
        )
        if self.mudar(
            arquivo,
            s.EM_REVISAO,
            (s.PUBLICANDO,),
            mensagem="A atualização do mapa foi interrompida. O mapa ficou como estava, e as "
            "decisões continuam aqui.",
        ):
            arquivo.publicacoes.filter(desfeita_em=None).update(volta_pedida_por=None)

    def descartar(self, usuario, arquivo):
        self.exigir(usuario, "change")
        with transaction.atomic():
            if not self.pode_descartar(arquivo) or not self.mudar(
                arquivo, self.model.Situacao.DESCARTADO, (arquivo.situacao,)
            ):
                raise ValidationError(
                    "Este arquivo não pode ser descartado na situação em que está."
                )
            arquivo.mudancas.update(destino=None, decisao="pendente", lei="")
            self.apagar_zonas_sem_uso(arquivo)
        return arquivo

    @classmethod
    def apagar_zonas_sem_uso(cls, arquivo, zona=None):
        """A zona criada na revisão que nunca teve desenho e que nenhuma mudança usa
        (ZON-ATU-005). ``zona``: só esta."""
        mudancas = arquivo.mudancas.model.objects
        em_uso = mudancas.exclude(destino=None).values("destino")
        criadas = arquivo.zonas_criadas.filter(desenhos=None)
        if zona is not None:
            criadas = criadas.filter(pk=zona.pk)
        criadas.exclude(pk__in=em_uso).delete()
