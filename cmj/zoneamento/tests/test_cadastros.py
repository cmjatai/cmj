"""O cadastro de tipos e de zonas e a carga que não o altera
(docs/specs/zoneamento/atualizacao.md, ZON-ATU-054, 063 a 070 e 089)."""

import re
from datetime import date
from pathlib import Path

import pytest
from django.apps import apps
from django.conf import settings
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import ProtectedError
from django.db.models.signals import post_delete

from cmj.globalrules import GROUP_V8_TESTADORES
from cmj.v8.services import s_portal
from cmj.zoneamento.importacao.legenda import SiglaDoTipo
from cmj.zoneamento.models import DesenhoDaZona, MudancaDoArquivo, TipoDeZona, Zona
from cmj.zoneamento.services.s_cadastro import PaletaDeCores, ServicoDoTipo
from cmj.zoneamento.services.s_dados import DadosVersionados
from cmj.zoneamento.services.s_lei import LeitorDaLei
from cmj.zoneamento.services.s_trechos import CatalogoDeTrechos

# as cenas são as do fluxo do arquivo
from cmj.zoneamento.tests.amostras import LeiDeTeste
from cmj.zoneamento.tests.test_arquivos import (  # noqa: F401
    FAIXA,
    Situacao,
    TravaDeTeste,
    areas,
    cidade,
    criar_zona,
    fila,
    operador,
    prefeitura,
    publicado,
    quadrado,
    resumo,
    revisao,
    zona_publicada,
)
from cmj.zoneamento.tests.test_carga import (  # noqa: F401
    Conferencia,
    DadosDeTeste,
    carga,
    dados,
    lei,
)
from cmj.zoneamento.tests.test_conferencia import Mesa
from cmj.zoneamento.tests.test_telas_arquivos import Navegador, rui  # noqa: F401
from sapl.compilacao.models import Dispositivo

pytestmark = pytest.mark.django_db

ZONAS, TIPOS = "/admin/zoneamento/zonas", "/admin/zoneamento/tipos"


class Cadastro:
    """Uma pessoa cuidando do cadastro pelo serviço, como as telas fazem."""

    def __init__(self, usuario):
        self.usuario = usuario

    def alterar(self, registro, **campos):
        for campo, valor in campos.items():
            setattr(registro, campo, valor)
        return registro.service.salvar(self.usuario, registro, {}, False)

    def criar(self, model, **campos):
        return model.service.salvar(self.usuario, model(**campos), {}, True)

    def excluir(self, registro):
        registro.service.excluir(self.usuario, registro)

    def nova_zona(self, nome="ZE, Nova", **campos):
        trecho = CatalogoDeTrechos().opcoes()[0]["chave"]
        padrao = {"tipo": tipo("ZE"), "dispositivo_id": trecho, "ordem": None}
        return self.criar(Zona, nome=nome, **{**padrao, **campos})


def tipo(sigla):
    return TipoDeZona.objects.get(sigla=sigla)


def zona(slug):
    return Zona.objects.get(slug=slug)


@pytest.fixture
def cadastro(prefeitura, operador):  # noqa: F811
    return Cadastro(operador)


def erros(recusa):
    return {campo: lista[0] for campo, lista in recusa.value.message_dict.items()}


# --- Tipos -----------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-063")
@pytest.mark.parametrize("sigla", ["ZR-05", "ZE", "ZIPQ", "ZEIA", "ZR-12"])
def test_toda_sigla_aceita_e_reconhecida_na_legenda(sigla):
    assert ServicoDoTipo.SIGLA.fullmatch(sigla)
    assert SiglaDoTipo([sigla]).ler(sigla) == sigla


@pytest.mark.spec("ZON-ATU-063", "ZON-ATU-054")
def test_criar_um_tipo(cadastro):
    novo = cadastro.criar(
        TipoDeZona,
        sigla=" zr-05 ",
        nome=" Zona   Residencial V",
        cor="zoneamento-azul",
        ordem=None,
    )
    assert (novo.sigla, novo.nome) == ("ZR-05", "Zona Residencial V")
    assert novo.ordem == 7  # no fim dos seis
    for sigla, motivo in (
        ("R-1", "como na lei"),
        ("ZR-5", "como na lei"),
        ("", "como na lei"),
        ("zr-05", "Já existe"),
    ):
        with pytest.raises(ValidationError) as recusa:
            cadastro.criar(
                TipoDeZona, sigla=sigla, nome="x", cor="zoneamento-cinza", ordem=1
            )
        assert motivo in erros(recusa)["sigla"]
    with pytest.raises(ValidationError) as recusa:
        cadastro.alterar(novo, sigla="ZR-06")
    assert "não muda" in erros(recusa)["sigla"]


