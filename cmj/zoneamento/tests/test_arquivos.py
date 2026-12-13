"""O arquivo enviado, da chegada à volta (docs/specs/zoneamento/atualizacao.md)."""

import json
from datetime import date, datetime, timedelta

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from model_bakery import baker
from shapely.geometry import Polygon
from shapely.ops import unary_union

from cmj.globalrules import GROUP_V8_TESTADORES, GROUP_ZONEAMENTO_GESTAO
from cmj.zoneamento.importacao.execucao import ExecutorDaLeitura, TravaOcupada
from cmj.zoneamento.importacao.geometria import ConversorGeoJson
from cmj.zoneamento.importacao.publicacao import (
    AplicadorDeAreas,
    AreaAceita,
    ExecutorDaPublicacao,
    ExecutorDaVolta,
    ZonaNoPlano,
)
from cmj.zoneamento.models import (
    ArquivoDeZoneamento,
    DesenhoDaZona,
    MudancaDoArquivo,
    PublicacaoDoZoneamento,
    TipoDeZona,
    Zona,
)
from cmj.zoneamento.services.s_arquivo import ArquivoRepetido, CofreDeArquivos
from cmj.zoneamento.services.s_pintura import PintorDoMapa
from cmj.zoneamento.services.s_revisao import ServicoDaRevisao
from cmj.zoneamento.services.s_trava import TravaDoMapa
from cmj.zoneamento.tests.amostras import (
    LESTE,
    NORTE,
    CidadeEmDxf,
    LeiDeTeste,
    quadrado,
)
from sapl.compilacao.models import Dispositivo

pytestmark = pytest.mark.django_db

Situacao = ArquivoDeZoneamento.Situacao
Conferencia = DesenhoDaZona.Conferencia

# a cidade: dois bairros, uma faixa entre eles e uma indústria
BASE = {
    "zr1": ("ZR-01", quadrado(0, 0, 400)),
    "zr2": ("ZR-02", quadrado(400, 0, 400)),
    "ze": ("ZE", quadrado(0, 400, 400)),
    "zi": ("ZI", quadrado(800, 0, 400)),
}


class FilaFalsa:
    """Guarda o que iria para o Celery."""

    def __init__(self):
        self.pedidos = []

    def ler(self, chave):
        self.pedidos.append(("ler", chave))

    def publicar(self, chave):
        self.pedidos.append(("publicar", chave))

    def desfazer(self, chave, arquivo):
        self.pedidos.append(("desfazer", chave))

    def pintar(self):
        self.pedidos.append(("pintar",))


class Prefeitura:
    """Envia desenhos e roda as tarefas no lugar do Celery."""

    def __init__(self, pasta, usuario, fila):
        self.pasta = pasta
        self.usuario = usuario
        self.fila = fila
        self.servico = ArquivoDeZoneamento.service
        self.dia = date(2018, 1, 1)

    def upload(self, areas, **opcoes):
        caminho = CidadeEmDxf(areas, **opcoes).gravar(self.pasta / "cidade.dxf")
        return SimpleUploadedFile("Mapa <b>novo.dxf", caminho.read_bytes())

    def enviar(self, areas, confirma=True, **opcoes):
        """O arquivo enviado e já lido."""
        self.dia += timedelta(days=30)
        arquivo = self.servico.receber(
            self.usuario, self.upload(areas, **opcoes), "Mapa", self.dia, confirma
        )
        return self.ler(arquivo)

    def enviar_geojson(self, *feicoes):
        geojson = ConversorGeoJson.from_settings()
        colecao = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": propriedades,
                    "geometry": geojson.para_geojson(Polygon(cantos)),
                }
                for propriedades, cantos in feicoes
            ],
        }
        upload = SimpleUploadedFile("lei.geojson", json.dumps(colecao).encode())
        arquivo = self.servico.receber(self.usuario, upload, "Lei nova", self.dia)
        return self.ler(arquivo)

    def ler(self, arquivo):
        ExecutorDaLeitura.from_settings().executar(arquivo.pk)
        arquivo.refresh_from_db()
        return arquivo

    def aceitar(self, arquivo, destino=None, lei="Lei nº 1/2026", **filtros):
        for mudanca in arquivo.mudancas.filter(publicacao=None, **filtros):
            MudancaDoArquivo.service.decidir(
                self.usuario,
                arquivo.pk,
                mudanca.pk,
                "aceita",
                Zona.objects.get(slug=destino).pk if destino else None,
                lei,
            )

    def publicar(self, arquivo):
        servico = PublicacaoDoZoneamento.service
        servico.pedir(self.usuario, arquivo.pk, servico.retrato(arquivo))
        ExecutorDaPublicacao.from_settings().executar(arquivo.pk)
        arquivo.refresh_from_db()
        return arquivo.publicacoes.filter(desfeita_em=None).first()

    def desfazer(self, publicacao):
        PublicacaoDoZoneamento.service.pedir_volta(self.usuario, publicacao.pk)
        ExecutorDaVolta.from_settings().executar(publicacao.pk)
        publicacao.refresh_from_db()


@pytest.fixture
def operador(django_user_model):
    """Conta comum só no grupo que opera o zoneamento."""
    usuario = django_user_model.objects.create_user("op-zon@exemplo.invalid", "x")
    usuario.groups.add(Group.objects.get(name=GROUP_ZONEAMENTO_GESTAO))
    return django_user_model.objects.get(pk=usuario.pk)


@pytest.fixture
def fila(monkeypatch):
    fila = FilaFalsa()
    monkeypatch.setattr(ArquivoDeZoneamento.service, "fila", fila)
    monkeypatch.setattr(PublicacaoDoZoneamento.service, "fila", fila)
    monkeypatch.setattr(DesenhoDaZona.service, "fila", fila)
    monkeypatch.setattr(Zona.service, "fila", fila)
    return fila


@pytest.fixture
def cidade(tmp_path, monkeypatch):
    """As zonas publicadas, iguais às do desenho da Prefeitura."""
    cofre = CofreDeArquivos(FileSystemStorage(location=str(tmp_path / "cofre")))
    monkeypatch.setattr(ArquivoDeZoneamento.service, "cofre", cofre)
    for ordem, sigla in enumerate((*CidadeEmDxf.LEGENDA, "ZIA"), 1):
        cor = f"zoneamento-{sigla.lower()}"
        baker.make(TipoDeZona, sigla=sigla, nome=sigla, ordem=ordem, cor=cor)
    for slug, (tipo, cantos) in BASE.items():
        zona_publicada(slug, tipo, cantos)
    return cofre


def zona_publicada(slug, tipo, cantos, recortavel=True, **campos):
    geojson = ConversorGeoJson.from_settings()
    lei = LeiDeTeste()
    artigo = lei.dispositivo("Art. 5º", "")
    zona = baker.make(
        Zona,
        slug=slug,
        nome=f"Zona {slug}",
        tipo=TipoDeZona.objects.get(sigla=tipo),
        ordem=1,
        recortavel=recortavel,
        dispositivo=lei.dispositivo("§ 1º", f"Memorial descritivo de {slug}.", artigo),
    )
    desenho = DesenhoDaZona(
        zona=zona,
        geometria=geojson.para_geojson(Polygon(cantos)),
        hectares=round(Polygon(cantos).area / 10000, 1),
        origem=DesenhoDaZona.Origem.BASE,
        fonte="Base",
        impressao_digital="de antes",
        **campos,
    )
    return DesenhoDaZona.service.publicar(desenho).zona


@pytest.fixture
def prefeitura(tmp_path, cidade, operador, fila):
    return Prefeitura(tmp_path, operador, fila)


def areas(**trocas):
    """As áreas da base, com algumas trocadas: ``None`` tira a área, e um nome novo soma."""
    todas = {**BASE, **trocas}
    return [area for area in todas.values() if area is not None]


def publicado(slug):
    return DesenhoDaZona.service.publicado(Zona.objects.get(slug=slug))


def hectares(slug):
    desenho = publicado(slug)
    if desenho is None:
        return None
    forma = ConversorGeoJson.from_settings().para_utm(desenho.geometria)
    return round(forma.area / 10000, 2)


def resumo(arquivo):
    return [(m.de, m.para, float(m.hectares)) for m in arquivo.mudancas.all()]


FAIXA = ("ZE", quadrado(400, 0, 100))


# --- Envio -----------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-002", "ZON-ATU-003", "ZON-ATU-084")
def test_envio_guarda_o_original_com_nome_do_servidor(prefeitura, cidade, fila):
    upload = prefeitura.upload(areas())
    conteudo = upload.read()
    arquivo = ArquivoDeZoneamento.service.receber(
        prefeitura.usuario, upload, "Mapa", date(2018, 1, 1), confirma=True
    )
    assert arquivo.formato == "dxf"
    assert arquivo.nome == "Mapa <b>novo.dxf"
    assert "Mapa" not in arquivo.caminho and arquivo.caminho.endswith(".dxf")
    with open(cidade.local(arquivo.caminho), "rb") as guardado:
        assert guardado.read() == conteudo
    assert arquivo.enviado_por == prefeitura.usuario
    assert fila.pedidos == [("ler", arquivo.pk)]


@pytest.mark.spec("ZON-ATU-003")
def test_o_mesmo_conteudo_leva_ao_envio_que_ja_existe(prefeitura):
    arquivo = prefeitura.enviar(areas())
    with pytest.raises(ArquivoRepetido) as erro:
        prefeitura.enviar(areas())
    assert erro.value.chave == arquivo.pk
    assert ArquivoDeZoneamento.objects.count() == 1


@pytest.mark.spec("ZON-ATU-002", "ZON-ATU-085")
@pytest.mark.parametrize(
    "conteudo, motivo",
    [
        (b"%PDF-1.7", "Envie um arquivo DWG"),
        (b"", "Envie um arquivo DWG"),
        (b"AutoCAD Binary DXF\r\n\x1a\x00", "binário"),
        (b"PK\x03\x04", "Envie um arquivo DWG"),
    ],
)
def test_formato_vem_do_conteudo(prefeitura, conteudo, motivo):
    upload = SimpleUploadedFile("mapa.dwg", conteudo)
    with pytest.raises(ValidationError, match=motivo):
        prefeitura.servico.receber(prefeitura.usuario, upload, "x", date.today())


