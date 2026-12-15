"""Settings do app cmj.draft (docs/specs/draft/draft.md)."""

# Núcleos de cada OCR (-j do ocrmypdf) na conversão do draft inteiro: o padrão e, pelo
# nome do grupo, os que têm mais (ARQ-DFT-073). Grupo que não existe no servidor não conta.
DRAFT_CONVERSAO_JOBS = 4
DRAFT_CONVERSAO_JOBS_POR_GRUPO = {"Operador do Modulo Arq": 8}
