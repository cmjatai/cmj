"""Exportação da prestação de contas da LOA (`/loa/<pk>/prestacaoconta`): a
página de escolha entre o relatório e o XLSX, o endereço antigo `?print=True`
e as quatro abas do XLSX (docs/specs/loa/prestacao-contas-tela.md)."""

import datetime
import re
from decimal import Decimal
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
from django.conf import settings
from django.contrib.messages import get_messages
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from model_bakery import baker as mommy

from cmj.core.tests.test_saida_multiformato import hiperlinks_do_xlsx, ler_xlsx
from cmj.loa.models import (
    EmendaLoa,
    Empenho,
    EmpenhoEmendaAjuste,
    Loa,
    OficioAjusteLoa,
    Orgao,
    RegistroAjusteLoa,
    RegistroAjusteLoaParlamentar,
)
from cmj.loa.services.s_planilhas_prestacaoconta import PlanilhasDaPrestacaoConta
from sapl.materia.models import MateriaLegislativa
from sapl.norma.models import NormaJuridica
from sapl.parlamentares.models import Legislatura

pytestmark = [pytest.mark.django_db]

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TITULO = "Exportar Prestação de Contas das Emendas Impositivas"
ABAS = ["Emendas", "Ofícios de Ajuste", "Registros de Ajuste", "Empenhos"]


# ---------------------------------------------------------------- cenário


@pytest.fixture(autouse=True)
def legislatura_atual(db):
    return Legislatura.objects.create(
        numero=99,
        data_inicio=datetime.date(2025, 1, 1),
        data_fim=datetime.date(2028, 12, 31),
        data_eleicao=datetime.date(2024, 10, 6),
    )


@pytest.fixture
def loa(legislatura_atual):
    """LOA publicada e com norma, sem emenda em elaboração."""
    materia = mommy.make(
        MateriaLegislativa,
        numero=2027,
        ano=2026,
        data_apresentacao=datetime.date(2026, 9, 1),
        em_tramitacao=False,
    )
    mommy.make(NormaJuridica, materia=materia)
    return mommy.make(
        Loa,
        ano=2027,
        publicado=True,
        materia=materia,
    )


@pytest.fixture
def url(loa):
    return f"/loa/{loa.pk}/prestacaoconta"


@pytest.fixture
def usuario(django_user_model):
    return django_user_model.objects.create_user(
        email="comum@test.local", password="testpass123!"
    )


def recaptcha(confirmado=True):
    return mock.patch("cmj.mixins.recaptcha_confirmado", return_value=confirmado)


def nomes_dos_templates(response):
    return [t.name for t in response.templates]


