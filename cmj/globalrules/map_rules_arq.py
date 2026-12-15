"""Regras do grupo do arq, à parte porque o app é opcional (docs/specs/infra/perfis.md)."""

from cmj.arq import models as arq_models
from cmj.draft import models as draft_models
from cmj.globalrules import GROUP_ARQ_OPERADOR
from sapl.rules.map_rules import __base__

rules_arq_group_operador = {
    "group": GROUP_ARQ_OPERADOR,
    "rules": [
        (
            draft_models.Draft,
            __base__
            + [
                "view_draft",
            ],
            set(),
        ),
        (
            draft_models.DraftMidia,
            __base__
            + [
                "view_draftmidia",
            ],
            set(),
        ),
        (
            arq_models.ArqClasse,
            __base__
            + [
                "view_arqclasse",
            ],
            set(),
        ),
        (
            arq_models.ArqDoc,
            __base__
            + [
                "view_arqdoc",
            ],
            set(),
        ),
    ],
}

rules_patterns = [rules_arq_group_operador]
