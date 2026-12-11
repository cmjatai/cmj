"""Assinatura de PDF pelo plugin java (docs/specs/core/assinatura-pdf.md)."""

import io
import logging
import os
import re
import shutil
import stat
import subprocess
from types import SimpleNamespace

import pikepdf
import pytest
from django.utils import timezone

from cmj.core.services import s_assinatura_pdf
from cmj.core.services.s_assinatura_pdf import (
    ArquivosDaAssinatura,
    AssinadorDePdf,
    ConferenciaDaAssinatura,
    ExecutorDoPlugin,
    ResultadoDaAssinatura,
    SaidaDoPlugin,
    SecoesDeReferencia,
)
from cmj.core.views import SeloCertidaoMixin

pytestmark = [pytest.mark.django_db]

TABELA = SecoesDeReferencia.TABELA
STREAM = SecoesDeReferencia.STREAM


class PdfDeTeste:
    """Builder de PDFs mínimos e de revisões anexadas, de cada tipo de seção."""

    MODOS = {
        TABELA: pikepdf.ObjectStreamMode.disable,
        STREAM: pikepdf.ObjectStreamMode.generate,
    }

    @classmethod
    def novo(cls, tipo, paginas=2):
        pdf = pikepdf.new()
        for _ in range(paginas):
            pdf.add_blank_page(page_size=(595, 842))
        saida = io.BytesIO()
        pdf.save(saida, object_stream_mode=cls.MODOS[tipo])
        return saida.getvalue()

    @classmethod
    def com_revisao(cls, dados, tipo, raiz_quebrada=False):
        """Anexa uma revisão incremental com um objeto novo, como o plugin faz."""
        pdf = pikepdf.open(io.BytesIO(dados))
        raiz = pdf.trailer.Root.objgen[0]
        tamanho = int(pdf.trailer.Size)
        anterior = int(re.findall(rb"startxref\s+(\d+)", dados)[-1])
        numero = tamanho
        corpo = bytearray(dados)
        if not corpo.endswith(b"\n"):
            corpo += b"\n"
        posicao_objeto = len(corpo)
        corpo += b"%d 0 obj\n<< /Revisao (teste) >>\nendobj\n" % numero
        if raiz_quebrada:
            raiz = numero
        posicao_secao = len(corpo)
        if tipo == TABELA:
            corpo += (
                b"xref\n0 1\n0000000000 65535 f \n%d 1\n%010d 00000 n \n"
                b"trailer\n<< /Size %d /Root %d 0 R /Prev %d >>\n"
                % (numero, posicao_objeto, numero + 1, raiz, anterior)
            )
        else:
            linhas = bytes([1]) + posicao_objeto.to_bytes(4, "big") + bytes(2)
            linhas += bytes([1]) + posicao_secao.to_bytes(4, "big") + bytes(2)
            corpo += (
                b"%d 0 obj\n<< /Type /XRef /Size %d /Root %d 0 R /Prev %d"
                b" /W [1 4 2] /Index [%d 2] /Length %d >>\nstream\n"
                % (numero + 1, numero + 2, raiz, anterior, numero, len(linhas))
            )
            corpo += linhas + b"\nendstream\nendobj\n"
        corpo += b"startxref\n%d\n%%%%EOF\n" % posicao_secao
        return bytes(corpo)


class ExecutorFalso:
    """Dublê do plugin: guarda cada chamada e aplica ``efeito`` aos arquivos."""

    def __init__(self, efeito=None, texto=""):
        self.efeito = efeito
        self.texto = texto
        self.chamadas = []

    def executar(self, comando, entrada, parametros):
        self.chamadas.append((comando, entrada, dict(parametros)))
        if self.efeito:
            self.efeito(entrada, parametros)
        return SaidaDoPlugin(0, self.texto)


class EfeitoDoPlugin:
    """Strategy do dublê: o que o plugin faz com o arquivo de saída."""

    def __init__(self, acao, tipo=None):
        self.acao = acao
        self.tipo = tipo

    def __call__(self, entrada, parametros):
        partes = entrada.split(",")
        origem, destino = partes[0], partes[-1]
        with open(origem, "rb") as arquivo:
            lido = arquivo.read()
        if self.acao == "anexa":
            gravado = PdfDeTeste.com_revisao(lido, self.tipo)
        elif self.acao == "raiz_quebrada":
            gravado = PdfDeTeste.com_revisao(lido, self.tipo, raiz_quebrada=True)
        elif self.acao == "reescreve":
            gravado = PdfDeTeste.novo(self.tipo)
        elif self.acao == "lixo":
            gravado = b"%PDF-1.7\nlixo"
        else:
            return
        with open(destino, "wb") as arquivo:
            arquivo.write(gravado)
        with open(destino + ".new", "wb") as arquivo:
            arquivo.write(b"sobra")


