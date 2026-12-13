"""Capa do portal no v8: as sessões da quinzena (docs/specs/cms/capa-sessoes.md)."""

import re
from dataclasses import fields
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from unittest import mock

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.cache import caches
from django.core.cache.backends.dummy import DummyCache
from django.db import connection
from django.template.loader import render_to_string
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from model_bakery import baker

from cmj.cms.conferencia.capa import ConferidorDaCapa
from cmj.cms.conferencia.conferencia import ResultadoDaConferencia
from cmj.cms.services.s_acesso_rapido import BlocoDeAcessoRapido
from cmj.cms.services.s_capa import BlocoDeDestaquesPrincipais, BlocosDaCapa
from cmj.cms.services.s_capa_sessoes import (
    BlocoDeSessoes,
    QuinzenasDoDia,
    SessaoDaCapa,
    SessoesDaQuinzena,
    SituacaoDaSessao,
    TextoDoPeriodo,
)
from cmj.cms.tests.test_capa import abrir, ligada, miolo  # noqa: F401
from cmj.cms.tests.test_parlamentar import leitor  # noqa: F401
from cmj.cms.tests.varredura import VarreduraDoCodigo
from cmj.core.templatetags.common_cmj_tags import sessaoplenaria_quinzena
from sapl.comissoes.models import Comissao
from sapl.parlamentares.models import Legislatura, SessaoLegislativa
from sapl.sessao.models import SessaoPlenaria, TipoSessaoPlenaria

pytestmark = pytest.mark.django_db

RAIZ = Path(__file__).resolve().parents[3]
CSS = RAIZ / "_frontend/v8/src/css/temas/oficial/elementos.css"
MODULO = "cmj/cms/services/s_capa_sessoes.py"
PARCIAL = "v8/partials/cms/capa/sessoes.html"
NUMERACAO = TipoSessaoPlenaria.TIPO_NUMERACAO_CHOICES


def relogio(dia):
    """Um relógio parado ao meio-dia do dia, no fuso do portal."""
    momento = timezone.make_aware(datetime.combine(dia, time(12)))
    return lambda: momento


def escolha(dia, **opcoes):
    return SessoesDaQuinzena(relogio=relogio(dia), **opcoes).escolher()[1]


def do_dia(dia):
    return [registro.pk for registro in escolha(dia)]


def do_portal_atual(dia):
    with mock.patch(
        "cmj.core.templatetags.common_cmj_tags.timezone.localdate", return_value=dia
    ):
        return [sessao.pk for sessao in sessaoplenaria_quinzena(0)]


def pks(*registros):
    return [registro.pk for registro in registros]


