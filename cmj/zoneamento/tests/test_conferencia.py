"""A conferência das zonas com o texto da lei (docs/specs/zoneamento/atualizacao.md,
ZON-ATU-050 a 057, 089 e 090)."""

from datetime import date, timedelta

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from cmj.globalrules import GROUP_V8_TESTADORES
from cmj.v8.services import s_portal
from cmj.zoneamento.importacao.execucao import TravaOcupada
from cmj.zoneamento.importacao.repintura import ExecutorDaPintura
from cmj.zoneamento.models import DesenhoDaZona, Zona
from cmj.zoneamento.services.s_conferencia import ServicoDaConferencia
from cmj.zoneamento.services.s_lei import LeitorDaLei

# as cenas são as do fluxo do arquivo
from cmj.zoneamento.tests.test_arquivos import (  # noqa: F401
    BASE,
    FAIXA,
    TravaDeTeste,
    areas,
    cidade,
    criar_zona,
    fila,
    operador,
    prefeitura,
    publicado,
    quadrado,
    revisao,
    zona_publicada,
)
from cmj.zoneamento.tests.test_telas_arquivos import Navegador, rui  # noqa: F401
from sapl.compilacao.models import Dispositivo

pytestmark = pytest.mark.django_db

LISTA = "/admin/zoneamento/conferencia"
Conferencia = DesenhoDaZona.Conferencia


class Mesa:
    """Uma pessoa conferindo: lê a zona como a página mostra e guarda o que concluiu."""

    def __init__(self, usuario):
        self.usuario = usuario
        self.servico = DesenhoDaZona.service

    def ver(self, slug):
        pagina = ServicoDaConferencia.from_settings().pagina(self.usuario, slug, "")
        return pagina["retrato"]

    def guardar(self, slug, conferencia, observacao="", retrato=None):
        return self.servico.conferir(
            self.usuario,
            Zona.objects.get(slug=slug),
            conferencia,
            observacao,
            self.ver(slug) if retrato is None else retrato,
        )


@pytest.fixture
def mesa(prefeitura, operador):  # noqa: F811
    # as quatro zonas da base, com o desenho feito para o texto de hoje
    for slug in BASE:
        desenho = publicado(slug)
        texto = LeitorDaLei.from_settings().da_zona(desenho.zona)
        DesenhoDaZona.objects.filter(pk=desenho.pk).update(
            impressao_digital=texto.impressao_digital
        )
    return Mesa(operador)


def mudar_a_lei(slug, texto="Memorial descritivo novo."):
    zona = Zona.objects.get(slug=slug)
    Dispositivo.objects.filter(pk=zona.dispositivo_id).update(texto=texto)


def desatualizada(slug):
    desenho = publicado(slug)
    texto = LeitorDaLei.from_settings().da_zona(desenho.zona)
    return DesenhoDaZona.service.desatualizado(desenho, texto)


def slugs(usuario, filtro=""):
    lista = ServicoDaConferencia.from_settings().lista(usuario, filtro)
    return [linha["dados"].zona.slug for linha in lista["linhas"]]


# --- Lista -----------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-050")
def test_lista_abre_no_que_falta_conferir_e_os_filtros_contam(mesa):
    usuario = mesa.usuario
    assert slugs(usuario) == ["zr1", "zr2", "ze", "zi"]
    mesa.guardar("zr1", "conferida")
    mesa.guardar("zr2", "divergente", "Falta a quadra 5.")
    # a que a pessoa já decidiu sai do trabalho, mesmo divergente
    assert slugs(usuario) == ["ze", "zi"]
    # e volta quando a lei muda
    mudar_a_lei("zr1")
    assert slugs(usuario) == ["zr1", "ze", "zi"]
    assert slugs(usuario, "desatualizadas") == ["zr1"]
    assert slugs(usuario, "divergentes") == ["zr2"]
    assert slugs(usuario, "conferidas") == ["zr1"]
    Zona.objects.filter(slug="zi").update(dispositivo=None)
    assert slugs(usuario, "sem-memorial") == ["zi"]
    lista = ServicoDaConferencia.from_settings().lista(usuario, "não existe")
    assert lista["filtro"] == "a-conferir"
    assert {f["rotulo"]: f["quantas"] for f in lista["filtros"]} == {
        "A conferir": 3,
        "A lei mudou": 2,
        "Divergentes": 1,
        "Sem memorial vigente": 1,
        "Conferidas": 1,
        "Sem desenho no mapa": 0,
        "Todas": 4,
    }


