"""Avatar de pessoa no v8 (docs/specs/v8/avatar.md).

- ``AvatarPronto`` (Value Object): o nome, o endereço da imagem e as iniciais.
- ``AvatarNaTela`` (Value Object): o avatar com o que o lugar de uso escolhe.
- ``FonteDoAvatar`` (Strategy): o nome e o endereço da imagem de um tipo de pessoa.
- ``FonteDoParlamentar``: a variação recortada da fotografia na API.
- ``FonteDoUsuario``: a miniatura recortada do avatar do usuário.
- ``FontesDeAvatar`` (Registry): a fonte de cada tipo de pessoa, pelo model.

Toda fonte pede o mesmo tamanho de arquivo, ``LADO`` (V8-AVT-013): o tamanho de exibição
é do CSS, escolhido pelo lugar de uso.
"""

import logging
from dataclasses import dataclass

from django.contrib.auth import get_user_model
from django.urls import reverse
from image_cropping.utils import get_backend

from sapl.parlamentares.models import Parlamentar

logger = logging.getLogger(__name__)

LADO = 256


@dataclass(frozen=True)
class AvatarPronto:
    nome: str = ""
    imagem: str = ""

    @property
    def iniciais(self):
        """A primeira letra do primeiro e do último nome, ou ``?`` sem nome
        (V8-AVT-004)."""
        partes = str(self.nome or "").split()
        if not partes:
            return "?"
        ultima = partes[-1][0] if len(partes) > 1 else ""
        return f"{partes[0][0]}{ultima}".upper()


@dataclass(frozen=True)
class AvatarNaTela:
    """O avatar com o que o lugar de uso escolhe: o tamanho, da lista fechada
    (V8-AVT-002), o contorno (003), se é decorativo, com o nome ao lado (005), e se a
    imagem carrega sob demanda (006)."""

    TAMANHOS = ("sm", "md", "lg", "xl")
    TAMANHO_PADRAO = "md"

    avatar: AvatarPronto
    tamanho: str = TAMANHO_PADRAO
    decorativo: bool = False
    contorno: bool = False
    adiado: bool = True
    lado: int = LADO

    @classmethod
    def de(cls, nome="", imagem="", tamanho=TAMANHO_PADRAO, **opcoes):
        if tamanho not in cls.TAMANHOS:
            tamanho = cls.TAMANHO_PADRAO
        return cls(
            avatar=AvatarPronto(nome=nome or "", imagem=imagem or ""),
            tamanho=tamanho,
            **opcoes,
        )


class FonteDoAvatar:
    """O contrato de uma fonte: o nome de exibição e o endereço da imagem de uma pessoa,
    ou texto vazio sem imagem."""

    lado = LADO

    def nome(self, pessoa):
        raise NotImplementedError

    def imagem(self, pessoa):
        raise NotImplementedError

    def avatar(self, pessoa):
        return AvatarPronto(nome=self.nome(pessoa), imagem=self.imagem(pessoa))


class FonteDoParlamentar(FonteDoAvatar):
    """A fotografia recortada pelo enquadramento do cadastro, pela variação ``c<n>`` da
    API (V8-AVT-011 e 040). O endereço é montado pelo nome da rota, com o número do
    registro e o tamanho fixo."""

    ROTA = "sapl.api:parlamentares_parlamentar-fotografia"

    def nome(self, pessoa):
        return pessoa.nome_parlamentar

    def imagem(self, pessoa):
        if not pessoa.fotografia:
            return ""
        return reverse(
            self.ROTA, kwargs={"pk": pessoa.pk, "format": f"c{self.lado}.jpg"}
        )


class FonteDoUsuario(FonteDoAvatar):
    """A miniatura do avatar com o recorte do cadastro, gerada na primeira vez e guardada
    (V8-AVT-012 e 043). Falha na miniatura é tratada como falta de imagem."""

    def __init__(self, miniaturas=None):
        self.miniaturas = miniaturas or get_backend()

    def nome(self, pessoa):
        return pessoa.get_full_name() or ""

    def imagem(self, pessoa):
        arquivo = getattr(pessoa, "avatar", None)
        if not arquivo:
            return ""
        try:
            return self.miniaturas.get_thumbnail_url(
                arquivo,
                {
                    "size": (self.lado, self.lado),
                    "box": getattr(pessoa, "cropping", None),
                    "crop": True,
                    "detail": True,
                },
            )
        except Exception as erro:
            logger.warning("v8: miniatura do avatar falhou (%s)", type(erro).__name__)
            return ""


class FontesDeAvatar:
    """Registry: a fonte de cada tipo de pessoa, pelo model (V8-AVT-010). Um tipo novo de
    pessoa entra com ``registrar``."""

    def __init__(self, fontes=None):
        self.fontes = dict(fontes or {})

    @classmethod
    def padrao(cls):
        return cls(
            {Parlamentar: FonteDoParlamentar(), get_user_model(): FonteDoUsuario()}
        )

    def registrar(self, model, fonte):
        self.fontes[model] = fonte

    def de(self, model):
        return self.fontes[model]

    def avatar(self, pessoa):
        return self.de(type(pessoa)).avatar(pessoa)
