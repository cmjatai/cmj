# Core: unicidade que conta o campo vazio como valor

Status: implementado
Última verificação: 2026-11-27 (commit `ae3fffd6b`, mais as mudanças desta spec)
Código principal: `sapl/base/models.py`, `cmj/diarios/models.py`, `cmj/mixins.py`
Testes: `cmj/core/tests/test_unicidade.py`
Quando ler: Antes de criar unicidade num model ou de mexer em `CmjCleanMixin` e
`UniqueConstraint(nulls_distinct=False)`.

O `unique_together` do Django e o índice único do PostgreSQL tratam dois valores nulos como
diferentes. O `CmjCleanMixin` (`cmj/mixins.py::CmjCleanMixin`) tratava como iguais, numa consulta no
`clean()`. Desde o Django 5.0, a `UniqueConstraint` com `nulls_distinct=False` faz o mesmo no banco
(`UNIQUE NULLS NOT DISTINCT`, PostgreSQL 15 ou mais novo) e na validação do Django e do DRF. Esta
spec registra a troca, model a model. A do `core.Trecho` é a CORE-TRE-015
(`docs/specs/core/trecho.md`), onde está a decisão (D5).

## Escopo

- **Models:** `base.Metadata` e `diarios.VinculoDocDiarioOficial`, com as migrations `0004` do
  `base` e `0003` do `diarios`.
- **Pontos de entrada:**
  - o form do vínculo no CRUD do diário (`VinculoDocDiarioOficialForm`);
  - a API gerada dos dois models;
  - quem grava pelo ORM: a classificação por IA grava o metadado de um objeto
    (`cmj/utils/genia/classificacao.py::IAClassificacaoMateriaService`), e o diário vincula as
    certidões (`cmj/diarios/views.py::DiarioOficialCrud.DetailView.associar_certidoes`).
- **Legado tocado:** só o `Meta` dos dois models. Quem grava pelo ORM já confere a existência
  antes de criar, nos dois pontos acima, e não conta com a recusa do `clean`.

### O que havia, por leitura do código e consulta no banco de dev (2026-11-27)

- O `Metadata` herda o `CmjModelMixin`, então o `clean` rodava em todo `save`. O vínculo herda
  só o `CmjCleanMixin`, e o `save` dele não chama o `clean`: a regra só valia em form.
- Nenhum dos dois tem duplicata, contando o vazio como valor: 16.731 metadados e 11.400 vínculos.

## Regras

- CORE-UNI-001 [implementado] Há um metadado por objeto (`content_type`, `object_id`), e o campo
  vazio conta como valor. A regra é uma `UniqueConstraint` com `nulls_distinct=False`, garantida
  pelo banco e pela validação do Django e do validador que o DRF tira dela, no lugar do
  `unique_together` com o `CmjCleanMixin`. Evidência: `sapl/base/models.py::Metadata.Meta`,
  `sapl/base/migrations/0004_alter_metadata_unique_together_and_more.py:1-26`.
- CORE-UNI-002 [implementado] Há um vínculo por documento (`object_id`, `content_type`) e diário,
  e o campo vazio conta como valor, pela mesma `UniqueConstraint`. O form do vínculo recusa com a
  mensagem de sempre, "Documento Já Registrado no Diário", porque o erro da restrição mantém o
  código `unique_together` que o form traduz
  (`cmj/diarios/forms.py::VinculoDocDiarioOficialForm.Meta`). Evidência:
  `cmj/diarios/models.py::VinculoDocDiarioOficial.Meta`,
  `cmj/diarios/migrations/0003_alter_vinculodocdiariooficial_unique_together_and_more.py:1-26`.

## Requisitos de segurança

Itens 1 a 7 da varredura: nenhum ponto de entrada novo, nenhum campo exposto, e a regra fica
mais forte, porque o banco a garante também contra `bulk_create`, `update()` e gravações
simultâneas.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-11-27).

## Dúvidas

- D1. Ordem da troca. Decisão do responsável (2026-11-27): depois do `Trecho`, fazer `Metadata` e
  `VinculoDocDiarioOficial`, que não têm duplicata no banco de dev. O `cerimonial.Contato`
  espera uma decisão sobre os 115 grupos duplicados com vazio.

## Fora do escopo

- O `cerimonial.Contato`, até a decisão sobre as duplicatas. Ele é o último model com
  `unique_together` que depende do `CmjCleanMixin`; depois dele, o mixin pode sair.