class Plenario:
    """O cadastro de sessões: as legislaturas de 2021 em diante, até a que contém o ano de
    hoje, uma sessão legislativa por ano, de 2024 ao último ano delas, os tipos de hoje e
    uma comissão. Cada sessão nova tem o número seguinte do tipo e, sem pedido, a pauta
    publicada e foi realizada."""

    def __init__(self):
        self.anterior = Legislatura.objects.create(
            numero=20,
            data_inicio=date(2021, 1, 1),
            data_fim=date(2024, 12, 31),
            data_eleicao=date(2020, 11, 15),
        )
        self.legislatura = Legislatura.objects.create(
            numero=21,
            data_inicio=date(2025, 1, 1),
            data_fim=date(2028, 12, 31),
            data_eleicao=date(2024, 10, 6),
        )
        self.legislaturas = [self.anterior, self.legislatura]
        # os testes que usam a data real precisam da legislatura e da sessão legislativa
        # do ano de hoje
        while self.legislaturas[-1].data_fim.year < timezone.localdate().year:
            ultima = self.legislaturas[-1]
            ano = ultima.data_fim.year + 1
            self.legislaturas.append(
                Legislatura.objects.create(
                    numero=ultima.numero + 1,
                    data_inicio=date(ano, 1, 1),
                    data_fim=date(ano + 3, 12, 31),
                    data_eleicao=date(ano - 1, 10, 6),
                )
            )
        self.sessoes_legislativas = {}
        for ano in range(2024, self.legislaturas[-1].data_fim.year + 1):
            legislatura = self.legislatura_de(ano)
            self.sessoes_legislativas[ano] = SessaoLegislativa.objects.create(
                legislatura=legislatura,
                numero=ano - legislatura.data_inicio.year + 1,
                tipo="O",
                data_inicio=date(ano, 1, 1),
                data_fim=date(ano, 12, 31),
            )
        geral = TipoSessaoPlenaria
        self.ordinaria = self.tipo(
            "Sessão Ordinária", NUMERACAO.quizenal, geral.TIPOGERAL_SESSAO
        )
        self.extraordinaria = self.tipo(
            "Sessão Extraordinária",
            NUMERACAO.sessao_legislativa,
            geral.TIPOGERAL_SESSAO,
        )
        self.especial = self.tipo(
            "Sessão Especial", NUMERACAO.unica, geral.TIPOGERAL_SESSAO
        )
        self.reuniao = self.tipo(
            "Comissões Temáticas", NUMERACAO.legislatura, geral.TIPOGERAL_REUNIAO
        )
        self.audiencia = self.tipo(
            "Audiência Pública", NUMERACAO.unica, geral.TIPOGERAL_AUDIENCIA
        )
        self.jovem = self.tipo(
            "Sessão Jovem Vereador", NUMERACAO.anual, geral.TIPOGERAL_JOVEM
        )
        self.comissao = baker.make(
            Comissao, nome="Comissão de Constituição, Justiça e Redação", sigla="CCJR"
        )
        self.numeros = {}

    def legislatura_de(self, ano):
        return next(
            legislatura
            for legislatura in self.legislaturas
            if legislatura.data_inicio.year <= ano <= legislatura.data_fim.year
        )

    def tipo(self, nome, numeracao, geral):
        return TipoSessaoPlenaria.objects.create(
            nome=nome, quorum_minimo=1, tipo_numeracao=numeracao, tipogeral=geral
        )

    def sessao(self, dia, tipo=None, hora="08:00", **campos):
        tipo = tipo or self.ordinaria
        self.numeros[tipo.pk] = self.numeros.get(tipo.pk, 0) + 1
        if tipo == self.reuniao:
            campos.setdefault("comissao", self.comissao)
        for marcador in ("pauta_publicada", "iniciada", "finalizada"):
            campos.setdefault(marcador, True)
        return SessaoPlenaria.objects.create(
            tipo=tipo,
            numero=self.numeros[tipo.pk],
            data_inicio=dia,
            hora_inicio=hora,
            legislatura=self.legislatura_de(dia.year),
            sessao_legislativa=self.sessoes_legislativas[dia.year],
            **campos,
        )


class Calendario(Plenario):
    """De outubro de 2025 a fevereiro de 2026, com as situações que a regra trata: a
    reunião e a audiência que sobram depois da última sessão de outubro; a reunião das
    "9:00" no mesmo dia da sessão das "14:42", que o texto ordena depois dela; a reunião
    e a sessão do Jovem Vereador que sobram nos últimos dias de novembro; sessões de 1 a
    15 e de 16 a 20 de dezembro; a virada do ano; a quinzena de janeiro sem sessão; e a
    sessão especial de fevereiro."""

    def __init__(self):
        super().__init__()
        d, s = date, self.sessao
        self.out_7, self.out_9 = s(d(2025, 10, 7)), s(d(2025, 10, 9))
        self.out_21, self.out_23 = s(d(2025, 10, 21)), s(d(2025, 10, 23))
        self.out_24 = s(d(2025, 10, 24), self.reuniao)
        self.out_31 = s(d(2025, 10, 31), self.audiencia)
        self.nov_4, self.nov_6 = s(d(2025, 11, 4)), s(d(2025, 11, 6))
        self.nov_13_reuniao = s(d(2025, 11, 13), self.reuniao, hora="9:00")
        self.nov_13_sessao = s(d(2025, 11, 13), hora="14:42")
        self.nov_18, self.nov_25 = s(d(2025, 11, 18)), s(d(2025, 11, 25))
        self.nov_26 = s(d(2025, 11, 26), self.reuniao)
        self.nov_28 = s(d(2025, 11, 28), self.jovem)
        self.dez_2, self.dez_4 = s(d(2025, 12, 2)), s(d(2025, 12, 4))
        self.dez_9 = s(d(2025, 12, 9), self.extraordinaria)
        self.dez_16 = s(d(2025, 12, 16), self.extraordinaria)
        self.dez_18 = s(d(2025, 12, 18))
        self.dez_19 = s(d(2025, 12, 19), self.reuniao)
        self.jan_14 = s(d(2026, 1, 14), self.audiencia)
        self.fev_3, self.fev_5 = s(d(2026, 2, 3)), s(d(2026, 2, 5))
        self.fev_19 = s(d(2026, 2, 19), self.especial)


