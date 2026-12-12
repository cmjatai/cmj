"""Leitura do texto vigente (ZON-DAD-009, 010 e 020 a 026)."""

from datetime import date

import pytest

from cmj.zoneamento.services.s_lei import LeitorDaLei, TextoPuro, TrechoCitado
from cmj.zoneamento.tests.amostras import LeiDeTeste

pytestmark = pytest.mark.django_db


@pytest.fixture
def lei():
    return LeiDeTeste()


@pytest.fixture
def paragrafo(lei):
    pai = lei.dispositivo("§ 1º", "Zona Residencial I - Parte I")
    pai.conceito = lei.dispositivo("1", "Conceituação - área de casas.", pai)
    pai.memorial = lei.dispositivo(
        "2",
        "Memorial descritivo - começa na Rua Um. Obs: Excluindo os lotes da "
        "Alameda Azul, os quais pertencem à Zona Estrutural.",
        pai,
    )
    return pai


@pytest.fixture
def leitor():
    return LeitorDaLei.from_settings()


@pytest.mark.spec("ZON-DAD-022")
def test_separa_conceituacao_memorial_e_complemento(lei, paragrafo, leitor):
    lei.dispositivo("3", "Exclui-se do item 2 a Rua Dois.", paragrafo)
    texto = leitor.ler(paragrafo)
    assert texto.titulo == "Zona Residencial I - Parte I"
    assert [i.texto for i in texto.conceituacao] == ["Conceituação - área de casas."]
    assert texto.memorial[0].texto.startswith("Memorial descritivo")
    assert [i.rotulo for i in texto.complementos] == ["3"]
    assert texto.avisos == ()


@pytest.mark.spec("ZON-DAD-022")
def test_paragrafo_com_tudo_num_texto_so(lei, leitor):
    junto = lei.dispositivo(
        "§ 32",
        "Zona Especial, 1 - Conceituação: são áreas; 2 - Memorial Descritivo - ÁREA 01",
    )
    texto = leitor.ler(junto)
    assert texto.titulo == "Zona Especial"
    assert texto.conceituacao[0].texto == "1 - Conceituação: são áreas"
    assert texto.memorial[0].texto == "2 - Memorial Descritivo - ÁREA 01"


@pytest.mark.spec("ZON-DAD-022")
def test_paragrafo_sem_marca_e_o_proprio_memorial(lei, leitor):
    texto = leitor.ler(lei.dispositivo("§ 2º", "Fica criada a zona de influência."))
    assert [i.texto for i in texto.memorial] == ["Fica criada a zona de influência."]


@pytest.mark.spec("ZON-DAD-020", "ZON-DAD-021", "ZON-DAD-024")
def test_segue_a_substituicao_e_diz_a_lei_da_redacao(lei, paragrafo, leitor):
    nova = lei.alteradora("3996", 2018)
    lei.substituir(
        paragrafo.memorial, "Memorial descritivo - novo.", nova, date(2018, 6, 5)
    )
    texto = leitor.ler(paragrafo)
    assert [i.texto for i in texto.memorial] == ["Memorial descritivo - novo."]
    assert texto.memorial[0].redacao == str(nova)
    assert texto.memorial[0].desde == date(2018, 6, 5)
    assert texto.conceituacao[0].redacao == ""
    # o item substituído, lido direto, leva ao atual
    assert leitor.ler(paragrafo.memorial).memorial[0].texto.endswith("novo.")


@pytest.mark.spec("ZON-DAD-020")
def test_paragrafo_substituido_leva_aos_itens_do_atual(lei, leitor):
    antigo = lei.dispositivo("§ 4º", "Zona antiga")
    atual = lei.substituir(
        antigo, "Zona atual", lei.alteradora("1", 2018), date(2018, 4, 12)
    )
    lei.dispositivo("2", "Memorial descritivo - do atual.", atual)
    texto = leitor.ler(antigo)
    assert texto.titulo == "Zona atual"
    assert texto.memorial[0].texto == "Memorial descritivo - do atual."