@pytest.mark.spec("ZON-ATU-064")
def test_cor_so_da_paleta_e_sem_repetir(cadastro):
    for cor, motivo in (
        ("red", "da lista"),
        ("", "da lista"),
        ("zoneamento-ze", "já é de ZE"),
    ):
        with pytest.raises(ValidationError) as recusa:
            cadastro.criar(TipoDeZona, sigla="ZX", nome="x", cor=cor, ordem=1)
        assert motivo in erros(recusa)["cor"]
    assert cadastro.alterar(tipo("ZE"), cor="zoneamento-azul").cor == "zoneamento-azul"


@pytest.mark.spec("ZON-ATU-064")
def test_toda_cor_da_paleta_tem_token_nos_dois_modos():
    raiz = Path(settings.BASE_DIR).parent
    tema = raiz / "_frontend/v8/src/css/temas/oficial/tokens.css"
    css = tema.read_text("utf-8")
    for cor in PaletaDeCores.CORES:
        assert len(re.findall(rf"--cor-{cor}: #", css)) == 3, cor
    dos_dados = {t["cor"] for t in DadosVersionados().tipos}
    assert dos_dados <= set(PaletaDeCores.CORES)
    assert len(PaletaDeCores.CORES) - len(dos_dados) == 6


@pytest.mark.spec("ZON-ATU-067")
def test_tipo_em_uso_nao_e_excluido(cadastro, prefeitura):  # noqa: F811
    with pytest.raises(ValidationError, match="ZE tem 1 zona e não pode"):
        cadastro.excluir(tipo("ZE"))
    # o tipo recém-criado, que um arquivo em revisão já cita, sem zona ainda
    Zona.objects.filter(slug="zi").update(tipo=tipo("ZE"))
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(nova=("ZR-03", quadrado(3000, 0))))
    assert resumo(arquivo) == [("", "ZR-03", 1.0)]
    with pytest.raises(ValidationError, match="ainda não foram publicadas"):
        cadastro.excluir(tipo("ZR-03"))
    mudanca = arquivo.mudancas.get()
    MudancaDoArquivo.service.decidir(
        prefeitura.usuario, arquivo.pk, mudanca.pk, "recusada"
    )
    cadastro.excluir(tipo("ZR-03"))
    assert not TipoDeZona.objects.filter(sigla="ZR-03").exists()


@pytest.mark.spec("ZON-ATU-067")
def test_arquivo_superado_nao_segura_o_tipo(cadastro, prefeitura):  # noqa: F811
    prefeitura.enviar(areas())
    prefeitura.enviar(areas(nova=("ZR-03", quadrado(3000, 0))))
    prefeitura.enviar(areas(outra=("ZE", quadrado(5000, 0))))
    cadastro.excluir(tipo("ZR-03"))


@pytest.mark.spec("ZON-ATU-069")
def test_tipo_excluido_volta_a_ser_perguntado(cadastro, prefeitura):  # noqa: F811
    nova = areas(nova=("ZR-03", quadrado(3000, 0)))
    prefeitura.enviar(areas())
    primeiro = prefeitura.enviar(nova, fora_da_legenda=("ZR-03",))
    (falta,) = [c for c in primeiro.leitura["combinacoes"] if not c["origem"]]
    escolha = {falta["combinacao"]: "ZR-03"}
    prefeitura.servico.escolher(prefeitura.usuario, primeiro, [], escolha, True)
    assert prefeitura.ler(primeiro).situacao == Situacao.EM_REVISAO
    prefeitura.servico.descartar(prefeitura.usuario, primeiro)
    cadastro.excluir(tipo("ZR-03"))
    # a escolha do próprio arquivo não vale mais
    prefeitura.servico.ler_de_novo(prefeitura.usuario, primeiro)
    prefeitura.ler(primeiro)
    assert primeiro.situacao == Situacao.A_COMPLETAR
    (falta,) = [c for c in primeiro.leitura["combinacoes"] if not c["origem"]]
    assert falta["tipo"] is None


# --- Zonas -----------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-065")
def test_criar_uma_zona_preenche_o_que_falta(cadastro):
    primeira = cadastro.nova_zona(" ZE,   Rua Nova ", citacao=" Rua  Nova ")
    assert (primeira.nome, primeira.slug) == ("ZE, Rua Nova", "ze-rua-nova")
    assert (primeira.citacao, primeira.ordem) == ("Rua Nova", 2)
    assert cadastro.nova_zona("ZE, Rua Nova!").slug == "ze-rua-nova-2"
    assert cadastro.nova_zona("Outra", slug="Meu Endereço").slug == "meu-endereco"
    for campos, campo in (
        ({"nome": "ze, rua nova"}, "nome"),
        ({"nome": ""}, "nome"),
        ({"nome": "x" * 161}, "nome"),
        ({"slug": "zr1"}, "slug"),
        ({"citacao": "x" * 121}, "citacao"),
        ({"dispositivo_id": None}, "dispositivo"),
        ({"dispositivo_id": 987654321}, "dispositivo"),
    ):
        with pytest.raises(ValidationError) as recusa:
            cadastro.nova_zona(**{"nome": "Mais uma", **campos})
        assert list(erros(recusa)) == [campo], campos


