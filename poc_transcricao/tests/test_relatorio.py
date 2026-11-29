import pytest

from transcricao.relatorio import CriterioDeJuncao, RelatorioLiteral
from transcricao.sincronizacao import TabelaDeSincronizacao
from transcricao.tempo import FormatadorDeTempo


@pytest.mark.parametrize(
    "texto, aberta",
    [
        ("Isabela, nossa", True),
        ("Eu acho que dispensa...", True),
        ("Eu acho que dispensa…", True),
        ("Isabela, com a palavra.", False),
        ("Alguém mais quer falar?", False),
        ('Ele disse "basta!"', False),
    ],
)
def test_frase_aberta(texto, aberta):
    assert CriterioDeJuncao().frase_aberta(texto) is aberta


def test_juncao_por_pausa_e_por_frase_aberta(fabrica_de_falas):
    falas = fabrica_de_falas.falas(
        [
            ("Pessoa 1", 0, 5, "Isabela, nossa"),
            ("Pessoa 1", 8, 12, "mestra de taekwondo."),
            ("Pessoa 1", 13, 15, "Pode ficar à vontade."),
            ("Pessoa 1", 20, 22, "Com a palavra."),
            ("Pessoa 1", 23, 25, "Sem ponto final"),
            ("Pessoa 1", 40, 42, "depois de muito tempo."),
            ("Pessoa 2", 43, 45, "Bom dia."),
        ]
    )
    criterio = CriterioDeJuncao()
    juntas = [criterio.juntar(a, b) for a, b in zip(falas, falas[1:])]
    # frase aberta | pausa curta | ponto final e pausa longa | pausa curta
    # | frase aberta, mas pausa acima de 10 s | outra pessoa
    assert juntas == [True, True, False, True, False, False]


def test_relatorio_junta_a_frase_cortada(fabrica_de_falas):
    video = fabrica_de_falas.video(
        [
            ("Pessoa 1", 212, 220, "Isabela, nossa"),
            ("Pessoa 1", 223, 230, "mestra de taekwondo, com a palavra."),
            ("Pessoa 2", 231, 240, "Bom dia."),
        ],
        vid="KooKoVqNhQE",
    )
    relatorio = (
        RelatorioLiteral(FormatadorDeTempo())
        .do_video(video)
        .com_sincronizacao(TabelaDeSincronizacao.deslocamento_fixo(0.0, 300.0), True)
        .construir()
    )
    assert [linha.texto for linha in relatorio.linhas] == [
        "Isabela, nossa mestra de taekwondo, com a palavra.",
        "Bom dia.",
    ]
    markdown = relatorio.para_markdown()
    assert "Sem o arquivo original" in markdown
    assert "Deslocamento fixo informado" not in markdown
    assert relatorio.para_dict()["sem_original"] is True
