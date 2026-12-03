"""Bloco de incorporação: de onde sai o endereço e como o player é exibido
(docs/specs/cms/incorporacao.md).

- ``LeitorDeIframe``: acha o ``src`` do primeiro ``iframe`` de um código colado.
- ``EnderecosDeIncorporacao``: tira o endereço de um código ou de um vídeo do canal e
  só aceita ``http`` e ``https``, com host.
- ``FormatoDeIncorporacao`` (Strategy): proporção de vídeo, faixa de áudio ou página
  alta, pelo host.

Nada do código colado é executado nem guardado: só o endereço.
"""

import re
from html.parser import HTMLParser
from urllib.parse import urlsplit


class LeitorDeIframe(HTMLParser):
    """Lê o código como HTML e guarda o ``src`` do primeiro ``iframe``. Não interpreta
    script nem segue endereço."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.src = None

    def handle_starttag(self, tag, attrs):
        if tag == "iframe" and self.src is None:
            self.src = dict(attrs).get("src") or ""

    @classmethod
    def src_de(cls, codigo):
        leitor = cls()
        try:
            leitor.feed(codigo or "")
        except Exception:
            return ""
        return (leitor.src or "").strip()


class EnderecosDeIncorporacao:
    ESQUEMAS = ("http", "https")
    TAMANHO_MAXIMO = 500
    ID_DE_VIDEO = re.compile(r"[A-Za-z0-9_-]{6,20}")
    PLAYER_DO_CANAL = "https://www.youtube.com/embed/{}"

    def do_codigo(self, codigo):
        """O endereço do primeiro ``iframe`` do código, ou texto vazio."""
        return self.aceito(LeitorDeIframe.src_de(codigo))

    def do_video(self, identificador):
        """O endereço do player de um vídeo do canal, pelo identificador dele."""
        if isinstance(identificador, str) and self.ID_DE_VIDEO.fullmatch(identificador):
            return self.PLAYER_DO_CANAL.format(identificador)
        return ""

    def dos_dados(self, dados):
        """O identificador guardado nos dados do vídeo: ``id`` ou ``id.videoId``."""
        if not isinstance(dados, dict):
            return ""
        identificador = dados.get("id")
        if isinstance(identificador, dict):
            identificador = identificador.get("videoId")
        return self.do_video(identificador)

    def aceito(self, endereco):
        """O endereço, com ``https`` quando veio sem esquema, ou texto vazio quando não
        é ``http`` nem ``https`` com host."""
        endereco = (endereco or "").strip()
        if endereco.startswith("//"):
            endereco = f"https:{endereco}"
        if not endereco or len(endereco) > self.TAMANHO_MAXIMO:
            return ""
        if any(ord(letra) < 33 for letra in endereco):
            return ""
        partes = urlsplit(endereco)
        if partes.scheme.lower() not in self.ESQUEMAS or not partes.netloc:
            return ""
        return endereco


class FormatoDeIncorporacao:
    VIDEO, AUDIO, DOCUMENTO = "video", "audio", "documento"
    # serviços cujo player é uma faixa de áudio
    HOSTS_DE_AUDIO = frozenset({"w.soundcloud.com", "soundcloud.com"})
    # serviços que incorporam uma página para ler ou preencher, como um formulário
    HOSTS_DE_DOCUMENTO = frozenset({"docs.google.com"})

    def de(self, endereco):
        """Os demais usam a proporção de vídeo."""
        host = urlsplit(endereco or "").netloc.lower()
        if host in self.HOSTS_DE_AUDIO:
            return self.AUDIO
        if host in self.HOSTS_DE_DOCUMENTO:
            return self.DOCUMENTO
        return self.VIDEO