@pytest.mark.spec("ZON-ATU-085")
def test_tamanho_maximo_por_formato(prefeitura, monkeypatch):
    monkeypatch.setitem(prefeitura.servico.formatos.LIMITES, "dxf", 100)
    with pytest.raises(ValidationError, match="limite para DXF"):
        prefeitura.enviar(areas())
    assert not ArquivoDeZoneamento.objects.exists()


def test_dwg_sem_o_conversor_pede_dxf(prefeitura, monkeypatch):
    monkeypatch.setattr(prefeitura.servico, "conversor", False)
    upload = SimpleUploadedFile("mapa.dwg", b"AC1032" + b"\0" * 50)
    with pytest.raises(ValidationError, match="Peça o desenho em DXF"):
        prefeitura.servico.receber(prefeitura.usuario, upload, "x", date.today())


@pytest.mark.spec("ZON-ATU-007")
def test_primeiro_desenho_que_nao_e_o_da_base_pede_confirmacao(prefeitura):
    with pytest.raises(ValidationError, match="desenho de 2018"):
        prefeitura.enviar(areas(), confirma=False)
    assert prefeitura.enviar(areas()).situacao == Situacao.REFERENCIA
    # dali em diante, não pergunta mais
    assert prefeitura.enviar(areas(faixa=FAIXA), confirma=False).mudancas.exists()


@pytest.mark.spec("ZON-ATU-007")
def test_desenho_mais_antigo_que_o_ultimo_e_recusado(prefeitura):
    prefeitura.enviar(areas())
    prefeitura.dia = date(2001, 1, 1)
    with pytest.raises(ValidationError, match="mais antigo"):
        prefeitura.enviar(areas(faixa=FAIXA))


# --- Leitura ---------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-021", "ZON-ATU-018")
def test_o_primeiro_e_referencia_e_mostra_o_que_leu(prefeitura):
    arquivo = prefeitura.enviar(areas())
    assert arquivo.situacao == Situacao.REFERENCIA
    assert not arquivo.mudancas.exists()
    leitura = arquivo.leitura
    assert leitura["camadas"] == {"zoneamentos": 9}
    assert leitura["usadas"] == ["zoneamentos"]
    assert leitura["com_legenda"] is True
    assert {(c["tipo"], c["areas"], c["origem"]) for c in leitura["combinacoes"]} == {
        ("ZR-01", 1, "legenda"),
        ("ZR-02", 1, "legenda"),
        ("ZE", 1, "legenda"),
        ("ZI", 1, "legenda"),
    }


@pytest.mark.spec("ZON-ATU-020", "ZON-ATU-025")
def test_segundo_arquivo_traz_so_o_que_mudou(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(faixa=FAIXA, novo=("ZR-03", quadrado(3000, 0))))
    assert arquivo.situacao == Situacao.EM_REVISAO
    assert sorted(resumo(arquivo)) == [("", "ZR-03", 1.0), ("ZR-02", "ZE", 1.0)]
    faixa = arquivo.mudancas.get(para="ZE")
    zr2 = Zona.objects.get(slug="zr2")
    assert faixa.atingidas == [{"zona": zr2.pk, "hectares": 1.0}]
    assert faixa.decisao == "pendente" and faixa.destino is None
    # sem zona vizinha do tipo, não há sugestão
    assert arquivo.mudancas.get(para="ZR-03").sugestoes == []


@pytest.mark.spec("ZON-ATU-004")
def test_arquivo_igual_ao_anterior_nao_tem_mudancas(prefeitura):
    prefeitura.enviar(areas())
    # o mesmo desenho, salvo de novo: outro conteúdo
    igual = prefeitura.enviar(list(reversed(areas())))
    assert igual.situacao == Situacao.SEM_MUDANCAS


@pytest.mark.spec("ZON-ATU-011")
def test_camada_com_outro_nome_espera_a_escolha(prefeitura, fila):
    arquivo = prefeitura.enviar(areas(), camada="ZONEAMENTO 2026")
    assert arquivo.situacao == Situacao.A_COMPLETAR
    assert arquivo.leitura["camadas"] == {"ZONEAMENTO 2026": 9}
    servico = prefeitura.servico
    with pytest.raises(ValidationError, match="próprio desenho"):
        servico.escolher(prefeitura.usuario, arquivo, ["outra"], {})
    servico.escolher(prefeitura.usuario, arquivo, ["ZONEAMENTO 2026"], {})
    assert prefeitura.ler(arquivo).situacao == Situacao.REFERENCIA
    # o arquivo seguinte já procura nessa camada
    seguinte = prefeitura.enviar(areas(faixa=FAIXA), camada="ZONEAMENTO 2026")
    assert seguinte.situacao == Situacao.EM_REVISAO


@pytest.mark.spec("ZON-ATU-012", "ZON-ATU-013")
def test_hachura_fora_da_legenda_espera_o_tipo_com_uma_sugestao(prefeitura):
    arquivo = prefeitura.enviar(areas(), fora_da_legenda=("ZI",))
    assert arquivo.situacao == Situacao.A_COMPLETAR
    (falta,) = [c for c in arquivo.leitura["combinacoes"] if c["tipo"] is None]
    assert falta["sugestao"] == "ZI"
    servico, usuario = prefeitura.servico, prefeitura.usuario
    with pytest.raises(ValidationError, match="não conhece"):
        servico.escolher(usuario, arquivo, [], {falta["combinacao"]: "ZX"})
    servico.escolher(usuario, arquivo, [], {falta["combinacao"]: "ZI"})
    assert prefeitura.ler(arquivo).situacao == Situacao.REFERENCIA
    # a escolha vale para o próximo, sem perguntar de novo
    seguinte = prefeitura.enviar(areas(faixa=FAIXA), fora_da_legenda=("ZI",))
    origens = {c["tipo"]: c["origem"] for c in seguinte.leitura["combinacoes"]}
    assert origens["ZI"] == "anterior" and origens["ZE"] == "legenda"


@pytest.mark.spec("ZON-ATU-012")
def test_a_pessoa_corrige_o_tipo_que_a_legenda_deu(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(faixa=FAIXA))
    prefeitura.servico.escolher(prefeitura.usuario, arquivo, [], {"ANSI31|4": "ZI"})
    arquivo = prefeitura.ler(arquivo)
    assert ("ZE", "ZI", 16.0) in resumo(arquivo)


@pytest.mark.spec("ZON-ATU-012")
def test_sem_legenda_os_tipos_herdados_pedem_confirmacao(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(faixa=FAIXA), legenda=False)
    assert arquivo.situacao == Situacao.A_COMPLETAR
    prefeitura.servico.escolher(prefeitura.usuario, arquivo, [], {}, confirma=True)
    assert prefeitura.ler(arquivo).situacao == Situacao.EM_REVISAO


@pytest.mark.spec("ZON-ATU-014", "ZON-ATU-016")
def test_desenho_fora_do_lugar_falha_com_a_explicacao(prefeitura):
    prefeitura.enviar(areas())
    movidas = [(t, [(x + 50, y - 43) for x, y in c]) for t, c in areas()]
    arquivo = prefeitura.enviar(movidas)
    assert arquivo.situacao == Situacao.FALHOU
    assert "66 metros fora do lugar" in arquivo.mensagem
    longe = [(t, [(x - 400000, y) for x, y in c]) for t, c in areas()]
    arquivo = prefeitura.enviar(longe)
    assert "fora do município" in arquivo.mensagem


@pytest.mark.spec("ZON-ATU-018")
def test_tipo_inteiro_que_some_e_avisado(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(zi=None))
    assert arquivo.leitura["tipos_que_sumiram"] == ["ZI"]
    assert resumo(arquivo) == [("ZI", "", 16.0)]


@pytest.mark.spec("ZON-ATU-010", "ZON-ATU-083", "ZON-ATU-087")
def test_erro_inesperado_nao_prende_o_arquivo_nem_vai_ao_log(prefeitura, monkeypatch):
    from cmj.zoneamento.importacao import execucao
    from cmj.zoneamento.importacao.leitura import LeitorDoDesenho

    registrados = []

    def quebrar(self, *_):
        raise RuntimeError("Loteamento do Fulano")

    with monkeypatch.context() as troca:
        troca.setattr(LeitorDoDesenho, "montar", quebrar)
        troca.setattr(
            execucao.logger, "error", lambda texto, *a: registrados.append(texto % a)
        )
        arquivo = prefeitura.enviar(areas())
    assert arquivo.situacao == Situacao.FALHOU
    assert "Fulano" not in arquivo.mensagem
    assert len(registrados) == 1 and "RuntimeError" in registrados[0]
    assert "Fulano" not in registrados[0]
    # e o mesmo arquivo pode ser lido de novo
    prefeitura.servico.ler_de_novo(prefeitura.usuario, arquivo)
    assert prefeitura.ler(arquivo).situacao == Situacao.REFERENCIA


# --- Situações -------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-082")
def test_tarefa_repetida_ou_fora_de_hora_nao_faz_nada(prefeitura):
    arquivo = prefeitura.enviar(areas())
    executor = ExecutorDaLeitura.from_settings()
    assert executor.executar(arquivo.pk) == ""
    assert executor.executar(0) == ""
    assert ExecutorDaPublicacao.from_settings().executar(arquivo.pk) == ""
    assert ExecutorDaVolta.from_settings().executar(99) == ""


class TravaDeTeste:
    NA_TELA = 3

    def __init__(self, livre):
        self.livre = livre
        self.vezes = None

    def tentar(self, vezes=1):
        self.vezes = vezes
        return self.livre