@pytest.fixture
def plenario():
    return Plenario()


@pytest.fixture
def calendario():
    return Calendario()


def secao(html):
    capa = miolo(html)
    if 'data-cms="capa-sessoes"' not in capa:
        return ""
    inicio = capa.index('data-cms="capa-sessoes"')
    return capa[inicio : capa.index("</section>", inicio)]


# --- Escolha das sessões -------------------------------------------------------------


@pytest.mark.spec("CMS-CSE-001")
@pytest.mark.spec("CMS-CSE-007")
def test_quinzena_atual_e_seguinte_pelo_dia_de_hoje():
    casos = {
        # dia: (início e fim da atual, início e fim da seguinte)
        date(2026, 3, 10): ((3, 1), (3, 15), (3, 16), (3, 31)),
        date(2026, 3, 15): ((3, 1), (3, 15), (3, 16), (3, 31)),
        date(2026, 3, 16): ((3, 16), (3, 31), (4, 1), (4, 15)),
        date(2026, 4, 20): ((4, 16), (4, 30), (5, 1), (5, 15)),
        date(2026, 2, 20): ((2, 16), (2, 28), (3, 1), (3, 15)),
        date(2024, 2, 20): ((2, 16), (2, 29), (3, 1), (3, 15)),
        # de 1 a 15 de dezembro a atual vai até o dia 31; a seguinte nunca se estende
        date(2026, 12, 5): ((12, 1), (12, 31), (12, 16), (12, 31)),
        date(2026, 12, 20): ((12, 16), (12, 31), (1, 1), (1, 15)),
        date(2026, 11, 20): ((11, 16), (11, 30), (12, 1), (12, 15)),
    }
    for dia, esperado in casos.items():
        quinzenas = QuinzenasDoDia.de(dia)
        assert quinzenas.hoje == dia
        datas = (
            quinzenas.inicio_atual,
            quinzenas.fim_atual,
            quinzenas.inicio_seguinte,
            quinzenas.fim_seguinte,
        )
        assert [(data.month, data.day) for data in datas] == list(esperado), dia
    assert QuinzenasDoDia.de(date(2026, 12, 20)).fim_seguinte == date(2027, 1, 15)
    # a janela de leitura nunca passa de 31 dias
    dia, maior = date(2024, 1, 1), 0
    while dia <= date(2027, 12, 31):
        inicio, fim = QuinzenasDoDia.de(dia).janela
        maior = max(maior, (fim - inicio).days + 1)
        dia += timedelta(days=1)
    assert maior == 31


@pytest.mark.spec("CMS-CSE-001")
def test_dia_de_hoje_e_a_data_local_do_portal(calendario):
    c = calendario
    # 1h do dia 10 em UTC ainda é o dia 9, às 22h, no fuso do portal: a quinzena atual
    # até a última sessão, a do dia 9
    noite = SessoesDaQuinzena(relogio=lambda: datetime(2025, 10, 10, 1, tzinfo=UTC))
    hoje, registros = noite.escolher()
    assert hoje == date(2025, 10, 9)
    assert [registro.pk for registro in registros] == pks(c.out_9, c.out_7)
    # 3h do dia 10 em UTC é a meia-noite do dia 10: passou da última sessão
    virada = SessoesDaQuinzena(relogio=lambda: datetime(2025, 10, 10, 3, tzinfo=UTC))
    hoje, registros = virada.escolher()
    assert hoje == date(2025, 10, 10)
    assert [registro.pk for registro in registros] == pks(
        c.out_31, c.out_24, c.out_23, c.out_21
    )


