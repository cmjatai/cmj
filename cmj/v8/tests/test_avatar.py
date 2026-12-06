"""Avatar de pessoa no v8 (docs/specs/v8/avatar.md)."""

from dataclasses import fields
from pathlib import Path

import pytest
from django.template import Context, Template

from cmj.v8.services import s_global
from cmj.v8.services.s_avatar import (
    LADO,
    AvatarNaTela,
    AvatarPronto,
    FonteDoParlamentar,
    FonteDoUsuario,
    FontesDeAvatar,
)
from sapl.parlamentares.models import Parlamentar

pytestmark = pytest.mark.django_db

CSS = Path(__file__).resolve().parents[3] / "_frontend/v8/src/css/temas/oficial"


def avatar(**valores):
    texto = (
        "{% load v8_tags %}{% v8_avatar nome imagem tamanho"
        + "".join(
            f" {chave}={chave}"
            for chave in ("decorativo", "contorno", "adiado")
            if chave in valores
        )
        + " %}"
    )
    valores.setdefault("nome", "Ana Maria Lima")
    valores.setdefault("imagem", "")
    valores.setdefault("tamanho", "md")
    return Template(texto).render(Context(valores))


class Miniaturas:
    """A biblioteca de miniaturas, sem tocar no volume de mídia."""

    def __init__(self, falha=False):
        self.pedidos = []
        self.falha = falha

    def get_thumbnail_url(self, arquivo, opcoes):
        if self.falha:
            raise OSError("sem arquivo")
        self.pedidos.append((arquivo, opcoes))
        return f"/media/{arquivo}.{opcoes['size'][0]}.jpg"


@pytest.fixture
def ana():
    Parlamentar.objects.create(
        pk=990101,
        nome_completo="Ana Maria da Silva",
        nome_parlamentar="Ana",
        sexo="F",
        ativo=True,
    )
    # o update não abre o arquivo, que não existe no teste
    Parlamentar.objects.filter(pk=990101).update(
        fotografia="sapl/public/parlamentar/990101/foto.jpg"
    )
    return Parlamentar.objects.get(pk=990101)


# --- Um avatar só --------------------------------------------------------------------


@pytest.mark.spec("V8-AVT-001")
@pytest.mark.spec("V8-AVT-006")
@pytest.mark.spec("V8-AVT-042")
def test_tag_desenha_a_marcacao_do_componente_com_escape():
    html = avatar(nome="Ana <b>", imagem="/api/x/1/foto.c256.jpg?a=1&b=2")
    assert html.startswith('<span class="v8-avatar-base" data-tamanho="md">')
    assert (
        '<img class="v8-avatar-base-imagem" src="/api/x/1/foto.c256.jpg?a=1&amp;b=2"'
        in html
    )
    assert 'alt="Ana &lt;b&gt;"' in html
    assert f'width="{LADO}" height="{LADO}" loading="lazy">' in html
    # o topo e a faixa carregam logo
    assert "loading" not in avatar(imagem="/x.jpg", adiado=False)


@pytest.mark.spec("V8-AVT-002")
@pytest.mark.spec("V8-AVT-003")
def test_tamanho_da_lista_fechada_e_contorno():
    for tamanho in ("sm", "md", "lg", "xl"):
        assert f'data-tamanho="{tamanho}"' in avatar(tamanho=tamanho)
    assert 'data-tamanho="md"' in avatar(tamanho="enorme")
    assert "data-contorno" in avatar(contorno=True)
    assert "data-contorno" not in avatar()
    css = (CSS / "estrutura.css").read_text()
    assert '.v8-avatar-base[data-tamanho="xl"]' in css
    assert ".v8-avatar-base[data-contorno]" in css
    # o CSS do avatar fica só na classe dele: saíram as regras soltas
    assert ".v8-avatar {" not in (CSS / "shell.css").read_text()
    elementos = (CSS / "elementos.css").read_text()
    assert '[data-cms="parlamentares"]:not([class]) img' not in elementos
    assert '[data-cms="fotografia"]' not in elementos


