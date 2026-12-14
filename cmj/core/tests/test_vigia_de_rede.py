"""O vigia de rede do conftest barra a comunicação externa nos testes.

Os destinos externos usados aqui são reservados para documentação: o nome
``externo.invalid`` nunca resolve e a faixa 203.0.113.0/24 não é roteada.
"""

import socket
from types import SimpleNamespace
from unittest import mock

import pytest
import requests
from django.conf import settings

IP_EXTERNO = "203.0.113.10"
NOME_EXTERNO = "externo.invalid"


@pytest.fixture
def raiz(request):
    """O conftest.py da raiz: ``import conftest`` pode trazer o de outra pasta."""
    plugins = request.config.pluginmanager
    return plugins.get_plugin(str(request.config.rootpath / "conftest.py"))


@pytest.fixture
def originais(vigia_de_rede):
    """As funções verdadeiras de socket, trocadas por mock: o teste confere
    que nenhuma foi chamada."""
    mocks = {chave: mock.Mock() for chave in vigia_de_rede._originais}
    with mock.patch.dict(vigia_de_rede._originais, mocks):
        yield mocks


def _nenhuma_chamada(originais):
    return not any(m.called for m in originais.values())


@pytest.mark.django_db
@pytest.mark.parametrize(
    "operacao",
    [
        lambda s: s.connect((IP_EXTERNO, 443)),
        lambda s: s.connect_ex((IP_EXTERNO, 443)),
        lambda s: s.sendto(b"x", (IP_EXTERNO, 53)),
        lambda s: s.sendto(b"x", 0, (IP_EXTERNO, 53)),
        lambda s: s.connect((NOME_EXTERNO, 443)),
        lambda s: socket.getaddrinfo(NOME_EXTERNO, 443),
        lambda s: socket.gethostbyname(NOME_EXTERNO),
        lambda s: socket.gethostbyname_ex(NOME_EXTERNO),
        lambda s: socket.create_connection((NOME_EXTERNO, 443)),
    ],
    ids=[
        "connect",
        "connect_ex",
        "sendto",
        "sendto com flags",
        "connect por nome",
        "getaddrinfo",
        "gethostbyname",
        "gethostbyname_ex",
        "create_connection",
    ],
)
def test_destino_externo_e_barrado_antes_de_sair(vigia_de_rede, originais, operacao):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        with pytest.raises(OSError, match="Comunicação externa barrada"):
            operacao(s)

    assert _nenhuma_chamada(originais)
    assert len(vigia_de_rede.tentativas) == 1
    vigia_de_rede.tentativas.clear()


@pytest.mark.django_db
def test_cliente_http_nao_alcanca_destino_externo(vigia_de_rede, originais):
    with pytest.raises(requests.ConnectionError):
        requests.get(f"https://{NOME_EXTERNO}/bot/sendMessage", timeout=1)

    assert _nenhuma_chamada(originais)
    assert vigia_de_rede.tentativas
    vigia_de_rede.tentativas.clear()


@pytest.mark.django_db
def test_tentativa_engolida_pelo_codigo_reprova_o_teste(vigia_de_rede, originais):
    assert vigia_de_rede.reprovacao() is None

    try:
        socket.create_connection((IP_EXTERNO, 443))
    except Exception:
        pass

    assert IP_EXTERNO in vigia_de_rede.reprovacao()
    vigia_de_rede.tentativas.clear()


@pytest.mark.django_db
def test_conexao_local_passa(vigia_de_rede):
    with socket.socket() as servidor:
        servidor.bind(("127.0.0.1", 0))
        servidor.listen(1)
        with socket.create_connection(servidor.getsockname(), timeout=2):
            pass

    assert socket.getaddrinfo("localhost", 80)
    assert vigia_de_rede.tentativas == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    "host, local",
    [
        ("127.0.0.1", True),
        ("::1", True),
        ("10.1.2.3", True),
        ("172.18.0.3", True),
        ("192.168.15.9", True),
        ("fe80::1", True),
        ("::ffff:192.168.15.9", True),
        ("8.8.8.8", False),
        ("::ffff:8.8.8.8", False),
        ("100.64.0.1", False),
        ("0.0.0.0", False),
        ("2001:4860:4860::8888", False),
        (IP_EXTERNO, False),
    ],
)
def test_ip_de_rede_privada_ou_loopback_e_local(vigia_de_rede, host, local):
    assert vigia_de_rede.liberado((host, 80), por_nome=False) is local


@pytest.mark.django_db
def test_nome_de_servico_das_settings_so_vale_para_resolver(vigia_de_rede):
    banco = settings.DATABASES["default"]["HOST"]

    for nome in (banco, settings.REDIS_HOST, "localhost"):
        assert vigia_de_rede.liberado((nome, 80), por_nome=True)

    # a conexão é conferida pelo IP: um nome não abre conexão
    assert not vigia_de_rede.liberado(("cmjredis", 6379), por_nome=False)
    assert not vigia_de_rede.liberado((NOME_EXTERNO, 80), por_nome=True)