@pytest.mark.spec("ZON-ATU-065")
def test_o_endereco_informado_nao_e_cortado(cadastro):
    # o form e o serviço aplicam as regras, uma depois da outra
    def criar(**campos):
        nova = Zona(
            tipo=tipo("ZE"),
            dispositivo_id=CatalogoDeTrechos().opcoes()[0]["chave"],
            ordem=None,
            **campos,
        )
        Zona.service.validar(cadastro.usuario, nova, {}, True)
        return Zona.service.salvar(cadastro.usuario, nova, {}, True)

    assert criar(nome="Uma", slug="a" * 80).slug == "a" * 80
    assert criar(nome="b" * 160).slug == "b" * 70
    assert criar(nome="b" * 159).slug == "b" * 70 + "-2"
    with pytest.raises(ValidationError) as recusa:
        criar(nome="Outra", slug="c" * 81)
    assert "até 80" in erros(recusa)["slug"]
    # o corte que cai entre duas palavras
    comeco = "d" * 69
    assert criar(nome=f"{comeco} Rua 5").slug == comeco
    assert criar(nome=f"{comeco} Rua 12").slug == comeco + "-2"


@pytest.mark.spec("ZON-ATU-065")
def test_zona_de_redacao_substituida_pode_ser_salva(cadastro):
    ze = zona("ze")
    antigo = ze.dispositivo
    novo = LeiDeTeste().substituir(
        antigo, "Texto novo.", LeiDeTeste("5", 2027).ta, date(2027, 1, 1)
    )
    assert not CatalogoDeTrechos().vigente(antigo.pk)
    assert cadastro.alterar(ze, nome="ZE, outro nome").dispositivo == antigo
    # a redação de hoje também pode, e o trecho antigo de outra zona, não
    with pytest.raises(ValidationError) as recusa:
        cadastro.alterar(zona("zi"), dispositivo_id=antigo.pk)
    assert list(erros(recusa)) == ["dispositivo"]
    assert (
        cadastro.alterar(zona("ze"), dispositivo_id=novo.pk).dispositivo_id == novo.pk
    )
    # e a zona que tem trecho não o perde
    with pytest.raises(ValidationError) as recusa:
        cadastro.alterar(zona("ze"), dispositivo_id=None)
    assert list(erros(recusa)) == ["dispositivo"]
    # a que já estava sem continua podendo ser corrigida
    Zona.objects.filter(slug="zi").update(dispositivo=None)
    assert cadastro.alterar(zona("zi"), nome="ZI, sem trecho").dispositivo is None


@pytest.mark.spec("ZON-ATU-065")
def test_a_lei_de_uma_zona_so_continua_na_lista_sem_o_vinculo(cadastro):
    outra = LeiDeTeste("4149", 2019)
    artigo = outra.dispositivo("Art. 2º", "")
    paragrafo = outra.dispositivo("§ 1º", "Zona do parque.", artigo)
    chaves = [o["chave"] for o in CatalogoDeTrechos().opcoes()]
    assert paragrafo.pk not in chaves

    class Dados:
        zonas = [{"dispositivo": paragrafo.pk}, {"dispositivo": None}]

    chaves = [o["chave"] for o in CatalogoDeTrechos(Dados()).opcoes()]
    assert paragrafo.pk in chaves


@pytest.mark.spec("ZON-ATU-066", "ZON-ATU-054")
def test_tipo_e_marca_travam_com_o_primeiro_desenho(cadastro, prefeitura):  # noqa: F811
    nova = cadastro.nova_zona()
    # sem desenho, ainda dá para corrigir, e ela vai para o fim do outro tipo
    cadastro.alterar(nova, tipo=tipo("ZI"), recortavel=False)
    assert nova.ordem == 2
    for campo, valor in (("tipo", tipo("ZI")), ("recortavel", False)):
        with pytest.raises(ValidationError) as recusa:
            cadastro.alterar(zona("ze"), **{campo: valor})
        assert "Não muda mais" in erros(recusa)[campo]
    with pytest.raises(ValidationError) as recusa:
        cadastro.alterar(zona("ze"), slug="outro")
    assert "não muda" in erros(recusa)["slug"]
    # fora do mapa, ela volta com o desenho antigo se a publicação for desfeita
    DesenhoDaZona.service.retirar(publicado("ze"))
    with pytest.raises(ValidationError):
        cadastro.alterar(zona("ze"), tipo=tipo("ZI"))