@pytest.mark.spec("ZON-ATU-050", "ZON-ATU-053")
def test_zona_sem_desenho_tem_filtro_proprio_e_nao_se_confere(mesa, rui):  # noqa: F811
    publicada = Zona.objects.get(slug="ze")
    publicada.pk, publicada.slug, publicada.nome = None, "nova", "ZE, Nova"
    publicada.save(force_insert=True)
    assert "nova" not in slugs(mesa.usuario)
    assert slugs(mesa.usuario, "sem-desenho") == ["nova"]
    html = rui.html(f"{LISTA}/nova")
    assert 'data-zon="sem-desenho"' in html and 'name="conferencia"' not in html
    assert "Memorial descritivo de ze." in html
    with pytest.raises(ValidationError, match="não tem desenho"):
        mesa.guardar("nova", "conferida")


# --- Conferir --------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-051", "ZON-ATU-068")
def test_conferir_guarda_quem_quando_e_o_texto_lido(mesa, fila):  # noqa: F811
    fila.pedidos.clear()
    antes = timezone.now()
    desenho = mesa.guardar("zr1", "conferida", "  Visto \n em campo. ")
    desenho.refresh_from_db()
    assert desenho.conferencia == Conferencia.CONFERIDA
    assert desenho.observacao == "Visto em campo."
    assert desenho.conferido_por == mesa.usuario and desenho.conferido_em >= antes
    assert desenho.impressao_conferida == desenho.impressao_digital
    assert fila.pedidos == [("pintar",)]
    # voltar atrás apaga os três
    desenho = mesa.guardar("zr1", "em_conferencia", "Visto em campo.")
    assert (desenho.conferido_por, desenho.conferido_em) == (None, None)
    assert desenho.impressao_conferida == ""


@pytest.mark.spec("ZON-ATU-051")
def test_divergente_exige_uma_observacao_escrita_agora(mesa):
    DesenhoDaZona.objects.filter(zona__slug="zr1").update(observacao="A rua mudou.")
    for observacao in ("", "   ", "A rua mudou."):
        with pytest.raises(ValidationError, match="no que o desenho difere"):
            mesa.guardar("zr1", "divergente", observacao)
    mesa.guardar("zr1", "divergente", "A rua mudou, e falta a quadra 5.")
    # confirmar a mesma divergência, sem nada novo, pode
    mesa.guardar("zr1", "divergente", "A rua mudou, e falta a quadra 5.")
    # com a lei mudada, a explicação antiga fala de outro texto
    mudar_a_lei("zr1")
    with pytest.raises(ValidationError, match="no que o desenho difere"):
        mesa.guardar("zr1", "divergente", "A rua mudou, e falta a quadra 5.")


@pytest.mark.spec("ZON-ATU-051", "ZON-ATU-053")
@pytest.mark.parametrize(
    "escrita, guardada",
    [
        ("<falta a quadra 5>", "< falta a quadra 5>"),
        (
            "O lado <da Rua 106 &lt;b&gt; ficou fora.",
            "O lado < da Rua 106 < b> ficou fora.",
        ),
        ("Recuo < 12 m, quadra 5 & 6", "Recuo < 12 m, quadra 5 & 6"),
    ],
)
def test_a_gravacao_nao_corta_o_que_foi_escrito(mesa, escrita, guardada):
    visto = mesa.ver("zr1")
    mesa.guardar("zr1", "divergente", escrita, visto)
    assert publicado("zr1").observacao == guardada
    # nem o segundo clique deixa de reconhecer o primeiro
    mesa.guardar("zr1", "divergente", escrita, visto)


