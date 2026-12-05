"""Settings do app cmj.cms (docs/specs/cms/fundacao.md)."""

from .zenv import config

# O cms só aceita gravação pelas telas e pela API quando a variável diz, de forma
# explícita, que não está em somente leitura (CMS-FUN-020 e 052). Qualquer outro valor,
# ou a falta dela, mantém o padrão seguro.
CMS_SOMENTE_LEITURA = config(
    "CMS_SOMENTE_LEITURA", default="true", cast=str
).strip().lower() not in ("false", "0", "no", "nao", "não", "off")

# Tipos de tela do cms ligados no despachante só para a conferência, antes da aprovação.
# Só vale em modo de desenvolvimento (docs/specs/cms/pagina-institucional.md).
CMS_TIPOS_EM_CONFERENCIA = tuple(
    tipo.strip()
    for tipo in config("CMS_TIPOS_EM_CONFERENCIA", default="", cast=str).split(",")
    if tipo.strip()
)

# Operação do migrador (docs/specs/cms/operacao-migrador.md). Quem valida e aplica o
# padrão é ConfiguracaoDoMigrador: valor que não é número, ou negativo, vale o padrão.
# Intervalo em segundos; zero desliga a task periódica.
CMS_MIGRADOR_INTERVALO = config("CMS_MIGRADOR_INTERVALO", default="60", cast=str)
# Páginas candidatas transformadas por execução da task.
CMS_MIGRADOR_TETO = config("CMS_MIGRADOR_TETO", default="200", cast=str)
# Percentual das páginas do destino que uma execução pode excluir.
CMS_MIGRADOR_LIMITE_DE_EXCLUSAO = config(
    "CMS_MIGRADOR_LIMITE_DE_EXCLUSAO", default="5", cast=str
)
# Entrega da mídia (docs/specs/cms/midia.md). Limites da geração de miniatura; valor que
# não é número positivo vale o padrão de ConfiguracaoDeMidia.
CMS_MIDIA_MAXIMO_DE_BYTES = config("CMS_MIDIA_MAXIMO_DE_BYTES", default="", cast=str)
CMS_MIDIA_MAXIMO_DE_PONTOS = config("CMS_MIDIA_MAXIMO_DE_PONTOS", default="", cast=str)
CMS_MIDIA_MAXIMO_DE_PENDENTES = config(
    "CMS_MIDIA_MAXIMO_DE_PENDENTES", default="", cast=str
)
# Pacote de fotos (docs/specs/cms/pacote-galeria.md, CMS-PAC-032 e 033). Limites da
# geração; valor que não é número positivo vale o padrão de LimitesDoPacote.
CMS_PACOTE_IMAGENS_DA_PAGINA = config(
    "CMS_PACOTE_IMAGENS_DA_PAGINA", default="", cast=str
)
CMS_PACOTE_IMAGENS_DO_ALBUM = config(
    "CMS_PACOTE_IMAGENS_DO_ALBUM", default="", cast=str
)
CMS_PACOTE_MAXIMO_DE_BYTES = config("CMS_PACOTE_MAXIMO_DE_BYTES", default="", cast=str)
CMS_PACOTE_MAXIMO_DE_PENDENTES = config(
    "CMS_PACOTE_MAXIMO_DE_PENDENTES", default="", cast=str
)
# Dias que fica o registro da execução que não fez nada.
CMS_MIGRADOR_RETENCAO_EM_DIAS = config(
    "CMS_MIGRADOR_RETENCAO_EM_DIAS", default="7", cast=str
)