@pytest.mark.spec("ZON-ATU-066", "ZON-ATU-067")
def test_destino_de_uma_mudanca_nao_muda_de_tipo_nem_e_excluido(
    cadastro, prefeitura, revisao  # noqa: F811
):
    nova = criar_zona(prefeitura, revisao)
    prefeitura.aceitar(revisao, destino=nova.slug)
    with pytest.raises(ValidationError) as recusa:
        cadastro.alterar(zona(nova.slug), tipo=tipo("ZI"))
    assert list(erros(recusa)) == ["tipo"]
    with pytest.raises(ValidationError, match="é o destino de uma mudança"):
        cadastro.excluir(zona(nova.slug))
    # segunda barreira: se ainda assim mudasse, a publicação não sairia
    Zona.objects.filter(pk=nova.pk).update(tipo=tipo("ZI"))
    prefeitura.publicar(revisao)
    assert "não é mais do tipo ZE" in revisao.mensagem
    assert publicado(nova.slug) is None


@pytest.mark.spec("ZON-ATU-067")
def test_zona_com_desenho_fica_e_a_sem_desenho_sai(cadastro):
    nova = cadastro.nova_zona()
    cadastro.excluir(nova)
    assert not Zona.objects.filter(slug="ze-nova").exists()
    DesenhoDaZona.service.retirar(publicado("ze"))
    with pytest.raises(ValidationError, match="já teve desenho"):
        cadastro.excluir(zona("ze"))
    with pytest.raises(ProtectedError):
        zona("ze").delete()


@pytest.mark.spec("ZON-ATU-067")
def test_arquivo_superado_nao_segura_a_zona(
    cadastro, prefeitura, revisao  # noqa: F811
):
    nova = criar_zona(prefeitura, revisao)
    prefeitura.aceitar(revisao, destino=nova.slug)
    prefeitura.enviar(areas(outra=("ZI", quadrado(5000, 0))))
    # o tipo também deixa de estar preso
    cadastro.alterar(zona(nova.slug), tipo=tipo("ZI"))
    cadastro.excluir(zona(nova.slug))
    assert not Zona.objects.filter(slug=nova.slug).exists()
    for mudanca in revisao.mudancas.all():
        assert (mudanca.decisao, mudanca.destino, mudanca.lei) == ("pendente", None, "")
        assert mudanca.decidido_por is None and mudanca.decidido_em is None


@pytest.mark.spec("ZON-ATU-067")
def test_registro_que_outro_pedido_acabou_de_excluir(cadastro):
    nova = cadastro.nova_zona()
    # dois cliques no mesmo botão: os dois pedidos leram a zona antes de ela sair
    lidas = [zona(nova.slug) for _ in range(3)]
    cadastro.excluir(lidas[0])

    def excluida(sender, **_):
        pytest.fail("a auditoria registraria outra exclusão")

    post_delete.connect(excluida, sender=Zona)
    try:
        cadastro.excluir(lidas[1])
    finally:
        post_delete.disconnect(excluida, sender=Zona)
    for acao in (
        lambda: cadastro.alterar(lidas[2], nome="Outro"),
        lambda: Zona.service.validar(cadastro.usuario, lidas[2], {}, False),
    ):
        with pytest.raises(ValidationError, match="já foi excluído"):
            acao()
    assert not Zona.objects.filter(slug=nova.slug).exists()


@pytest.mark.spec("ZON-ATU-066")
def test_alterar_espera_a_vez_do_mapa(cadastro, monkeypatch):
    monkeypatch.setattr(Zona.service, "trava", TravaDeTeste(False))
    with pytest.raises(ValidationError, match="sendo atualizado"):
        cadastro.alterar(zona("ze"), nome="Outro")
    with pytest.raises(ValidationError, match="sendo atualizado"):
        cadastro.excluir(zona("ze"))
    # criar não depende dela: é o que se faz no meio de uma revisão
    assert cadastro.nova_zona().pk