class ConexaoDeTeste:
    """Responde à trava o que se mandar, uma resposta por tentativa."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, *_):
        pass

    def fetchone(self):
        return (self.respostas.pop(0),)


@pytest.mark.spec("ZON-ATU-046", "ZON-ATU-053")
def test_quem_esta_na_tela_espera_a_trava_por_um_instante(monkeypatch):
    monkeypatch.setattr(TravaDoMapa, "PAUSA", 0)
    assert TravaDoMapa.NA_TELA > 1
    assert TravaDoMapa(ConexaoDeTeste(False, False, True)).tentar(3)
    assert not TravaDoMapa(ConexaoDeTeste(False, False, True)).tentar(2)
    # as tarefas não esperam: voltam para a fila
    assert not TravaDoMapa(ConexaoDeTeste(False, True)).tentar()


@pytest.mark.spec("ZON-ATU-046", "ZON-ATU-082")
def test_trava_ocupada_devolve_o_arquivo_a_espera(prefeitura, fila):
    arquivo = prefeitura.servico.receber(
        prefeitura.usuario, prefeitura.upload(areas()), "x", date.today(), True
    )
    executor = ExecutorDaLeitura.from_settings()
    executor.trava = TravaDeTeste(livre=False)
    with pytest.raises(TravaOcupada):
        executor.executar(arquivo.pk)
    arquivo.refresh_from_db()
    assert arquivo.situacao == Situacao.RECEBIDO
    executor.trava = TravaDeTeste(livre=True)
    assert executor.executar(arquivo.pk) == Situacao.REFERENCIA


@pytest.mark.spec("ZON-ATU-006")
def test_arquivo_parado_pode_ser_lido_de_novo(prefeitura):
    arquivo = prefeitura.enviar(areas())
    servico = prefeitura.servico
    for situacao in (Situacao.RECEBIDO, Situacao.LENDO):
        ArquivoDeZoneamento.objects.filter(pk=arquivo.pk).update(
            situacao=situacao, situacao_desde=timezone.now()
        )
        arquivo.refresh_from_db()
        # ainda dentro do prazo: a tarefa pode estar rodando
        assert not servico.pode_ler_de_novo(arquivo)
        with pytest.raises(ValidationError):
            servico.ler_de_novo(prefeitura.usuario, arquivo)
        ArquivoDeZoneamento.objects.filter(pk=arquivo.pk).update(
            situacao_desde=timezone.now() - timedelta(hours=1)
        )
        arquivo.refresh_from_db()
        servico.ler_de_novo(prefeitura.usuario, arquivo)
        assert prefeitura.ler(arquivo).situacao == Situacao.REFERENCIA


@pytest.mark.spec("ZON-ATU-006")
def test_publicacao_interrompida_volta_a_revisao(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(faixa=FAIXA))
    ArquivoDeZoneamento.objects.filter(pk=arquivo.pk).update(
        situacao=Situacao.PUBLICANDO,
        situacao_desde=timezone.now() - timedelta(hours=1),
    )
    arquivo.refresh_from_db()
    prefeitura.servico.ler_de_novo(prefeitura.usuario, arquivo)
    arquivo.refresh_from_db()
    assert arquivo.situacao == Situacao.EM_REVISAO
    assert arquivo.mudancas.count() == 1


@pytest.mark.spec("ZON-ATU-005", "ZON-ATU-006", "ZON-ATU-033")
def test_descartar_apaga_a_zona_criada_e_o_arquivo_pode_voltar(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(faixa=FAIXA))
    nova = criar_zona(prefeitura, arquivo)
    prefeitura.aceitar(arquivo, destino=nova.slug)
    prefeitura.servico.descartar(prefeitura.usuario, arquivo)
    assert not Zona.objects.filter(pk=nova.pk).exists()
    assert hectares("zr2") == 16.0
    prefeitura.servico.ler_de_novo(prefeitura.usuario, arquivo)
    assert prefeitura.ler(arquivo).situacao == Situacao.EM_REVISAO


# --- Decisões --------------------------------------------------------------------------


def criar_zona(prefeitura, arquivo, nome="ZE, Rua Nova", tipo="ZE"):
    servico = MudancaDoArquivo.service
    return servico.criar_zona(
        prefeitura.usuario,
        arquivo.pk,
        tipo,
        nome,
        servico.dispositivos()[0]["chave"],
        citacao="Rua Nova",
    )


@pytest.fixture
def revisao(prefeitura):
    """Um arquivo em revisão, com uma mudança."""
    prefeitura.enviar(areas())
    return prefeitura.enviar(areas(faixa=FAIXA))


@pytest.mark.spec("ZON-ATU-031", "ZON-ATU-032", "ZON-ATU-034")
def test_aceitar_exige_destino_do_mesmo_tipo_e_grava_quem_decidiu(prefeitura, revisao):
    (mudanca,) = revisao.mudancas.all()
    servico, usuario = MudancaDoArquivo.service, prefeitura.usuario
    ze, zi = (Zona.objects.get(slug=slug) for slug in ("ze", "zi"))

    def decidir(*argumentos):
        return servico.decidir(usuario, revisao.pk, mudanca.pk, *argumentos)

    with pytest.raises(ValidationError, match="Escolha a zona"):
        decidir("aceita")
    with pytest.raises(ValidationError, match="tem de ser ZE"):
        decidir("aceita", zi.pk)
    with pytest.raises(ValidationError, match="desconhecida"):
        decidir("outra", ze.pk)
    aceita = decidir("aceita", ze.pk, "  Lei   nº 9/2026 ")
    assert (aceita.destino, aceita.lei) == (ze, "Lei nº 9/2026")
    assert aceita.decidido_por == usuario and aceita.decidido_em
    # e volta atrás
    voltou = decidir("pendente")
    assert (voltou.destino, voltou.lei, voltou.decidido_por) == (None, "", None)


@pytest.mark.spec("ZON-ATU-026", "ZON-ATU-031")
def test_grupo_so_alcanca_as_sem_decisao_e_nunca_as_de_lei_posterior(prefeitura):
    # o mapa já tem uma faixa de lei posterior dentro do bairro
    zona_publicada("faixa", "ZI", quadrado(400, 200, 100))
    cortar("zr2", quadrado(400, 200, 100))
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(
        areas(zr2=("ZE", quadrado(400, 0, 400)), longe=("ZE", quadrado(3000, 0)))
    )
    grupos = {(m.de, m.para, m.diverge) for m in arquivo.mudancas.all()}
    assert ("ZR-02", "ZE", False) in grupos and ("ZR-02", "ZE", True) in grupos
    ze = Zona.objects.get(slug="ze")
    quantas = MudancaDoArquivo.service.decidir_grupo(
        prefeitura.usuario, arquivo.pk, "ZR-02", "ZE", "aceita", ze.pk
    )
    aceitas = arquivo.mudancas.filter(decisao="aceita")
    assert quantas == aceitas.count() > 0
    assert not aceitas.filter(diverge=True).exists()
    assert not aceitas.filter(de="").exists()
    # recusar o grupo depois não mexe no que já foi decidido
    recusadas = MudancaDoArquivo.service.decidir_grupo(
        prefeitura.usuario, arquivo.pk, "ZR-02", "ZE", "recusada"
    )
    assert recusadas == 0


def cortar(slug, cantos):
    """Tira uma área de uma zona publicada, como a carga faria com uma lei posterior."""
    geojson = ConversorGeoJson.from_settings()
    desenho = publicado(slug)
    forma = geojson.para_utm(desenho.geometria).difference(Polygon(cantos).buffer(0))
    DesenhoDaZona.objects.filter(pk=desenho.pk).update(
        geometria=geojson.para_geojson(forma)
    )


@pytest.mark.spec("ZON-ATU-033")
def test_zona_criada_na_revisao(prefeitura, revisao):
    servico, usuario = MudancaDoArquivo.service, prefeitura.usuario
    nova = criar_zona(prefeitura, revisao)
    assert (nova.slug, nova.faixa, nova.recortavel) == ("ze-rua-nova", True, True)
    assert nova.criada_em == revisao and publicado("ze-rua-nova") is None
    chave = servico.dispositivos()[0]["chave"]
    for argumentos, campo in (
        (("ZE", "ZE, Rua Nova", chave), "nome"),
        (("ZE", "  ", chave), "nome"),
        (("ZX", "Outra", chave), "tipo"),
        (("ZE", "Outra", 0), "dispositivo"),
    ):
        with pytest.raises(ValidationError) as erro:
            servico.criar_zona(usuario, revisao.pk, *argumentos)
        assert campo in erro.value.message_dict


@pytest.mark.spec("ZON-ATU-081")
def test_mudanca_de_outro_arquivo_nao_e_alcancada(prefeitura, revisao):
    parcial = prefeitura.enviar_geojson(({"tipo": "ZE"}, quadrado(600, 0)))
    (alheia,) = parcial.mudancas.all()
    with pytest.raises(MudancaDoArquivo.DoesNotExist):
        MudancaDoArquivo.service.decidir(
            prefeitura.usuario, revisao.pk, alheia.pk, "recusada"
        )


# --- Publicação e volta ----------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-040", "ZON-ATU-041", "ZON-ATU-004", "ZON-ROT-008")
def test_publicar_da_a_area_ao_destino_e_tira_das_vizinhas(prefeitura, revisao):
    antes = publicado("zi")
    nova = criar_zona(prefeitura, revisao)
    prefeitura.aceitar(revisao, destino=nova.slug)
    publicacao = prefeitura.publicar(revisao)
    assert revisao.situacao == Situacao.PUBLICADO
    assert (hectares("ze-rua-nova"), hectares("zr2")) == (1.0, 15.0)
    desenho = publicado("ze-rua-nova")
    assert desenho.origem == DesenhoDaZona.Origem.ARQUIVO
    assert desenho.fonte == f"Mapa ({revisao.data:%m/%Y})"
    assert desenho.leis_aplicadas == ["Lei nº 1/2026"]
    assert desenho.conferencia == Conferencia.EM_CONFERENCIA
    # a zona nova nasce com o texto de hoje
    assert desenho.impressao_digital != "de antes"
    # quem não mudou não ganha desenho novo
    assert publicado("zi") == antes
    assert {t.zona.slug for t in publicacao.trocas.all()} == {"ze-rua-nova", "zr2"}
    assert publicacao.publicada_por == prefeitura.usuario


@pytest.mark.spec("ZON-ATU-032", "ZON-ATU-049")
def test_sem_lei_o_destino_fica_divergente_e_os_avisos_da_vizinha_continuam(
    prefeitura, revisao
):
    DesenhoDaZona.objects.filter(zona__slug="zr2").update(
        conferencia=Conferencia.DIVERGENTE, observacao="Falta conferir a rua."
    )
    DesenhoDaZona.objects.filter(zona__slug="ze").update(
        conferencia=Conferencia.CONFERIDA, observacao="Certa."
    )
    prefeitura.aceitar(revisao, destino="ze", lei="")
    prefeitura.publicar(revisao)
    ze, zr2 = publicado("ze"), publicado("zr2")
    assert ze.conferencia == Conferencia.DIVERGENTE
    assert ze.observacao == "Certa. O Mapa mudou a área sem lei indicada."
    assert zr2.conferencia == Conferencia.DIVERGENTE
    assert zr2.observacao == "Falta conferir a rua."
    # só uma pessoa tira o aviso de que a lei mudou depois do desenho
    assert {ze.impressao_digital, zr2.impressao_digital} == {"de antes"}


@pytest.mark.spec("ZON-ATU-049")
def test_zona_conferida_volta_a_conferencia(prefeitura, revisao):
    DesenhoDaZona.objects.filter(zona__slug="zr2").update(
        conferencia=Conferencia.CONFERIDA
    )
    prefeitura.aceitar(revisao, destino="ze")
    prefeitura.publicar(revisao)
    assert publicado("zr2").conferencia == Conferencia.EM_CONFERENCIA


@pytest.mark.spec("ZON-ATU-042", "ZON-ATU-004")
def test_mudanca_sem_decisao_nao_impede_e_continua_na_lista(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(faixa=FAIXA, novo=("ZE", quadrado(3000, 0))))
    prefeitura.aceitar(arquivo, destino="ze", de="ZR-02")
    prefeitura.publicar(arquivo)
    assert arquivo.situacao == Situacao.EM_REVISAO
    assert hectares("ze") == 17.0
    (aberta,) = arquivo.mudancas.filter(publicacao=None)
    assert aberta.de == ""
    prefeitura.aceitar(arquivo, destino="ze")
    prefeitura.publicar(arquivo)
    assert arquivo.situacao == Situacao.PUBLICADO
    assert hectares("ze") == 18.0


@pytest.mark.spec("ZON-ATU-043")
def test_publicar_exige_as_decisoes_que_a_pagina_mostrou(prefeitura, revisao):
    servico, usuario = PublicacaoDoZoneamento.service, prefeitura.usuario
    with pytest.raises(ValidationError, match="Aceite ao menos uma"):
        servico.pedir(usuario, revisao.pk, servico.retrato(revisao))
    prefeitura.aceitar(revisao, destino="ze")
    visto = servico.retrato(revisao)
    prefeitura.aceitar(revisao, destino="ze", lei="")
    with pytest.raises(ValidationError, match="Confira de novo"):
        servico.pedir(usuario, revisao.pk, visto)


@pytest.mark.spec("ZON-ATU-044")
def test_publicacao_para_quando_o_mapa_ja_nao_e_o_que_a_pessoa_viu(prefeitura, revisao):
    prefeitura.aceitar(revisao, destino="ze")
    # outra zona entrou na área depois da comparação
    cortar("zr2", quadrado(400, 0, 60))
    prefeitura.publicar(revisao)
    assert revisao.situacao == Situacao.EM_REVISAO
    assert "O mapa mudou" in revisao.mensagem and "número 1" in revisao.mensagem
    assert not revisao.publicacoes.exists()


@pytest.mark.spec("ZON-ATU-048", "ZON-ATU-045")
def test_zona_engolida_sai_do_mapa_e_a_volta_a_traz(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(zi=("ZE", BASE["zi"][1])))
    prefeitura.aceitar(arquivo, destino="ze")
    publicacao = prefeitura.publicar(arquivo)
    assert (hectares("zi"), hectares("ze")) == (None, 32.0)
    assert Zona.objects.filter(slug="zi").exists()
    prefeitura.desfazer(publicacao)
    assert (hectares("zi"), hectares("ze")) == (16.0, 16.0)


@pytest.mark.spec("ZON-ATU-032", "ZON-ATU-048")
def test_area_que_ficou_sem_tipo_sai_do_mapa(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(zi=None))
    prefeitura.aceitar(arquivo)
    prefeitura.publicar(arquivo)
    assert hectares("zi") is None and hectares("zr2") == 16.0


@pytest.mark.spec("ZON-ATU-045")
def test_desfazer_devolve_o_mapa_e_as_decisoes(prefeitura, revisao):
    antes = {slug: publicado(slug).pk for slug in BASE}
    nova = criar_zona(prefeitura, revisao)
    prefeitura.aceitar(revisao, destino=nova.slug)
    publicacao = prefeitura.publicar(revisao)
    prefeitura.desfazer(publicacao)
    assert {slug: publicado(slug).pk for slug in BASE} == antes
    assert publicado(nova.slug) is None
    revisao.refresh_from_db()
    assert revisao.situacao == Situacao.EM_REVISAO
    (mudanca,) = revisao.mudancas.all()
    assert (mudanca.decisao, mudanca.destino) == ("aceita", nova)
    # publicar de novo não duplica a zona, e desfazer de novo volta ao começo
    segunda = prefeitura.publicar(revisao)
    assert hectares(nova.slug) == 1.0
    prefeitura.desfazer(segunda)
    assert {slug: publicado(slug).pk for slug in BASE} == antes


@pytest.mark.spec("ZON-ATU-045")
def test_pedido_repetido_nao_desfaz_a_publicacao_anterior(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(faixa=FAIXA, novo=("ZE", quadrado(3000, 0))))
    prefeitura.aceitar(arquivo, destino="ze", de="ZR-02")
    primeira = prefeitura.publicar(arquivo)
    prefeitura.aceitar(arquivo, destino="ze", de="")
    segunda = prefeitura.publicar(arquivo)
    servico, usuario = PublicacaoDoZoneamento.service, prefeitura.usuario
    # a primeira ainda não é a última
    with pytest.raises(ValidationError, match="Só a última"):
        servico.pedir_volta(usuario, primeira.pk)
    prefeitura.desfazer(segunda)
    with pytest.raises(ValidationError, match="Só a última"):
        servico.pedir_volta(usuario, segunda.pk)
    assert hectares("ze") == 17.0


@pytest.mark.spec("ZON-ATU-027")
def test_pendencia_reaparece_no_arquivo_seguinte_e_a_recusada_nao(prefeitura):
    prefeitura.enviar(areas())
    trocas = {"faixa": FAIXA, "novo": ("ZE", quadrado(3000, 0))}
    segundo = prefeitura.enviar(areas(**trocas))
    recusada = segundo.mudancas.get(de="")
    MudancaDoArquivo.service.decidir(
        prefeitura.usuario, segundo.pk, recusada.pk, "recusada"
    )
    terceiro = prefeitura.enviar(areas(**trocas, mais=("ZI", quadrado(5000, 0))))
    assert sorted(resumo(terceiro)) == [("", "ZI", 1.0), ("ZR-02", "ZE", 1.0)]
    # o anterior fica só para leitura
    segundo.refresh_from_db()
    assert not prefeitura.servico.aceita_decisao(segundo)
    with pytest.raises(ValidationError, match="não está mais em revisão"):
        prefeitura.aceitar(segundo, destino="ze", de="ZR-02")
    # descartado o novo, o anterior volta a valer
    prefeitura.servico.descartar(prefeitura.usuario, terceiro)
    assert prefeitura.servico.aceita_decisao(segundo)


@pytest.mark.spec("ZON-ATU-022")
def test_geojson_muda_a_divisa_entre_duas_zonas_do_mesmo_tipo(prefeitura):
    zona_publicada("zr1-b", "ZR-01", quadrado(0, -400, 400))
    arquivo = prefeitura.enviar_geojson(({"zona": "zr1-b"}, quadrado(0, -100, 400)))
    (mudanca,) = arquivo.mudancas.all()
    assert (mudanca.de, mudanca.para) == ("ZR-01", "ZR-01")
    assert mudanca.destino.slug == "zr1-b" and mudanca.decisao == "pendente"
    prefeitura.aceitar(arquivo, destino="zr1-b")
    prefeitura.publicar(arquivo)
    assert (hectares("zr1"), hectares("zr1-b")) == (4.0, 28.0)


@pytest.mark.spec("ZON-ATU-046", "ZON-ATU-047")
def test_carga_nao_desfaz_o_que_veio_de_arquivo(prefeitura, revisao, tmp_path):
    from cmj.zoneamento.services.s_carga import ServicoDeCarga
    from cmj.zoneamento.services.s_dados import DadosVersionados
    from cmj.zoneamento.services.s_lei import LeitorDaLei

    geojson = ConversorGeoJson.from_settings()
    dados = DadosVersionados(tmp_path / "dados")
    dados.pasta.mkdir()

    def escrever(nome, conteudo):
        (dados.pasta / nome).write_text(json.dumps(conteudo), "utf-8")

    manifesto = [
        {
            "slug": slug,
            "tipo": tipo,
            "nome": f"Zona {slug}",
            "dispositivo": None,
            "ordem": 1,
        }
        for slug, (tipo, _) in BASE.items()
    ]
    escrever("tipos.json", [])
    escrever("fontes.json", DadosVersionados().fontes)
    escrever("zonas.json", manifesto)
    # os dados trazem uma divisa diferente da de hoje
    feicoes = [
        {
            "type": "Feature",
            "properties": {"slug": slug, "origem": "base", "hectares": 1.0},
            "geometry": geojson.para_geojson(Polygon(cantos).buffer(-20)),
        }
        for slug, (_, cantos) in BASE.items()
    ]
    dados.gravar_desenhos({"type": "FeatureCollection", "features": feicoes})
    carga = ServicoDeCarga(dados, LeitorDaLei.from_settings(), geojson)
    carga.tipos = lambda resultado: {t.sigla: t for t in TipoDeZona.objects.all()}

    prefeitura.aceitar(revisao, destino="ze")
    prefeitura.publicar(revisao)
    arquivo = prefeitura.enviar(areas(faixa=FAIXA, zi=None))
    prefeitura.aceitar(arquivo)
    prefeitura.publicar(arquivo)
    antes = {slug: hectares(slug) for slug in BASE}
    assert antes["zi"] is None
    resultado = carga.carregar()
    assert {slug: hectares(slug) for slug in BASE} == antes
    avisos = " ".join(resultado.avisos)
    assert "zi: saiu do mapa" in avisos and "zr1: o desenho dos dados mudou" in avisos


@pytest.mark.spec("ZON-ATU-008")
def test_titulo_e_data_errados_sao_corrigidos_ate_publicar(prefeitura, revisao):
    servico, usuario = prefeitura.servico, prefeitura.usuario
    certa = revisao.data + timedelta(days=5)
    servico.corrigir(usuario, revisao, "  Mapa\0  de   2020 ", certa)
    revisao.refresh_from_db()
    assert (revisao.titulo, revisao.data) == ("Mapa de 2020", certa)
    for titulo, data, motivo in (
        ("", certa, "título"),
        ("x", timezone.localdate() + timedelta(days=1), "futura"),
        ("x", revisao.anterior.data - timedelta(days=1), "mais antigo"),
    ):
        with pytest.raises(ValidationError, match=motivo):
            servico.corrigir(usuario, revisao, titulo, data)
    # o que já foi comparado com um mais novo, ou está no mapa, fica como está
    with pytest.raises(ValidationError, match="não pode mais"):
        servico.corrigir(usuario, revisao.anterior, "x", revisao.anterior.data)
    prefeitura.aceitar(revisao, destino="ze")
    prefeitura.publicar(revisao)
    with pytest.raises(ValidationError, match="não pode mais"):
        servico.corrigir(usuario, revisao, "x", certa)


@pytest.mark.spec("ZON-ATU-006", "ZON-ATU-011")
def test_camada_escolhida_errada_pode_ser_trocada(prefeitura):
    prefeitura.enviar(areas())
    cidade = CidadeEmDxf(areas(faixa=FAIXA), camada="CERTA")
    for posicao in range(5):
        cidade.hachura("ANSI31", posicao + 1, quadrado(0, 2000), camada="ERRADA")
    caminho = cidade.gravar(prefeitura.pasta / "b.dxf")
    upload = SimpleUploadedFile("b.dxf", caminho.read_bytes())
    prefeitura.dia += timedelta(days=30)
    servico, usuario = prefeitura.servico, prefeitura.usuario
    arquivo = prefeitura.ler(servico.receber(usuario, upload, "B", prefeitura.dia))
    servico.escolher(usuario, arquivo, ["ERRADA"], {})
    prefeitura.ler(arquivo)
    combinacoes = [c["combinacao"] for c in arquivo.leitura["combinacoes"]]
    servico.escolher(usuario, arquivo, [], {combinacoes[0]: None}, True)
    prefeitura.ler(arquivo)
    servico.escolher(usuario, arquivo, ["CERTA"], {})
    # os tipos ditos para uma camada não valem para outra
    assert arquivo.escolhas == {"camadas": ["CERTA"]}
    prefeitura.ler(arquivo)
    assert resumo(arquivo) == [("ZR-02", "ZE", 1.0)]


@pytest.mark.spec("ZON-ATU-006", "ZON-ATU-011", "ZON-ATU-018")
def test_camada_errada_que_falha_continua_a_vista_para_ser_trocada(prefeitura):
    cidade = CidadeEmDxf(areas())
    # fora do município
    cidade.hachura("ANSI31", 1, quadrado(900000, 0), camada="ERRADA")
    caminho = cidade.gravar(prefeitura.pasta / "b.dxf")
    upload = SimpleUploadedFile("b.dxf", caminho.read_bytes())
    servico, usuario = prefeitura.servico, prefeitura.usuario
    arquivo = servico.receber(usuario, upload, "B", date(2018, 3, 1), True)
    assert prefeitura.ler(arquivo).situacao == Situacao.REFERENCIA
    servico.escolher(usuario, arquivo, ["ERRADA"], {})
    prefeitura.ler(arquivo)
    assert arquivo.situacao == Situacao.FALHOU and "fora do município" in (
        arquivo.mensagem
    )
    # a página mostra a camada que falhou, e não a de antes
    camadas = ServicoDaRevisao.camadas(arquivo)
    assert [(c["nome"], c["usada"]) for c in camadas] == [
        ("zoneamentos", False),
        ("ERRADA", True),
    ]
    assert len(arquivo.leitura["combinacoes"]) == 1
    servico.escolher(usuario, arquivo, ["zoneamentos"], {})
    assert prefeitura.ler(arquivo).situacao == Situacao.REFERENCIA


@pytest.mark.spec("ZON-ATU-012")
def test_sem_legenda_todas_as_hachuras_aparecem_para_confirmar(prefeitura):
    prefeitura.enviar(areas(zi=None), fora_da_legenda=("ZI",))
    # sem legenda, com três herdadas e uma que ninguém conhece
    arquivo = prefeitura.enviar(areas(), legenda=False)
    assert arquivo.situacao == Situacao.A_COMPLETAR
    assert "Confirme o tipo de cada hachura" in arquivo.mensagem
    combinacoes = arquivo.leitura["combinacoes"]
    assert len(combinacoes) == 4 and all("geometria" in c for c in combinacoes)
    assert [c["sugestao"] for c in combinacoes if not c["origem"]] == ["ZI"]


@pytest.mark.spec("ZON-ATU-027", "ZON-ATU-044")
def test_desenho_superado_enquanto_esperava_nao_publica(prefeitura, revisao):
    prefeitura.aceitar(revisao, destino="ze")
    servico = PublicacaoDoZoneamento.service
    servico.pedir(prefeitura.usuario, revisao.pk, servico.retrato(revisao))
    # o mais novo termina de ser lido antes de a tarefa da publicação pegar a trava
    prefeitura.enviar(areas(faixa=FAIXA, mais=("ZI", quadrado(5000, 0))))
    ExecutorDaPublicacao.from_settings().executar(revisao.pk)
    revisao.refresh_from_db()
    assert revisao.situacao == Situacao.EM_REVISAO
    assert "mais novo" in revisao.mensagem
    assert hectares("ze") == 16.0 and not revisao.publicacoes.exists()


@pytest.mark.spec("ZON-ATU-044")
def test_mudanca_recusada_volta_com_as_zonas_de_hoje_e_tem_saida(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(faixa=FAIXA, novo=("ZE", quadrado(3000, 0))))
    prefeitura.aceitar(arquivo, destino="ze", de="")
    prefeitura.publicar(arquivo)
    # com uma publicação em vigor, o arquivo não pode ser lido de novo
    assert not prefeitura.servico.pode_ler_de_novo(arquivo)
    prefeitura.aceitar(arquivo, destino="ze")
    cortar("zr2", quadrado(400, 0, 60))
    prefeitura.publicar(arquivo)
    mudanca = arquivo.mudancas.get(de="ZR-02")
    zr2 = Zona.objects.get(slug="zr2")
    assert (mudanca.decisao, mudanca.destino, mudanca.lei) == ("pendente", None, "")
    assert mudanca.atingidas == [{"zona": zr2.pk, "hectares": 0.64}]
    # decidida de novo, agora vai
    prefeitura.aceitar(arquivo, destino="ze")
    prefeitura.publicar(arquivo)
    assert arquivo.publicacoes.count() == 2 and hectares("ze") == 18.0


@pytest.mark.spec("ZON-ATU-045")
def test_volta_vence_a_comparacao_do_arquivo_mais_novo(prefeitura, revisao):
    prefeitura.aceitar(revisao, destino="ze")
    publicacao = prefeitura.publicar(revisao)
    novo = prefeitura.enviar(areas(faixa=FAIXA, mais=("ZI", quadrado(5000, 0))))
    assert resumo(novo) == [("", "ZI", 1.0)]
    prefeitura.desfazer(publicacao)
    novo.refresh_from_db()
    assert "Leia o arquivo de novo" in novo.mensagem
    with pytest.raises(ValidationError, match="não está mais em revisão"):
        prefeitura.aceitar(novo, destino="zi")
    # relido, ele volta a trazer a mudança que saiu do mapa
    prefeitura.servico.ler_de_novo(prefeitura.usuario, novo)
    prefeitura.ler(novo)
    assert sorted(resumo(novo)) == [("", "ZI", 1.0), ("ZR-02", "ZE", 1.0)]
    assert prefeitura.servico.aceita_decisao(novo)


@pytest.mark.spec("ZON-ATU-005", "ZON-ATU-033")
def test_decidir_so_apaga_a_zona_que_a_mudanca_deixou(prefeitura, revisao):
    usada = criar_zona(prefeitura, revisao, "ZE, usada")
    guardada = criar_zona(prefeitura, revisao, "ZE, à espera")
    prefeitura.aceitar(revisao, destino=usada.slug)
    assert Zona.objects.filter(pk=guardada.pk).exists()
    prefeitura.aceitar(revisao, destino="ze")
    existem = set(Zona.objects.filter(criada_em=revisao))
    assert existem == {guardada}


@pytest.mark.spec("ZON-ATU-049")
def test_zona_que_volta_ao_mapa_ainda_deve_a_conferencia(prefeitura):
    DesenhoDaZona.objects.filter(zona__slug="zi").update(
        conferencia=Conferencia.DIVERGENTE, observacao="Falta a lei."
    )
    prefeitura.enviar(areas())
    sem = prefeitura.enviar(areas(zi=None))
    prefeitura.aceitar(sem)
    prefeitura.publicar(sem)
    assert publicado("zi") is None
    # as mesmas áreas em outra ordem: o conteúdo igual seria recusado
    com = prefeitura.enviar(areas()[::-1])
    prefeitura.aceitar(com, destino="zi")
    prefeitura.publicar(com)
    desenho = publicado("zi")
    assert desenho.conferencia == Conferencia.DIVERGENTE
    assert desenho.observacao == "Falta a lei."
    assert desenho.impressao_digital == "de antes"


@pytest.mark.spec("ZON-ATU-086")
def test_tarefa_morta_a_forca_deixa_o_arquivo_com_a_explicacao(prefeitura, revisao):
    from celery.app.task import Context

    from cmj.zoneamento import tasks

    def morrer(arquivo):
        """O que o Celery faz quando o processo da tarefa morre."""
        tarefa = tasks.task_zoneamento_ler
        tarefa.backend.mark_as_failure(
            "chave",
            RuntimeError("morta"),
            request=Context(
                errbacks=[tasks.task_zoneamento_interrompida.si(arquivo.pk)],
                delivery_info={"is_eager": True},
            ),
            store_result=False,
        )
        arquivo.refresh_from_db()

    situacoes = ArquivoDeZoneamento.objects.filter(pk=revisao.pk)
    situacoes.update(situacao=Situacao.LENDO)
    morrer(revisao)
    assert revisao.situacao == Situacao.FALHOU
    assert "interrompida" in revisao.mensagem
    situacoes.update(situacao=Situacao.PUBLICANDO)
    morrer(revisao)
    assert revisao.situacao == Situacao.EM_REVISAO
    assert "ficou como estava" in revisao.mensagem
    # a falha já tratada pela própria tarefa não é mexida
    situacoes.update(situacao=Situacao.FALHOU, mensagem="O motivo certo.")
    morrer(revisao)
    assert (revisao.situacao, revisao.mensagem) == ("falhou", "O motivo certo.")


@pytest.fixture
def escondida(prefeitura):
    """Um parágrafo antigo da lei, por baixo de um bairro de redação mais nova."""
    zr1 = Zona.objects.get(slug="zr1")
    Dispositivo.objects.filter(pk=zr1.dispositivo_id).update(
        inicio_vigencia=date(2018, 6, 5)
    )
    zona_publicada("velha", "ZI", quadrado(80, 80, 150), recortavel=False)
    PintorDoMapa.from_settings().pintar()
    assert aparece("velha", quadrado(100, 100)) == 0
    return Zona.objects.get(slug="velha")


def aparece(slug, cantos):
    """Os hectares que a zona pinta numa área."""
    geojson, desenho = ConversorGeoJson.from_settings(), publicado(slug)
    visivel = geojson.para_utm(desenho.pintura or desenho.geometria)
    return round(visivel.intersection(Polygon(cantos)).area / 10000, 2)


@pytest.mark.spec("ZON-ATU-039", "ZON-ATU-025")
def test_a_area_aceita_aparece_mesmo_sobre_um_paragrafo_escondido(
    prefeitura, escondida
):
    nova = quadrado(100, 100)
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(nova=("ZE", nova)))
    (mudanca,) = arquivo.mudancas.all()
    # não é lei posterior: o mapa mostrava ali o tipo de antes
    assert not mudanca.diverge
    assert mudanca.sobrepostas == [{"zona": escondida.pk, "aparece": False}]
    prefeitura.aceitar(arquivo, destino="ze")
    publicacao = prefeitura.publicar(arquivo)
    assert (aparece("ze", nova), aparece("velha", nova)) == (1.0, 0.0)
    # o parágrafo continua no mapa, com o contorno inteiro
    assert hectares("velha") == 2.25
    # outra mudança na mesma zona não perde o que esta ganhou
    outro = prefeitura.enviar(areas(nova=("ZE", nova), longe=("ZE", quadrado(3000, 0))))
    prefeitura.aceitar(outro, destino="ze")
    segunda = prefeitura.publicar(outro)
    assert (aparece("ze", nova), aparece("velha", nova)) == (1.0, 0.0)
    prefeitura.desfazer(segunda)
    assert aparece("ze", nova) == 1.0
    prefeitura.desfazer(publicacao)
    assert (aparece("zr1", nova), aparece("velha", nova)) == (1.0, 0.0)


@pytest.mark.spec("ZON-ATU-039")
def test_lei_mais_nova_que_a_publicacao_volta_a_pintar_por_cima(prefeitura, escondida):
    nova = quadrado(100, 100)
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(nova=("ZE", nova)))
    prefeitura.aceitar(arquivo, destino="ze")
    prefeitura.publicar(arquivo)
    Dispositivo.objects.filter(pk=escondida.dispositivo_id).update(
        inicio_vigencia=timezone.localdate() + timedelta(days=2)
    )
    PintorDoMapa.from_settings().pintar()
    assert (aparece("ze", nova), aparece("velha", nova)) == (0.0, 1.0)


@pytest.mark.spec("ZON-ATU-039", "ZON-ATU-045")
def test_a_volta_nao_rejuvenesce_o_que_o_arquivo_deu(prefeitura, escondida):
    nova = quadrado(100, 100)
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(nova=("ZE", nova)))
    prefeitura.aceitar(arquivo, destino="ze")
    prefeitura.publicar(arquivo)
    # anos depois, uma lei refaz o parágrafo que estava por baixo
    DesenhoDaZona.objects.filter(pk=publicado("ze").pk).update(
        criado_em=datetime(2020, 1, 1, tzinfo=timezone.get_current_timezone())
    )
    Dispositivo.objects.filter(pk=escondida.dispositivo_id).update(
        inicio_vigencia=date(2022, 1, 1)
    )
    PintorDoMapa.from_settings().pintar()
    assert (aparece("ze", nova), aparece("velha", nova)) == (0.0, 1.0)
    # outra publicação na mesma zona, e a volta dela, não mudam isso
    outro = prefeitura.enviar(areas(nova=("ZE", nova), longe=("ZE", quadrado(3000, 0))))
    prefeitura.aceitar(outro, destino="ze", de="")
    segunda = prefeitura.publicar(outro)
    assert (aparece("ze", nova), aparece("velha", nova)) == (0.0, 1.0)
    prefeitura.desfazer(segunda)
    assert (aparece("ze", nova), aparece("velha", nova)) == (0.0, 1.0)


@pytest.mark.spec("ZON-ATU-039", "ZON-ATU-025", "ZON-ATU-045")
def test_zona_por_cima_continua_aparecendo_sob_destino_mais_novo(prefeitura):
    zona_publicada("parque", "ZR-03", quadrado(100, 100, 200), recortavel=False)
    ze = Zona.objects.get(slug="ze")
    # a lei que ampara a mudança costuma deixar o destino com a redação mais nova
    Dispositivo.objects.filter(pk=ze.dispositivo_id).update(
        inicio_vigencia=date(2023, 1, 1)
    )
    PintorDoMapa.from_settings().pintar()
    antes = publicado("parque")
    DesenhoDaZona.objects.filter(pk=antes.pk).update(
        conferencia=Conferencia.CONFERIDA, observacao="Vista em campo."
    )
    nova = quadrado(100, 100)
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(nova=("ZE", nova)))
    (mudanca,) = arquivo.mudancas.all()
    assert mudanca.sobrepostas == [{"zona": antes.zona_id, "aparece": True}]
    prefeitura.aceitar(arquivo, destino="ze")
    publicacao = prefeitura.publicar(arquivo)
    assert (aparece("parque", nova), aparece("ze", nova)) == (1.0, 0.0)
    # o desenho dela é o mesmo, e a conferência de uma pessoa continua valendo
    depois = publicado("parque")
    assert depois.pk != antes.pk and depois.geometria == antes.geometria
    assert (depois.origem, depois.fonte) == (antes.origem, antes.fonte)
    assert depois.conferencia == Conferencia.CONFERIDA
    assert depois.observacao == "Vista em campo."
    prefeitura.desfazer(publicacao)
    assert publicado("parque").pk == antes.pk and aparece("parque", nova) == 1.0


@pytest.mark.spec("ZON-ATU-039")
def test_publicar_repinta_antes_com_a_lei_de_hoje(prefeitura, escondida):
    nova = quadrado(100, 100)
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(nova=("ZE", nova)))
    prefeitura.aceitar(arquivo, destino="ze")
    prefeitura.publicar(arquivo)
    DesenhoDaZona.objects.filter(pk=publicado("ze").pk).update(
        criado_em=datetime(2020, 1, 1, tzinfo=timezone.get_current_timezone())
    )
    # a lei refaz o parágrafo, e ninguém roda a carga antes da publicação seguinte
    Dispositivo.objects.filter(pk=escondida.dispositivo_id).update(
        inicio_vigencia=date(2022, 1, 1)
    )
    outro = prefeitura.enviar(areas(nova=("ZE", nova), longe=("ZE", quadrado(3000, 0))))
    prefeitura.aceitar(outro, destino="ze", de="")
    prefeitura.publicar(outro)
    assert (aparece("ze", nova), aparece("velha", nova)) == (0.0, 1.0)


@pytest.mark.spec("ZON-ATU-040", "ZON-ATU-025")
def test_zona_por_cima_perde_a_area_que_mostrava_com_o_tipo_de_antes(prefeitura):
    parque = quadrado(100, 100, 200)
    zona_publicada("parque", "ZR-03", parque, recortavel=False)
    PintorDoMapa.from_settings().pintar()
    prefeitura.enviar(areas(parque=("ZR-03", parque)))
    metade = [(x, y) for x, y in parque[:2]] + [
        (parque[2][0], parque[2][1] - 100),
        (parque[3][0], parque[3][1] - 100),
    ]
    arquivo = prefeitura.enviar(areas(parque=("ZR-03", metade)))
    (mudanca,) = arquivo.mudancas.all()
    assert (mudanca.de, mudanca.para, mudanca.diverge) == ("ZR-03", "ZR-01", False)
    parque_id = Zona.objects.get(slug="parque").pk
    assert {"zona": parque_id, "hectares": 2.0} in mudanca.atingidas
    assert mudanca.sobrepostas == []
    prefeitura.aceitar(arquivo, destino="zr1")
    publicacao = prefeitura.publicar(arquivo)
    de_cima = [(x, y + 100) for x, y in metade]
    assert hectares("parque") == 2.0 and aparece("zr1", de_cima) == 2.0
    # tirada do desenho de vez, ela sai do mapa
    ultimo = prefeitura.enviar(areas())
    prefeitura.aceitar(ultimo, destino="zr1")
    prefeitura.publicar(ultimo)
    assert hectares("parque") is None and hectares("zr1") == 16.0
    prefeitura.desfazer(ultimo.publicacoes.get())
    prefeitura.desfazer(publicacao)
    assert hectares("parque") == 4.0 and aparece("zr1", parque) == 0.0


@pytest.mark.spec("ZON-ATU-045")
def test_a_volta_vence_todos_os_desenhos_que_vieram_depois(prefeitura, revisao):
    prefeitura.aceitar(revisao, destino="ze")
    publicacao = prefeitura.publicar(revisao)
    # o terceiro não traz mudança, e o quarto traz outra
    terceiro = prefeitura.enviar(areas(faixa=FAIXA)[::-1])
    assert terceiro.situacao == Situacao.SEM_MUDANCAS
    com_outra = areas(faixa=FAIXA, mais=("ZI", quadrado(5000, 0)))
    quarto = prefeitura.enviar(com_outra)
    prefeitura.desfazer(publicacao)
    servico, usuario = prefeitura.servico, prefeitura.usuario
    for arquivo in (terceiro, quarto):
        arquivo.refresh_from_db()
        assert arquivo.leitura["vencida"] and "Leia o arquivo" in arquivo.mensagem
    # lido contra um vencido, o quarto esqueceria a mudança que saiu do mapa
    servico.ler_de_novo(usuario, quarto)
    prefeitura.ler(quarto)
    assert quarto.situacao == Situacao.FALHOU and "leia de novo" in quarto.mensagem
    servico.ler_de_novo(usuario, terceiro)
    prefeitura.ler(terceiro)
    assert resumo(terceiro) == [("ZR-02", "ZE", 1.0)]
    servico.ler_de_novo(usuario, quarto)
    prefeitura.ler(quarto)
    assert sorted(resumo(quarto)) == [("", "ZI", 1.0), ("ZR-02", "ZE", 1.0)]


@pytest.mark.spec("ZON-ATU-045")
def test_a_volta_de_um_geojson_vence_o_desenho_que_contou_com_ele(prefeitura):
    prefeitura.enviar(areas())
    lei = prefeitura.enviar_geojson(({"tipo": "ZE"}, FAIXA[1]))
    prefeitura.aceitar(lei, destino="ze")
    publicacao = prefeitura.publicar(lei)
    desenho = prefeitura.enviar(areas(faixa=FAIXA))
    assert desenho.situacao == Situacao.SEM_MUDANCAS
    prefeitura.desfazer(publicacao)
    desenho.refresh_from_db()
    assert desenho.leitura["vencida"]
    prefeitura.servico.ler_de_novo(prefeitura.usuario, desenho)
    assert resumo(prefeitura.ler(desenho)) == [("ZR-02", "ZE", 1.0)]
    assert "vencida" not in desenho.leitura


@pytest.mark.spec("ZON-ATU-045", "ZON-ATU-044")
def test_publicacao_na_fila_nao_sai_se_a_comparacao_venceu(prefeitura, revisao):
    prefeitura.aceitar(revisao, destino="ze")
    primeira = prefeitura.publicar(revisao)
    novo = prefeitura.enviar(areas(faixa=FAIXA, mais=("ZI", quadrado(5000, 0))))
    prefeitura.aceitar(novo, destino="zi")
    servico, usuario = PublicacaoDoZoneamento.service, prefeitura.usuario
    # os dois pedidos entram na fila, e a volta roda primeiro
    servico.pedir_volta(usuario, primeira.pk)
    servico.pedir(usuario, novo.pk, servico.retrato(novo))
    ExecutorDaVolta.from_settings().executar(primeira.pk)
    ExecutorDaPublicacao.from_settings().executar(novo.pk)
    novo.refresh_from_db()
    assert novo.situacao == Situacao.EM_REVISAO and "Leia o arquivo" in novo.mensagem
    assert not novo.publicacoes.exists()
    assert prefeitura.servico.pode_ler_de_novo(novo)


@pytest.mark.spec("ZON-ATU-007")
def test_desenho_mais_antigo_nao_passa_a_frente_de_um_por_ler(prefeitura):
    servico, usuario = prefeitura.servico, prefeitura.usuario
    prefeitura.enviar(areas())
    novo = prefeitura.enviar(areas(faixa=FAIXA), camada="OUTRO NOME")
    assert novo.situacao == Situacao.A_COMPLETAR
    velho = prefeitura.upload(areas(zi=None))
    antes = novo.data - timedelta(days=1)
    with pytest.raises(ValidationError, match="ainda não foi comparado"):
        servico.receber(usuario, velho, "Velho", antes)
    # descartado o novo, o velho entra; e o novo, relido depois, é comparado com ele
    servico.descartar(usuario, novo)
    velho.seek(0)
    recebido = prefeitura.ler(servico.receber(usuario, velho, "Velho", antes))
    assert recebido.situacao == Situacao.EM_REVISAO
    # a data de antes da leitura é conferida de novo na hora de ler
    ArquivoDeZoneamento.objects.filter(pk=recebido.pk).update(data=date(2017, 1, 1))
    servico.ler_de_novo(usuario, recebido)
    prefeitura.ler(recebido)
    assert recebido.situacao == Situacao.FALHOU
    assert "Um mais antigo desfaria" in recebido.mensagem


@pytest.mark.spec("ZON-ATU-006", "ZON-ATU-007")
def test_arquivo_superado_nao_segura_os_seguintes(prefeitura):
    servico, usuario = prefeitura.servico, prefeitura.usuario
    prefeitura.enviar(areas())
    hoje = timezone.localdate()
    parado = prefeitura.enviar(areas(faixa=FAIXA), camada="OUTRO NOME")
    ArquivoDeZoneamento.objects.filter(pk=parado.pk).update(data=hoje)
    prefeitura.dia = hoje - timedelta(days=30)
    lido = prefeitura.enviar(areas(faixa=FAIXA))
    # a data errada é corrigida só no que foi lido
    servico.corrigir(usuario, lido, "Certo", hoje - timedelta(days=60))
    prefeitura.dia = hoje - timedelta(days=60)
    assert prefeitura.enviar(areas(zi=None)).situacao == Situacao.EM_REVISAO


@pytest.mark.spec("ZON-ATU-032", "ZON-ATU-044")
def test_zona_que_so_tem_parte_da_area_pode_receber_o_resto(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(novo=("ZE", quadrado(3000, 0, 300))))
    nova = criar_zona(prefeitura, arquivo)
    prefeitura.aceitar(arquivo, destino=nova.slug)
    lei = prefeitura.enviar_geojson(({"tipo": "ZE"}, quadrado(3000, 0, 100)))
    prefeitura.aceitar(lei, destino="ze")
    prefeitura.publicar(lei)
    prefeitura.publicar(arquivo)
    mudanca = arquivo.mudancas.get()
    ze = Zona.objects.get(slug="ze")
    assert mudanca.atingidas == [{"zona": ze.pk, "hectares": 1.0}]
    # um hectare dos nove já é dela: os outros ainda não são de ninguém
    prefeitura.aceitar(arquivo, destino="ze")
    prefeitura.publicar(arquivo)
    assert hectares("ze") == 25.0


@pytest.mark.spec("ZON-ATU-026", "ZON-ATU-031", "ZON-ATU-044")
def test_reaberta_por_lei_posterior_sai_do_aceite_em_grupo(prefeitura):
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(
        areas(faixa=FAIXA, outra=("ZE", quadrado(600, 200, 100)))
    )
    prefeitura.aceitar(arquivo, destino="ze", ordem=1)
    # uma lei nova passa metade da área a ZI antes de a publicação sair
    (x, y), *_ = FAIXA[1]
    primeira = arquivo.mudancas.get(ordem=1)
    cantos = ConversorGeoJson.from_settings().para_utm(primeira.geometria)
    metade = [(p[0], p[1]) for p in cantos.geoms[0].envelope.exterior.coords][:4]
    metade = Polygon(metade).intersection(
        Polygon(metade).buffer(-30).envelope.buffer(10, join_style="mitre")
    )
    lei = prefeitura.enviar_geojson(({"tipo": "ZI"}, list(metade.exterior.coords)[:-1]))
    prefeitura.aceitar(lei, destino="zi")
    prefeitura.publicar(lei)
    prefeitura.publicar(arquivo)
    primeira.refresh_from_db()
    assert (primeira.decisao, primeira.diverge) == ("pendente", True)
    quantas = MudancaDoArquivo.service.decidir_grupo(
        prefeitura.usuario,
        arquivo.pk,
        "ZR-02",
        "ZE",
        "aceita",
        Zona.objects.get(slug="ze").pk,
    )
    primeira.refresh_from_db()
    assert quantas == 1 and primeira.decisao == "pendente"


@pytest.mark.spec("ZON-ATU-006", "ZON-ATU-018")
def test_primeira_leitura_que_falha_ainda_mostra_as_camadas(prefeitura):
    cidade = CidadeEmDxf(areas(), camada="NOVA")
    # na camada de sempre, um contorno que o leitor não entende
    cidade.par(0, "HATCH").par(8, "zoneamentos").par(62, 1).par(2, "ANSI31")
    cidade.par(91, 1).par(92, 1).par(93, 1).par(72, 9).par(10, 1.0).par(97, 0)
    caminho = cidade.gravar(prefeitura.pasta / "b.dxf")
    upload = SimpleUploadedFile("b.dxf", caminho.read_bytes())
    servico, usuario = prefeitura.servico, prefeitura.usuario
    arquivo = servico.receber(usuario, upload, "B", date(2018, 3, 1), True)
    prefeitura.ler(arquivo)
    assert arquivo.situacao == Situacao.FALHOU and "contorno" in arquivo.mensagem
    assert arquivo.leitura["camadas"] == {"NOVA": 9, "zoneamentos": 1}
    servico.escolher(usuario, arquivo, ["NOVA"], {})
    assert prefeitura.ler(arquivo).situacao == Situacao.REFERENCIA


@pytest.mark.spec("ZON-ATU-022", "ZON-ATU-031")
def test_grupo_respeita_a_zona_que_o_geojson_indica(prefeitura):
    zona_publicada("zr1-b", "ZR-01", quadrado(0, -400, 400))
    arquivo = prefeitura.enviar_geojson(
        ({"zona": "zr1"}, quadrado(0, -100, 100)),
        ({"zona": "zr1-b"}, quadrado(200, 0, 150)),
    )
    servico, usuario = MudancaDoArquivo.service, prefeitura.usuario
    zr1 = Zona.objects.get(slug="zr1")
    quantas = servico.decidir_grupo(usuario, arquivo.pk, "ZR-01", "ZR-01", "aceita")
    assert quantas == 2
    assert {m.destino.slug for m in arquivo.mudancas.all()} == {"zr1", "zr1-b"}
    # recusar e deixar sem decisão devolve o destino que o arquivo indicou
    de_b = arquivo.mudancas.get(indicada__slug="zr1-b")
    servico.decidir(usuario, arquivo.pk, de_b.pk, "recusada")
    assert servico.decidir(usuario, arquivo.pk, de_b.pk, "pendente").destino.slug == (
        "zr1-b"
    )
    # a área já é de quem a perde: dar a ela não mudaria nada
    with pytest.raises(ValidationError, match="já é desta zona"):
        servico.decidir(usuario, arquivo.pk, de_b.pk, "aceita", zr1.pk)
    servico.decidir(usuario, arquivo.pk, de_b.pk, "aceita", de_b.indicada_id)
    prefeitura.publicar(arquivo)
    assert (hectares("zr1"), hectares("zr1-b")) == (14.75, 17.25)


@pytest.mark.spec("ZON-ATU-031")
def test_grupo_sem_indicacao_exige_o_destino(prefeitura, revisao):
    servico = MudancaDoArquivo.service
    with pytest.raises(ValidationError, match="Escolha a zona"):
        servico.decidir_grupo(prefeitura.usuario, revisao.pk, "ZR-02", "ZE", "aceita")
    assert revisao.mudancas.get().decisao == "pendente"


@pytest.mark.spec("ZON-ATU-085")
def test_reconhecer_o_formato_nao_prende_o_processo():
    from time import perf_counter

    from cmj.zoneamento.services.s_arquivo import FormatoDoArquivo

    formatos = FormatoDoArquivo()
    inicio = perf_counter()
    with pytest.raises(ValidationError):
        formatos.pelo_comeco(b"999\n\n" * 13000)
    assert perf_counter() - inicio < 1
    comentado = b"999\nfeito no CAD\n  0\nSECTION\n  2\nHEADER\n"
    assert formatos.pelo_comeco(comentado) == "dxf"


# --- Geometria da aplicação ------------------------------------------------------------


def plano(**zonas):
    return {
        chave: ZonaNoPlano(chave, forma, recortavel)
        for chave, (forma, recortavel) in zonas.items()
    }


@pytest.mark.spec("ZON-ATU-040")
def test_destino_desenhado_por_cima_nao_corta_ninguem():
    bairro, parque = Polygon(quadrado(0, 0, 400)), Polygon(quadrado(0, 0, 100))
    zonas = plano(bairro=(bairro, True), parque=(parque, False))
    nova = Polygon(quadrado(100, 0, 100))
    mudado = AplicadorDeAreas().aplicar(zonas, [AreaAceita(nova, "parque")])
    assert set(mudado.geometrias) == {"parque"}
    assert mudado.geometrias["parque"].area == pytest.approx(20000, rel=0.01)


@pytest.mark.spec("ZON-ATU-040")
def test_zona_desenhada_por_cima_nao_e_cortada():
    bairro, parque = Polygon(quadrado(0, 0, 400)), Polygon(quadrado(0, 0, 100))
    vazia = Polygon()
    zonas = plano(bairro=(bairro, True), parque=(parque, False), nova=(vazia, True))
    area = Polygon(quadrado(0, 0, 200))
    mudado = AplicadorDeAreas().aplicar(zonas, [AreaAceita(area, "nova")])
    # o parque só ganha a garantia de continuar aparecendo
    assert set(mudado.geometrias) == {"bairro", "nova", "parque"}
    assert mudado.intactas == {"parque"}
    assert mudado.geometrias["parque"].equals(parque)
    assert mudado.prevalecem["nova"].intersection(parque).area == 0


@pytest.mark.spec("ZON-ATU-040")
def test_a_divisa_fica_sem_fresta_nem_sobreposicao():
    # o mapa tem a divisa a 20 cm da do arquivo
    zonas = plano(
        a=(Polygon(quadrado(0, 0, 400)), True),
        b=(Polygon(quadrado(400.2, 0, 400)), True),
    )
    area = Polygon(quadrado(300, 0, 100))
    mudado = AplicadorDeAreas().aplicar(zonas, [AreaAceita(area, "b")])
    a, b = mudado.geometrias["a"], mudado.geometrias["b"]
    assert a.intersection(b).area < 0.01
    assert all(len(poligono.interiors) == 0 for poligono in b.geoms)
    assert len(b.geoms) == 1 and b.area > 40000 + 10000


@pytest.mark.spec("ZON-ATU-040")
def test_o_destino_so_corta_as_vizinhas_na_area_que_ganha():
    # uma zona publicada por dentro do desenho do destino, antes de qualquer mudança
    zonas = plano(
        grande=(Polygon(quadrado(0, 0, 400)), True),
        dentro=(Polygon(quadrado(100, 100, 100)), True),
    )
    area = Polygon(quadrado(400, 0, 100))
    mudado = AplicadorDeAreas().aplicar(zonas, [AreaAceita(area, "grande")])
    assert set(mudado.geometrias) == {"grande"}


@pytest.mark.spec("ZON-ATU-048")
def test_o_resto_fica_com_quem_tem_a_maior_divisa():
    zonas = plano(
        faixa=(Polygon(quadrado(0, 0, 100)), True),
        # encosta no resto só por uma quina, e vem antes na ordem alfabética
        canto=(Polygon(quadrado(-100, -100, 100)), True),
        vizinha=(Polygon(quadrado(100, 0, 400)), True),
    )
    aceitas = [
        AreaAceita(Polygon(quadrado(3, 0, 100)), "vizinha"),
        AreaAceita(Polygon(quadrado(-200, -100, 100)), "canto"),
    ]
    mudado = AplicadorDeAreas().aplicar(zonas, aceitas)
    assert mudado.geometrias["faixa"] is None
    assert mudado.geometrias["canto"].area == pytest.approx(20000, rel=0.001)
    assert mudado.geometrias["vizinha"].area == pytest.approx(170000, rel=0.001)


@pytest.mark.spec("ZON-ATU-040")
def test_zona_esvaziada_por_uma_mudanca_e_tocada_por_outra():
    parque, bairro = Polygon(quadrado(0, 0, 200)), Polygon(quadrado(200, 0, 200))
    zonas = plano(parque=(parque, False), bairro=(bairro, True))
    zonas["parque"].tipo = "ZIA"
    zonas["nova"] = ZonaNoPlano("nova", Polygon(), True)
    # a segunda área encosta no parque por uma linha e por um ponto
    cantos = [(200, 0), (300, 0), (300, 300), (150, 300), (200, 200), (250, 150)]
    cantos = [*cantos, (200, 100)]
    vizinha = Polygon([(LESTE + x, NORTE + y) for x, y in cantos])
    aceitas = [AreaAceita(parque, "nova", "ZIA"), AreaAceita(vizinha, "nova", "ZIA")]
    mudado = AplicadorDeAreas().aplicar(zonas, aceitas)
    assert mudado.geometrias["parque"] is None


@pytest.mark.spec("ZON-ATU-039")
def test_o_que_um_arquivo_deu_a_zona_por_cima_continua_com_ela():
    parque = Polygon(quadrado(0, 0, 300))
    zonas = plano(
        parque=(parque, False),
        bairro=(Polygon(quadrado(0, 0, 900)), True),
    )
    zonas["parque"].prevalece = zonas["parque"].prevalecia = parque
    por_baixo = Polygon(quadrado(0, 0, 200))
    amplia = Polygon(quadrado(300, 0, 100))
    mudado = AplicadorDeAreas().aplicar(
        zonas,
        # por baixo, uma área sai do mapa; e a própria zona cresce noutro ponto
        [AreaAceita(por_baixo, "", "ZR-01"), AreaAceita(amplia, "parque")],
    )
    prevalece = mudado.prevalecem["parque"]
    assert prevalece.area == pytest.approx(parque.area + amplia.area, abs=1)
    assert mudado.intactas == set()


@pytest.mark.spec("ZON-ATU-048")
def test_resto_solto_vai_para_quem_ficou_com_a_zona():
    solto = Polygon(quadrado(130, 0, 14))
    zonas = plano(
        faixa=(unary_union([Polygon(quadrado(0, 0, 100)), solto]), True),
        longe=(Polygon(quadrado(160, 0, 50)), True),
        vizinha=(Polygon(quadrado(-400, 0, 400)), True),
    )
    aceitas = [
        AreaAceita(Polygon(quadrado(0, 0, 100)), "vizinha"),
        # outro destino, mais perto do resto, que nada tirou da faixa
        AreaAceita(Polygon(quadrado(210, 0, 50)), "longe"),
    ]
    mudado = AplicadorDeAreas().aplicar(zonas, aceitas)
    assert mudado.geometrias["faixa"] is None
    assert mudado.geometrias["vizinha"].intersection(solto).area == solto.area
    # saindo do mapa sem destino, o resto sai junto
    zonas = plano(faixa=(unary_union([Polygon(quadrado(0, 0, 100)), solto]), True))
    sem = AplicadorDeAreas().aplicar(zonas, [AreaAceita(Polygon(quadrado(0, 0, 100)))])
    assert sem.geometrias == {"faixa": None}


@pytest.mark.spec("ZON-ATU-048")
def test_restos_de_divisa_vao_para_o_destino():
    zonas = plano(
        faixa=(Polygon(quadrado(0, 0, 100)), True),
        bairro=(Polygon(quadrado(100, 0, 400)), True),
    )
    quase_toda = Polygon(quadrado(3, 0, 100))
    mudado = AplicadorDeAreas().aplicar(zonas, [AreaAceita(quase_toda, "bairro")])
    assert mudado.geometrias["faixa"] is None
    assert mudado.geometrias["bairro"].area == pytest.approx(170000, rel=0.001)


# --- Acesso ----------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-080", "ZON-ATU-081")
def test_so_quem_opera_grava(prefeitura, revisao, django_user_model):
    comum = django_user_model.objects.create_user("comum-arq@exemplo.invalid", "x")
    testador = django_user_model.objects.create_user("t-arq@exemplo.invalid", "x")
    testador.groups.add(Group.objects.get(name=GROUP_V8_TESTADORES))
    testador = django_user_model.objects.get(pk=testador.pk)
    arquivos, mudancas = ArquivoDeZoneamento.service, MudancaDoArquivo.service
    publicacoes = PublicacaoDoZoneamento.service
    mudanca = revisao.mudancas.get()
    prefeitura.aceitar(revisao, destino="ze")
    publicacao = prefeitura.publicar(revisao)
    for usuario in (None, comum, testador):
        for acao in (
            lambda: arquivos.receber(
                usuario, prefeitura.upload(areas()), "x", date.today(), True
            ),
            lambda: arquivos.escolher(usuario, revisao, [], {}),
            lambda: arquivos.ler_de_novo(usuario, revisao),
            lambda: arquivos.corrigir(usuario, revisao, "x", revisao.data),
            lambda: arquivos.descartar(usuario, revisao),
            lambda: mudancas.decidir(usuario, revisao.pk, mudanca.pk, "recusada"),
            lambda: mudancas.decidir_grupo(usuario, revisao.pk, "", "ZE", "recusada"),
            lambda: mudancas.criar_zona(usuario, revisao.pk, "ZE", "x", 1),
            lambda: publicacoes.pedir(usuario, revisao.pk, ""),
            lambda: publicacoes.pedir_volta(usuario, publicacao.pk),
        ):
            with pytest.raises(PermissionDenied):
                acao()
    # e os models continuam fechados para as telas geradas
    assert not arquivos.pode(prefeitura.usuario, "create")
    with pytest.raises(ValidationError):
        arquivos.salvar(prefeitura.usuario, revisao, {}, False)


def test_pintor_refaz_a_pintura_depois_de_publicar(prefeitura, revisao):
    prefeitura.aceitar(revisao, destino="ze")
    prefeitura.publicar(revisao)
    assert PintorDoMapa.from_settings().pintar() == []