def mensagens(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


def _materia(numero, ano=2027):
    return mommy.make(MateriaLegislativa, numero=numero, ano=ano)


def _ajuste(loa, numero, tipo, fase, partes, emendas=(), ano=None):
    oficio = mommy.make(OficioAjusteLoa, loa=loa)
    # o hook de busca do ajuste lê o M2M antes de haver pk
    ajuste = mommy.prepare(
        RegistroAjusteLoa,
        numero=numero,
        ano=ano or loa.ano,
        tipo=tipo,
        fase=fase,
        oficio_ajuste_loa=oficio,
        unidade=None,
        entidade=None,
        descricao=f"Ajuste {numero}",
    )
    ajuste.save(auto_update_search=False)
    ajuste.emendaloa.add(*emendas)
    for parlamentar, valor in partes:
        RegistroAjusteLoaParlamentar.objects.create(
            registro=ajuste, parlamentar=parlamentar, valor=Decimal(valor)
        )
    return ajuste


def _empenho(loa, codigo, empenhado="100.00", liquidado="80.00", pago="60.00"):
    orgao = Orgao.objects.filter(loa=loa).first() or mommy.make(
        Orgao, loa=loa, codigo="01"
    )
    return mommy.make(
        Empenho,
        orgao=orgao,
        codigo=codigo,
        valor_empenhado=Decimal(empenhado),
        valor_liquidado=Decimal(liquidado),
        valor_pago_bruto=Decimal(pago),
        valor_anulado=Decimal("5.00"),
        _fill_optional=False,
    )


@pytest.fixture
def cenario(loa, parlamentar, parlamentar_b, make_emenda):
    """e1 diversos, aprovada, 1000 (A), matéria, empenho emp1
    e2 saúde, em execução, 600 (A)
    e3 diversos, aprovada, 500 (A), ajuste aj1 (vale zero), empenho emp2
    aj1 diversos, em execução, A 450, da e3, com emp2 também (uma vez só)
    aj2 saúde, impedido, B 70, sem emenda
    """
    m1, m3 = _materia(11), _materia(33)
    e1 = make_emenda(
        tipo=EmendaLoa.DIVERSOS,
        fase=30,
        valor=Decimal("1000.00"),
        parlamentar=parlamentar,
        materia=m1,
    )
    e2 = make_emenda(
        tipo=EmendaLoa.SAUDE,
        fase=60,
        valor=Decimal("600.00"),
        parlamentar=parlamentar,
    )
    e3 = make_emenda(
        tipo=EmendaLoa.DIVERSOS,
        fase=30,
        valor=Decimal("500.00"),
        parlamentar=parlamentar_b,
        materia=m3,
    )
    aj1 = _ajuste(loa, 1, 99, 60, [(parlamentar, "450.00")], emendas=[e3])
    aj2 = _ajuste(loa, 2, 10, 40, [(parlamentar_b, "70.00")])
    emp1 = _empenho(loa, 1001)
    emp2 = _empenho(loa, 1002, "200.00", "150.00", "120.00")
    EmpenhoEmendaAjuste.objects.create(emendaloa=e1, empenho=emp1)
    EmpenhoEmendaAjuste.objects.create(emendaloa=e3, empenho=emp2)
    EmpenhoEmendaAjuste.objects.create(ajuste=aj1, empenho=emp2)
    return {
        "loa": loa,
        "emendas": [e1, e2, e3],
        "ajustes": [aj1, aj2],
        "empenhos": [emp1, emp2],
        "materias": [m1, m3],
    }


def _indice_da_coluna(letras):
    indice = 0
    for letra in letras:
        indice = indice * 26 + ord(letra) - 64
    return indice - 1


def abas_do_xlsx(conteudo):
    """Os nomes das abas e, de cada uma, as linhas como listas de valores
    (número como ``Decimal``, célula vazia como ``""``), na ordem das colunas."""
    nomes, dados = None, {}
    for numero in range(1, 5):
        lido = ler_xlsx(conteudo, numero)
        nomes = lido.abas
        linhas = {}
        for ref, celula in lido.celulas.items():
            coluna = re.match(r"[A-Z]+", ref).group()
            linhas.setdefault(int(ref[len(coluna) :]), {})[
                _indice_da_coluna(coluna)
            ] = celula
        largura = len(linhas[1])
        dados[nomes[numero - 1]] = [
            [
                (
                    ""
                    if i not in l or l[i].valor is None
                    else Decimal(l[i].valor) if l[i].numero else l[i].valor
                )
                for i in range(largura)
            ]
            for _n, l in sorted(linhas.items())
        ]
    return nomes, dados


def baixar(client, url, query="", formato="xlsx"):
    sep = "&" if query else ""
    return client.get(f"{url}?format={formato}{sep}{query}")


# ------------------------------------------------ página de exportação (071)


@pytest.mark.spec("LOA-PCT-071")
def test_pagina_de_exportacao_do_anonimo_tem_os_botoes_o_retornar_e_o_recaptcha(
    client, url
):
    resposta = client.get(f"{url}?view=list&situacao=IMPEDIMENTO&exportar")

    assert resposta.status_code == 200
    assert "crud/gate.html" in nomes_dos_templates(resposta)
    contexto = resposta.context
    assert contexto["recaptcha_gate_title"] == TITULO
    assert contexto["exportacao_botoes"] == [
        ("relatorio", "Html imprimível"),
        ("xlsx", "XLSX"),
    ]
    assert contexto["recaptcha_return_url"] == f"{url}?view=list&situacao=IMPEDIMENTO"
    assert contexto["exportacao_sem_verificacao"] is False
    html = resposta.content.decode()
    assert "g-recaptcha" in html
    assert 'name="format" value="xlsx"' in html
    assert 'name="format" value="relatorio"' in html
    assert f'href="{url}?view=list&amp;situacao=IMPEDIMENTO"' in html


@pytest.mark.spec("LOA-PCT-071")
def test_retornar_sem_filtros_volta_ao_painel_sem_exportar(client, url):
    resposta = client.get(f"{url}?exportar")

    assert resposta.context["recaptcha_return_url"] == url
    assert f'<a href="{url}" class="btn btn-secondary">' in resposta.content.decode()


@pytest.mark.spec("LOA-PCT-071")
def test_usuario_logado_vê_a_pagina_sem_recaptcha_e_baixa_direto(
    client, url, usuario, cenario
):
    client.force_login(usuario)

    pagina = client.get(f"{url}?exportar")

    assert pagina.context["exportacao_sem_verificacao"] is True
    html = pagina.content.decode()
    assert "g-recaptcha" not in html
    assert "recaptcha/api.js" not in html

    with recaptcha(False) as confirmar:
        resposta = client.post(f"{url}?exportar", {"format": "xlsx"})

    assert not confirmar.called
    assert resposta["Content-Type"] == XLSX


@pytest.mark.spec("LOA-PCT-071")
def test_em_desenvolvimento_o_anonimo_ve_a_pagina_sem_recaptcha(client, url):
    with override_settings(DEBUG=True):
        pagina = client.get(f"{url}?exportar")

    assert pagina.context["exportacao_sem_verificacao"] is True
    assert "g-recaptcha" not in pagina.content.decode()


@pytest.mark.spec("LOA-PCT-071")
def test_em_desenvolvimento_o_relatorio_dispensa_o_recaptcha(client, url):
    with override_settings(DEBUG=True):
        direto = client.get(f"{url}?format=relatorio")

    assert direto.status_code == 200
    html = direto.content.decode()
    assert "Prestação de Contas das Emendas Impositivas" in html
    assert "g-recaptcha" not in html


@pytest.mark.spec("LOA-PCT-071")
def test_em_desenvolvimento_a_conferencia_da_loa_continua_valendo(client):
    nao_publicada = mommy.make(Loa, ano=2098, publicado=False)

    with override_settings(DEBUG=True):
        resposta = client.get(f"/loa/{nao_publicada.pk}/prestacaoconta?exportar")

    assert resposta.status_code == 404


@pytest.mark.spec("LOA-PCT-071")
def test_anonimo_com_recaptcha_recusado_ou_ausente_volta_a_pagina_com_erro(client, url):
    with recaptcha(False):
        recusado = client.post(
            f"{url}?exportar", {"format": "xlsx", "g-recaptcha-response": "token"}
        )
    ausente = client.post(f"{url}?exportar", {"format": "xlsx"})

    for resposta in (recusado, ausente):
        assert resposta.status_code == 200
        assert "crud/gate.html" in nomes_dos_templates(resposta)
        assert resposta.context["error"]
        assert len(resposta.context["exportacao_botoes"]) == 2
        assert resposta["Content-Type"].startswith("text/html")


@pytest.mark.spec("LOA-PCT-071")
def test_anonimo_com_recaptcha_aceito_recebe_o_formato_do_botao(client, cenario, url):
    with recaptcha():
        resposta = client.post(
            f"{url}?exportar", {"format": "xlsx", "g-recaptcha-response": "token"}
        )

    assert resposta["Content-Type"] == XLSX


# --------------------------------------------------- endereço antigo (072)


@pytest.mark.spec("LOA-PCT-072")
def test_print_true_redireciona_a_pagina_de_exportacao_com_os_filtros(client, url):
    resposta = client.get(
        f"{url}?view=list&tipo__in=10&tipo__in=99&situacao=IMPEDIMENTO&print=True"
    )

    assert resposta.status_code == 302
    destino = urlparse(resposta["Location"])
    assert destino.path == url
    assert parse_qs(destino.query, keep_blank_values=True) == {
        "view": ["list"],
        "tipo__in": ["10", "99"],
        "situacao": ["IMPEDIMENTO"],
        "exportar": [""],
    }
    assert "print" not in destino.query

    pagina = client.get(resposta["Location"])
    assert "crud/gate.html" in nomes_dos_templates(pagina)


@pytest.mark.spec("LOA-PCT-072")
@pytest.mark.parametrize("valor", ["true", "False", "1", ""])
def test_print_com_outro_valor_nao_redireciona(client, url, valor):
    resposta = client.get(f"{url}?print={valor}")

    assert resposta.status_code == 200
    assert "crud/gate.html" not in nomes_dos_templates(resposta)


@pytest.mark.spec("LOA-PCT-072")
def test_loa_invisivel_responde_404_antes_do_redirect(client):
    nao_publicada = mommy.make(Loa, ano=2097, publicado=False)

    resposta = client.get(f"/loa/{nao_publicada.pk}/prestacaoconta?print=True")

    assert resposta.status_code == 404


# ------------------------------------------------------- relatório (073)


@pytest.mark.spec("LOA-PCT-073")
def test_acessar_conteudo_logado_devolve_o_relatorio_para_impressao(
    client, url, usuario, cenario
):
    client.force_login(usuario)

    resposta = client.post(f"{url}?exportar", {"format": "relatorio"})

    assert resposta.status_code == 200
    assert "loa/prestacaoconta_print.html" in nomes_dos_templates(resposta)
    assert "Prestação de Contas das Emendas Impositivas" in resposta.content.decode()


@pytest.mark.spec("LOA-PCT-073")
def test_acessar_conteudo_anonimo_com_recaptcha_aceito_devolve_o_relatorio(
    client, url, cenario
):
    with recaptcha():
        resposta = client.post(
            f"{url}?exportar", {"format": "relatorio", "g-recaptcha-response": "t"}
        )

    assert resposta.status_code == 200
    assert "loa/prestacaoconta_print.html" in nomes_dos_templates(resposta)
    assert "Prestação de Contas das Emendas Impositivas" in resposta.content.decode()


@pytest.mark.spec("LOA-PCT-073")
def test_formato_fora_da_lista_volta_ao_painel_com_aviso(client, url, usuario):
    client.force_login(usuario)

    resposta = client.post(f"{url}?situacao=IMPEDIMENTO&exportar", {"format": "pdf"})

    assert resposta.status_code == 302
    assert resposta["Location"] == f"{url}?situacao=IMPEDIMENTO"
    assert "Formato de exportação inválido." in [
        str(m) for m in get_messages(resposta.wsgi_request)
    ]


@pytest.mark.spec("LOA-PCT-073")
@pytest.mark.parametrize("formato", ["relatorio", "xlsx"])
def test_filtro_invalido_responde_400_nos_dois_formatos(client, url, usuario, formato):
    client.force_login(usuario)

    resposta = client.post(f"{url}?unidade=abc&exportar", {"format": formato})

    assert resposta.status_code == 400
    assert "Filtro inválido" in resposta.content.decode()


# ------------------------------------------------------------ XLSX (074)


@pytest.mark.spec("LOA-PCT-074")
def test_xlsx_tem_o_nome_do_arquivo_e_as_quatro_abas_na_ordem(
    client, url, usuario, cenario
):
    client.force_login(usuario)

    resposta = baixar(client, url)

    assert resposta["Content-Type"] == XLSX
    assert resposta["Content-Disposition"] == (
        'attachment; filename="prestacaoconta_2027.xlsx"'
    )
    nomes, _dados = abas_do_xlsx(resposta.content)
    assert nomes == ABAS


@pytest.mark.spec("LOA-PCT-074")
def test_aba_sem_itens_sai_so_com_o_cabecalho(client, url, usuario, loa):
    client.force_login(usuario)

    nomes, dados = abas_do_xlsx(baixar(client, url).content)

    assert nomes == ABAS
    colunas = {
        "Emendas": PlanilhasDaPrestacaoConta.COLUNAS_DA_EMENDA,
        "Ofícios de Ajuste": PlanilhasDaPrestacaoConta.COLUNAS_DO_OFICIO,
        "Registros de Ajuste": PlanilhasDaPrestacaoConta.COLUNAS_DO_REGISTRO,
        "Empenhos": PlanilhasDaPrestacaoConta.COLUNAS_DO_EMPENHO,
    }
    for aba, cabecalho in colunas.items():
        assert dados[aba] == [[rotulo for _c, rotulo in cabecalho]], aba


@pytest.mark.spec("LOA-PCT-074")
def test_xlsx_segue_os_filtros_do_painel_como_o_relatorio(
    client, url, usuario, cenario
):
    client.force_login(usuario)
    e1, e2, e3 = cenario["emendas"]

    _n, so_saude = abas_do_xlsx(baixar(client, url, "tipo__in=10").content)
    _n, em_execucao = abas_do_xlsx(
        baixar(client, url, "situacao=EM_EXECUCAO&tipo__in=10&tipo__in=99").content
    )

    # a coluna 0 é o ID; o cabeçalho é a linha 0
    assert [l[0] for l in so_saude["Emendas"][1:]] == [Decimal(e2.pk)]
    assert [l[0] for l in em_execucao["Emendas"][1:]] == [Decimal(e2.pk)]

    # o relatório para impressão traz as mesmas emendas
    relatorio = client.get(f"{url}?format=relatorio&tipo__in=10")
    assert [e.pk for e in relatorio.context["emendaloa_list"]] == [e2.pk]


@pytest.mark.spec("LOA-PCT-074")
def test_colunas_de_valor_sao_numero_com_formato_de_duas_casas(
    client, url, usuario, cenario
):
    client.force_login(usuario)
    conteudo = baixar(client, url).content
    cabecalho = [r for _c, r in PlanilhasDaPrestacaoConta.COLUNAS_DA_EMENDA]
    lido = ler_xlsx(conteudo, 1)

    for rotulo in ("Valor Original (R$)", "Valor Final (R$)", "Empenhado (R$)"):
        coluna = chr(ord("A") + cabecalho.index(rotulo))
        celula = lido.celulas[f"{coluna}2"]
        assert celula.numero, rotulo
        assert not celula.formula
        assert celula.formato == "#,##0.00", rotulo

    empenhos = ler_xlsx(conteudo, 4)
    cab = [r for _c, r in PlanilhasDaPrestacaoConta.COLUNAS_DO_EMPENHO]
    coluna = chr(ord("A") + cab.index("Pago Bruto (R$)"))
    assert empenhos.celulas[f"{coluna}2"].numero
    assert empenhos.celulas[f"{coluna}2"].formato == "#,##0.00"


def _quantas_consultas(client, url, loa, parlamentar, make_emenda, quantidade):
    base = Empenho.objects.count()
    for n in range(quantidade):
        e = make_emenda(
            tipo=EmendaLoa.DIVERSOS,
            fase=30,
            valor=Decimal("10.00"),
            parlamentar=parlamentar,
            materia=_materia(500 + base + n),
        )
        aj = _ajuste(loa, 100 + base + n, 99, 60, [(parlamentar, "5.00")], emendas=[e])
        emp = _empenho(loa, 9000 + base + n)
        EmpenhoEmendaAjuste.objects.create(emendaloa=e, empenho=emp)
        EmpenhoEmendaAjuste.objects.create(ajuste=aj, empenho=emp)
    with CaptureQueriesContext(connection) as consultas:
        resposta = baixar(client, url)
    assert resposta["Content-Type"] == XLSX
    return consultas


@pytest.mark.spec("LOA-PCT-074")
def test_consultas_do_xlsx_nao_crescem_com_a_quantidade_de_itens(
    client, url, usuario, loa, parlamentar, make_emenda
):
    client.force_login(usuario)
    client.get(url)  # aquece o que a primeira requisição carrega

    uma = _quantas_consultas(client, url, loa, parlamentar, make_emenda, 1)
    # agora há 1 emenda; acrescenta 3, ficando 4
    quatro = _quantas_consultas(client, url, loa, parlamentar, make_emenda, 3)

    repetidas = sorted(
        {
            re.sub(r"\d+", "N", q["sql"])[:160]
            for q in quatro.captured_queries
            for _ in [0]
        }
        - {re.sub(r"\d+", "N", q["sql"])[:160] for q in uma.captured_queries}
    )
    assert len(quatro) == len(uma), (len(uma), len(quatro), repetidas)


# ------------------------------------------------------- aba Emendas (075)


@pytest.mark.spec("LOA-PCT-075")
def test_aba_de_emendas_tem_o_cabecalho_exato(client, url, usuario, cenario):
    client.force_login(usuario)

    _n, dados = abas_do_xlsx(baixar(client, url).content)

    assert dados["Emendas"][0] == [
        "ID",
        "LOA",
        "Tipo da Matéria",
        "Número da Matéria",
        "Ano da Matéria",
        "Área de Aplicação",
        "Fase",
        "Valor Original (R$)",
        "Valor Final (R$)",
        "Motivo do Valor Final Zerado",
        "Registros de Ajuste",
        "Unidade Orçamentária",
        "Parlamentares",
        "Entidade",
        "CNES ou CPF/CNPJ da Entidade",
        "Finalidade",
        "Empenhos",
        "Empenhado (R$)",
        "Liquidado (R$)",
        "Pago Bruto (R$)",
        "Anulado (R$)",
        "URL",
    ]


@pytest.mark.spec("LOA-PCT-074")
def test_url_de_cada_aba_vai_como_hiperlink_na_celula(client, url, usuario, cenario):
    client.force_login(usuario)
    e1 = cenario["emendas"][0]

    conteudo = baixar(client, url).content
    nomes, dados = abas_do_xlsx(conteudo)

    portal = settings.BASE_URL.rstrip("/")
    for numero, nome in enumerate(nomes, start=1):
        cab = dados[nome][0]
        coluna = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[cab.index("URL")]
        links = hiperlinks_do_xlsx(conteudo, numero)
        urls = [l[cab.index("URL")] for l in dados[nome][1:]]
        assert urls, nome
        assert {f"{coluna}{n}": u for n, u in enumerate(urls, start=2)} == links
        assert all(u.startswith(portal + "/loa/") for u in urls)
    assert (
        portal + reverse("cmj.loa:emendaloa_detail", kwargs={"pk": e1.pk})
        in hiperlinks_do_xlsx(conteudo, 1).values()
    )


@pytest.mark.spec("LOA-PCT-075")
def test_aba_de_emendas_traz_os_valores_de_cada_emenda(client, url, usuario, cenario):
    client.force_login(usuario)
    e1, e2, e3 = cenario["emendas"]
    aj1 = cenario["ajustes"][0]
    m1, m3 = cenario["materias"]

    _n, dados = abas_do_xlsx(baixar(client, url).content)
    por_id = {l[0]: l for l in dados["Emendas"][1:]}
    cab = dados["Emendas"][0]

    def campo(linha, rotulo):
        return linha[cab.index(rotulo)]

    assert set(por_id) == {Decimal(e.pk) for e in (e1, e2, e3)}

    l1 = por_id[Decimal(e1.pk)]
    assert campo(l1, "LOA") == Decimal(2027)
    assert campo(l1, "Tipo da Matéria") == m1.tipo.sigla
    assert campo(l1, "Número da Matéria") == Decimal(m1.numero)
    assert campo(l1, "Ano da Matéria") == Decimal(m1.ano)
    assert campo(l1, "Área de Aplicação") == e1.get_tipo_display()
    assert campo(l1, "Fase") == e1.get_fase_display()
    assert "Parlamentar A" in campo(l1, "Parlamentares")
    assert campo(l1, "Valor Original (R$)") == Decimal("1000.00")
    assert campo(l1, "Valor Final (R$)") == Decimal("1000.00")
    assert campo(l1, "Motivo do Valor Final Zerado") in ("", None)
    assert campo(l1, "Empenhos") == "1001"
    assert campo(l1, "Empenhado (R$)") == Decimal("100.00")
    assert campo(l1, "Liquidado (R$)") == Decimal("80.00")
    assert campo(l1, "Pago Bruto (R$)") == Decimal("60.00")
    assert campo(l1, "Anulado (R$)") == Decimal("5.00")
    assert campo(l1, "URL") == settings.BASE_URL.rstrip("/") + reverse(
        "cmj.loa:emendaloa_detail", kwargs={"pk": e1.pk}
    )

    # com registro de ajuste: valor final zerado pelo ajuste
    l3 = por_id[Decimal(e3.pk)]
    assert campo(l3, "Tipo da Matéria") == m3.tipo.sigla
    assert campo(l3, "Número da Matéria") == Decimal(m3.numero)
    assert campo(l3, "Ano da Matéria") == Decimal(m3.ano)
    assert campo(l3, "Valor Original (R$)") == Decimal("500.00")
    assert campo(l3, "Valor Final (R$)") == Decimal("0.00")
    assert campo(l3, "Motivo do Valor Final Zerado") == (
        "Valor remanejado para os registros de ajuste"
    )
    assert campo(l3, "Registros de Ajuste") == aj1.epigrafe_short
    assert campo(l3, "Empenhos") == "1002"
    assert campo(l3, "Empenhado (R$)") == Decimal("200.00")


@pytest.mark.spec("LOA-PCT-075")
def test_emenda_impedida_tem_o_motivo_de_impedimento_e_totais_contam_uma_vez(
    client, url, usuario, loa, parlamentar, make_emenda
):
    client.force_login(usuario)
    emenda = make_emenda(
        tipo=EmendaLoa.DIVERSOS,
        fase=EmendaLoa.IMPEDIMENTO_TECNICO,
        valor=Decimal("300.00"),
        parlamentar=parlamentar,
    )
    emp = _empenho(loa, 7001, "100.00", "80.00", "60.00")
    # o mesmo empenho ligado duas vezes à emenda (com e sem registro)
    EmpenhoEmendaAjuste.objects.create(emendaloa=emenda, empenho=emp)
    ajuste = _ajuste(loa, 9, 99, 60, [(parlamentar, "1.00")])
    EmpenhoEmendaAjuste.objects.create(emendaloa=emenda, ajuste=ajuste, empenho=emp)

    _n, dados = abas_do_xlsx(baixar(client, url).content)
    cab, linha = dados["Emendas"][0], dados["Emendas"][1]

    assert linha[cab.index("Valor Final (R$)")] == Decimal("0.00")
    assert linha[cab.index("Motivo do Valor Final Zerado")] == "Impedimento técnico"
    assert linha[cab.index("Empenhado (R$)")] == Decimal("100.00")
    assert linha[cab.index("Empenhos")] == "7001"


# ------------------------------------------------- abas de ajuste (076)


@pytest.mark.spec("LOA-PCT-076")
def test_aba_de_registros_tem_o_cabecalho_na_ordem_decidida(
    client, url, usuario, cenario
):
    client.force_login(usuario)
    aj1 = cenario["ajustes"][0]

    _n, dados = abas_do_xlsx(baixar(client, url).content)
    cab = dados["Registros de Ajuste"][0]

    assert cab == [
        "ID",
        "Número do Registro",
        "Ano do Registro",
        "Ofício",
        "LOA",
        "Área de Aplicação",
        "Fase",
        "Unidade Orçamentária",
        "Entidade",
        "CNES ou CPF/CNPJ da Entidade",
        "Descrição",
        "Emendas Relacionadas",
        "Valor (R$)",
        "Valor Final (R$)",
        "Empenhos",
        "Empenhado (R$)",
        "Liquidado (R$)",
        "Pago Bruto (R$)",
        "Anulado (R$)",
        "URL",
    ]
    linha = {l[0]: l for l in dados["Registros de Ajuste"][1:]}[Decimal(aj1.pk)]
    assert linha[cab.index("Número do Registro")] == Decimal(aj1.numero)
    assert linha[cab.index("Ano do Registro")] == Decimal(aj1.ano)
    assert linha[cab.index("URL")] == settings.BASE_URL.rstrip("/") + reverse(
        "cmj.loa:registroajusteloa_detail", kwargs={"pk": aj1.pk}
    )
    oficio = aj1.oficio_ajuste_loa
    cab_oficio = dados["Ofícios de Ajuste"][0]
    assert cab_oficio == [
        "ID",
        "LOA",
        "Epígrafe",
        "Parlamentares",
        "Registros de Ajuste",
        "URL",
    ]
    linha_oficio = {l[0]: l for l in dados["Ofícios de Ajuste"][1:]}[Decimal(oficio.pk)]
    assert linha_oficio[cab_oficio.index("URL")] == settings.BASE_URL.rstrip(
        "/"
    ) + reverse("cmj.loa:oficioajusteloa_detail", kwargs={"pk": oficio.pk})


@pytest.mark.spec("LOA-PCT-076")
def test_registros_sao_a_uniao_dos_ajustes_da_selecao_e_dos_ligados_as_emendas(
    client, url, usuario, cenario
):
    client.force_login(usuario)
    e1, e2, e3 = cenario["emendas"]
    aj1, aj2 = cenario["ajustes"]

    # sem ajustes=True, o relatório não traz a seção de ajustes
    relatorio = client.get(f"{url}?format=relatorio&tipo__in=99")
    assert list(relatorio.context["registroajusteloa_list"]) == []

    _n, dados = abas_do_xlsx(baixar(client, url, "tipo__in=99").content)

    registros = dados["Registros de Ajuste"]
    assert [l[0] for l in registros[1:]] == [Decimal(aj1.pk)]
    oficios = dados["Ofícios de Ajuste"]
    assert [l[0] for l in oficios[1:]] == [Decimal(aj1.oficio_ajuste_loa_id)]
    assert oficios[1][oficios[0].index("Registros de Ajuste")] == aj1.epigrafe_short

    # com ajustes=True entram também os da seleção (aj2, sem emenda)
    _n, todos = abas_do_xlsx(baixar(client, url, "ajustes=True").content)
    assert {l[0] for l in todos["Registros de Ajuste"][1:]} == {
        Decimal(aj1.pk),
        Decimal(aj2.pk),
    }


@pytest.mark.spec("LOA-PCT-076")
def test_registros_sem_repeticao_e_na_ordem_ano_da_loa_ano_e_numero(
    client, url, usuario, loa, parlamentar, make_emenda
):
    client.force_login(usuario)
    e = make_emenda(
        tipo=EmendaLoa.DIVERSOS,
        fase=30,
        valor=Decimal("10.00"),
        parlamentar=parlamentar,
    )
    r3 = _ajuste(loa, 3, 99, 60, [(parlamentar, "1.00")], emendas=[e])
    r1 = _ajuste(loa, 1, 99, 60, [(parlamentar, "1.00")], emendas=[e])
    r2 = _ajuste(loa, 2, 99, 60, [(parlamentar, "1.00")], emendas=[e])

    # ajustes=True: r1..r3 entram pela seleção e pela emenda, uma vez cada
    _n, dados = abas_do_xlsx(baixar(client, url, "ajustes=True").content)

    ids = [l[0] for l in dados["Registros de Ajuste"][1:]]
    assert ids == [Decimal(r.pk) for r in (r1, r2, r3)]
    oficios = [l[0] for l in dados["Ofícios de Ajuste"][1:]]
    assert len(oficios) == len(set(oficios)) == 3


@pytest.mark.spec("LOA-PCT-076")
def test_oficio_com_dois_registros_aparece_uma_vez_com_os_registros(
    client, url, usuario, loa, parlamentar
):
    client.force_login(usuario)
    r1 = _ajuste(loa, 1, 99, 60, [(parlamentar, "1.00")])
    r2 = _ajuste(loa, 2, 99, 60, [(parlamentar, "1.00")])
    RegistroAjusteLoa.objects.filter(pk=r2.pk).update(
        oficio_ajuste_loa=r1.oficio_ajuste_loa
    )

    _n, dados = abas_do_xlsx(baixar(client, url, "ajustes=True").content)

    oficios = dados["Ofícios de Ajuste"]
    assert len(oficios) == 2
    texto = oficios[1][oficios[0].index("Registros de Ajuste")]
    assert r1.epigrafe_short in texto and r2.epigrafe_short in texto


# ------------------------------------------------------ aba Empenhos (077)


@pytest.mark.spec("LOA-PCT-077")
def test_aba_de_empenhos_tem_o_cabecalho_na_ordem_decidida(
    client, url, usuario, cenario
):
    client.force_login(usuario)

    _n, dados = abas_do_xlsx(baixar(client, url).content)

    assert dados["Empenhos"][0] == [
        "Código",
        "Data",
        "Emendas Vinculadas",
        "Registros de Ajuste Vinculados",
        "Dotação",
        "Empenhado (R$)",
        "Liquidado (R$)",
        "Pago Bruto (R$)",
        "Anulado (R$)",
        "Fornecedor",
        "CPF/CNPJ do Fornecedor",
        "Tipo",
        "Modalidade",
        "Número da Licitação",
        "Processo",
        "Histórico",
        "URL",
    ]


@pytest.mark.spec("LOA-PCT-077")
def test_empenho_ligado_a_emenda_e_registro_aparece_uma_vez_com_as_duas_origens(
    client, url, usuario, cenario
):
    client.force_login(usuario)
    e1, e2, e3 = cenario["emendas"]
    aj1 = cenario["ajustes"][0]

    _n, dados = abas_do_xlsx(baixar(client, url).content)
    empenhos = dados["Empenhos"]
    cab = empenhos[0]

    assert [l[cab.index("Código")] for l in empenhos[1:]] == [
        Decimal(1001),
        Decimal(1002),
    ]
    emp2 = empenhos[2]
    assert emp2[cab.index("Emendas Vinculadas")] == cenario_rotulo(e3, cenario)
    assert emp2[cab.index("Registros de Ajuste Vinculados")] == aj1.epigrafe_short
    assert emp2[cab.index("Empenhado (R$)")] == Decimal("200.00")


def cenario_rotulo(emenda, cenario):
    for e, m in zip(
        (cenario["emendas"][0], cenario["emendas"][2]), cenario["materias"]
    ):
        if e.pk == emenda.pk:
            return m.epigrafe_short
    return f"Emenda {emenda.pk}"


@pytest.mark.spec("LOA-PCT-077")
def test_empenho_ligado_a_duas_emendas_aparece_uma_vez_com_as_duas(
    client, url, usuario, loa, parlamentar, make_emenda
):
    client.force_login(usuario)
    ma, mb = _materia(21), _materia(22)
    ea = make_emenda(fase=30, parlamentar=parlamentar, materia=ma)
    eb = make_emenda(fase=30, parlamentar=parlamentar, materia=mb)
    emp = _empenho(loa, 8001)
    EmpenhoEmendaAjuste.objects.create(emendaloa=ea, empenho=emp)
    EmpenhoEmendaAjuste.objects.create(emendaloa=eb, empenho=emp)

    _n, dados = abas_do_xlsx(baixar(client, url).content)
    empenhos = dados["Empenhos"]
    cab = empenhos[0]

    assert len(empenhos) == 2
    vinculadas = empenhos[1][cab.index("Emendas Vinculadas")]
    assert ma.epigrafe_short in vinculadas and mb.epigrafe_short in vinculadas


@pytest.mark.spec("LOA-PCT-077")
def test_so_entram_os_empenhos_ligados_as_emendas_e_registros_das_abas(
    client, url, usuario, cenario
):
    client.force_login(usuario)
    e1, e2, e3 = cenario["emendas"]
    # fora da seleção: tipo__in=10 só tem a e2, que não tem empenho
    _n, dados = abas_do_xlsx(baixar(client, url, "tipo__in=10").content)
    assert len(dados["Empenhos"]) == 1  # só o cabeçalho

    # um empenho solto, sem vínculo, nunca entra
    _empenho(cenario["loa"], 8500)
    _n, dados = abas_do_xlsx(baixar(client, url).content)
    codigos = {l[0] for l in dados["Empenhos"][1:]}
    assert Decimal(8500) not in codigos


# ------------------------------------------------- erro na montagem (078)


@pytest.mark.spec("LOA-PCT-078")
def test_erro_na_montagem_volta_ao_painel_com_aviso_e_registra_no_log(
    client, url, usuario, cenario
):
    client.force_login(usuario)

    with mock.patch(
        "cmj.loa.views.v_loa.PlanilhasDaPrestacaoConta.montar",
        side_effect=RuntimeError("falha"),
    ), mock.patch("cmj.loa.views.v_loa.logger") as logger:
        resposta = client.post(
            f"{url}?situacao=EM_EXECUCAO&tipo__in=10&exportar", {"format": "xlsx"}
        )

    assert resposta.status_code == 302
    assert resposta["Location"] == f"{url}?situacao=EM_EXECUCAO&tipo__in=10"
    assert (
        "Não foi possível gerar o XLSX da prestação de contas com esses filtros."
        in mensagens(resposta)
    )
    # logger.exception registra a mensagem e o traceback da causa
    (mensagem,) = logger.exception.call_args.args
    assert "Erro ao gerar o XLSX da prestação de contas" in mensagem
    assert f"LOA {cenario['loa'].pk}" in mensagem
    assert "situacao=EM_EXECUCAO" in mensagem