def montar_assinador(executor):
    return AssinadorDePdf(
        executor,
        ArquivosDaAssinatura(),
        ConferenciaDaAssinatura.from_settings(),
        logging.getLogger("teste.assinatura"),
    )


@pytest.fixture
def pdf(tmp_path):
    """Grava um PDF de teste do tipo pedido e devolve o caminho."""

    def _pdf(dados, nome="materia.pdf"):
        caminho = tmp_path / nome
        caminho.write_bytes(dados)
        return str(caminho)

    return _pdf


@pytest.mark.spec("CORE-ASS-002")
@pytest.mark.parametrize("tipo, compressao", [(TABELA, False), (STREAM, True)])
def test_compressao_segue_o_tipo_das_secoes_do_arquivo(pdf, tipo, compressao):
    caminho = pdf(PdfDeTeste.com_revisao(PdfDeTeste.novo(tipo), tipo))
    executor = ExecutorFalso(EfeitoDoPlugin("anexa", tipo))

    resultado = montar_assinador(executor).assinar(
        "deliberacao_plenario", caminho, {"x": 1}
    )

    assert SecoesDeReferencia.ler(PdfDeTeste.novo(tipo)).tipos == (tipo,)
    assert executor.chamadas[0][2]["compression"] is compressao
    assert resultado == ResultadoDaAssinatura(True, compressao=compressao)


@pytest.mark.spec("CORE-ASS-002")
@pytest.mark.parametrize("tipo", [TABELA, STREAM])
def test_secoes_sao_seguidas_pela_cadeia_do_ultimo_startxref(tipo):
    dados = PdfDeTeste.com_revisao(
        PdfDeTeste.com_revisao(PdfDeTeste.novo(tipo), tipo), tipo
    )

    secoes = SecoesDeReferencia.ler(dados)

    assert secoes.tipos == (tipo, tipo, tipo)
    assert (secoes.tipo, secoes.compressao) == (tipo, tipo == STREAM)


@pytest.mark.spec("CORE-ASS-003")
@pytest.mark.parametrize(
    "dados",
    [
        PdfDeTeste.com_revisao(PdfDeTeste.novo(TABELA), STREAM),
        PdfDeTeste.com_revisao(PdfDeTeste.novo(STREAM), TABELA),
        b"isto nao e um pdf",
    ],
    ids=["tabela-com-stream", "stream-com-tabela", "ilegivel"],
)
def test_arquivo_misto_ou_ilegivel_nao_e_assinado(pdf, dados, caplog):
    caminho = pdf(dados)
    executor = ExecutorFalso(EfeitoDoPlugin("anexa", TABELA))

    with caplog.at_level(logging.ERROR):
        resultado = montar_assinador(executor).assinar(
            "deliberacao_plenario", caminho, {}
        )

    assert executor.chamadas == []
    assert not resultado.confirmada
    assert "refaça o protocolo" in resultado.motivo
    assert open(caminho, "rb").read() == dados
    assert "refaça o protocolo" in caplog.text


@pytest.mark.spec("CORE-ASS-004")
@pytest.mark.parametrize(
    "tipo, efeito, confirmada",
    [
        (TABELA, EfeitoDoPlugin("anexa", TABELA), True),
        (STREAM, EfeitoDoPlugin("anexa", STREAM), True),
        (TABELA, EfeitoDoPlugin("anexa", STREAM), False),
        (STREAM, EfeitoDoPlugin("anexa", TABELA), False),
        (TABELA, EfeitoDoPlugin("reescreve", TABELA), False),
        (TABELA, EfeitoDoPlugin("nada"), False),
        (TABELA, EfeitoDoPlugin("raiz_quebrada", TABELA), False),
    ],
    ids=[
        "anexa-tabela",
        "anexa-stream",
        "tabela-recebe-stream",
        "stream-recebe-tabela",
        "reescreve",
        "nao-grava",
        "nao-abre",
    ],
)
def test_assinatura_so_e_confirmada_com_revisao_anexada_do_mesmo_tipo(
    pdf, tipo, efeito, confirmada
):
    caminho = pdf(PdfDeTeste.novo(tipo))

    resultado = montar_assinador(ExecutorFalso(efeito)).assinar(
        "deliberacao_plenario", caminho, {}
    )

    assert resultado.confirmada is confirmada
    assert bool(resultado.motivo) is not confirmada


