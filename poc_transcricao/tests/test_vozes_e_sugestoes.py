import numpy as np
import pytest

from transcricao.persistencia import ArquivoJson
from transcricao.sugestoes import (
    ORIGEM_MENCAO,
    ORIGEM_VOZ,
    SugeridorComposto,
    SugeridorPorMencao,
    SugeridorPorVoz,
)
from transcricao.vozes import BaseDeVozes


def test_base_persiste_pessoas_e_amostras(tmp_path, base, normalizador):
    ana = base.garantir_parlamentar(1, "Ana Souza")
    convidado = base.criar_avulsa("Dr. João")
    base.gravar_amostra(ana.id, "vidA", "Pessoa 1", "emb", np.ones(4))
    base.gravar_amostra(convidado.id, "vidA", "Pessoa 2", "emb", np.zeros(4))

    relida = BaseDeVozes(tmp_path / "vozes", ArquivoJson(), normalizador)
    assert {p.nome for p in relida.pessoas()} == {"Ana Souza", "Dr. João"}
    assert relida.pessoa("parlamentar:1").parlamentar_id == 1
    assert convidado.id == "avulso:dr-joao"
    assert len(relida.amostras(modelo="emb")) == 2
    assert relida.amostras(modelo="outro") == []


def test_confirmar_de_novo_substitui_a_amostra(base):
    ana = base.garantir_parlamentar(1, "Ana Souza")
    zé = base.garantir_parlamentar(2, "Zé do Posto")
    base.gravar_amostra(ana.id, "vidA", "Pessoa 1", "emb", np.ones(4))
    base.gravar_amostra(zé.id, "vidA", "Pessoa 1", "emb", np.ones(4))
    amostras = base.amostras()
    assert [a.pessoa_id for a, _ in amostras] == [zé.id]
    assert len(list((base.pasta / "amostras").glob("*.npy"))) == 1


def test_nomes_avulsos_repetidos_ganham_sufixo(base):
    assert base.criar_avulsa("Maria").id == "avulso:maria"
    assert base.criar_avulsa("Maria").id == "avulso:maria-2"


def test_sugestao_por_voz_marca_acima_do_limiar_e_ignora_o_proprio_video(
    base, fabrica_de_falas
):
    rng = np.random.default_rng(0)
    voz_ana, voz_ze = rng.standard_normal(16), rng.standard_normal(16)
    ana = base.garantir_parlamentar(1, "Ana Souza")
    ze = base.garantir_parlamentar(2, "Zé do Posto")
    base.gravar_amostra(ana.id, "vidA", "Pessoa 1", "emb-teste", voz_ana)
    base.gravar_amostra(ze.id, "vidA", "Pessoa 2", "emb-teste", voz_ze)
    # Amostra do próprio vídeo B não conta.
    base.gravar_amostra(ze.id, "vidB", "Pessoa 1", "emb-teste", voz_ana)

    video = fabrica_de_falas.video(
        [("Pessoa 1", 0, 10, "bom dia a todos")],
        embeddings={"Pessoa 1": tuple(voz_ana + 0.1 * rng.standard_normal(16))},
    )
    sugestoes = SugeridorPorVoz(base, limiar_marcar=0.9, limiar_sugerir=-1).sugerir(
        video, "Pessoa 1"
    )
    assert sugestoes[0].pessoa_id == ana.id
    assert sugestoes[0].marcada
    assert sugestoes[0].origem == ORIGEM_VOZ
    assert not any(s.marcada for s in sugestoes[1:])


def test_sugestao_por_voz_sem_embedding_ou_de_outro_modelo(base, fabrica_de_falas):
    ana = base.garantir_parlamentar(1, "Ana Souza")
    base.gravar_amostra(ana.id, "vidA", "Pessoa 1", "outro-modelo", np.ones(4))
    video = fabrica_de_falas.video(
        [("Pessoa 1", 0, 10, "texto"), ("Pessoa 2", 11, 20, "texto")],
        embeddings={"Pessoa 1": (1.0, 1.0, 1.0, 1.0)},
    )
    sugeridor = SugeridorPorVoz(base)
    assert sugeridor.sugerir(video, "Pessoa 1") == []
    assert sugeridor.sugerir(video, "Pessoa 2") == []


def test_sugestao_por_mencao_usa_o_ultimo_nome_citado(
    base, catalogo, normalizador, fabrica_de_falas
):
    video = fabrica_de_falas.video(
        [
            (
                "Pessoa 1",
                0,
                5,
                "agradeço a vereadora Ana Souza e concedo a palavra ao vereador Zé do Posto",
            ),
            (
                "Pessoa 2",
                6,
                30,
                "senhor presidente nobres colegas venho a esta tribuna",
            ),
            ("Pessoa 1", 31, 35, "com a palavra a vereadora Ana Souza"),
            ("Pessoa 3", 36, 60, "obrigada presidente quero falar da saúde"),
            ("Pessoa 1", 61, 65, "obrigado com a palavra o vereador Zé do Posto"),
            ("Pessoa 2", 66, 90, "retomo o tema da estrada vicinal"),
        ]
    )
    sugeridor = SugeridorPorMencao(catalogo, base, normalizador)
    sugestoes = sugeridor.sugerir(video, "Pessoa 2")
    assert [(s.pessoa_id, s.pontuacao) for s in sugestoes] == [("parlamentar:2", 1.0)]
    assert sugestoes[0].origem == ORIGEM_MENCAO
    assert not sugestoes[0].marcada
    assert sugeridor.sugerir(video, "Pessoa 3")[0].pessoa_id == "parlamentar:1"


def test_composto_junta_origens_e_poe_a_marcada_na_frente(
    base, catalogo, normalizador, fabrica_de_falas
):
    voz = np.ones(8)
    ze = base.garantir_parlamentar(2, "Zé do Posto")
    base.gravar_amostra(ze.id, "vidA", "Pessoa 9", "emb-teste", voz)
    video = fabrica_de_falas.video(
        [
            ("Pessoa 1", 0, 5, "com a palavra a vereadora Ana Souza"),
            ("Pessoa 2", 6, 30, "bom dia a todos os presentes"),
            ("Pessoa 1", 31, 35, "com a palavra o vereador Zé do Posto"),
            ("Pessoa 2", 36, 60, "continuo meu discurso de hoje"),
        ],
        embeddings={"Pessoa 2": tuple(voz)},
    )
    composto = SugeridorComposto(
        [
            SugeridorPorVoz(base, limiar_marcar=0.9),
            SugeridorPorMencao(catalogo, base, normalizador),
        ]
    )
    sugestoes = composto.sugerir(video, "Pessoa 2")
    assert sugestoes[0].pessoa_id == ze.id
    assert sugestoes[0].origem == "voz+menção"
    assert sugestoes[0].marcada
    assert sugestoes[1].pessoa_id == "parlamentar:1"
    assert sugestoes[1].pontuacao == pytest.approx(0.5)