@pytest.mark.spec("CMS-CSE-002")
@pytest.mark.spec("CMS-CSE-003")
def test_fim_da_quinzena_e_o_dia_da_ultima_sessao(calendario):
    c = calendario
    # até o dia da última sessão, a quinzena atual até ela, de qualquer tipo
    assert do_dia(date(2025, 10, 1)) == pks(c.out_9, c.out_7)
    assert do_dia(date(2025, 10, 9)) == pks(c.out_9, c.out_7)
    assert do_dia(date(2025, 10, 16)) == pks(c.out_23, c.out_21)
    # a reunião depois da última sessão não move o fim
    assert do_dia(date(2025, 10, 23)) == pks(c.out_23, c.out_21)
    # de 1 a 15 de dezembro, a quinzena vai até a última sessão de dezembro
    dezembro = pks(c.dez_18, c.dez_16, c.dez_9, c.dez_4, c.dez_2)
    assert do_dia(date(2025, 12, 1)) == dezembro
    assert do_dia(date(2025, 12, 15)) == dezembro
    assert do_dia(date(2025, 12, 17)) == pks(c.dez_18, c.dez_16)
    # a quinzena sem sessão vai até o último dia dela
    assert do_dia(date(2026, 1, 10)) == pks(c.jan_14)
    assert do_dia(date(2026, 1, 20)) == []
    # a sessão especial também é do tipo geral "Sessão"
    assert do_dia(date(2026, 2, 19)) == pks(c.fev_19)


@pytest.mark.spec("CMS-CSE-004")
def test_depois_da_ultima_sessao_a_quinzena_seguinte_com_o_que_sobrou(calendario):
    c = calendario
    # a seguinte inteira e as que vieram depois da última sessão da atual
    assert do_dia(date(2025, 10, 24)) == pks(
        c.nov_13_reuniao, c.nov_13_sessao, c.nov_6, c.nov_4, c.out_31, c.out_24
    )
    # a seguinte sem nada que sobrou começa no primeiro dia dela
    assert do_dia(date(2025, 10, 10)) == pks(c.out_31, c.out_24, c.out_23, c.out_21)
    assert do_dia(date(2026, 2, 10)) == pks(c.fev_19)
    assert do_dia(date(2026, 2, 20)) == []
    # vinda de novembro, a seguinte vai de 1 a 15 de dezembro, sem se estender
    assert do_dia(date(2025, 11, 27)) == pks(
        c.dez_9, c.dez_4, c.dez_2, c.nov_28, c.nov_26
    )
    # a virada do ano
    assert do_dia(date(2025, 12, 31)) == pks(c.jan_14, c.dez_19)
    # a reunião das "9:00" vem depois da sessão das "14:42" na ordem do texto: sobra, e
    # a lista começa no dia dela, inteiro, com a sessão do mesmo dia
    assert do_dia(date(2025, 11, 14)) == pks(
        c.nov_28, c.nov_26, c.nov_25, c.nov_18, c.nov_13_reuniao, c.nov_13_sessao
    )


@pytest.mark.spec("CMS-CSE-005")
def test_ordem_pela_hora_como_texto_e_teto_de_doze(plenario):
    dia = date(2026, 3, 10)
    sessao = plenario.sessao(dia, hora="14:42")
    reuniao = plenario.sessao(dia, plenario.reuniao, hora="9:00")
    empate = plenario.sessao(dia, plenario.audiencia, hora="14:42")
    # "9:00" conta como posterior a "14:42"; no empate, o id maior primeiro
    assert do_dia(dia) == pks(reuniao, empate, sessao)
    # passando de 12, ficam de fora os mais antigos
    antigas = [plenario.sessao(date(2026, 3, n)) for n in range(1, 11)]
    assert (
        do_dia(date(2026, 3, 1))
        == pks(reuniao, empate, sessao) + pks(*reversed(antigas))[:9]
    )
    assert len(escolha(date(2026, 3, 1))) == 12
    assert len(escolha(date(2026, 3, 1), teto=3)) == 3


@pytest.mark.spec("CMS-CSE-006")
def test_sem_registro_o_bloco_nao_aparece(plenario, abrir, ligada):
    assert not BlocoDeSessoes().dados(AnonymousUser())
    assert 'data-cms="capa-sessoes"' not in miolo(abrir().content.decode())
    plenario.sessao(timezone.localdate())
    assert BlocoDeSessoes().dados(AnonymousUser())
    assert 'data-cms="capa-sessoes"' in miolo(abrir().content.decode())