@pytest.mark.spec("ZON-ATU-051", "ZON-ATU-090")
@pytest.mark.parametrize(
    "conferencia, observacao, campo",
    [("outra", "", "conferencia"), ("conferida", "x" * 1001, "observacao")],
)
def test_valores_fora_do_que_a_tela_oferece(mesa, conferencia, observacao, campo):
    with pytest.raises(ValidationError) as recusa:
        mesa.guardar("zr1", conferencia, observacao)
    assert list(recusa.value.message_dict) == [campo]
    assert publicado("zr1").conferencia == Conferencia.EM_CONFERENCIA


@pytest.mark.spec("ZON-ATU-052")
@pytest.mark.parametrize("conferencia", ["conferida", "divergente"])
def test_conferir_com_a_lei_nova_tira_o_aviso_e_desfazer_o_devolve(mesa, conferencia):
    original = publicado("zr1").impressao_digital
    mudar_a_lei("zr1")
    assert desatualizada("zr1")
    mesa.guardar("zr1", conferencia, "Comparado com o texto novo.")
    assert not desatualizada("zr1")
    # o texto do desenho continua o de quando ele foi feito
    assert publicado("zr1").impressao_digital == original
    mesa.guardar("zr1", "em_conferencia")
    assert desatualizada("zr1")


@pytest.mark.spec("ZON-ATU-053")
def test_so_vale_para_o_que_a_pagina_mostrou(mesa):
    visto = mesa.ver("zr1")
    # outra pessoa concluiu primeiro
    mesa.guardar("zr1", "divergente", "Falta a quadra 5.")
    with pytest.raises(ValidationError, match="mudou depois que a página"):
        mesa.guardar("zr1", "conferida", retrato=visto)
    assert publicado("zr1").observacao == "Falta a quadra 5."
    # a lei mudou
    visto = mesa.ver("zr2")
    mudar_a_lei("zr2")
    with pytest.raises(ValidationError, match="mudou depois que a página"):
        mesa.guardar("zr2", "conferida", retrato=visto)
    # o desenho foi trocado
    visto = mesa.ver("ze")
    zona = Zona.objects.get(slug="ze")
    DesenhoDaZona.service.publicar(
        DesenhoDaZona(
            zona=zona, geometria=publicado("zi").geometria, origem="base", fonte="x"
        )
    )
    with pytest.raises(ValidationError, match="mudou depois que a página"):
        mesa.guardar("ze", "conferida", retrato=visto)


@pytest.mark.spec("ZON-ATU-053")
def test_espera_o_mapa_que_esta_sendo_atualizado(mesa, monkeypatch):
    visto, trava = mesa.ver("zr1"), TravaDeTeste(False)
    monkeypatch.setattr(DesenhoDaZona.service, "trava", trava)
    with pytest.raises(ValidationError, match="sendo atualizado"):
        mesa.guardar("zr1", "conferida", retrato=visto)
    assert trava.vezes == trava.NA_TELA
    assert publicado("zr1").conferido_em is None


@pytest.mark.spec("ZON-ATU-053")
def test_trecho_da_lei_trocado_enquanto_esperava_a_vez(mesa):
    visto, aberta = mesa.ver("zr1"), Zona.objects.get(slug="zr1")
    outra = Zona.objects.get(slug="zr2")
    Zona.objects.filter(slug="zr1").update(dispositivo=outra.dispositivo_id)
    with pytest.raises(ValidationError, match="mudou depois que a página"):
        mesa.servico.conferir(mesa.usuario, aberta, "conferida", "", visto)