@pytest.mark.spec("V8-AVT-004")
@pytest.mark.spec("V8-AVT-005")
def test_sem_imagem_iniciais_e_o_modo_decorativo():
    assert AvatarPronto("Ana Maria Lima").iniciais == "AL"
    assert AvatarPronto("ana").iniciais == "A"
    assert AvatarPronto("").iniciais == "?"
    sozinho = avatar()
    assert 'role="img" aria-label="Ana Maria Lima">AL</span>' in sozinho
    decorativo = avatar(decorativo=True)
    assert (
        'aria-hidden="true">AL</span>' in decorativo and "aria-label" not in decorativo
    )
    com_imagem = avatar(imagem="/x.jpg", decorativo=True)
    assert 'alt=""' in com_imagem


# --- Fonte da imagem -----------------------------------------------------------------


@pytest.mark.spec("V8-AVT-010")
@pytest.mark.spec("V8-AVT-011")
@pytest.mark.spec("V8-AVT-013")
@pytest.mark.spec("V8-AVT-040")
def test_fonte_do_parlamentar_e_a_variacao_recortada_da_api(ana, django_user_model):
    fontes = FontesDeAvatar.padrao()
    pronto = fontes.avatar(ana)
    assert pronto == AvatarPronto(
        nome="Ana", imagem="/api/parlamentares/parlamentar/990101/fotografia.c256.jpg"
    )
    Parlamentar.objects.filter(pk=ana.pk).update(fotografia="")
    ana.refresh_from_db()
    assert FonteDoParlamentar().imagem(ana) == ""
    # um tipo novo de pessoa registra a sua fonte
    assert isinstance(fontes.de(django_user_model), FonteDoUsuario)

    class Outra:
        pass

    class FonteDaOutra(FonteDoParlamentar):
        def nome(self, pessoa):
            return "Outra"

        def imagem(self, pessoa):
            return ""

    fontes.registrar(Outra, FonteDaOutra())
    assert fontes.avatar(Outra()).nome == "Outra"


@pytest.mark.spec("V8-AVT-012")
@pytest.mark.spec("V8-AVT-013")
@pytest.mark.spec("V8-AVT-043")
def test_fonte_do_usuario_e_a_miniatura_recortada_de_256(django_user_model):
    usuario = django_user_model.objects.create_user(email="u@v8.teste", password="x")
    miniaturas = Miniaturas()
    assert FonteDoUsuario(miniaturas).imagem(usuario) == ""
    usuario.avatar = "avatares/u.jpg"
    usuario.cropping = "0,0,10,10"
    assert FonteDoUsuario(miniaturas).imagem(usuario).endswith(".256.jpg")
    ((_, opcoes),) = miniaturas.pedidos
    assert opcoes == {
        "size": (256, 256),
        "box": "0,0,10,10",
        "crop": True,
        "detail": True,
    }
    assert FonteDoUsuario(Miniaturas(falha=True)).imagem(usuario) == ""


@pytest.mark.spec("V8-AVT-041")
def test_do_cadastro_so_saem_nome_e_imagem():
    assert [campo.name for campo in fields(AvatarPronto)] == ["nome", "imagem"]
    assert [campo.name for campo in fields(AvatarNaTela)] == [
        "avatar",
        "tamanho",
        "decorativo",
        "contorno",
        "adiado",
        "lado",
    ]


@pytest.mark.spec("V8-AVT-044")
def test_avatar_do_usuario_vem_da_fonte_e_fica_fora_do_cache(
    django_user_model, monkeypatch
):
    usuario = django_user_model.objects.create_user(email="v@v8.teste", password="x")
    monkeypatch.setattr(
        FonteDoUsuario, "imagem", lambda self, pessoa: "/media/v.256.jpg"
    )
    assert s_global._avatar(usuario) == "/media/v.256.jpg"
    monkeypatch.setattr(FonteDoUsuario, "imagem", lambda self, pessoa: "")
    assert s_global._avatar(usuario) is None
