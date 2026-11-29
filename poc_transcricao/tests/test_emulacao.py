import shutil
import wave

import numpy as np
import pytest

from transcricao.audio import CarregadorFfmpeg
from transcricao.configuracao import ConfiguracaoPoc, FabricaDaPoc
from transcricao.emulacao import (
    ErroDeEmulacao,
    GrafoDeFiltrosFfmpeg,
    RoteiroDeEmulacao,
    TrechoFora,
)
from transcricao.processamento import ErroDeEntrada, ProcessadorDeVideo
from transcricao.sincronizacao import SincronizadorDeAudio

com_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="precisa do ffmpeg",
)


class AudioSintetico:
    """Rajadas de ruído no ritmo de fala, gravadas em WAV."""

    @staticmethod
    def gravar(caminho, segundos: int, taxa: int = 8000, semente: int = 5) -> None:
        rng = np.random.default_rng(semente)
        rajadas = np.repeat(rng.random(segundos * 4) > 0.5, taxa // 4)
        sinal = rng.standard_normal(taxa * segundos) * (0.02 + 0.3 * rajadas)
        amostras = (np.clip(sinal, -1, 1) * 32767).astype(np.int16)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(caminho), "wb") as arquivo:
            arquivo.setnchannels(1)
            arquivo.setsampwidth(2)
            arquivo.setframerate(taxa)
            arquivo.writeframes(amostras.tobytes())


@pytest.fixture
def processador(tmp_path):
    fabrica = FabricaDaPoc(ConfiguracaoPoc(dados=tmp_path))
    pasta = fabrica.pasta("abc")
    AudioSintetico.gravar(pasta.raiz / "youtube.wav", 400)
    return ProcessadorDeVideo(fabrica, pasta, fabrica.monitor())


def test_roteiro_monta_os_pedacos_e_os_deslocamentos():
    roteiro = RoteiroDeEmulacao(
        1000.0, 20.0, (TrechoFora(300.0, 50.0), TrechoFora(700.0, 30.0))
    )
    pedacos = roteiro.pedacos()
    assert [p.invertido for p in pedacos] == [True, False, True, False, True, False]
    assert [(p.inicio, p.fim) for p in pedacos if not p.invertido] == [
        (0.0, 300.0),
        (300.0, 700.0),
        (700.0, None),
    ]
    assert [p.fim - p.inicio for p in pedacos if p.invertido] == [20.0, 50.0, 30.0]
    assert roteiro.deslocamentos_esperados() == [
        (0.0, 20.0),
        (300.0, 70.0),
        (700.0, 100.0),
    ]


def test_roteiro_sem_atraso_comeca_pelo_video():
    pedacos = RoteiroDeEmulacao(1000.0).pedacos()
    assert len(pedacos) == 1 and not pedacos[0].invertido


@pytest.mark.parametrize(
    "roteiro",
    [
        {"atraso": -1.0},
        {"atraso": 600.0},
        {"trechos_fora": (TrechoFora(1200.0, 10.0),)},
        {"trechos_fora": (TrechoFora(500.0, 10.0), TrechoFora(300.0, 10.0))},
        {"trechos_fora": (TrechoFora(500.0, 0.0),)},
    ],
)
def test_roteiro_invalido(roteiro):
    with pytest.raises(ErroDeEmulacao):
        RoteiroDeEmulacao(1000.0, **roteiro)


def test_trecho_fora_de_texto():
    assert TrechoFora.de_texto("900:120") == TrechoFora(900.0, 120.0)
    with pytest.raises(ErroDeEmulacao):
        TrechoFora.de_texto("900")


def test_grafo_de_filtros():
    roteiro = RoteiroDeEmulacao(1000.0, 20.0, (TrechoFora(300.0, 50.0),), 1.5)
    grafo = GrafoDeFiltrosFfmpeg(16000).construir(roteiro)
    assert grafo.startswith("[0:a]aresample=16000,aformat=channel_layouts=mono,")
    assert "asplit=4[e0][e1][e2][e3]" in grafo
    assert grafo.count("areverse") == 2
    assert "[e3]atrim=start=300.000,asetpts=PTS-STARTPTS[p3]" in grafo
    assert grafo.endswith("[p0][p1][p2][p3]concat=n=4:v=0:a=1,volume=1.500[saida]")


@com_ffmpeg
def test_sem_original_usa_o_youtube_com_deslocamento_zero(processador):
    assert processador.sem_original
    tabela = processador.sincronizar()
    assert not tabela.tem_cortes
    assert [t.deslocamento for t in tabela.trechos] == [0.0]
    assert tabela.para_youtube(123.0) == pytest.approx(123.0)


@com_ffmpeg
def test_original_emulado_e_achado_pela_sincronizacao(processador):
    roteiro = processador.emular_original(17.3, [TrechoFora(200.0, 40.0)], 1.8)
    pasta = processador.pasta
    assert pasta.original == pasta.destino_original_emulado
    assert CarregadorFfmpeg().duracao(pasta.original) == pytest.approx(457.3, abs=0.1)
    assert processador.emulacao()["deslocamentos_esperados"] == [
        {"inicio_youtube": 0.0, "deslocamento": 17.3},
        {"inicio_youtube": 200.0, "deslocamento": 57.3},
    ]
    assert roteiro.ganho == 1.8

    tabela = SincronizadorDeAudio.padrao(CarregadorFfmpeg(), passo_s=100).sincronizar(
        pasta.original, pasta.youtube
    )
    assert [t.deslocamento for t in tabela.trechos] == pytest.approx(
        [17.3, 57.3], abs=0.05
    )
    assert tabela.trechos[1].inicio_youtube == pytest.approx(200.0, abs=25.0)


@com_ffmpeg
def test_emulacao_nao_troca_um_original_de_verdade(processador):
    AudioSintetico.gravar(processador.pasta.raiz / "original.wav", 60)
    with pytest.raises(ErroDeEntrada, match="--refazer"):
        processador.emular_original(10.0, [])
    with pytest.raises(ErroDeEntrada, match="não foi emulado"):
        processador.emular_original(10.0, [], refazer=True)
    assert (processador.pasta.raiz / "original.wav").exists()


@com_ffmpeg
def test_emulacao_refeita_apaga_as_etapas_seguintes(processador):
    processador.emular_original(10.0, [])
    processador.sincronizar(10.0)
    processador.arquivo.gravar(processador.pasta.transcricao, {})
    processador.emular_original(12.0, [], refazer=True)
    assert not processador.pasta.sincronizacao.exists()
    assert not processador.pasta.transcricao.exists()