@pytest.mark.spec("ZON-ATU-070", "ZON-ATU-068")
def test_trocar_de_trecho_devolve_a_conferencia(cadastro, fila):  # noqa: F811
    ze = zona("ze")
    artigo = ze.dispositivo.dispositivo_pai
    da_lei = LeiDeTeste()
    da_lei.ta, da_lei.ordem = ze.dispositivo.ta, 900000
    igual = da_lei.dispositivo("§ 8º", ze.dispositivo.texto, artigo)
    outro = da_lei.dispositivo("§ 9º", "Memorial descritivo de outro lugar.", artigo)
    texto = LeitorDaLei.from_settings().da_zona(ze)
    DesenhoDaZona.objects.filter(pk=publicado("ze").pk).update(
        conferencia="conferida",
        observacao="Vista em campo.",
        impressao_conferida=texto.impressao_digital,
        conferido_por=cadastro.usuario,
        conferido_em="2026-01-01T00:00:00Z",
    )
    fila.pedidos.clear()
    cadastro.alterar(zona("ze"), dispositivo_id=igual.pk)
    assert publicado("ze").conferencia == "conferida"
    cadastro.alterar(zona("ze"), dispositivo_id=outro.pk)
    desenho = publicado("ze")
    assert (desenho.conferencia, desenho.conferido_por) == ("em_conferencia", None)
    assert desenho.observacao == "Vista em campo." and desenho.anotado_em
    # a lei não mudou: mudou o vínculo
    novo = LeitorDaLei.from_settings().da_zona(zona("ze"))
    assert not DesenhoDaZona.service.desatualizado(desenho, novo)
    assert fila.pedidos == [("pintar",)] * 2


@pytest.mark.spec("ZON-ATU-070", "ZON-ATU-053")
def test_trocar_a_citacao_devolve_a_conferencia(cadastro):
    mesa = Mesa(cadastro.usuario)
    Dispositivo.objects.filter(pk=zona("ze").dispositivo_id).update(
        texto="Memorial descritivo - a Rua Um até o fim. A Rua Dois inteira."
    )
    cadastro.alterar(zona("ze"), citacao="Rua Um")
    mesa.guardar("ze", "conferida")
    # a mesma frase, citada de outro jeito, não muda o que se lê
    cadastro.alterar(zona("ze"), citacao="RUA UM")
    assert publicado("ze").conferencia == "conferida"
    visto = mesa.ver("ze")
    cadastro.alterar(zona("ze"), citacao="Rua Dois")
    assert publicado("ze").conferencia == "em_conferencia"
    assert publicado("ze").conferido_por is None
    with pytest.raises(ValidationError, match="mudou depois que a página"):
        mesa.guardar("ze", "conferida", retrato=visto)
    # mesmo sem conferência a devolver, quem está com a página aberta viu outras frases
    visto = mesa.ver("ze")
    cadastro.alterar(zona("ze"), citacao="Rua Um")
    with pytest.raises(ValidationError, match="mudou depois que a página"):
        mesa.guardar("ze", "conferida", retrato=visto)


@pytest.mark.spec("ZON-ATU-070", "ZON-ATU-056")
def test_a_volta_nao_traz_a_conferencia_de_outro_trecho(
    cadastro, prefeitura  # noqa: F811
):
    mesa = Mesa(cadastro.usuario)
    mesa.guardar("zr2", "conferida")
    mesa.guardar("zi", "conferida")
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(faixa=FAIXA, zi=None))
    prefeitura.aceitar(arquivo, destino="ze", para="ZE")
    prefeitura.aceitar(arquivo, para="")
    publicacao = prefeitura.publicar(arquivo)
    assert publicado("zi") is None
    trecho = zona("zr1").dispositivo_id
    for slug in ("zr2", "zi"):
        cadastro.alterar(zona(slug), dispositivo_id=trecho)
    prefeitura.desfazer(publicacao)
    for slug in ("zr2", "zi"):
        desenho = publicado(slug)
        assert (desenho.conferencia, desenho.conferido_por) == ("em_conferencia", None)
        texto = LeitorDaLei.from_settings().da_zona(desenho.zona)
        assert not DesenhoDaZona.service.desatualizado(desenho, texto)


@pytest.mark.spec("ZON-ATU-070", "ZON-ATU-052")
def test_trocar_o_vinculo_nao_tira_o_aviso_de_que_a_lei_mudou(
    cadastro, prefeitura  # noqa: F811
):
    def desatualizada(slug):
        texto = LeitorDaLei.from_settings().da_zona(zona(slug))
        return DesenhoDaZona.service.desatualizado(publicado(slug), texto)

    def redacao(slug, texto):
        chave = zona(slug).dispositivo_id
        Dispositivo.objects.filter(pk=chave).update(texto=texto)

    mesa = Mesa(cadastro.usuario)
    redacao("ze", "Memorial descritivo - a Rua Um inteira.")
    cadastro.alterar(zona("ze"), citacao="Rua Um")
    for slug in ("ze", "zi"):
        mesa.guardar(slug, "conferida")
    # a lei nova muda o nome da via, e a citação tem de ser corrigida para haver o que ler
    redacao("ze", "Memorial descritivo - a Avenida Um, até o rio.")
    redacao("zi", "Memorial descritivo de outro perímetro.")
    cadastro.alterar(zona("ze"), citacao="Avenida Um")
    cadastro.alterar(zona("zi"), dispositivo_id=zona("zr1").dispositivo_id)
    for slug in ("ze", "zi"):
        assert publicado(slug).conferencia == "em_conferencia"
        assert desatualizada(slug), slug
        # só a conferência de uma pessoa tira o aviso
        mesa.guardar(slug, "conferida")
        assert not desatualizada(slug), slug


