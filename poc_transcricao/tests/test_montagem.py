from transcricao.asr import NormalizadorDePalavras, VocabularioDaSessao
from transcricao.diarizacao import NumeradorDeFalantes
from transcricao.modelos import Diarizacao, Palavra, Transcricao, Turno
from transcricao.montagem import AtribuidorDePalavras, MontadorDeFalas


class Entradas:
    @staticmethod
    def transcricao(*palavras):
        return Transcricao("pt", tuple(Palavra(i, f, t) for i, f, t in palavras))

    @staticmethod
    def diarizacao(*turnos):
        return Diarizacao(tuple(Turno(i, f, s) for i, f, s in turnos))


def test_palavra_vai_para_maior_sobreposicao():
    turnos = (Turno(0, 1.2, "A"), Turno(1.0, 3.0, "B"))
    palavras = (Palavra(0.9, 1.5, "x"),)  # 0,3 s com A e 0,5 s com B
    assert AtribuidorDePalavras().atribuir(palavras, turnos) == ["B"]


def test_sem_sobreposicao_vai_para_turno_mais_proximo():
    turnos = (Turno(0, 1, "A"), Turno(5, 6, "B"), Turno(1, 4.5, "C"))
    palavras = (Palavra(4.6, 4.7, "x"), Palavra(4.95, 4.98, "y"), Palavra(10, 11, "z"))
    assert AtribuidorDePalavras().atribuir(palavras, turnos) == ["C", "B", "B"]


def test_turno_longo_que_comecou_antes_e_considerado():
    turnos = (Turno(0, 100, "A"), Turno(10, 11, "B"), Turno(20, 21, "C"))
    palavras = (Palavra(50, 51, "x"),)
    assert AtribuidorDePalavras().atribuir(palavras, turnos) == ["A"]


def test_falas_por_falante_e_por_pausa():
    montador = MontadorDeFalas(AtribuidorDePalavras())
    falas = montador.montar(
        Entradas.transcricao(
            (0.0, 0.5, "Bom"),
            (0.6, 1.0, "dia."),
            (3.0, 3.5, "Continua"),  # pausa de 2 s: nova fala, mesmo falante
            (4.0, 4.5, "Obrigado."),
        ),
        Entradas.diarizacao((0, 3.6, "Pessoa 1"), (3.9, 5, "Pessoa 2")),
    )
    assert [(f.falante, f.texto) for f in falas] == [
        ("Pessoa 1", "Bom dia."),
        ("Pessoa 1", "Continua"),
        ("Pessoa 2", "Obrigado."),
    ]
    assert [f.indice for f in falas] == [0, 1, 2]


def test_fala_curta_no_meio_e_absorvida():
    montador = MontadorDeFalas(AtribuidorDePalavras())
    falas = montador.montar(
        Entradas.transcricao(
            (0, 1, "Senhores"), (1.1, 1.4, "é"), (1.5, 2.5, "vereadores")
        ),
        Entradas.diarizacao(
            (0, 1.05, "Pessoa 1"), (1.05, 1.45, "Pessoa 2"), (1.45, 3, "Pessoa 1")
        ),
    )
    assert [(f.falante, f.texto) for f in falas] == [
        ("Pessoa 1", "Senhores é vereadores")
    ]


def test_fala_curta_entre_falantes_diferentes_fica():
    montador = MontadorDeFalas(AtribuidorDePalavras())
    falas = montador.montar(
        Entradas.transcricao(
            (0, 1, "Pergunto"), (1.1, 1.4, "sim"), (1.5, 2.5, "Respondo")
        ),
        Entradas.diarizacao(
            (0, 1.05, "Pessoa 1"), (1.05, 1.45, "Pessoa 2"), (1.45, 3, "Pessoa 3")
        ),
    )
    assert [f.falante for f in falas] == ["Pessoa 1", "Pessoa 2", "Pessoa 3"]


def test_numerador_segue_a_ordem_da_primeira_fala():
    original = Diarizacao(
        (Turno(5, 6, "SPEAKER_00"), Turno(0, 4, "SPEAKER_03")),
        {"SPEAKER_00": (1.0,), "SPEAKER_03": (2.0,)},
    )
    numerada = NumeradorDeFalantes().numerar(original)
    assert [t.falante for t in numerada.turnos] == ["Pessoa 1", "Pessoa 2"]
    assert numerada.embeddings == {"Pessoa 1": (2.0,), "Pessoa 2": (1.0,)}


def test_normalizador_preenche_tempo_de_numero():
    segmentos = [
        {
            "start": 10.0,
            "end": 13.0,
            "words": [
                {"word": "Requerimento", "start": 10.0, "end": 10.8, "score": 0.9},
                {"word": "123"},
                {"word": "aprovado", "start": 11.5, "end": 12.2, "score": 0.8},
                {"word": "2025"},
            ],
        }
    ]
    palavras = NormalizadorDePalavras().normalizar(segmentos)
    assert [(p.texto, p.inicio, p.fim) for p in palavras] == [
        ("Requerimento", 10.0, 10.8),
        ("123", 10.8, 11.5),
        ("aprovado", 11.5, 12.2),
        ("2025", 12.2, 13.0),
    ]


def test_vocabulario_inclui_nomes_e_respeita_limite():
    vocabulario = VocabularioDaSessao(
        nomes=("Ana Souza", "Zé do Posto"), limite_caracteres=80
    )
    assert "Ana Souza" in vocabulario.prompt()
    assert len(vocabulario.prompt()) <= 80
    assert vocabulario.hotwords() == "Ana Souza Zé do Posto"