@pytest.mark.spec("CMS-CSE-007")
@pytest.mark.spec("CMS-CSE-044")
def test_le_o_cadastro_a_cada_pedido_sem_copia_nem_cache(calendario):
    dia = date(2025, 12, 5)
    with CaptureQueriesContext(connection) as capturadas:
        antes = do_dia(dia)
    (sql,) = [consulta["sql"] for consulta in capturadas.captured_queries]
    # a janela das duas quinzenas: de 1 a 31 de dezembro
    assert "BETWEEN '2025-12-01'::date AND '2025-12-31'::date" in sql
    # a mudança no cadastro aparece no pedido seguinte
    SessaoPlenaria.objects.filter(pk=calendario.dez_18.pk).delete()
    assert do_dia(dia) == [pk for pk in antes if pk != calendario.dez_18.pk]
    varredura = VarreduraDoCodigo.do_arquivo(MODULO)
    assert not varredura.importa("django.core.cache")
    assert not varredura.importa("cmj.core.templatetags")
    assert not varredura.importa("cmj.cms.models")


@pytest.mark.spec("CMS-CSE-008")
@pytest.mark.spec("CMS-CSE-040")
def test_mesma_lista_para_qualquer_pessoa(
    plenario, abrir, ligada, leitor, django_user_model
):
    hoje = timezone.localdate()
    plenario.sessao(hoje, pauta_publicada=False, iniciada=False, finalizada=False)
    plenario.sessao(hoje, plenario.reuniao, hora="07:30")
    sem_vinculo = django_user_model.objects.create_user(
        email="sem@cms.teste", password="x"
    )
    blocos = [
        secao(abrir(usuario=usuario).content.decode())
        for usuario in (None, sem_vinculo, leitor, abrir.superusuario)
    ]
    assert blocos[0] and blocos.count(blocos[0]) == 4
    assert blocos[0].count('data-cms="cartao-de-sessao"') == 2
    # só o resumo: nem a tela de detalhe do cadastro, nem pauta, ata ou PDF
    enderecos = re.findall(r'href="([^"]+)"', blocos[0])
    assert len(enderecos) == 2
    assert all(re.fullmatch(r"/sessao/\d+/resumo", e) for e in enderecos)


# --- Bloco na capa -------------------------------------------------------------------


@pytest.mark.spec("CMS-CSE-010")
def test_bloco_logo_depois_dos_destaques(plenario, abrir, ligada):
    nomes = [bloco.NOME for bloco in BlocosDaCapa.padrao().blocos]
    destaques = nomes.index(BlocoDeDestaquesPrincipais.NOME)
    assert nomes[destaques + 1] == BlocoDeSessoes.NOME
    assert nomes.index(BlocoDeAcessoRapido.NOME) < destaques
    plenario.sessao(timezone.localdate())
    capa = miolo(abrir().content.decode())
    assert '<h2 id="cms-capa-sessoes">Sessões em Destaque</h2>' in capa
    assert 'aria-labelledby="cms-capa-sessoes"' in capa


@pytest.mark.spec("CMS-CSE-011")
@pytest.mark.spec("CMS-CSE-043")
def test_cartao_com_nome_abertura_tipo_e_periodos(plenario):
    dia = date(2025, 12, 5)
    elaboracao = plenario.sessao(
        dia, pauta_publicada=False, iniciada=False, finalizada=False
    )
    reuniao = plenario.sessao(dia, plenario.reuniao, hora="9:00")
    fora = plenario.sessao(dia, plenario.audiencia, hora="14")
    dados = BlocoDeSessoes(SessoesDaQuinzena(relogio=relogio(dia))).dados(None)
    html = render_to_string(PARCIAL, {"dados": dados})
    # o nome curto do cadastro é o título, que leva ao resumo, também o de pauta em
    # elaboração (D5)
    assert (
        f'<h3><a href="/sessao/{elaboracao.pk}/resumo">1ª Sessão Ordinária da 1ª '
        "Quinzena do mês de Dezembro de 2025</a></h3>"
    ) in html
    assert (
        f'<h3><a href="/sessao/{reuniao.pk}/resumo">1ª Reunião da Comissão de '
        "Constituição, Justiça e Redação</a></h3>"
    ) in html
    assert f'<a href="/sessao/{fora.pk}/resumo">1ª Audiência Pública</a>' in html
    # a data por extenso com o dia da semana e a hora como foi cadastrada; o datetime
    # só leva a hora no formato hh:mm
    assert (
        '<time datetime="2025-12-05T08:00">Sexta-feira, 5 de Dezembro de 2025 às '
        "08:00</time>"
    ) in html
    assert (
        '<time datetime="2025-12-05">Sexta-feira, 5 de Dezembro de 2025 às 9:00</time>'
        in html
    )
    assert (
        '<time datetime="2025-12-05">Sexta-feira, 5 de Dezembro de 2025 às 14</time>'
        in html
    )
    assert "<dt>Tipo</dt><dd>Comissões Temáticas</dd>" in html
    assert "<dt>Legislatura</dt><dd>21ª (2025 - 2028) (Atual)</dd>" in html
    assert "<dt>Sessão Legislativa</dt><dd>1º (2025 - 2025) (Atual)</dd>" in html
    assert html.count('data-cms="cartao-de-sessao"') == 3
    # o tipo e o nome que chegam com marcação saem com escape
    TipoSessaoPlenaria.objects.filter(pk=plenario.audiencia.pk).update(
        nome="<b>Audiência</b>"
    )
    dados = BlocoDeSessoes(SessoesDaQuinzena(relogio=relogio(dia))).dados(None)
    html = render_to_string(PARCIAL, {"dados": dados})
    assert "&lt;b&gt;Audiência&lt;/b&gt;" in html and "<b>" not in html
    assert "|safe" not in (RAIZ / "_templates/v8" / PARCIAL).read_text()
    assert VarreduraDoCodigo.do_arquivo(MODULO).marcas_de_seguro == []