@pytest.mark.spec("CORE-ASS-005")
def test_assinatura_recusada_restaura_o_arquivo_e_registra_a_saida(pdf, caplog):
    original = PdfDeTeste.novo(TABELA)
    caminho = pdf(original)
    os.chmod(caminho, 0o640)
    executor = ExecutorFalso(
        EfeitoDoPlugin("anexa", STREAM), texto="PdfException: Append mode requires"
    )

    with caplog.at_level(logging.ERROR):
        resultado = montar_assinador(executor).assinar(
            "deliberacao_plenario", caminho, {}
        )

    pasta = os.path.dirname(caminho)
    assert not resultado.confirmada
    assert open(caminho, "rb").read() == original
    assert stat.S_IMODE(os.stat(caminho).st_mode) == 0o640
    assert sorted(os.listdir(pasta)) == ["materia.pdf"]
    assert resultado.motivo in caplog.text
    assert "PdfException: Append mode requires" in caplog.text


@pytest.mark.spec("CORE-ASS-005")
def test_assinatura_confirmada_tambem_apaga_as_sobras_do_plugin(pdf):
    caminho = pdf(PdfDeTeste.novo(STREAM))

    resultado = montar_assinador(
        ExecutorFalso(EfeitoDoPlugin("anexa", STREAM))
    ).assinar("deliberacao_plenario", caminho, {})

    assert resultado.confirmada
    assert sorted(os.listdir(os.path.dirname(caminho))) == ["materia.pdf"]


@pytest.mark.spec("CORE-ASS-006")
def test_protocolo_refeito_le_o_original_e_grava_no_arquivo_do_registro(pdf):
    original = pdf(PdfDeTeste.novo(TABELA), "original.pdf")
    anterior = PdfDeTeste.com_revisao(PdfDeTeste.novo(TABELA, paginas=3), TABELA)
    caminho = pdf(anterior, "materia.pdf")
    executor = ExecutorFalso(EfeitoDoPlugin("anexa", TABELA))

    resultado = montar_assinador(executor).assinar(
        "cert_protocolo", caminho, {}, original=original
    )

    gravado = open(caminho, "rb").read()
    assert resultado.confirmada
    assert executor.chamadas[0][1] == f"{original},{caminho}"
    assert gravado.startswith(open(original, "rb").read())
    assert gravado != anterior


@pytest.mark.spec("CORE-ASS-006")
def test_protocolo_refeito_que_falha_devolve_o_conteudo_do_registro(pdf):
    original = pdf(PdfDeTeste.novo(TABELA), "original.pdf")
    anterior = PdfDeTeste.com_revisao(PdfDeTeste.novo(TABELA), TABELA)
    caminho = pdf(anterior, "materia.pdf")

    resultado = montar_assinador(ExecutorFalso(EfeitoDoPlugin("lixo"))).assinar(
        "cert_protocolo", caminho, {}, original=original
    )

    assert not resultado.confirmada
    assert open(caminho, "rb").read() == anterior


class EspiaoDeTemporario:
    """Guarda a pasta e o prefixo de cada temporário criado pela restauração."""

    def __init__(self, original):
        self.original = original
        self.pedidos = []

    def __call__(self, *args, **kwargs):
        self.pedidos.append(kwargs)
        return self.original(*args, **kwargs)


@pytest.mark.spec("CORE-ASS-021")
def test_restauracao_usa_temporario_aleatorio_na_mesma_pasta(pdf, monkeypatch):
    caminho = pdf(b"conteudo novo")
    espiao = EspiaoDeTemporario(s_assinatura_pdf.tempfile.mkstemp)
    monkeypatch.setattr(s_assinatura_pdf.tempfile, "mkstemp", espiao)

    ArquivosDaAssinatura().restaurar(caminho, b"conteudo anterior")

    assert open(caminho, "rb").read() == b"conteudo anterior"
    assert espiao.pedidos == [
        {"dir": os.path.dirname(caminho), "prefix": ".assinatura-", "suffix": ".tmp"}
    ]
    assert os.listdir(os.path.dirname(caminho)) == ["materia.pdf"]