@pytest.mark.spec("ZON-ATU-053")
def test_o_segundo_clique_nao_e_recusado(mesa, fila):  # noqa: F811
    for slug, conferencia in (
        ("zr1", "conferida"),
        ("zr2", "divergente"),
        ("ze", "em_conferencia"),
    ):
        visto = mesa.ver(slug)
        fila.pedidos.clear()
        primeiro = mesa.guardar(slug, conferencia, "Falta algo.", visto)
        segundo = mesa.guardar(slug, conferencia, "Falta algo.", visto)
        assert segundo.anotado_em == primeiro.anotado_em, slug
        assert fila.pedidos == [("pintar",)]
        # outra conclusão, com a página velha, continua recusada
        with pytest.raises(ValidationError, match="mudou depois que a página"):
            mesa.guardar(slug, "divergente", "Outra coisa.", visto)


@pytest.mark.spec("ZON-ATU-053")
def test_o_mesmo_pedido_de_outra_pessoa_ou_com_outra_lei_e_recusado(mesa):
    visto = mesa.ver("zr1")
    mesa.guardar("zr1", "conferida", "Vista.", visto)
    mudar_a_lei("zr1")
    with pytest.raises(ValidationError, match="mudou depois que a página"):
        mesa.guardar("zr1", "conferida", "Vista.", visto)
    visto = mesa.ver("zr2")
    mesa.guardar("zr2", "conferida", "Vista.", visto)
    DesenhoDaZona.objects.filter(zona__slug="zr2").update(conferido_por=None)
    with pytest.raises(ValidationError, match="mudou depois que a página"):
        mesa.guardar("zr2", "conferida", "Vista.", visto)


@pytest.mark.spec("ZON-ATU-057")
def test_sem_texto_que_a_descreva_nao_ha_como_conferir(mesa, rui):  # noqa: F811
    Zona.objects.filter(slug="zi").update(dispositivo=None)
    with pytest.raises(ValidationError, match="não pode ser dada como conferida"):
        mesa.guardar("zi", "conferida")
    html = rui.html(f"{LISTA}/zi")
    assert 'data-zon="sem-texto"' in html and 'value="conferida"' not in html
    assert mesa.guardar("zi", "divergente", "Sem parágrafo.").conferido_em


@pytest.mark.spec("ZON-ATU-055")
def test_a_proxima_segue_o_filtro_e_acaba(mesa):
    servico = ServicoDaConferencia.from_settings()

    def proxima(slug, filtro=""):
        return servico.proxima(mesa.usuario, slug, filtro)

    mesa.guardar("ze", "conferida")
    assert proxima("zr2") == f"{LISTA}/zi"
    # depois da última, a primeira que ainda falta
    assert proxima("zi") == f"{LISTA}/zr1"
    for slug in ("zr1", "zr2", "zi"):
        mesa.guardar(slug, "divergente", f"Falta algo em {slug}.")
    assert proxima("zi") == ""
    # na consulta, a última encerra
    assert proxima("zr1", "divergentes") == f"{LISTA}/zr2?filtro=divergentes"
    assert proxima("zi", "divergentes") == ""


# --- O que não desfaz a conferência ----------------------------------------------------


@pytest.mark.spec("ZON-ATU-056", "ZON-ATU-049")
def test_publicacao_e_volta(prefeitura, mesa):  # noqa: F811
    mesa.guardar("zr1", "conferida")
    mesa.guardar("zi", "divergente", "Falta a quadra 5.")
    mesa.guardar("zr2", "conferida")
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(faixa=FAIXA, zi=("ZI", quadrado(800, 0, 300))))
    prefeitura.aceitar(arquivo, destino="ze", para="ZE")
    prefeitura.aceitar(arquivo, para="")
    publicacao = prefeitura.publicar(arquivo)
    # a que não mudou continua conferida; a que perdeu área falta conferir de novo
    assert publicado("zr1").conferencia == Conferencia.CONFERIDA
    assert publicado("zr2").conferencia == Conferencia.EM_CONFERENCIA
    assert publicado("zr2").conferido_por is None
    # a divergência de uma pessoa continua sendo dela
    assert publicado("zi").conferencia == Conferencia.DIVERGENTE
    assert publicado("zi").conferido_por == mesa.usuario
    mesa.guardar("zr2", "conferida")
    prefeitura.desfazer(publicacao)
    # o contorno voltou ao de antes, e a conferência feita nele também
    assert publicado("zr2").conferencia == Conferencia.CONFERIDA