@pytest.mark.spec("ZON-DAD-021", "ZON-DAD-023", "ZON-ROT-005")
def test_redacao_inconstitucional_nao_vale_e_a_anterior_nao_volta(
    lei, paragrafo, leitor
):
    derrubada = lei.alteradora("4442", 2022)
    lei.substituir(
        paragrafo.memorial,
        "Memorial descritivo - derrubado.",
        derrubada,
        date(2022, 8, 16),
        inconstitucionalidade=True,
        fim_vigencia=date(2022, 8, 16),
    )
    texto = leitor.ler(paragrafo)
    assert texto.memorial == ()
    assert len(texto.conceituacao) == 1
    assert texto.avisos == (
        f"Sem memorial vigente: a última redação, da {derrubada}, foi declarada "
        "inconstitucional.",
    )


@pytest.mark.spec("ZON-DAD-009")
def test_data_da_redacao_mais_recente(lei, paragrafo, leitor):
    assert leitor.ler(paragrafo).redacao_mais_recente == date(2010, 6, 28)
    lei.substituir(
        paragrafo.memorial,
        "Memorial descritivo - novo.",
        lei.alteradora("1", 2023),
        date(2023, 2, 16),
    )
    assert leitor.ler(paragrafo).redacao_mais_recente == date(2023, 2, 16)


@pytest.mark.spec("ZON-DAD-010")
def test_faixa_traz_so_a_frase_que_a_cita(paragrafo, leitor):
    texto = leitor.ler(paragrafo.memorial, "alameda azul")
    assert len(texto.trechos) == 1
    assert texto.trechos[0].endswith(
        "lotes da Alameda Azul, os quais pertencem à Zona Estrutural."
    )
    assert "Rua Um" not in texto.trechos[0]


@pytest.mark.spec("ZON-DAD-010")
def test_faixa_que_o_texto_deixou_de_citar_sai_com_aviso(paragrafo, leitor):
    texto = leitor.ler(paragrafo.memorial, "Alameda Verde")
    assert texto.trechos == ()
    assert texto.avisos == ("O texto vigente não cita Alameda Verde.",)


@pytest.mark.spec("ZON-DAD-010")
def test_trecho_ignora_acento_e_caixa():
    texto = "Primeira frase; Os lotes da RUA JOSÉ, à direita. Outra."
    assert TrechoCitado.em(texto, "rua jose") == ("Os lotes da RUA JOSÉ, à direita.",)


@pytest.mark.spec("ZON-DAD-010")
def test_abreviacao_nao_parte_a_frase():
    texto = "Começa aqui. Os lotes da Av. Dep. J. O. França, em toda a extensão. Fim."
    assert TrechoCitado.em(texto, "França") == (
        "Os lotes da Av. Dep. J. O. França, em toda a extensão.",
    )


@pytest.mark.spec("ZON-DAD-025", "ZON-ROT-024")
def test_texto_sai_sem_html():
    bruto = (
        "<div>Rua&nbsp;A<br>e &lt;b&gt;B&lt;/b&gt;</div>\n\t fim &amp; c&iacute;rculo"
    )
    assert TextoPuro.de(bruto) == "Rua A e B fim & círculo"
    assert "<" not in TextoPuro.de("&lt;script&gt;alert(1)&lt;/script&gt;")
    assert TextoPuro.de(None) == ""


@pytest.mark.spec("ZON-DAD-026")
def test_impressao_digital_so_muda_com_o_texto(lei, paragrafo, leitor):
    antes = leitor.ler(paragrafo).impressao_digital
    memorial = paragrafo.memorial
    memorial.texto = f"<p>{memorial.texto.upper()}</p>\n"
    type(memorial).objects.filter(pk=memorial.pk).update(texto=memorial.texto)
    assert leitor.ler(paragrafo).impressao_digital == antes
    type(memorial).objects.filter(pk=memorial.pk).update(texto="Memorial - outro.")
    assert leitor.ler(paragrafo).impressao_digital != antes
