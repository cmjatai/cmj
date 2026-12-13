"""Serviço do desenho da zona (docs/specs/zoneamento/dados.md, ZON-DAD-007 e 026;
docs/specs/zoneamento/atualizacao.md, ZON-ATU-051 a 053, 056, 057 e 070).

Este módulo não importa model: os models o importam para declarar o serviço.
"""

import hashlib
import html
import re

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from cmj.zoneamento.services.s_fila import FilaDoZoneamento
from cmj.zoneamento.services.s_registros import ServicoDeRegistroDoZoneamento
from cmj.zoneamento.services.s_trava import TravaDoMapa


class ServicoDoDesenho(ServicoDeRegistroDoZoneamento):
    """Publica um desenho, guarda a conferência de uma pessoa e diz se o texto da lei mudou
    depois dele."""

    MAXIMO_DA_OBSERVACAO = 1000
    CONFERENCIA = (
        "conferencia",
        "observacao",
        "impressao_conferida",
        "conferido_por",
        "conferido_em",
        "anotado_em",
    )
    OCUPADO = "O mapa está sendo atualizado agora. Espere um instante e guarde de novo."
    VENCIDA = (
        "O desenho, o texto da lei ou a conferência desta zona mudou depois que a página foi "
        "aberta. Veja abaixo o que há agora e guarde de novo."
    )

    def __init__(self, trava=None, fila=None, leitor=None):
        self.trava = trava or TravaDoMapa()
        self.fila = fila or FilaDoZoneamento()
        self._leitor = leitor

    @property
    def leitor(self):
        if self._leitor is None:
            from cmj.zoneamento.services.s_lei import LeitorDaLei

            self._leitor = LeitorDaLei.from_settings()
        return self._leitor

    # --- no mapa

    def publicado(self, zona):
        return zona.desenhos.filter(situacao=self.model.Situacao.PUBLICADO).first()

    def publicar(self, desenho):
        """Grava o desenho como publicado e o anterior como substituído, na mesma
        transação."""
        situacao = self.model.Situacao
        with transaction.atomic():
            # trava a zona: duas publicações ao mesmo tempo saem uma depois da outra
            type(desenho.zona).objects.select_for_update().get(pk=desenho.zona_id)
            desenho.zona.desenhos.filter(situacao=situacao.PUBLICADO).exclude(
                pk=desenho.pk
            ).update(situacao=situacao.SUBSTITUIDO)
            desenho.situacao = situacao.PUBLICADO
            desenho.publicado_em = timezone.now()
            desenho.save()
        return desenho

    def retirar(self, desenho):
        """Tira o desenho do mapa sem pôr outro no lugar (ZON-ATU-048)."""
        desenho.situacao = self.model.Situacao.SUBSTITUIDO
        desenho.save(update_fields=["situacao", "modificado_em"])
        return desenho

    @classmethod
    def desatualizado(cls, desenho, texto):
        """O texto vigente já não é o do desenho, nem o que alguém conferiu
        (ZON-DAD-026)."""
        return desenho.impressao_valida != texto.impressao_digital

    # --- conferência

    def retrato(self, desenho, texto):
        """Resume o que a página mostra: se algo mudar depois, o retrato é outro
        (ZON-ATU-053)."""
        visto = (
            desenho.pk,
            texto.impressao_digital,
            texto.trechos,
            texto.avisos,
            desenho.conferencia,
            desenho.observacao,
            desenho.conferido_em,
        )
        return hashlib.sha256(repr(visto).encode()).hexdigest()[:32]

    def conferir(self, usuario, zona, conferencia, observacao, retrato):
        """Guarda o que a pessoa concluiu ao comparar o desenho com o texto de hoje."""
        self.exigir(usuario, "change")
        observacao = self.como_fica(observacao)
        with transaction.atomic():
            if not self.trava.tentar(self.trava.NA_TELA):
                raise ValidationError(self.OCUPADO, code="ocupado")
            desenho = self.publicado(zona)
            if desenho is None:
                raise ValidationError(
                    "Esta zona não tem desenho no mapa: não há o que conferir."
                )
            # o trecho da lei pode ter mudado enquanto se esperava a vez
            zona.refresh_from_db()
            texto = self.leitor.da_zona(zona)
            if retrato != self.retrato(desenho, texto):
                if self.ja_guardada(usuario, desenho, texto, conferencia, observacao):
                    # o segundo clique no mesmo botão
                    return desenho
                raise ValidationError(self.VENCIDA)
            self.recusar(desenho, texto, conferencia, observacao)
            desfaz = conferencia == self.model.Conferencia.EM_CONFERENCIA
            desenho.conferencia = conferencia
            desenho.observacao = observacao
            desenho.impressao_conferida = "" if desfaz else texto.impressao_digital
            desenho.conferido_por = None if desfaz else usuario
            desenho.anotado_em = timezone.now()
            desenho.conferido_em = None if desfaz else desenho.anotado_em
            desenho.save(update_fields=[*self.CONFERENCIA, "modificado_em"])
            # a lei pode ter mudado a ordem em que as zonas pintam
            self.fila.pintar()
        return desenho

    @classmethod
    def como_fica(cls, observacao):
        """O texto como vai ser gravado: é ele que se confere e compara. A gravação tira o
        que parece marca de HTML, e “<da Rua 5” sumiria; com o espaço, ele fica."""
        texto = observacao.replace("\0", "")
        while (sem_codigo := html.unescape(texto)) != texto:
            texto = sem_codigo
        return " ".join(re.sub(r"<(?=\S)", "< ", texto).split())

    def ja_guardada(self, usuario, desenho, texto, conferencia, observacao):
        """O pedido repete o que esta pessoa já guardou neste desenho, com o texto de hoje.
        Deixar em conferência não tem autor: basta o desenho já estar assim."""
        if (desenho.conferencia, desenho.observacao) != (conferencia, observacao):
            return False
        if desenho.anotado_em is None or desenho.anotado_em < desenho.publicado_em:
            # herdado do desenho anterior: ninguém disse isto deste contorno
            return False
        if conferencia == self.model.Conferencia.EM_CONFERENCIA:
            return True
        return (
            desenho.conferido_por_id == usuario.pk
            and desenho.impressao_conferida == texto.impressao_digital
        )

    def recusar(self, desenho, texto, conferencia, observacao):
        c = self.model.Conferencia
        erros = {}
        if conferencia not in c.values:
            erros["conferencia"] = "Escolha a situação da zona."
        elif conferencia == c.CONFERIDA and texto.avisos:
            # não há texto com que conferir (ZON-ATU-057)
            erros["conferencia"] = (
                "Esta zona não pode ser dada como conferida: "
                f"{texto.avisos[0][0].lower()}{texto.avisos[0][1:]}"
            )
        if len(observacao) > self.MAXIMO_DA_OBSERVACAO:
            erros["observacao"] = (
                f"Escreva até {self.MAXIMO_DA_OBSERVACAO} letras na observação."
            )
        elif conferencia == c.DIVERGENTE:
            ja_dizia = (
                observacao == desenho.observacao
                and desenho.conferencia == c.DIVERGENTE
                and not self.desatualizado(desenho, texto)
            )
            if not observacao or (observacao == desenho.observacao and not ja_dizia):
                erros["observacao"] = (
                    "Diga na observação no que o desenho difere do texto de hoje."
                )
        if erros:
            raise ValidationError(erros)

    def que_podem_voltar(self, zona):
        """O desenho que está no mapa e os que a volta de uma publicação traria."""
        from django.apps import apps

        trocas = apps.get_model("zoneamento", "TrocaDeDesenho").objects.filter(
            zona=zona, publicacao__desfeita_em=None
        )
        return zona.desenhos.filter(
            Q(situacao=self.model.Situacao.PUBLICADO)
            | Q(pk__in=trocas.exclude(anterior=None).values("anterior"))
        )

    def trocar_de_texto(self, antes, depois):
        """A zona passou a outro trecho da lei, ou a outra citação dentro dele. Se o que se lê
        mudou, ninguém conferiu o desenho com isso, e a lei não mudou: mudou o vínculo. O
        desenho que já devia conferência a uma lei nova continua a dever (ZON-ATU-070).
        """
        velho, novo = self.leitor.da_zona(antes), self.leitor.da_zona(depois)
        if (velho.impressao_digital, velho.trechos, velho.avisos) == (
            novo.impressao_digital,
            novo.trechos,
            novo.avisos,
        ):
            return
        for desenho in self.que_podem_voltar(depois):
            if not self.desatualizado(desenho, velho):
                desenho.impressao_digital = novo.impressao_digital
            desenho.impressao_conferida = ""
            desenho.conferencia = self.model.Conferencia.EM_CONFERENCIA
            desenho.conferido_por = desenho.conferido_em = None
            desenho.anotado_em = timezone.now()
            desenho.save(
                update_fields=[*self.CONFERENCIA, "impressao_digital", "modificado_em"]
            )

    def levar_conferencia(self, origem, destino):
        """O mesmo contorno em outro registro continua com a conferência feita."""
        for campo in (*self.CONFERENCIA, "impressao_digital"):
            setattr(destino, campo, getattr(origem, campo))

    def herdar_conferencia(self, novo, anterior):
        """O que passa para um desenho de contorno diferente: a observação e a divergência
        seguem, e a conferida volta a faltar conferir (ZON-ATU-049 e 056)."""
        c = self.model.Conferencia
        novo.observacao = anterior.observacao
        novo.anotado_em = anterior.anotado_em
        if anterior.conferencia == c.DIVERGENTE:
            novo.impressao_digital = anterior.impressao_digital
            for campo in self.CONFERENCIA:
                setattr(novo, campo, getattr(anterior, campo))
        else:
            novo.impressao_digital = anterior.impressao_valida
            novo.conferencia = c.EM_CONFERENCIA
