"""Identidade da Casa Legislativa no cabeçalho do v8 (docs/specs/v8/shell.md, V8-SHELL-060).

A faixa acima do cabeçalho e a marca compacta da topbar mostram o brasão e o nome da
casa. Tudo vem do cadastro da ``CasaLegislativa``, lido pelo ``casa_cache()``.
"""

from dataclasses import dataclass

from image_cropping.utils import get_backend

from sapl.base.models import CasaLegislativa


@dataclass(frozen=True)
class IdentidadeDaCasa:
    """Value Object: o que a faixa e a marca compacta do cabeçalho mostram.

    ``brasao`` é a URL da miniatura do logotipo, ou ``""`` sem imagem.
    """

    nome: str
    nome_curto: str
    subtitulo: str
    brasao: str


class MiniaturaDoBrasao:
    """Strategy: a URL da miniatura do logotipo, que pesa bem menos que o original.

    A miniatura é gerada na primeira vez e reaproveitada depois, como a do avatar.
    """

    TAMANHO = (128, 128)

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
        )

    def _brasao(self, casa):
        logotipo = getattr(casa, "logotipo", None)
        if not logotipo:
            return ""
        try:
            return self.miniatura(logotipo) or ""
        except Exception:
            return ""