@pytest.mark.spec("CMS-CSE-011")
def test_marca_de_atual_pelo_relogio_da_escolha(plenario):
    dia = date(2024, 12, 3)
    plenario.sessao(dia)
    (sessao,) = (
        BlocoDeSessoes(SessoesDaQuinzena(relogio=relogio(dia))).dados(None).sessoes
    )
    # pelo relógio de 2024, e não pelo do processo
    assert sessao.legislatura == "20ª (2021 - 2024) (Atual)"
    assert sessao.sessao_legislativa == "4º (2024 - 2024) (Atual)"
    # pelo dia de hoje da escolha, e não pela data da sessão: em 31 de dezembro de 2024,
    # a sessão de 2025 sai sem a marca, e a reunião que sobrou de 2024, com ela
    plenario.sessao(date(2024, 12, 17))
    sobra = plenario.sessao(date(2024, 12, 30), plenario.reuniao)
    nova = plenario.sessao(date(2025, 1, 2))
    virada = SessoesDaQuinzena(relogio=relogio(date(2024, 12, 31)))
    assert [registro.pk for registro in virada.escolher()[1]] == pks(nova, sobra)
    textos = [
        (sessao.legislatura, sessao.sessao_legislativa)
        for sessao in BlocoDeSessoes(virada).dados(None).sessoes
    ]
    assert textos == [
        ("21ª (2025 - 2028)", "1º (2025 - 2025)"),
        ("20ª (2021 - 2024) (Atual)", "4º (2024 - 2024) (Atual)"),
    ]
    texto = TextoDoPeriodo.da_legislatura(plenario.anterior, date(2025, 1, 1))
    assert str(texto) == "20ª (2021 - 2024)"
    assert (
        str(TextoDoPeriodo.da_legislatura(plenario.legislatura, date(2028, 12, 31)))
        == "21ª (2025 - 2028) (Atual)"
    )
    assert SessaoDaCapa.momento_de(dia, "23:59") == "2024-12-03T23:59"
    for hora in ("24:00", "9:00", "14", "14;06", "12:60", " 12:00", ""):
        assert SessaoDaCapa.momento_de(dia, hora) == "2024-12-03", hora


@pytest.mark.spec("CMS-CSE-012")
def test_situacao_em_texto_pelos_marcadores(plenario):
    casos = [
        # pauta publicada, iniciada, finalizada: textos
        ((False, True, True), ("Pauta em elaboração",)),
        ((None, None, None), ("Pauta em elaboração",)),
        ((True, False, False), ("Pauta publicada",)),
        ((True, None, None), ("Pauta publicada",)),
        ((True, True, False), ("Pauta publicada", "Sessão em andamento")),
        ((True, True, None), ("Pauta publicada", "Sessão em andamento")),
        ((True, True, True), ("Pauta publicada", "Sessão realizada")),
        ((True, False, True), ("Pauta publicada", "Sessão cancelada")),
        ((True, None, True), ("Pauta publicada", "Sessão cancelada")),
    ]
    for marcadores, textos in casos:
        assert SituacaoDaSessao(*marcadores, "Sessão").textos == textos, marcadores
    dia = date(2026, 3, 3)
    plenario.sessao(dia, plenario.reuniao, iniciada=True, finalizada=False)
    dados = BlocoDeSessoes(SessoesDaQuinzena(relogio=relogio(dia))).dados(None)
    assert dados.sessoes[0].situacao == ("Pauta publicada", "Reunião em andamento")
    html = render_to_string(PARCIAL, {"dados": dados})
    assert (
        '<p data-cms="situacao-da-sessao"><span>Pauta publicada</span> '
        "<span>Reunião em andamento</span></p>"
    ) in html


