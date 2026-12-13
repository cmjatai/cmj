"""Carga no banco, publicação, acesso e commands (ZON-DAD-004, 006, 007, 026, 061 a 065 e
080)."""

import json
from datetime import date
from io import StringIO

import pytest
from django.contrib.auth.models import AnonymousUser, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.utils import timezone
from model_bakery import baker
from shapely.geometry import Polygon

from cmj.core.models import User
from cmj.zoneamento.importacao.geometria import ConversorGeoJson
from cmj.zoneamento.models import DesenhoDaZona, TipoDeZona, Zona
from cmj.zoneamento.services.s_carga import ServicoDeCarga
from cmj.zoneamento.services.s_dados import DadosVersionados
from cmj.zoneamento.services.s_lei import LeitorDaLei
from cmj.zoneamento.tests.amostras import (
    LeiDeTeste,
    MapaDeTeste,
    ViasDeTeste,
    quadrado,
)

pytestmark = pytest.mark.django_db

Situacao = DesenhoDaZona.Situacao
Conferencia = DesenhoDaZona.Conferencia


class DadosDeTeste(DadosVersionados):
    """Uma pasta de dados com uma zona do artigo e uma faixa sem texto."""

    def __init__(self, pasta, dispositivo):
        super().__init__(pasta)
        self.manifesto = [
            {
                "slug": "zr1",
                "tipo": "ZR-01",
                "nome": "ZR I (§ 1º)",
                "dispositivo": dispositivo,
                "leis": ["Lei Ordinária nº 1/2018"],
                "ordem": 1,
            },
            {
                "slug": "solta",
                "tipo": "ZR-01",
                "nome": "Área solta",
                "dispositivo": None,
                "conferencia": "divergente",
                "observacao": "Sem parágrafo.",
                "ordem": 2,
            },
        ]
        self.escrever("tipos.json", [self.tipo()])
        self.escrever("fontes.json", DadosVersionados().fontes)
        self.escrever("zonas.json", self.manifesto)
        self.desenhar(zr1=quadrado(0, 0), solta=quadrado(300, 0))

    @classmethod
    def tipo(cls):
        return {
            "sigla": "ZR-01",
            "nome": "Zona Residencial I",
            "ordem": 1,
            "cor": "zona-zr-01",
            "grupo": "art5",
        }

    def escrever(self, nome, conteudo):
        (self.pasta / nome).write_text(json.dumps(conteudo), "utf-8")

    def desenhar(self, **areas):
        geojson = ConversorGeoJson.from_settings()
        feicoes = [
            {
                "type": "Feature",
                "properties": {"slug": slug, "origem": "base", "hectares": 1.0},
                "geometry": geojson.para_geojson(Polygon(cantos)),
            }
            for slug, cantos in areas.items()
        ]
        self.gravar_desenhos({"type": "FeatureCollection", "features": feicoes})


@pytest.fixture
def lei():
    lei = LeiDeTeste()
    lei.paragrafo = lei.dispositivo("§ 1º", "Zona Residencial I")
    lei.memorial = lei.dispositivo(
        "2", "Memorial descritivo - da Rua Um à Rua Longe e à Rua Nova.", lei.paragrafo
    )
    return lei


@pytest.fixture
def dados(tmp_path, lei):
    return DadosDeTeste(tmp_path, lei.paragrafo.pk)


@pytest.fixture
def carga(dados):
    return ServicoDeCarga(
        dados=dados,
        leitor=LeitorDaLei.from_settings(),
        geojson=ConversorGeoJson.from_settings(),
    )


def publicado(slug):
    return DesenhoDaZona.objects.get(zona__slug=slug, situacao=Situacao.PUBLICADO)


@pytest.mark.spec("ZON-DAD-006", "ZON-DAD-061", "ZON-DAD-064")
def test_carga_cria_tudo_em_conferencia(carga, lei):
    resultado = carga.carregar()
    assert resultado.criados == ["ZR-01", "zr1", "solta"]
    assert resultado.publicados == ["zr1", "solta"]
    desenho = publicado("zr1")
    assert desenho.zona.dispositivo == lei.paragrafo
    assert desenho.conferencia == Conferencia.EM_CONFERENCIA
    assert desenho.leis_aplicadas == ["Lei Ordinária nº 1/2018"]
    assert desenho.origem == DesenhoDaZona.Origem.BASE
    assert desenho.fonte and desenho.publicado_em
    texto = LeitorDaLei.from_settings().da_zona(desenho.zona)
    assert desenho.impressao_digital == texto.impressao_digital


