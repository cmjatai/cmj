from pathlib import Path

import numpy as np
import pytest

from transcricao.audio import CarregadorDeAudio
from transcricao.sincronizacao import (
    CorrelacaoNormalizadaPorFft,
    EnvelopeDeEnergia,
    ErroDeSincronizacao,
    SincronizadorDeAudio,
    TabelaDeSincronizacao,
)

FPS = 100


class CarregadorEmMemoria(CarregadorDeAudio):
    def __init__(self, sinais: dict[str, np.ndarray]):
        self.sinais = sinais

    def carregar(self, caminho: Path, taxa: int) -> np.ndarray:
        return self.sinais[caminho.name]

    def duracao(self, caminho: Path) -> float:
        return len(self.sinais[caminho.name]) / 8000


class EnvelopeIdentidade(EnvelopeDeEnergia):
    """Usa a série como envelope, para testar só a busca."""

    def extrair(self, sinal, taxa):
        return sinal


@pytest.fixture
def sincronizador():
    return SincronizadorDeAudio(
        CarregadorEmMemoria({}), EnvelopeIdentidade(), CorrelacaoNormalizadaPorFft()
    )


@pytest.fixture
def envelope_original():
    return np.random.default_rng(7).standard_normal(3000 * FPS).astype(np.float32)


def test_correlacao_acha_o_atraso_com_confianca():
    rng = np.random.default_rng(1)
    referencia = rng.standard_normal(50_000)
    trecho = referencia[12_345:14_345] * 3 + 0.2 * rng.standard_normal(2000)
    alinhamento = CorrelacaoNormalizadaPorFft().alinhar(referencia, trecho)
    assert alinhamento.atraso_quadros == 12_345
    assert alinhamento.correlacao > 0.9
    assert alinhamento.confianca > 3


def test_deslocamento_unico(sincronizador, envelope_original):
    youtube = envelope_original[3740:]  # o original começa 37,4 s antes
    tabela = sincronizador.sincronizar_envelopes(envelope_original, youtube)
    assert len(tabela.trechos) == 1
    assert tabela.trechos[0].deslocamento == pytest.approx(37.4, abs=0.011)
    assert tabela.para_youtube(137.4) == pytest.approx(100.0, abs=0.011)
    assert tabela.para_youtube(10.0) is None  # gravação antes da transmissão


def test_corte_na_transmissao_vira_dois_trechos(sincronizador, envelope_original):
    inicio, corte, removido = 1000, 1000 * FPS, 120 * FPS
    youtube = np.concatenate(
        [
            envelope_original[inicio : inicio + corte],
            envelope_original[inicio + corte + removido :],
        ]
    )
    tabela = sincronizador.sincronizar_envelopes(envelope_original, youtube)
    assert tabela.tem_cortes
    primeiro, segundo = tabela.trechos
    assert primeiro.deslocamento == pytest.approx(10.0, abs=0.011)
    assert segundo.deslocamento == pytest.approx(130.0, abs=0.011)
    assert primeiro.fim_youtube == pytest.approx(1000, abs=20)
    # O trecho removido não existe no YouTube.
    assert tabela.para_youtube(10 + 1000 + 60) is None
    assert tabela.para_youtube(10 + 1500 + 120) == pytest.approx(1500, abs=0.011)


def test_sem_ponto_confiavel_levanta_erro(sincronizador, envelope_original):
    outro = np.random.default_rng(99).standard_normal(600 * FPS).astype(np.float32)
    with pytest.raises(ErroDeSincronizacao):
        sincronizador.sincronizar_envelopes(envelope_original, outro)


def test_sinal_real_com_ganho_e_ruido_diferentes():
    """Envelope de energia sobre áudio sintético de 8 kHz: falas em rajadas."""
    rng = np.random.default_rng(3)
    taxa, segundos = 8000, 400
    modulacao = np.repeat(rng.random(segundos * 4) > 0.5, taxa // 4).astype(np.float32)
    original = (rng.standard_normal(taxa * segundos) * (0.02 + modulacao)).astype(
        np.float32
    )
    deslocamento = 12.5
    youtube = original[int(deslocamento * taxa) :] * 0.3
    youtube = youtube + 0.005 * rng.standard_normal(len(youtube)).astype(np.float32)
    carregador = CarregadorEmMemoria({"original.wav": original, "youtube.m4a": youtube})
    tabela = SincronizadorDeAudio.padrao(carregador, passo_s=100).sincronizar(
        Path("original.wav"), Path("youtube.m4a")
    )
    assert len(tabela.trechos) == 1
    assert tabela.trechos[0].deslocamento == pytest.approx(deslocamento, abs=0.02)


def test_tabela_ida_e_volta(sincronizador, envelope_original):
    tabela = sincronizador.sincronizar_envelopes(
        envelope_original, envelope_original[500:]
    )
    copia = TabelaDeSincronizacao.de_dict(tabela.para_dict())
    assert copia == tabela


def test_deslocamento_fixo():
    tabela = TabelaDeSincronizacao.deslocamento_fixo(5.0, 100.0)
    assert tabela.para_youtube(5.0) == 0.0
    assert tabela.para_youtube(105.0) == 100.0
    assert tabela.para_youtube(106.0) is None