class TestSoOServidor:
    """O alcance da fumaça do perfil ``isolado`` (docs/specs/infra/perfis.md)."""

    pytestmark = pytest.mark.django_db

    @pytest.mark.spec("INFRA-PRF-075")
    @pytest.mark.parametrize(
        "host, passa",
        [
            ("127.0.0.1", True),
            ("127.0.1.1", True),
            ("::1", True),
            ("::ffff:127.0.0.1", True),
            ("10.1.2.3", False),
            ("172.18.0.3", False),
            ("192.168.15.9", False),
            ("169.254.1.1", False),
            ("fe80::1", False),
            ("::ffff:192.168.15.9", False),
            (IP_EXTERNO, False),
        ],
    )
    def test_so_o_loopback_passa_sem_nome(self, vigia_de_rede, host, passa):
        with vigia_de_rede.so_o_servidor():
            assert vigia_de_rede.liberado((host, 80), por_nome=False) is passa

    @pytest.mark.spec("INFRA-PRF-075")
    @pytest.mark.parametrize(
        "operacao",
        [
            lambda s: s.connect(("192.168.15.9", 25)),
            lambda s: s.sendto(b"x", ("192.168.15.9", 25)),
            lambda s: s.sendmsg([b"x"], [], 0, ("192.168.15.9", 25)),
            lambda s: socket.gethostbyaddr("192.168.15.9"),
            lambda s: socket.getnameinfo(("192.168.15.9", 25), 0),
        ],
        ids=["connect", "sendto", "sendmsg", "gethostbyaddr", "getnameinfo"],
    )
    def test_a_rede_privada_e_barrada_antes_de_sair(
        self, raiz, vigia_de_rede, originais, operacao
    ):
        with vigia_de_rede.so_o_servidor(), socket.socket() as sock:
            with pytest.raises(raiz.ConexaoExternaBarrada):
                operacao(sock)

        assert _nenhuma_chamada(originais)
        assert "192.168.15.9" in vigia_de_rede.reprovacao()
        vigia_de_rede.tentativas.clear()

        # fora dela, nada disso mudou
        with socket.socket() as sock:
            operacao(sock)
        assert vigia_de_rede.tentativas == []

    @pytest.mark.spec("INFRA-PRF-075")
    @pytest.mark.parametrize("servico", ["banco", "redis", "solr"])
    def test_o_servico_das_settings_passa_no_endereco_que_o_nome_dele_tem(
        self, vigia_de_rede, originais, settings, monkeypatch, servico
    ):
        """Nos containers, o banco, o Redis e o Solr ficam na rede privada."""
        if servico == "banco":
            monkeypatch.setitem(settings.DATABASES["default"], "HOST", "Servico")
        elif servico == "redis":
            settings.REDIS_HOST = "servico"
        else:
            settings.SOLR_URL = "http://a:b@servico:8983"
        originais[socket, "getaddrinfo"].return_value = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("172.18.0.3", 80))
        ]

        with vigia_de_rede.so_o_servidor(), socket.socket() as sock:
            assert not vigia_de_rede.liberado(("172.18.0.3", 80), por_nome=False)
            socket.getaddrinfo("servico", 80)
            sock.connect(("172.18.0.3", 80))
            assert not vigia_de_rede.liberado(("172.18.0.4", 80), por_nome=False)

        assert vigia_de_rede.tentativas == []

    @pytest.mark.spec("INFRA-PRF-075")
    def test_o_servico_configurado_pelo_endereco_passa(self, vigia_de_rede, settings):
        settings.REDIS_HOST = "10.1.2.3"

        with vigia_de_rede.so_o_servidor():
            assert vigia_de_rede.liberado(("10.1.2.3", 6379), por_nome=False)
            assert not vigia_de_rede.liberado(("10.1.2.4", 6379), por_nome=False)

    @pytest.mark.spec("INFRA-PRF-075")
    def test_o_dev_server_nao_e_do_servidor(self, vigia_de_rede, settings):
        settings.DEV_HOST_NAME = "dev.exemplo.invalid"

        with vigia_de_rede.so_o_servidor():
            destino = ("dev.exemplo.invalid", 5173)
            assert not vigia_de_rede.liberado(destino, por_nome=True)

    @pytest.mark.spec("INFRA-PRF-075")
    def test_depois_do_bloco_vale_o_alcance_de_sempre(self, vigia_de_rede):
        with pytest.raises(ZeroDivisionError), vigia_de_rede.so_o_servidor():
            1 / 0

        assert vigia_de_rede.liberado(("192.168.15.9", 80), por_nome=False)


class TestMarcadoresDoPerfil:
    pytestmark = pytest.mark.django_db

    @staticmethod
    def _item(marca=None):
        return SimpleNamespace(
            get_closest_marker=lambda nome: object() if nome == marca else None,
            add_marker=mock.Mock(),
        )

    @pytest.mark.spec("INFRA-PRF-074", "INFRA-PRF-078")
    @pytest.mark.parametrize(
        "perfil, pulado",
        [
            ("completo", "perfil_isolado"),
            ("publico", "perfil_isolado"),
            ("isolado", "portal"),
        ],
    )
    def test_cada_marcador_so_roda_onde_vale(self, raiz, perfil, pulado):
        itens = {
            marca: self._item(marca) for marca in ("perfil_isolado", "portal", None)
        }

        raiz.MarcadoresDoPerfil(perfil).pular(itens.values())

        assert [m for m, item in itens.items() if item.add_marker.called] == [pulado]

    @pytest.mark.spec("INFRA-PRF-075")
    @pytest.mark.parametrize(
        "marca, passa", [("perfil_isolado", False), ("portal", True), (None, True)]
    )
    def test_so_a_fumaca_perde_a_rede_privada(self, raiz, vigia_de_rede, marca, passa):
        marcadores = raiz.MarcadoresDoPerfil("isolado")

        with marcadores.alcance(self._item(marca), vigia_de_rede):
            destino = ("192.168.15.9", 80)
            assert vigia_de_rede.liberado(destino, por_nome=False) is passa


@pytest.mark.django_db
def test_socket_de_arquivo_passa(vigia_de_rede):
    assert vigia_de_rede.liberado("/var/run/servico.sock", por_nome=False)
    assert vigia_de_rede.liberado(b"/var/run/servico.sock", por_nome=False)