# --- Carga -----------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-054")
def test_carga_avisa_a_diferenca_e_nao_altera_o_cadastro(carga, dados):  # noqa: F811
    carga.carregar()
    Zona.objects.filter(slug="zr1").update(nome="ZR I, corrigida", ordem=9)
    TipoDeZona.objects.update(nome="Outro nome")
    dados.desenhar(zr1=quadrado(0, 0, 200), solta=quadrado(300, 0))
    resultado = carga.carregar()
    assert resultado.criados == []
    assert Zona.objects.get(slug="zr1").nome == "ZR I, corrigida"
    avisos = " ".join(resultado.avisos)
    assert "zr1: o cadastro difere dos dados em nome, ordem" in avisos
    assert "ZR-01: o cadastro difere dos dados em nome" in avisos
    # nome e ordem não mudam para que zona o desenho foi feito
    assert resultado.publicados == ["zr1"]


@pytest.mark.spec("ZON-ATU-054")
@pytest.mark.parametrize("campo", ["dispositivo", "recortavel"])
def test_desenho_feito_para_outro_cadastro_nao_entra(carga, dados, campo):  # noqa: F811
    carga.carregar()
    valor = None if campo == "dispositivo" else False
    Zona.objects.filter(slug="zr1").update(**{campo: valor})
    dados.desenhar(zr1=quadrado(0, 0, 200), solta=quadrado(300, 0))
    resultado = carga.carregar()
    assert resultado.publicados == []
    assert "foi feito para outro cadastro" in " ".join(resultado.avisos)


@pytest.mark.spec("ZON-ATU-054")
def test_nome_ou_cor_ja_usados_viram_aviso_sem_parar_a_carga(carga):  # noqa: F811
    TipoDeZona.objects.create(sigla="ZX", nome="x", ordem=1, cor="zona-zr-01")
    resultado = carga.carregar()
    assert resultado.criados == [] and len(resultado.trilhas) == 5
    avisos = " ".join(resultado.avisos)
    assert "ZR-01: não foi criado" in avisos and "zr1: falta o tipo ZR-01" in avisos
    TipoDeZona.objects.update(cor="outra")
    Zona.objects.create(
        slug="minha", nome="zr i (§ 1º)", ordem=1, tipo=TipoDeZona.objects.get()
    )
    resultado = carga.carregar()
    assert resultado.criados == ["ZR-01", "solta"]
    assert "zr1: não foi criado, porque zr i (§ 1º) já usa" in " ".join(
        resultado.avisos
    )


@pytest.mark.spec("ZON-ATU-056")
def test_carga_nao_apaga_o_que_uma_pessoa_conferiu(
    carga, dados, operador
):  # noqa: F811
    carga.carregar()
    publicados = DesenhoDaZona.objects.filter(situacao="publicado")
    for slug, conferencia in (("zr1", "conferida"), ("solta", "divergente")):
        publicados.filter(zona__slug=slug).update(
            conferencia=conferencia,
            observacao="Escrita por uma pessoa.",
            impressao_conferida="lida",
            conferido_por=operador,
            conferido_em="2026-01-01T00:00:00Z",
            anotado_em="2026-01-01T00:00:00Z",
        )
    # fonte, lei e observação dos dados mudam, e o contorno não
    dados.manifesto[0].update(leis=["Lei nº 2/2027"], observacao="Dos dados.")
    dados.escrever("zonas.json", dados.manifesto)
    resultado = carga.carregar()
    assert resultado.publicados == []
    assert resultado.alterados == ["zr1 (leis_aplicadas)"]
    zr1 = publicados.get(zona__slug="zr1")
    assert zr1.leis_aplicadas == ["Lei nº 2/2027"]
    assert (zr1.conferencia, zr1.observacao) == (
        Conferencia.CONFERIDA,
        "Escrita por uma pessoa.",
    )
    assert not carga.carregar().mudou
    # com outro contorno, a conferida volta a faltar conferir, e a divergência continua
    dados.desenhar(zr1=quadrado(0, 0, 200), solta=quadrado(300, 0, 150))
    assert carga.carregar().publicados == ["zr1", "solta"]
    zr1, solta = (publicados.get(zona__slug=s) for s in ("zr1", "solta"))
    assert (zr1.conferencia, zr1.conferido_em) == (Conferencia.EM_CONFERENCIA, None)
    assert zr1.observacao == "Escrita por uma pessoa."
    assert zr1.impressao_digital == "lida"
    assert solta.conferencia == Conferencia.DIVERGENTE
    assert solta.conferido_por == operador


