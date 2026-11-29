import pytest

from transcricao.identificacao import (
    AvaliadorDeSugestoes,
    IdentificacaoInterativa,
    MapaDeIdentificacao,
    NomeConfirmado,
    RegistradorDeIdentificacao,
    RepositorioDeIdentificacao,
    SeletorDeTrechos,
)
from transcricao.persistencia import ArquivoJson
from transcricao.relatorio import RelatorioLiteral
from transcricao.sincronizacao import TabelaDeSincronizacao
from transcricao.sugestoes import Sugestao
from transcricao.tempo import FormatadorDeTempo


class Roteiro:
    """Entrada e saída de terminal simuladas."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.saidas = []

    def entrada(self, _prompt):
        if not self.respostas:
            raise AssertionError("o CLI pediu mais respostas do que o roteiro tem")
        return self.respostas.pop(0)

    def saida(self, texto):
        self.saidas.append(texto)


@pytest.fixture
def video(fabrica_de_falas):
    return fabrica_de_falas.video(
        [
            (
                "Pessoa 1",
                10,
                15,
                "declaro aberta a sessão com a palavra a vereadora Ana Souza",
            ),
            (
                "Pessoa 2",
                16,
                60,
                "senhor presidente trago hoje o requerimento da saúde",
            ),
            ("Pessoa 3", 61, 70, "aparte rápido sobre o requerimento"),
            ("Pessoa 2", 71, 90, "concluo meu pedido aos colegas"),
            ("Pessoa 4", 91, 95, "obrigado vereadora em votação"),
        ],
        embeddings={
            "Pessoa 1": (1.0, 0.0, 0.0),
            "Pessoa 2": (0.0, 1.0, 0.0),
            "Pessoa 3": (0.0, 0.0, 1.0),
            "Pessoa 4": (0.9, 0.1, 0.0),
        },
    )


@pytest.fixture
def tabela():
    # O YouTube começa 12 s depois do original.
    return TabelaDeSincronizacao.deslocamento_fixo(12.0, 1000.0)


@pytest.fixture
def repositorio(tmp_path):
    return RepositorioDeIdentificacao(tmp_path / "identificacao.json", ArquivoJson())


class Cenario:
    def __init__(self, base, repositorio, catalogo, normalizador, biometria=True):
        self.base = base
        self.repositorio = repositorio
        self.registrador = RegistradorDeIdentificacao(base, repositorio, biometria)
        self.catalogo = catalogo
        self.normalizador = normalizador

    def rodar(self, video, tabela, respostas, sugestoes=None, revisar=False):
        roteiro = Roteiro(respostas)
        interativa = IdentificacaoInterativa(
            self.registrador,
            self.catalogo,
            self.normalizador,
            SeletorDeTrechos(2),
            FormatadorDeTempo(),
            roteiro.entrada,
            roteiro.saida,
        )
        mapa = self.repositorio.obter(video.vid)
        interativa.executar(video, mapa, tabela, sugestoes or {}, revisar)
        return mapa, roteiro


@pytest.fixture
def cenario(base, repositorio, catalogo, normalizador):
    return Cenario(base, repositorio, catalogo, normalizador)


def test_identificacao_completa_grava_nomes_e_vozes(
    cenario, video, tabela, base, repositorio
):
    sugestoes = {
        "Pessoa 2": [
            Sugestao("parlamentar:1", "Ana Souza", "menção", 1.0, False, 1, "citada")
        ],
        "Pessoa 1": [
            Sugestao("parlamentar:2", "Zé do Posto", "voz", 0.8, True, 2, "voz 0.80")
        ],
    }
    # Ordem: Pessoa 2 (mais tempo), Pessoa 3, Pessoa 1, Pessoa 4.
    mapa, roteiro = cenario.rodar(
        video,
        tabela,
        ["1", "n Dr. João Convidado", "", "j 1"],
        sugestoes,
    )
    assert mapa.nome_de("Pessoa 2").nome == "Ana Souza"
    assert mapa.nome_de("Pessoa 3").nome == "Dr. João Convidado"
    assert mapa.nome_de("Pessoa 1").nome == "Zé do Posto"
    assert mapa.nome_de("Pessoa 4").nome == "Zé do Posto"  # juntado na Pessoa 1

    gravadas = {(a.falante, a.pessoa_id) for a, _ in base.amostras()}
    assert gravadas == {
        ("Pessoa 2", "parlamentar:1"),
        ("Pessoa 3", "avulso:dr-joao-convidado"),
        ("Pessoa 1", "parlamentar:2"),
        ("Pessoa 4", "parlamentar:2"),
    }
    # O mapa está em disco.
    assert repositorio.obter(video.vid).nome_de("Pessoa 4").nome == "Zé do Posto"
    # Os trechos mostram o tempo do YouTube e o link.
    assert any("[00:00:04]" in s and "youtu.be/vidB?t=4" in s for s in roteiro.saidas)


def test_sem_biometria_nao_grava_embedding(
    base, repositorio, catalogo, normalizador, video, tabela
):
    cenario = Cenario(base, repositorio, catalogo, normalizador, biometria=False)
    mapa, _ = cenario.rodar(video, tabela, ["p ana", "1", "q"])
    assert mapa.nome_de("Pessoa 2").nome == "Ana Souza"
    assert base.amostras() == []


def test_deixar_sem_nome_remove_amostra(cenario, video, tabela, base):
    cenario.rodar(video, tabela, ["n Fulana", "q"])
    assert len(base.amostras()) == 1

    # Segunda rodada: só os pendentes; a Pessoa 3 fica sem nome.
    mapa, _ = cenario.rodar(video, tabela, ["s", "q"])
    assert mapa.sem_nome == {"Pessoa 3"}
    assert len(base.amostras()) == 1

    # Revisão: a Pessoa 2 volta, fica sem nome e perde a amostra.
    mapa, _ = cenario.rodar(video, tabela, ["s", "q"], revisar=True)
    assert mapa.nome_de("Pessoa 2") is None
    assert base.amostras() == []


def test_mover_fala_e_relatorio(cenario, video, tabela):
    mapa, roteiro = cenario.rodar(
        video, tabela, ["n Fulana", "t 2 2", "t 9 2", "pular", "q"]
    )
    assert mapa.correcoes == {2: "Pessoa 2"}
    assert any("fala 9 não existe" in s for s in roteiro.saidas)

    relatorio = (
        RelatorioLiteral(FormatadorDeTempo())
        .do_video(video, "Sessão ordinária")
        .com_sincronizacao(tabela)
        .com_identificacao(mapa)
        .construir()
    )
    # As falas 1, 2 e 3 viraram uma só linha da Fulana (pausas < 1,5 s).
    nomes = [linha.nome for linha in relatorio.linhas]
    assert nomes == ["Pessoa 1", "Fulana", "Pessoa 4"]
    markdown = relatorio.para_markdown()
    assert "# Sessão ordinária" in markdown
    assert "[00:00:04](https://youtu.be/vidB?t=4) **Fulana:**" in markdown
    assert "[fora do vídeo · original 00:00:10] **Pessoa 1:**" in markdown
    dados = relatorio.para_dict()
    assert dados["falas"][0]["inicio_youtube"] is None
    assert dados["falas"][1]["link"] == "https://youtu.be/vidB?t=4"


def test_mapa_ida_e_volta():
    mapa = MapaDeIdentificacao("v", {"Pessoa 4": "Pessoa 1"}, {3: "Pessoa 2"})
    copia = MapaDeIdentificacao.de_dict(mapa.para_dict())
    assert copia == mapa
    assert copia.resolver("Pessoa 4") == "Pessoa 1"


def test_juntar_em_si_mesmo_e_recusado(cenario, video, tabela):
    mapa, roteiro = cenario.rodar(video, tabela, ["j 2", "q"])
    assert mapa.juncoes == {}
    assert any("juntado nele mesmo" in s for s in roteiro.saidas)


def test_avaliador_conta_acertos():
    mapa = MapaDeIdentificacao("v")
    sugestoes = {
        "Pessoa 1": [Sugestao("p:a", "A", "voz", 0.9, True)],
        "Pessoa 2": [
            Sugestao("p:x", "X", "voz", 0.6),
            Sugestao("p:b", "B", "voz+menção", 0.5),
        ],
        "Pessoa 3": [Sugestao("p:z", "Z", "voz", 0.8, True)],
    }
    mapa.nomes = {
        "Pessoa 1": NomeConfirmado("p:a", "A"),
        "Pessoa 2": NomeConfirmado("p:b", "B"),
        "Pessoa 3": NomeConfirmado("p:c", "C"),
    }
    resultado = AvaliadorDeSugestoes().avaliar(sugestoes, mapa)
    assert resultado["falantes_confirmados"] == 3
    assert resultado["voz_primeira_certa"] == 1
    assert resultado["voz_entre_as_tres"] == 2
    assert resultado["marcadas_certas"] == 1
    assert resultado["marcadas_erradas"] == 1


def test_formatador_de_tempo():
    f = FormatadorDeTempo()
    assert f.hms(3725.9) == "01:02:05"
    assert f.duracao(125) == "2 min 05 s"
    assert f.duracao(7300) == "2 h 01 min"
