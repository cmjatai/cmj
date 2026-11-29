"""Identidade e localização da Casa Legislativa no v8 (docs/specs/v8/shell.md,
V8-SHELL-060, e docs/specs/v8/templates.md, V8-TPL-027).

A faixa acima do cabeçalho, a marca compacta da topbar e a marca do rodapé mostram o
brasão e o nome da casa; o rodapé mostra também o endereço e os contatos. Tudo vem do
cadastro da ``CasaLegislativa``, lido pelo ``casa_cache()``.
"""

from dataclasses import dataclass

from image_cropping.utils import get_backend

from sapl.base.models import CasaLegislativa


@dataclass(frozen=True)
class IdentidadeDaCasa:
    """Value Object: o que a faixa e a marca compacta do cabeçalho mostram.

    ``brasao`` é a URL da miniatura do logotipo, ou ``""`` sem imagem. ``prefixo`` e
    ``municipio`` são as duas partes do ``nome``, separadas para a marca do rodapé, que
    destaca a cidade; sem cadastro, os dois ficam vazios.
    """

    nome: str
    nome_curto: str
    subtitulo: str
    brasao: str
    prefixo: str = ""
    municipio: str = ""


class MiniaturaDoBrasao:
    """Strategy: a URL da miniatura do logotipo, que pesa bem menos que o original.

    A miniatura é gerada na primeira vez e reaproveitada depois, como a do avatar. Tem
    128 px de largura e a altura proporcional (o ``0``): a mesma imagem serve à faixa,
    à marca compacta e ao rodapé, e o navegador a reduz ao tamanho de cada um.
    """

    TAMANHO = (128, 0)

    def __init__(self, backend=None):
        self.backend = backend

    def url(self, arquivo):
        backend = self.backend or get_backend()
        return backend.get_thumbnail_url(
            arquivo, {"size": self.TAMANHO, "detail": True}
        )


class FonteDaIdentidade:
    """Repository: monta a identidade a partir do cadastro da Casa Legislativa.

    Recebe quem lê a casa e quem gera a miniatura do brasão, para os testes trocarem os
    dois; ``from_settings()`` monta a fonte padrão. Sem casa cadastrada, vale a
    identidade padrão; sem logotipo, ou se a miniatura falhar, não há brasão.
    """

    PREFIXO_NOME = "Câmara Municipal de"
    PREFIXO_NOME_CURTO = "Câmara de"
    SUBTITULO = "Poder Legislativo"
    PADRAO = IdentidadeDaCasa("PortalCMJ", "PortalCMJ", "", "")

    def __init__(self, ler_casa, miniatura):
        self.ler_casa = ler_casa
        self.miniatura = miniatura

    @classmethod
    def from_settings(cls):
        return cls(CasaLegislativa.casa_cache, MiniaturaDoBrasao().url)

    def identidade(self):
        casa = self.ler_casa()
        municipio = (getattr(casa, "municipio", "") or "").strip()
        if not municipio:
            return self.PADRAO
        return IdentidadeDaCasa(
            nome=f"{self.PREFIXO_NOME} {municipio}",
            nome_curto=f"{self.PREFIXO_NOME_CURTO} {municipio}",
            subtitulo=self.SUBTITULO,
            brasao=self._brasao(casa),
            prefixo=self.PREFIXO_NOME,
            municipio=municipio,
        )

    def _brasao(self, casa):
        logotipo = getattr(casa, "logotipo", None)
        if not logotipo:
            return ""
        try:
            return self.miniatura(logotipo) or ""
        except Exception:
            return ""


@dataclass(frozen=True)
class LocalizacaoDaCasa:
    """Value Object: o endereço e os contatos da casa, para o rodapé.

    Campo sem valor no cadastro fica vazio. A página na web do cadastro não entra.
    """

    endereco: str
    cep: str
    municipio: str
    uf: str
    telefone: str = ""
    fax: str = ""
    email: str = ""
    informacao_geral: str = ""


class FonteDaLocalizacao:
    """Repository: monta a localização a partir do cadastro da Casa Legislativa.

    Recebe quem lê a casa, para os testes o trocarem; ``from_settings()`` monta a fonte
    padrão. Sem casa cadastrada, não há localização.
    """

    def __init__(self, ler_casa):
        self.ler_casa = ler_casa

    @classmethod
    def from_settings(cls):
        return cls(CasaLegislativa.casa_cache)

    def localizacao(self):
        casa = self.ler_casa()
        if casa is None:
            return None
        return LocalizacaoDaCasa(
            endereco=self._texto(casa, "endereco"),
            cep=self._texto(casa, "cep"),
            municipio=self._texto(casa, "municipio"),
            uf=self._texto(casa, "uf"),
            telefone=self._texto(casa, "telefone"),
            fax=self._texto(casa, "fax"),
            email=self._texto(casa, "email"),
            informacao_geral=self._texto(casa, "informacao_geral"),
        )

    @staticmethod
    def _texto(casa, campo):
        return (getattr(casa, campo, "") or "").strip()
