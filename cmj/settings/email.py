from .perfil import PERFIL
from .zenv import config

# No perfil sem saída externa, o backend não envia, e o servidor de e-mail fica vazio
# (docs/specs/infra/perfis.md, INFRA-PRF-046 e 047)
EMAIL_BACKEND = PERFIL.saidas_externas.email("cmj.utils.CmjEmailBackend")

EMAIL_HOST = PERFIL.saidas_externas.chave("EMAIL_HOST", default="smtp.jatai.go.leg.br")
EMAIL_PORT = config("EMAIL_PORT", cast=int, default=465)
EMAIL_HOST_USER = PERFIL.saidas_externas.chave(
    "EMAIL_HOST_USER", default="noreply@jatai.go.leg.br"
)
EMAIL_HOST_PASSWORD = PERFIL.saidas_externas.chave("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = config("EMAIL_USE_TLS", cast=bool, default=False)
EMAIL_USE_SSL = config("EMAIL_USE_SSL", cast=bool, default=True)
EMAIL_SEND_USER = config(
    "EMAIL_SEND_USER", cast=str, default="Portal CMJ <noreply@jatai.go.leg.br>"
)
EMAIL_TIMEOUT = config("EMAIL_TIMEOUT", cast=int, default=60)
EMAIL_RUNNING = None