@pytest.mark.spec("ZON-ATU-056")
def test_conferida_depois_da_publicacao_com_o_mesmo_contorno_nao_se_perde(
    prefeitura, mesa  # noqa: F811
):
    zona_publicada("parque", "ZR-03", quadrado(100, 100, 200), recortavel=False)
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(nova=("ZE", quadrado(100, 100))))
    prefeitura.aceitar(arquivo, destino="ze")
    publicacao = prefeitura.publicar(arquivo)
    mudar_a_lei("parque")
    mesa.guardar("parque", "conferida", "Visto com a lei nova.")
    prefeitura.desfazer(publicacao)
    desenho = publicado("parque")
    assert desenho.conferencia == Conferencia.CONFERIDA
    assert desenho.conferido_por == mesa.usuario
    assert desenho.observacao == "Visto com a lei nova."
    assert not desatualizada("parque")


@pytest.mark.spec("ZON-ATU-056")
def test_retirada_depois_da_publicacao_tambem_fica(prefeitura, mesa):  # noqa: F811
    zona_publicada("parque", "ZR-03", quadrado(100, 100, 200), recortavel=False)
    mesa.guardar("parque", "conferida")
    mesa.guardar("zr1", "conferida", "De antes.")
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(nova=("ZE", quadrado(100, 100))))
    prefeitura.aceitar(arquivo, destino="ze")
    publicacao = prefeitura.publicar(arquivo)
    mesa.guardar("parque", "em_conferencia", "Preciso rever.")
    mesa.guardar("zr1", "em_conferencia", "Com a área nova.")
    prefeitura.desfazer(publicacao)
    parque = publicado("parque")
    assert parque.conferencia == Conferencia.EM_CONFERENCIA
    assert parque.observacao == "Preciso rever." and parque.conferido_por is None
    # o contorno que saiu leva com ele o que se disse dele
    assert publicado("zr1").conferencia == Conferencia.CONFERIDA
    assert publicado("zr1").observacao == "De antes."


@pytest.mark.spec("ZON-ATU-049", "ZON-ATU-052")
def test_divergencia_herdada_guarda_o_texto_de_que_o_desenho_foi_feito(
    prefeitura, mesa  # noqa: F811
):
    original = publicado("zi").impressao_digital
    mudar_a_lei("zi")
    mesa.guardar("zi", "divergente", "Falta a quadra 5.")
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(zi=("ZI", quadrado(800, 0, 300))))
    prefeitura.aceitar(arquivo, para="")
    prefeitura.publicar(arquivo)
    desenho = publicado("zi")
    assert desenho.conferencia == Conferencia.DIVERGENTE
    assert desenho.impressao_digital == original and not desatualizada("zi")
    # desfeita a divergência, o aviso de que a lei mudou volta
    mesa.guardar("zi", "em_conferencia")
    assert desatualizada("zi")


@pytest.mark.spec("ZON-ATU-051", "ZON-ATU-053")
def test_confirmar_a_divergencia_no_contorno_novo_fica_registrado(
    prefeitura, mesa  # noqa: F811
):
    mesa.guardar("zi", "divergente", "Falta a quadra 5.")
    aberta_antes = mesa.ver("zi")
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(zi=("ZI", quadrado(800, 0, 300))))
    prefeitura.aceitar(arquivo, para="")
    prefeitura.publicar(arquivo)
    herdado = publicado("zi")
    assert herdado.conferido_em < herdado.publicado_em
    # a página aberta antes mostrava outro contorno
    with pytest.raises(ValidationError, match="mudou depois que a página"):
        mesa.guardar("zi", "divergente", "Falta a quadra 5.", aberta_antes)
    mesa.guardar("zi", "divergente", "Falta a quadra 5.")
    assert publicado("zi").conferido_em > herdado.publicado_em