@pytest.mark.spec("CMS-CSE-013")
def test_cartoes_lado_a_lado_sem_consulta_de_midia_nem_rolagem():
    css = CSS.read_text()
    inicio = css.index('[data-cms="cartoes-de-sessao"]:not([class]) {')
    regra = css[inicio : css.index("}", inicio)]
    assert "repeat(auto-fill, minmax(min(100%, 18rem), 1fr))" in regra
    trecho = css[inicio : css.index('[data-cms="credito"]', inicio)]
    assert "@media" not in trecho
    assert "overflow" not in trecho and "max-height" not in trecho
    # na largura toda: nenhuma regra tira o bloco da coluna inteira da grade
    assert 'data-cms="capa-sessoes"' not in css


@pytest.mark.spec("CMS-CSE-014")
def test_reuniao_sem_comissao_sai_com_numero_e_tipo(plenario, abrir, ligada):
    hoje = timezone.localdate()
    sem = plenario.sessao(hoje, plenario.reuniao, comissao=None)
    plenario.sessao(hoje)
    (cartao,) = [
        sessao
        for sessao in BlocoDeSessoes().dados(AnonymousUser()).sessoes
        if sessao.url == f"/sessao/{sem.pk}/resumo"
    ]
    assert cartao.nome == "1ª Comissões Temáticas"
    html = secao(abrir().content.decode())
    assert html.count('data-cms="cartao-de-sessao"') == 2
    assert f'<a href="/sessao/{sem.pk}/resumo">1ª Comissões Temáticas</a>' in html


# --- Segurança -----------------------------------------------------------------------


@pytest.mark.spec("CMS-CSE-041")
def test_le_do_cadastro_so_os_campos_do_bloco(plenario):
    assert [campo.name for campo in fields(SessaoDaCapa)] == [
        "nome",
        "url",
        "data",
        "hora",
        "momento",
        "tipo",
        "legislatura",
        "sessao_legislativa",
        "situacao",
    ]
    plenario.sessao(
        date(2026, 3, 3),
        plenario.reuniao,
        titulo="Título próprio",
        url_video="https://video.exemplo.invalid/1",
        metadata={"segredo": 1},
    )
    with CaptureQueriesContext(connection) as capturadas:
        (registro,) = escolha(date(2026, 3, 3))
        BlocoDeSessoes().prontas(date(2026, 3, 3), [registro])
    (sql,) = [consulta["sql"] for consulta in capturadas.captured_queries]
    colunas = set(re.findall(r'"(\w+)"\."(\w+)"', sql.split(" FROM ")[0]))
    assert colunas == {
        ("sessao_sessaoplenaria", campo)
        for campo in (
            "id",
            "tipo_id",
            "sessao_legislativa_id",
            "legislatura_id",
            "comissao_id",
            "numero",
            "data_inicio",
            "hora_inicio",
            "pauta_publicada",
            "iniciada",
            "finalizada",
        )
    } | {
        ("sessao_tiposessaoplenaria", "id"),
        ("sessao_tiposessaoplenaria", "nome"),
        ("sessao_tiposessaoplenaria", "tipogeral"),
        ("sessao_tiposessaoplenaria", "tipo_numeracao"),
        ("comissoes_comissao", "id"),
        ("comissoes_comissao", "nome"),
        ("parlamentares_legislatura", "id"),
        ("parlamentares_legislatura", "numero"),
        ("parlamentares_legislatura", "data_inicio"),
        ("parlamentares_legislatura", "data_fim"),
        ("parlamentares_sessaolegislativa", "id"),
        ("parlamentares_sessaolegislativa", "numero"),
        ("parlamentares_sessaolegislativa", "data_inicio"),
        ("parlamentares_sessaolegislativa", "data_fim"),
    }