@pytest.mark.spec("ZON-ATU-056", "ZON-DAD-061")
def test_carga_nao_apaga_a_observacao_de_quem_ainda_nao_concluiu(
    carga, dados, operador, fila  # noqa: F811
):
    mesa = Mesa(operador)
    carga.carregar()
    mesa.guardar("zr1", "em_conferencia", "Falta medir a divisa.")
    assert not carga.carregar().mudou
    assert publicado("zr1").observacao == "Falta medir a divisa."
    # o contorno muda, a observação segue, e as cargas seguintes também não a apagam
    mesa.guardar("zr1", "conferida", "Medida em campo.")
    dados.desenhar(zr1=quadrado(0, 0, 200), solta=quadrado(300, 0))
    assert carga.carregar().publicados == ["zr1"]
    assert not carga.carregar().mudou
    desenho = publicado("zr1")
    assert desenho.conferencia == Conferencia.EM_CONFERENCIA
    assert desenho.observacao == "Medida em campo."
    # também a de quem não concluiu
    dados.desenhar(zr1=quadrado(0, 0, 150), solta=quadrado(300, 0))
    assert carga.carregar().publicados == ["zr1"]
    assert publicado("zr1").observacao == "Medida em campo."
    assert not carga.carregar().mudou


@pytest.mark.spec("ZON-ATU-056")
def test_carga_acerta_a_divergencia_dos_dados_com_o_motivo(
    carga, dados, operador, fila  # noqa: F811
):
    carga.carregar()
    dados.manifesto[0].update(conferencia="divergente", observacao="Falta a quadra 5.")
    dados.manifesto[1].update(observacao="Outro motivo.")
    dados.escrever("zonas.json", dados.manifesto)
    Mesa(operador).guardar("solta", "divergente", "O meu motivo.")
    assert carga.carregar().alterados == ["zr1 (observacao, conferencia)"]
    zr1, solta = publicado("zr1"), publicado("solta")
    assert zr1.conferencia == Conferencia.DIVERGENTE and zr1.conferido_por is None
    assert zr1.observacao == "Falta a quadra 5."
    assert solta.observacao == "O meu motivo."


@pytest.mark.spec("ZON-ATU-061")
def test_trilha_com_parametros_nao_para_a_carga(carga):  # noqa: F811
    trilhas = apps.get_model("cms", "TrilhaDeRota").objects
    trilhas.filter(nome="zoneamento_conferencias").delete()
    for parametros in ("filtro=divergentes", "filtro=conferidas"):
        trilhas.create(nome="zoneamento_conferencias", parametros=parametros)
    assert "zoneamento_conferencias" in carga.carregar().trilhas
    assert trilhas.filter(nome="zoneamento_conferencias").count() == 3
    assert carga.carregar().trilhas == []


# --- Telas -----------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-054", "ZON-ATU-065", "ZON-ATU-066", "ZON-ATU-070")
def test_zona_pelo_crud_gerado(rui, cadastro):  # noqa: F811
    html = rui.html(f"{ZONAS}/novo")
    assert "Em branco, sai do nome" in html and "criada_em" not in html
    campos = {
        "nome": "ZE, Pela tela",
        "tipo": tipo("ZE").pk,
        "dispositivo": zona("ze").dispositivo_id,
        "recortavel": "on",
    }
    resposta = rui.cliente.post(f"{ZONAS}/novo", campos)
    nova = zona("ze-pela-tela")
    assert resposta["Location"] == f"{ZONAS}/{nova.pk}" and nova.ordem == 2
    # sem o trecho da lei, o erro fica no campo, e não vira página de erro
    sem_trecho = rui.cliente.post(
        f"{ZONAS}/novo", {**campos, "nome": "Outra", "dispositivo": ""}
    )
    assert sem_trecho.status_code == 200
    assert "v8-erro-campo" in sem_trecho.content.decode()
    # com desenho, o tipo e a marca não mudam, nem com o campo forjado
    ze = zona("ze")
    html = rui.html(f"{ZONAS}/{ze.pk}/editar")
    assert "Não muda mais" in html and "devolve a zona a “em conferência”" in html
    assert "Se as frases que a citam forem outras" in html
    assert 'name="slug"' not in html
    rui.cliente.post(
        f"{ZONAS}/{ze.pk}/editar",
        {**campos, "nome": "ZE, renomeada", "tipo": tipo("ZI").pk, "slug": "x"},
    )
    ze.refresh_from_db()
    assert (ze.nome, ze.tipo.sigla, ze.slug) == ("ZE, renomeada", "ZE", "ze")
    html = rui.html(ZONAS)
    assert "ZE, renomeada" in html
    detalhe = rui.html(f"{ZONAS}/{ze.pk}")
    assert 'href="/admin/zoneamento/conferencia/ze"' in detalhe