@pytest.mark.spec("ZON-ATU-056")
def test_conferida_depois_de_receber_a_area_que_ja_tinha_por_baixo(
    prefeitura, mesa  # noqa: F811
):
    parque = quadrado(100, 100, 200)
    zona_publicada("parque", "ZR-03", parque, recortavel=False)
    ExecutorDaPintura.from_settings().executar()
    mesa.guardar("zr1", "conferida", "De antes.")
    prefeitura.enviar(areas(parque=("ZR-03", parque)))
    arquivo = prefeitura.enviar(areas())
    prefeitura.aceitar(arquivo, destino="zr1")
    antes = publicado("zr1")
    publicacao = prefeitura.publicar(arquivo)
    novo = publicado("zr1")
    # o que se vê mudou, e o contorno, não
    assert novo.pk != antes.pk and novo.geometria == antes.geometria
    assert novo.conferencia == Conferencia.EM_CONFERENCIA
    mesa.guardar("zr1", "divergente", "Medida em campo.")
    prefeitura.desfazer(publicacao)
    assert publicado("zr1").pk == antes.pk
    assert publicado("zr1").conferencia == Conferencia.DIVERGENTE
    assert publicado("zr1").observacao == "Medida em campo."


def test_a_versao_anterior_ainda_grava_com_o_banco_migrado(prefeitura):  # noqa: F811
    # num deploy que não vingou, ela volta a operar sem conhecer as colunas novas
    novas = ("impressao_conferida", "conferido_por", "conferido_em", "anotado_em")
    for nome in novas:
        campo = DesenhoDaZona._meta.get_field(nome)
        assert campo.null or campo.has_db_default(), nome


# --- Pintura ---------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-068")
def test_a_tarefa_repinta_com_a_lei_de_hoje(prefeitura):  # noqa: F811
    zona_publicada("velha", "ZI", quadrado(80, 80, 150), recortavel=False)
    executor = ExecutorDaPintura.from_settings()
    assert executor.executar() == ["zr1"]
    assert executor.executar() == []
    zr1 = Zona.objects.get(slug="zr1")
    Dispositivo.objects.filter(pk=zr1.dispositivo_id).update(
        inicio_vigencia=date(2018, 6, 5)
    )
    assert sorted(executor.executar()) == ["velha", "zr1"]
    assert publicado("velha").pintura["coordinates"] == []
    executor.trava = TravaDeTeste(False)
    with pytest.raises(TravaOcupada):
        executor.executar()


@pytest.mark.spec("ZON-ATU-068", "ZON-ATU-082")
def test_a_pintura_vai_para_a_fila_sem_arquivo(
    monkeypatch, django_capture_on_commit_callbacks
):
    from cmj.zoneamento import tasks
    from cmj.zoneamento.services.s_fila import FilaDoZoneamento

    pedidos = []
    monkeypatch.setattr(
        tasks.task_zoneamento_pintar, "apply_async", lambda *a, **o: pedidos.append(a)
    )
    with django_capture_on_commit_callbacks(execute=True):
        FilaDoZoneamento().pintar()
        assert pedidos == []
    assert pedidos == [()]

    def quebrada(*_, **__):
        raise ConnectionError("redis")

    monkeypatch.setattr(tasks.task_zoneamento_pintar, "apply_async", quebrada)
    with django_capture_on_commit_callbacks(execute=True):
        FilaDoZoneamento().pintar()


