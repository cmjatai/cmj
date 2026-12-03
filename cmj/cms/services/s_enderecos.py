"""Regras do endereço de um caminho (docs/specs/cms/modelo.md, CMS-MOD-025)."""


class EnderecosDoCms:
    """Diz se um texto serve de endereço de conteúdo. A lista de prefixos reservados a
    outras rotas do portal fica só aqui."""

    PREFIXOS_RESERVADOS = (
        "api",
        "v6",
        "v8",
        "app",
        "admin",
        "django-admin",
        "media",
        "static",
        "sistema",
        "login",
        "logout",
    )
    TAMANHO_MAXIMO = 500

    def motivo_da_recusa(self, endereco):
        """Frase curta com o motivo, ou ``None`` quando o endereço serve."""
        if not endereco:
            return "endereço vazio"
        if len(endereco) > self.TAMANHO_MAXIMO:
            return "endereço longo demais"
        if endereco.startswith("/") or endereco.endswith("/") or "." in endereco:
            return "endereço com barra nas pontas ou com ponto"
        primeiro = endereco.split("/", 1)[0].lower()
        if primeiro in self.PREFIXOS_RESERVADOS:
            return "prefixo reservado a outra rota do portal"
        if primeiro.startswith("j") and "/" not in endereco and primeiro.isalnum():
            return "endereço que se confunde com endereço curto"
        return None

    def valido(self, endereco):
        return self.motivo_da_recusa(endereco) is None
