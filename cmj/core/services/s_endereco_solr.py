"""Endereço do Solr com a credencial à parte (docs/specs/infra/celery.md, INFRA-CEL-016).

O ``SOLR_URL`` traz usuário e senha (``http://usuario:senha@host:porta``). O pysolr e o haystack
gravam a URL da conexão no log quando o Solr falha; por isso a URL que vai para as conexões
sai sem a credencial, que segue em ``auth``.

Lido pelas settings: não importa o Django.
"""

from dataclasses import dataclass
from typing import Optional
from urllib.parse import unquote, urlsplit, urlunsplit


@dataclass(frozen=True)
class EnderecoDoSolr:
    """Value Object: a URL do Solr sem usuário e senha, e a credencial separada."""

    base: str
    auth: Optional[tuple]

    @classmethod
    def da_url(cls, url):
        partes = urlsplit(url)
        credencial, arroba, servidor = partes.netloc.rpartition("@")
        if not arroba:
            return cls(base=url, auth=None)
        base = urlunsplit(partes._replace(netloc=servidor))
        usuario, dois_pontos, senha = credencial.partition(":")
        if not dois_pontos:
            # só o usuário: como a URL com ele, que não mandava autenticação
            return cls(base=base, auth=None)
        return cls(base=base, auth=(unquote(usuario), unquote(senha)))

    def colecao(self, nome):
        return f"{self.base}/solr/{nome}"

    @property
    def kwargs(self):
        """O que as conexões do haystack repassam ao ``pysolr.Solr``."""
        return {"auth": self.auth} if self.auth else {}