# --- Telas -----------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-050", "ZON-ATU-051", "ZON-ATU-060")
def test_lista_e_pagina_legiveis_sem_javascript(mesa, rui):  # noqa: F811
    mesa.guardar("zr1", "conferida")
    html = rui.html(LISTA)
    assert "A conferir (3)" in html and f'href="{LISTA}/zr2"' in html
    assert f'href="{LISTA}/zr1"' not in html
    conferidas = rui.html(f"{LISTA}?filtro=conferidas")
    assert f'href="{LISTA}/zr1?filtro=conferidas"' in conferidas
    assert "op-zon@exemplo.invalid" in conferidas
    pagina = rui.html(f"{LISTA}/zr2")
    assert "Memorial descritivo de zr2." in pagina
    assert 'data-vue-island="zoneamento-conferencia"' in pagina
    assert "Aparece no mapa público" in pagina
    assert rui.get(f"{LISTA}/nao-existe").status_code == 404
    # o item do menu da tela fica marcado
    assert f'href="{LISTA}" aria-current="page"' in pagina


@pytest.mark.spec("ZON-ATU-051", "ZON-ATU-055")
def test_guardar_pela_pagina_e_seguir(mesa, rui):  # noqa: F811
    def enviar(slug, **campos):
        dados = {"retrato": mesa.ver(slug), "filtro": "a-conferir", **campos}
        return rui.cliente.post(f"{LISTA}/{slug}", dados)

    resposta = enviar("zr1", conferencia="conferida", seguir="1")
    assert (resposta.status_code, resposta["Location"]) == (302, f"{LISTA}/zr2")
    assert publicado("zr1").conferencia == Conferencia.CONFERIDA
    resposta = enviar("zr2", conferencia="conferida")
    assert resposta["Location"] == f"{LISTA}/zr2"
    enviar("ze", conferencia="conferida")
    resposta = enviar("zi", conferencia="conferida", seguir="1")
    assert resposta["Location"] == LISTA
    html = rui.html(LISTA)
    assert "Não há outra zona neste filtro" in html
    assert "Nenhuma zona falta conferir" in html


@pytest.mark.spec("ZON-ATU-055")
def test_na_consulta_a_ultima_nao_diz_que_nao_ha_outra(mesa, rui):  # noqa: F811
    for slug in ("zr1", "zi"):
        mesa.guardar(slug, "divergente", f"Falta algo em {slug}.")
    dados = {
        "retrato": mesa.ver("zi"),
        "filtro": "divergentes",
        "conferencia": "divergente",
        "observacao": "Falta algo em zi.",
        "seguir": "1",
    }
    resposta = rui.cliente.post(f"{LISTA}/zi", dados)
    assert resposta["Location"] == f"{LISTA}?filtro=divergentes"
    html = rui.html(resposta["Location"])
    assert "Divergentes (2)" in html
    assert "Esta era a última zona deste filtro." in html
    assert "Não há outra zona" not in html


@pytest.mark.spec("ZON-ATU-053")
def test_recusa_mostra_o_de_agora_sem_perder_o_que_foi_escrito(mesa, rui):  # noqa: F811
    velho = mesa.ver("zr1")
    mesa.guardar("zr1", "divergente", "Falta a quadra 5.")
    dados = {
        "retrato": velho,
        "conferencia": "conferida",
        "observacao": "Tudo certo <b>",
    }
    resposta = rui.cliente.post(f"{LISTA}/zr1", dados)
    html = resposta.content.decode()
    assert resposta.status_code == 400 and "mudou depois que a página" in html
    assert "Tudo certo &lt;b&gt;" in html and "“Falta a quadra 5.”" in html
    # guardar de novo vale para o que a página passou a mostrar
    assert mesa.ver("zr1") in html
    # o erro do campo fica no campo
    resposta = rui.cliente.post(
        f"{LISTA}/zr2", {"retrato": mesa.ver("zr2"), "conferencia": "divergente"}
    )
    assert "v8-erro-campo" in resposta.content.decode()