@pytest.mark.spec("CMS-CSE-042")
@pytest.mark.spec("CMS-CSE-044")
def test_bloco_ignora_parametros_e_nao_leva_a_arquivo(plenario, abrir, ligada):
    hoje = timezone.localdate()
    sessao = plenario.sessao(hoje, url_audio="https://audio.exemplo.invalid/1.mp3")
    # o arquivo gravado direto no banco, sem passar pelo armazenamento
    SessaoPlenaria.objects.filter(pk=sessao.pk).update(
        upload_pauta="sapl/sessao/1/pauta/pauta.pdf"
    )
    sem = secao(abrir().content.decode())
    com = secao(abrir("?data=2020-01-01&teto=99&sessao=1").content.decode())
    assert sem and sem == com
    for reservado in ("pauta.pdf", "audio.exemplo", "/media/", "/ata", "/pauta"):
        assert reservado not in sem
    assert "private" in abrir()["Cache-Control"]
    varredura = VarreduraDoCodigo.do_arquivo(MODULO)
    assert varredura.funcoes_com_requisicao == []


@pytest.mark.spec("CMS-CSE-045")
def test_uma_consulta_com_um_ou_doze_registros(plenario):
    dia = date(2026, 3, 10)
    plenario.sessao(dia, plenario.reuniao)

    def consultas():
        with CaptureQueriesContext(connection) as capturadas:
            dados = BlocoDeSessoes(SessoesDaQuinzena(relogio=relogio(dia))).dados(None)
        return len(dados.sessoes), len(capturadas)

    um, n_um = consultas()
    for n in range(1, 13):
        plenario.sessao(date(2026, 3, n), plenario.reuniao if n % 3 else None)
    doze, n_doze = consultas()
    assert (um, doze) == (1, 12)
    assert n_um == n_doze == 1
    varredura = VarreduraDoCodigo.do_arquivo(MODULO)
    for cliente in ("requests", "urllib.request", "httpx", "django.conf"):
        assert not varredura.importa(cliente)


# --- Conferência ---------------------------------------------------------------------


@pytest.mark.spec("CMS-CSE-021")
def test_mesma_escolha_do_filtro_do_portal_atual_dia_a_dia(calendario):
    # o cache dos testes é o nulo: o filtro calcula a lista a cada chamada
    assert isinstance(caches["default"], DummyCache)
    dia, dias, com_lista = date(2025, 10, 1), 0, 0
    while dia <= date(2026, 2, 28):
        atual = do_portal_atual(dia)
        assert do_dia(dia) == atual, dia
        dias += 1
        com_lista += bool(atual)
        dia += timedelta(days=1)
    assert dias == 151 and com_lista > 100


@pytest.mark.spec("CMS-CSE-020")
def test_conferencia_compara_com_o_filtro_e_a_tela(plenario, abrir, ligada):
    class Coletor:
        def pedir(self, endereco, v8):
            return abrir(endereco)

    class OrdemTrocada(BlocoDeSessoes):
        """O bloco com os registros em outra ordem: a tela mostra a do cadastro."""

        def prontas(self, hoje, registros):
            return super().prontas(hoje, list(reversed(registros)))

    def invertida_do_portal_atual(limite):
        return list(reversed(list(sessaoplenaria_quinzena(limite))))

    hoje = timezone.localdate()
    plenario.sessao(hoje)
    plenario.sessao(hoje, plenario.reuniao, hora="07:30")
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor()).comparar(resultado)
    assert resultado.contagens["capa_sessoes_conferidas"] == 2
    assert resultado.contagens["capa_telas_conferidas"] == 1
    assert resultado.diferencas == []
    # outra lista no portal atual é diferença
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(
        Coletor(), sessoes_do_portal_atual=invertida_do_portal_atual
    ).comparar(resultado)
    assert [d.campo for d in resultado.diferencas] == ["sessoes"]
    # as mesmas listas, com a tela em outra ordem
    resultado = ResultadoDaConferencia()
    ConferidorDaCapa(Coletor(), bloco_de_sessoes=OrdemTrocada()).comparar(resultado)
    assert [d.campo for d in resultado.diferencas] == ["sessoes_na_tela"]
    # o relógio fixo é lido uma vez
    momento = timezone.now()
    relogio_contado = mock.Mock(return_value=momento)
    ConferidorDaCapa(Coletor(), relogio=relogio_contado).comparar(
        ResultadoDaConferencia()
    )
    assert relogio_contado.call_count == 1
