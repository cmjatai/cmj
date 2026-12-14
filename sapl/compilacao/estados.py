"""Estados do texto articulado (``TextoArticulado.privacidade``), sem dependência do model,
para o ``models.py`` e os serviços do app usarem."""

STATUS_TA_PRIVATE = 99  # Só os donos podem ver
STATUS_TA_EDITION = 89
STATUS_TA_IMMUTABLE_RESTRICT = 79

STATUS_TA_IMMUTABLE_PUBLIC = 69

STATUS_TA_PUBLIC = 0
