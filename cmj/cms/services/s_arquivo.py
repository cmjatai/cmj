"""Bloco de arquivo: o nome do tipo exibido (docs/specs/cms/arquivo.md, CMS-ARQ-011)."""


class NomeDoTipoDeArquivo:
    """Strategy: do tipo de conteúdo gravado na versão para o nome que a página mostra.
    O cms não lê o arquivo para saber o tipo nem o tamanho."""

    PADRAO = "Arquivo"
    EXATOS = {
        "application/pdf": "PDF",
        "application/msword": "Documento",
        "application/rtf": "Documento",
        "application/vnd.oasis.opendocument.text": "Documento",
        "application/vnd.ms-excel": "Planilha",
        "application/vnd.oasis.opendocument.spreadsheet": "Planilha",
        "text/csv": "Planilha",
    }
    PREFIXOS = (
        ("application/vnd.openxmlformats-officedocument.wordprocessingml", "Documento"),
        ("application/vnd.openxmlformats-officedocument.spreadsheetml", "Planilha"),
        ("image/", "Imagem"),
    )

    def de(self, tipo_de_conteudo):
        tipo = (tipo_de_conteudo or "").strip().lower()
        if tipo in self.EXATOS:
            return self.EXATOS[tipo]
        for prefixo, nome in self.PREFIXOS:
            if tipo.startswith(prefixo):
                return nome
        return self.PADRAO