@pytest.mark.spec("ZON-ATU-053")
def test_com_o_mapa_ocupado_fica_o_que_a_pessoa_viu(
    mesa, rui, monkeypatch  # noqa: F811
):
    visto = mesa.ver("zr1")
    mudar_a_lei("zr1")
    trava = DesenhoDaZona.service.trava
    monkeypatch.setattr(DesenhoDaZona.service, "trava", TravaDeTeste(False))
    dados = {"retrato": visto, "conferencia": "conferida", "observacao": "Vista."}
    html = rui.cliente.post(f"{LISTA}/zr1", dados).content.decode()
    # guardar de novo não pode valer para um texto que ninguém comparou
    assert "sendo atualizado" in html and "Vista." in html
    assert visto in html and mesa.ver("zr1") not in html
    monkeypatch.setattr(DesenhoDaZona.service, "trava", trava)
    resposta = rui.cliente.post(f"{LISTA}/zr1", dados)
    assert "mudou depois que a página" in resposta.content.decode()


@pytest.mark.spec("ZON-ATU-053")
def test_zona_que_saiu_do_mapa_enquanto_se_escrevia(mesa, rui):  # noqa: F811
    dados = {
        "retrato": mesa.ver("zi"),
        "conferencia": "divergente",
        "observacao": "Falta a <b>quadra 5.",
    }
    DesenhoDaZona.service.retirar(publicado("zi"))
    resposta = rui.cliente.post(f"{LISTA}/zi", dados)
    html = resposta.content.decode()
    assert resposta.status_code == 400 and "não tem desenho no mapa" in html
    assert "Falta a &lt;b&gt;quadra 5." in html and 'data-zon="escrito"' in html
    # quem só abre a página não vê recusa nenhuma
    assert 'data-zon="escrito"' not in rui.html(f"{LISTA}/zi")


@pytest.mark.spec("ZON-ATU-089", "ZON-ATU-090")
def test_so_quem_opera_abre_e_confere(mesa, operador, django_user_model):  # noqa: F811
    mesa.guardar("zr1", "conferida")
    testador = django_user_model.objects.create_user("t-conf@exemplo.invalid", "x")
    testador.groups.add(Group.objects.get(name=GROUP_V8_TESTADORES))
    testador = django_user_model.objects.get(pk=testador.pk)
    comum = django_user_model.objects.create_user("c-conf@exemplo.invalid", "x")
    cookie = s_portal.cookie_ativar(operador)["value"]
    for usuario, codigo in ((None, 302), (comum, 403), (testador, 403)):
        navegador = Navegador(usuario, cookie=False).ligar(cookie)
        for endereco in (LISTA, f"{LISTA}/zr1"):
            assert navegador.get(endereco).status_code == codigo, endereco
        assert navegador.cliente.post(f"{LISTA}/zr1").status_code == codigo
        if usuario is not None:
            with pytest.raises(PermissionDenied):
                Mesa(usuario).guardar("zr2", "conferida", retrato="")
    # sem o cookie, a rota não existe; e a gravação pede proteção contra falsificação
    assert Navegador(operador, cookie=False).get(LISTA).status_code == 404
    com_csrf = Navegador(operador, csrf=True)
    assert com_csrf.cliente.post(f"{LISTA}/zr2").status_code == 403
    # quem só lê o mapa vê a situação, e não quem conferiu nem quando
    navegador = Navegador(testador)
    publico = navegador.html("/zoneamento")
    desenhos = navegador.get("/v8/zoneamento/desenhos/").content.decode()
    assert "Conferida" in publico
    for texto in (publico, desenhos):
        assert "op-zon@exemplo" not in texto and "conferido" not in texto


@pytest.mark.spec("ZON-ATU-050")
def test_divergencia_sem_autor_diz_que_veio_do_sistema(mesa, rui):  # noqa: F811
    DesenhoDaZona.objects.filter(zona__slug="ze").update(
        conferencia=Conferencia.DIVERGENTE
    )
    assert "marcada pelo sistema" in rui.html(f"{LISTA}?filtro=divergentes")
    antigo = timezone.now() - timedelta(days=3)
    DesenhoDaZona.objects.filter(zona__slug="ze").update(conferido_em=antigo)
    # a conta de quem conferiu pode ter sido excluída
    html = rui.html(f"{LISTA}?filtro=divergentes")
    assert "marcada pelo sistema" not in html