@pytest.mark.spec("ZON-DAD-054", "ZON-DAD-064")
def test_area_sem_texto_entra_divergente(carga):
    carga.carregar()
    desenho = publicado("solta")
    assert desenho.conferencia == Conferencia.DIVERGENTE
    assert desenho.observacao == "Sem parágrafo."
    texto = LeitorDaLei.from_settings().da_zona(desenho.zona)
    assert texto.avisos == ("Sem parágrafo da lei que a descreva.",)


@pytest.mark.spec("ZON-DAD-061")
def test_repetir_a_carga_nao_muda_nada(carga):
    carga.carregar()
    antes = list(DesenhoDaZona.objects.values())
    assert not carga.carregar().mudou
    assert list(DesenhoDaZona.objects.values()) == antes


@pytest.mark.spec("ZON-DAD-061")
def test_simular_relata_e_desfaz(carga):
    assert carga.carregar(simular=True).mudou
    assert not TipoDeZona.objects.exists()
    assert not DesenhoDaZona.objects.exists()


@pytest.mark.spec("ZON-DAD-007", "ZON-DAD-061")
def test_desenho_novo_substitui_o_anterior_sem_apagar(carga, dados):
    carga.carregar()
    antigo = publicado("zr1")
    dados.desenhar(zr1=quadrado(0, 0, 200), solta=quadrado(300, 0))
    assert carga.carregar().publicados == ["zr1"]
    novo = publicado("zr1")
    geometria = antigo.geometria
    antigo.refresh_from_db()
    assert antigo.situacao == Situacao.SUBSTITUIDO
    assert antigo.geometria == geometria != novo.geometria


@pytest.mark.spec("ZON-DAD-062")
def test_desenho_publicado_por_arquivo_fica(carga, dados):
    carga.carregar()
    DesenhoDaZona.objects.filter(zona__slug="zr1").update(
        origem=DesenhoDaZona.Origem.ARQUIVO
    )
    dados.desenhar(zr1=quadrado(0, 0, 200), solta=quadrado(300, 0))
    assert carga.carregar().publicados == []


@pytest.mark.spec("ZON-DAD-062")
def test_carga_nao_desfaz_a_conferencia_de_uma_pessoa(carga):
    carga.carregar()
    DesenhoDaZona.objects.update(
        conferencia=Conferencia.CONFERIDA, anotado_em=timezone.now()
    )
    carga.carregar()
    assert publicado("zr1").conferencia == Conferencia.CONFERIDA


@pytest.mark.spec("ZON-DAD-063")
@pytest.mark.parametrize("caso", ["ausente", "de outra lei"])
def test_dispositivo_errado_avisa_e_nao_interrompe(tmp_path, caso):
    outra = LeiDeTeste(numero="9999", ano=2001).dispositivo("§ 1º", "Outra coisa")
    dados = DadosDeTeste(tmp_path, outra.pk if caso == "de outra lei" else 987654321)
    resultado = ServicoDeCarga(
        dados, LeitorDaLei.from_settings(), ConversorGeoJson.from_settings()
    ).carregar()
    assert Zona.objects.get(slug="zr1").dispositivo is None
    assert len(resultado.avisos) == 1 and "zr1" in resultado.avisos[0]


@pytest.mark.spec("ZON-DAD-061")
def test_zona_que_saiu_dos_dados_fica_e_e_avisada(carga, dados):
    carga.carregar()
    dados.escrever("zonas.json", dados.manifesto[:1])
    dados.desenhar(zr1=quadrado(0, 0))
    assert carga.carregar().avisos == ["solta: está no banco e não está nos dados."]
    assert Zona.objects.filter(slug="solta").exists()


@pytest.mark.spec("ZON-DAD-004", "ZON-ROT-022")
def test_excluir_o_dispositivo_na_compilacao_nao_e_impedido(carga, lei):
    carga.carregar()
    lei.memorial.delete()
    lei.paragrafo.delete()
    assert Zona.objects.get(slug="zr1").dispositivo is None


@pytest.mark.spec("ZON-DAD-007")
def test_banco_garante_um_desenho_publicado_por_zona(carga):
    carga.carregar()
    atual = publicado("zr1")
    atual.pk = None
    with pytest.raises(IntegrityError), transaction.atomic():
        atual.save()


@pytest.mark.spec("ZON-DAD-026")
def test_texto_que_muda_deixa_a_zona_desatualizada(carga, lei):
    carga.carregar()
    desenho, leitor = publicado("zr1"), LeitorDaLei.from_settings()
    servico = DesenhoDaZona.service
    assert not servico.desatualizado(desenho, leitor.da_zona(desenho.zona))
    lei.substituir(
        lei.memorial,
        "Memorial descritivo - outro.",
        lei.alteradora("5", 2027),
        date(2027, 1, 1),
    )
    assert servico.desatualizado(desenho, leitor.da_zona(desenho.zona))
    # carregar de novo o mesmo desenho não esconde a mudança
    carga.carregar()
    assert servico.desatualizado(publicado("zr1"), leitor.da_zona(desenho.zona))


