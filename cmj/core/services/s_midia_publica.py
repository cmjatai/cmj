from dataclasses import dataclass
from urllib.parse import quote, unquote


@dataclass(frozen=True)
class CaminhoDeMidia:
    """Caminho pedido na rota pública de mídia (Value Object;
    docs/specs/core/midia-publica.md).

    Recebe o caminho já decodificado uma vez pelo servidor da aplicação. A
    aplicação confere e o servidor web entrega: os dois têm de ler o mesmo
    caminho, e por isso só há uma leitura possível do que é aceito.
    """

    caminho: str

    LOCAL_INTERNO = "/mediaredirect/"
    MARCA_DE_PRIVADO = "private"
    PREFIXO_DE_ORIGINAL = "original__"

    @property
    def tem_leitura_unica(self):
        """Decodificar de novo não muda o caminho, e nenhum trecho dele sobe de
        pasta ou traz caractere de controle ou barra invertida (CORE-MID-003)."""
        return (
            unquote(self.caminho) == self.caminho
            and ".." not in self.caminho.split("/")
            and "\\" not in self.caminho
            and not any(ord(c) < 32 or ord(c) == 127 for c in self.caminho)
        )

    @property
    def e_copia_original(self):
        """A cópia do arquivo como foi enviado, guardada em pasta paralela
        (CORE-MID-004)."""
        return any(
            trecho.startswith(self.PREFIXO_DE_ORIGINAL)
            for trecho in self.caminho.split("/")
        )

    @property
    def e_publico(self):
        return (
            self.tem_leitura_unica
            and self.MARCA_DE_PRIVADO not in self.caminho
            and not self.e_copia_original
        )

    @property
    def endereco_interno(self):
        """O endereço para o servidor web, que o decodifica: vai codificado, para
        que ele chegue ao caminho conferido aqui (CORE-MID-001)."""
        return self.LOCAL_INTERNO + quote(self.caminho, safe="/")
