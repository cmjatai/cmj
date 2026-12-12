"""Os dados versionados do zoneamento (docs/specs/zoneamento/dados.md, ZON-DAD-034, 040 e
060)."""

import json
from pathlib import Path


class DadosVersionados:
    """Repository dos arquivos de ``cmj/zoneamento/dados``."""

    PASTA = Path(__file__).resolve().parent.parent / "dados"

    def __init__(self, pasta=None):
        self.pasta = Path(pasta or self.PASTA)

    @classmethod
    def from_settings(cls):
        return cls()

    def ler(self, nome):
        return json.loads((self.pasta / nome).read_text("utf-8"))

    @property
    def tipos(self):
        return self.ler("tipos.json")

    @property
    def zonas(self):
        return self.ler("zonas.json")

    @property
    def fontes(self):
        return self.ler("fontes.json")

    @property
    def desenhos(self):
        return self.ler("zonas.geojson")

    def gravar_desenhos(self, colecao):
        texto = json.dumps(colecao, ensure_ascii=False, separators=(",", ":"))
        # uma feição por linha: a diferença no git mostra a zona que mudou
        texto = texto.replace('{"type":"Feature",', '\n{"type":"Feature",')
        (self.pasta / "zonas.geojson").write_text(texto + "\n", "utf-8")