@pytest.mark.spec("ZON-ATU-065")
def test_editar_sem_mudar_nada_uma_zona_de_redacao_substituida(
    rui, cadastro  # noqa: F811
):
    ze = zona("ze")
    LeiDeTeste().substituir(
        ze.dispositivo, "Texto novo.", LeiDeTeste("5", 2027).ta, date(2027, 1, 1)
    )
    html = rui.html(f"{ZONAS}/{ze.pk}/editar")
    assert "como está hoje" in html
    # quem cria uma zona não vê o trecho que seria recusado
    assert f'<option value="{ze.dispositivo_id}"' in html
    assert f'<option value="{ze.dispositivo_id}"' not in rui.html(f"{ZONAS}/novo")
    resposta = rui.cliente.post(
        f"{ZONAS}/{ze.pk}/editar",
        {"nome": ze.nome, "dispositivo": ze.dispositivo_id, "ordem": ze.ordem},
    )
    assert resposta.status_code == 302


@pytest.mark.spec("ZON-ATU-054", "ZON-ATU-064", "ZON-ATU-067")
def test_tipo_pelo_crud_gerado(rui, cadastro):  # noqa: F811
    html = rui.html(f"{TIPOS}/novo")
    # só as cores que ninguém usa
    assert "zoneamento-azul" in html and 'value="zoneamento-ze"' not in html
    campos = {
        "sigla": "ZX-01",
        "nome": "Zona nova",
        "cor": "zoneamento-azul",
        "grupo": "outras",
    }
    rui.cliente.post(f"{TIPOS}/novo", campos)
    novo = tipo("ZX-01")
    lista = rui.html(TIPOS)
    assert "background: var(--cor-zoneamento-azul)" in lista and "Azul" in lista
    assert 'name="sigla"' not in rui.html(f"{TIPOS}/{novo.pk}/editar")
    # a recusa de excluir diz o motivo na própria página
    resposta = rui.cliente.post(f"{TIPOS}/{tipo('ZE').pk}/apagar")
    assert resposta.status_code == 200
    assert "não pode ser excluído" in resposta.content.decode()
    assert rui.cliente.post(f"{TIPOS}/{novo.pk}/apagar").status_code == 302
    assert not TipoDeZona.objects.filter(pk=novo.pk).exists()


@pytest.mark.spec("ZON-ATU-089", "ZON-ATU-083")
def test_so_quem_opera_abre_os_cadastros(
    cadastro, operador, django_user_model, revisao, prefeitura  # noqa: F811
):
    nova = criar_zona(prefeitura, revisao)
    type(revisao).objects.filter(pk=revisao.pk).update(titulo="Planta reservada")
    # o arquivo da Prefeitura em que ela nasceu não aparece
    assert "Planta reservada" not in Navegador(operador).html(f"{ZONAS}/{nova.pk}")
    testador = django_user_model.objects.create_user("t-cad@exemplo.invalid", "x")
    testador.groups.add(Group.objects.get(name=GROUP_V8_TESTADORES))
    testador = django_user_model.objects.get(pk=testador.pk)
    cookie = s_portal.cookie_ativar(operador)["value"]
    for usuario, codigo in ((None, 302), (testador, 403)):
        navegador = Navegador(usuario, cookie=False).ligar(cookie)
        for base, registro in ((ZONAS, nova), (TIPOS, nova.tipo)):
            for fim in ("", "/novo", f"/{registro.pk}", f"/{registro.pk}/editar"):
                assert navegador.get(base + fim).status_code == codigo, base + fim
            apagar = navegador.cliente.post(f"{base}/{registro.pk}/apagar")
            assert apagar.status_code == codigo
    outro = Cadastro(testador)
    for acao in (
        lambda: outro.alterar(zona("ze"), nome="x"),
        lambda: outro.excluir(tipo("ZE")),
        lambda: outro.nova_zona(),
    ):
        with pytest.raises(PermissionDenied):
            acao()


@pytest.mark.spec("ZON-ATU-060", "ZON-ATU-061")
def test_menu_marca_a_tela_do_cadastro(rui, cadastro):  # noqa: F811
    for base in (ZONAS, TIPOS):
        assert f'href="{base}" aria-current="page"' in rui.html(base)


def test_nenhum_dispositivo_da_compilacao_muda(cadastro):
    antes = list(Dispositivo.objects.order_by("pk").values())
    nova = cadastro.nova_zona()
    cadastro.alterar(nova, nome="Outra")
    cadastro.excluir(nova)
    assert list(Dispositivo.objects.order_by("pk").values()) == antes
