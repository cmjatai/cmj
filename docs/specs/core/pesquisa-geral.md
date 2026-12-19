# Core: pesquisa geral

Status: implementado (só o título com conteúdo fixo e a citação de model nos templates; o resto da
pesquisa não tem spec)
Última verificação: 2026-12-14 (commit `98ce5e9bc`)
Código principal: `cmj/search/services/s_model_fixo.py`, `cmj/core/services/s_referencia_de_model.py`,
`cmj/search/views.py`, `_templates/v2018/search/search.html`, `cmj/core/templatetags/common_cmj_tags.py`,
`sapl/base/templatetags/common_tags.py`
Testes: `cmj/search/tests/test_pesquisa_geral.py`
Quando ler: Antes de mexer no título da pesquisa geral (`/pesquisar/`) ou nas tags que dão o nome
de um model ou campo.

## Regras

- CORE-PSQ-001 [implementado] Em `/pesquisar/`, com `fix_model`, o título nomeia o conteúdo pedido
  em `models` só quando ele é um dos indexados na busca, no formato `app_label.model`. Com qualquer
  outro valor, ou sem `models`, a tela responde normalmente e o título não nomeia conteúdo.
  Evidência: `cmj/search/services/s_model_fixo.py::ModelFixoDaPesquisa.nome_plural`,
  `cmj/search/views.py::CmjSearchView.get_context`, `_templates/v2018/search/search.html:9`.
- CORE-PSQ-002 [implementado] As tags de nome de model e de campo recebem `label.Model` ou
  `<app>.models.Model` e procuram o model no registro de apps. O que não está registrado não
  resolve, e o nome no plural sai vazio.
  Evidência: `cmj/core/services/s_referencia_de_model.py::ReferenciaDeModel.model`,
  `cmj/core/templatetags/common_cmj_tags.py::model_verbose_name_plural`,
  `sapl/base/templatetags/common_tags.py::model_verbose_name_plural`.

## Riscos de segurança

Nenhum risco em aberto no recorte desta spec (2026-12-14).