# acesso


@pytest.mark.spec("ZON-DAD-080", "ZON-ROT-021")
@pytest.mark.parametrize("model", [TipoDeZona, Zona, DesenhoDaZona])
def test_so_le_e_so_grava_quem_tem_a_permissao(carga, model):
    carga.carregar()
    servico, registro = model.service, model.objects.first()
    comum = baker.make(User, is_active=True)
    leitor = baker.make(User, is_active=True)
    leitor.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="zoneamento",
            codename__in=[
                f"{acao}_{model._meta.model_name}" for acao in ("list", "detail")
            ],
        )
    )
    raiz = baker.make(User, is_active=True, is_superuser=True)
    visiveis = {
        nome: servico.visiveis(usuario, model.objects.all()).exists()
        for nome, usuario in {
            "ninguém": None,
            "anônimo": AnonymousUser(),
            "comum": comum,
            "leitor": leitor,
            "raiz": raiz,
        }.items()
    }
    assert visiveis == {
        "ninguém": False,
        "anônimo": False,
        "comum": False,
        "leitor": True,
        "raiz": True,
    }
    for usuario in (comum, leitor):
        assert not any(
            servico.pode(usuario, a, registro) for a in ("create", "update", "delete")
        )
        with pytest.raises((PermissionDenied, ValidationError)):
            servico.salvar(usuario, registro, {}, False)
        with pytest.raises((PermissionDenied, ValidationError)):
            servico.excluir(usuario, registro)
    # o desenho não se grava por tela gerada, nem pelo superusuário
    assert servico.pode(raiz, "update", registro) is (model is not DesenhoDaZona)
    if model is DesenhoDaZona:
        with pytest.raises(ValidationError):
            servico.salvar(raiz, registro, {}, False)
        with pytest.raises(ValidationError):
            servico.excluir(raiz, registro)


# commands


@pytest.mark.spec("ZON-DAD-061")
def test_command_da_carga(carga, monkeypatch):
    monkeypatch.setattr(ServicoDeCarga, "from_settings", classmethod(lambda c: carga))
    saida = StringIO()
    call_command("zoneamento_carregar", simular=True, stdout=saida)
    assert "Simulação: nada foi gravado." in saida.getvalue()
    assert not Zona.objects.exists()
    call_command("zoneamento_carregar", stdout=StringIO())
    saida = StringIO()
    call_command("zoneamento_carregar", stdout=saida)
    assert "Nada a mudar." in saida.getvalue()


@pytest.mark.spec("ZON-DAD-065")
def test_command_da_conferencia(carga, dados, tmp_path, monkeypatch):
    carga.carregar()
    folha = MapaDeTeste().zona(quadrado(0, 0), (255, 127, 0))
    fontes = dados.fontes
    fontes["mapa"].update(encaixe=folha.encaixe, limite_da_legenda=10000)
    dados.escrever("fontes.json", fontes)
    monkeypatch.setattr(DadosVersionados, "from_settings", classmethod(lambda c: dados))
    vias = ViasDeTeste.quarteirao().via("Rua Longe", (900, 900), (950, 900))
    saida = StringIO()
    call_command(
        "zoneamento_conferir",
        mapa=str(folha.gravar(tmp_path / "m.pdf")),
        vias=str(vias.gravar(tmp_path / "v.json")),
        stdout=saida,
    )
    texto = saida.getvalue()
    assert "## ZR I (§ 1º)\n\n- Área: 1.0 ha" in texto
    assert "- Vias do texto que encostam no desenho: Rua Um\n" in texto
    assert "- Vias do texto longe do desenho: Rua Longe\n" in texto
    assert "- Vias do texto que não estão no mapa: Rua Nova\n" in texto
    assert "- No mapa da Prefeitura de 2023 é: ZE (1.0 ha)\n" in texto
    assert "- Aviso: Sem parágrafo da lei que a descreva.\n" in texto


@pytest.mark.spec("ZON-DAD-082")
def test_command_com_arquivo_que_nao_existe_responde_com_mensagem():
    with pytest.raises(CommandError, match="--base"):
        call_command(
            "zoneamento_importar", base="nada.dwg", mapa="nada.pdf", vias="nada.json"
        )
    with pytest.raises(CommandError, match="arquivos de origem"):
        call_command("zoneamento_conferir", mapa="nada.pdf", vias="nada.json")