@pytest.mark.spec("CORE-ASS-021")
def test_sobras_apagadas_sao_as_do_proprio_arquivo(tmp_path):
    caminho = str(tmp_path / "materia.pdf")
    for nome in ("materia.pdf", "materia.pdf.new", "materia.pdf.old", "outro.pdf.new"):
        (tmp_path / nome).write_bytes(b"x")

    ArquivosDaAssinatura().apagar_sobras(caminho)

    assert sorted(os.listdir(tmp_path)) == ["materia.pdf", "outro.pdf.new"]


class LogFalso:
    def __init__(self):
        self.linhas = []

    def info(self, msg, *args):
        self.linhas.append(msg % args if args else msg)

    error = info


class ProcessoFalso:
    """Dublê do ``subprocess.run``: guarda os argumentos e devolve a saída pedida."""

    def __init__(self, stdout="", stderr="", returncode=0):
        self.resposta = SimpleNamespace(
            stdout=stdout, stderr=stderr, returncode=returncode
        )
        self.chamadas = []

    def __call__(self, argumentos, **opcoes):
        self.chamadas.append((argumentos, opcoes))
        return self.resposta


def parametros_do_selo(**trocas):
    parametros = {nome: f"<{nome}>" for nome in ExecutorDoPlugin.PARAMETROS}
    parametros.update(trocas)
    return parametros


@pytest.mark.spec("CORE-ASS-022")
def test_argumentos_vao_ao_plugin_como_lista_sem_shell():
    processo = ProcessoFalso()
    executor = ExecutorDoPlugin(
        "p.jar", "cert.pfx", "senha", LogFalso(), rodar=processo
    )
    titulo = 'PL "1" "x" 2\nsegunda linha'

    executor.executar(
        "deliberacao_plenario", "a b.pdf", parametros_do_selo(titulo=titulo, x=193)
    )

    argumentos, opcoes = processo.chamadas[0]
    indice = ExecutorDoPlugin.PARAMETROS.index
    assert argumentos[:7] == [
        "java",
        "-jar",
        "p.jar",
        "deliberacao_plenario",
        "a b.pdf",
        "cert.pfx",
        "senha",
    ]
    assert argumentos[7 + indice("titulo")] == titulo
    assert argumentos[7 + indice("x")] == "193"
    assert len(argumentos) == 7 + len(ExecutorDoPlugin.PARAMETROS) + 1
    assert "shell" not in opcoes


@pytest.mark.spec("CORE-ASS-023", "SESSAO-SELO-022")
def test_log_e_saida_do_plugin_trazem_a_senha_mascarada():
    log = LogFalso()
    processo = ProcessoFalso(
        stdout="SLF4J: aviso\nerro com valor-de-teste\n", stderr="mais"
    )
    executor = ExecutorDoPlugin(
        "p.jar", "cert.pfx", "valor-de-teste", log, rodar=processo
    )

    saida = executor.executar("cert_protocolo", "a.pdf", parametros_do_selo())

    assert "valor-de-teste" in processo.chamadas[0][0]
    assert len(log.linhas) == 1
    assert "valor-de-teste" not in log.linhas[0] and "***" in log.linhas[0]
    assert saida == SaidaDoPlugin(0, "erro com ***\nmais")


@pytest.mark.spec("CORE-ASS-005")
def test_plugin_que_estoura_o_tempo_vira_saida_sem_codigo():
    def demora(*args, **kwargs):
        raise subprocess.TimeoutExpired("java", 1)

    executor = ExecutorDoPlugin("p.jar", "c", "s", LogFalso(), rodar=demora)

    assert executor.executar("x", "a.pdf", parametros_do_selo()) == SaidaDoPlugin(
        None, "tempo esgotado"
    )


class AssinadorFalso:
    """Dublê do serviço para os pontos de entrada: devolve o resultado pedido."""

    def __init__(self, resultado):
        self.resultado = resultado
        self.chamadas = []

    def assinar(self, comando, caminho, parametros, original=None):
        self.chamadas.append((comando, caminho, original))
        return self.resultado


class CertidaoFalsa:
    FIELDFILE_NAME = ("certificado",)

    def __init__(self):
        self.certificado = SimpleNamespace(path="/m/c.pdf", original_path="/m/o.pdf")
        self.created = None
        self.metadata = {}
        self.salva = False

    def save(self):
        self.salva = True


class SeloDaCertidao(SeloCertidaoMixin):
    def __init__(self, objeto):
        self.object = objeto
        self.request = SimpleNamespace(GET={})


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-007", "CORE-ASS-010")
@pytest.mark.parametrize("confirmada", [True, False])
def test_certidao_grava_o_selo_pelo_servico(monkeypatch, confirmada):
    resultado = ResultadoDaAssinatura(confirmada, "" if confirmada else "motivo", True)
    assinador = AssinadorFalso(resultado)
    monkeypatch.setattr(AssinadorDePdf, "from_settings", lambda: assinador)
    certidao = CertidaoFalsa()
    certidao.created = timezone.now()

    falhas = SeloDaCertidao(certidao).add_selo_certidao()

    assert assinador.chamadas == [("selo_certidao", "/m/c.pdf", None)]
    if confirmada:
        assert falhas == []
        assert certidao.metadata["selos"]["selo_certidao"]["compression"] is True
        assert certidao.salva
    else:
        assert falhas == ["motivo"]
        assert certidao.metadata == {} and not certidao.salva


class CertificadoDeTeste:
    """Builder do certificado autoassinado, em PKCS12, que o plugin real usa no teste."""

    SENHA = "senha-de-teste"

    @classmethod
    def gravar(cls, caminho):
        from datetime import datetime, timedelta
        from datetime import timezone as fuso

        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives.serialization import pkcs12
        from cryptography.x509.oid import NameOID

        chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Teste")])
        agora = datetime.now(fuso.utc)
        certificado = (
            x509.CertificateBuilder()
            .subject_name(nome)
            .issuer_name(nome)
            .public_key(chave.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(agora - timedelta(days=1))
            .not_valid_after(agora + timedelta(days=1))
            .sign(chave, hashes.SHA256())
        )
        conteudo = pkcs12.serialize_key_and_certificates(
            b"teste",
            chave,
            certificado,
            None,
            serialization.BestAvailableEncryption(cls.SENHA.encode()),
        )
        with open(caminho, "wb") as arquivo:
            arquivo.write(conteudo)
        return caminho


@pytest.mark.slow
@pytest.mark.spec("CORE-ASS-002", "CORE-ASS-004")
@pytest.mark.skipif(shutil.which("java") is None, reason="sem java no ambiente")
@pytest.mark.parametrize("tipo", [TABELA, STREAM])
def test_plugin_real_anexa_protocolo_e_dois_selos_sem_estragar_o_arquivo(
    tmp_path, tipo
):
    from cmj.mixins import PluginSignMixin

    certificado = CertificadoDeTeste.gravar(str(tmp_path / "teste.p12"))
    caminho = str(tmp_path / "materia.pdf")
    with open(caminho, "wb") as arquivo:
        arquivo.write(PdfDeTeste.novo(tipo))
    log = logging.getLogger("teste.assinatura")
    assinador = AssinadorDePdf(
        ExecutorDoPlugin(
            PluginSignMixin.plugin_path, certificado, CertificadoDeTeste.SENHA, log
        ),
        ArquivosDaAssinatura(),
        ConferenciaDaAssinatura.from_settings(),
        log,
    )
    selo = parametros_do_selo(
        data_ocorrencia="10/12/2026",
        hora_ocorrencia="21:28",
        data_comando="11/12/2026",
        hora_comando="10:00",
        titulopre='Sessão "teste"\nsubtítulo',
        titulo="APROVADO",
        titulopos="1ª Votação",
        x=193,
        w=12,
        h=50,
        cor="0, 76, 130, 255",
    )

    resultados = [
        assinador.assinar("cert_protocolo", caminho, {**selo, "y": 50, "h": 60}),
        assinador.assinar(
            "deliberacao_plenario",
            caminho,
            {**selo, "y": 120, "hora_ocorrencia": "08:31"},
        ),
        assinador.assinar(
            "deliberacao_plenario",
            caminho,
            {**selo, "y": 173, "hora_ocorrencia": "08:32"},
        ),
    ]

    with open(caminho, "rb") as arquivo:
        secoes = SecoesDeReferencia.ler(arquivo.read())
    with pikepdf.open(caminho) as documento:
        campos = [str(campo.T) for campo in documento.Root.AcroForm.Fields]
    assert [r.confirmada for r in resultados] == [True, True, True], resultados
    assert secoes.tipos == (tipo,) * 4
    assert len(campos) == 3 and campos[0] == "PortalCMJ_CertProtocolo"
