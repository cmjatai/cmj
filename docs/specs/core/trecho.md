# Core: Trecho no CRUD gerado do v8

Status: implementado
Última verificação: 2026-11-27 (commit `abaac2b1a`, mais as mudanças desta spec)
Código principal: `cmj/mixins.py`, `cmj/core/models.py`, `cmj/core/forms.py`, `cmj/core/views.py`,
`cmj/core/urls.py`, `cmj/v8/urls_raiz.py`, `_templates/v8/yamls/core/trecho_layout.yaml`,
`_templates/v2018/base_menu_right.html`, `_templates/v2018/cmj_sistema.html`, `cmj/settings/drf.py`
Testes: `cmj/core/tests/test_cmj_search_mixin.py`, `cmj/core/tests/test_trecho_v8.py`

O CRUD do legado do trecho de logradouro (`TrechoCrud`, um `CrudAux`) passa para o CRUD gerado do
v8 (`docs/specs/crud/layout.md` e `docs/specs/crud/telas-v8.md`). Na migração, a regra que os
dois FIXME do legado cuidavam, o CEP dentro do `search`, foi para o `CmjSearchMixin`, e a busca
textual no `search` ganhou um padrão para todo model com o mixin.

## Escopo

- **Pontos de entrada:**
  - as telas do trecho no v8, em `/sistema/core/trecho/`, só com a troca de portal;
  - a busca de endereços do cerimonial (`/api/enderecos.json`, `TrechoJsonSearchView`);
  - os links do v2018 para a tela do trecho.
- **Legado tocado:**
  - o `save` do `CmjSearchMixin`;
  - o `fields_search`, o `Meta.indexes` e a unicidade do `Trecho`, com as migrations `0011` e
    `0012` do `core`;
  - o `CmjCleanMixin`, que deixou de levantar erro do servidor com relação obrigatória vazia;
  - o `TrechoCrud`, que perde as `CreateView` e `UpdateView` próprias e a rota;
  - o `TrechoJsonSearchView` e dois templates do v2018;
  - o auxiliar `paginas()` dos testes de templates do v8, com a ressalva na V8-TPL-050.

### O que o legado fazia, por leitura do código e verificação local no banco de dev (2026-11-27)

- **Os FIXME:** depois de gravar, as `CreateView` e `UpdateView` do `TrechoCrud` gravavam
  `search = str(trecho)`, já com os CEPs, que são muitos-para-muitos.
  - O `save` do `CmjSearchMixin` lia o `"cep"` do `fields_search` como o texto do manager,
    `core.Cep.None`.
  - Os 1.688 trechos com CEP tinham o número no `search`, e só por causa dos FIXME.
- **A busca da listagem:** o campo `q` dividia o texto em palavras sem acento e exigia todas no
  `search` (`sapl/crud/base.py:609-623`). O `TrechoJsonSearchView` fazia o mesmo.
- **As permissões:** o `CrudAux` declara `base.view_tabelas_auxiliares`, mas as views do trecho só
  exigiam as do model, `core.<ação>_trecho`.
- **O padrão da `EmendaLoa`:** índice GIN trigram sobre `search`
  (`cmj/loa/models/m_emendaloa.py:273-278`) e filtro `search__unaccent__icontains`
  (`cmj/loa/forms/f_emendaloa.py:982-991`). O filtro compara `UPPER(UNACCENT(search))`, e o
  `EXPLAIN` no banco de dev é `Seq Scan`: o índice não é usado.

## Regras

### Busca do `CmjSearchMixin`

- CORE-TRE-001 [implementado] Relação múltipla citada no `fields_search` entra no `search` pelos
  seus itens, como os números de CEP do trecho, e não pelo texto do manager. Evidência:
  `cmj/mixins.py:447-468`.
- CORE-TRE-002 [implementado] Quando a relação muda, por qualquer lado, o `search` do registro é
  refeito, porque o `save` roda antes dela na criação e antes da nova na alteração. A gravação é
  só do `search`, por `update`, sem os signals do `save`. Evidência: `cmj/mixins.py:471-510`.
- CORE-TRE-003 [implementado] O `fields_search` do trecho inclui a UF do município, que o
  `str(trecho)` dos FIXME trazia. Evidência: `cmj/core/models.py:583`.
- CORE-TRE-004 [implementado] A busca textual padrão no `search` divide o texto em palavras, tira
  os acentos e exige cada palavra. Detalhes:
  - a comparação é `UPPER(search) LIKE`, e o índice trigram do model é sobre `UPPER(search)`,
    para o banco usá-lo;
  - no CRUD gerado, a busca que cita `search`, num model com `CmjSearchMixin`, usa esse filtro;
  - vale para todo model com o mixin, e a `EmendaLoa` fica com o padrão antigo até a LOA ser
    migrada (D3).

  Evidência: `cmj/mixins.py:513-533`, `cmj/core/forms.py:183-207`,
  `cmj/core/models.py:620-625`, `cmj/settings/drf.py:64`.
- CORE-TRE-005 [implementado] A busca de endereços do cerimonial usa a mesma busca textual.
  Evidência: `cmj/core/views.py:181`.

### Telas

- CORE-TRE-010 [implementado] As telas do trecho são as do CRUD gerado, nos caminhos próprios do
  v8 (`/sistema/core/trecho/`, `novo/`, `<pk>/`, `<pk>/editar/`, `<pk>/apagar/`), só com a troca
  de portal, nos nomes `autocrud:core:trecho_*` (D1). Evidência: `cmj/v8/urls_raiz.py:19-25`.
- CORE-TRE-011 [implementado] O layout version 3 do trecho tem:
  - a tabela com as colunas do `list_field_names` do legado: tipo e logradouro na mesma célula,
    bairro, município e CEP;
  - o detalhe e os forms com o layout do legado;
  - a busca pelo `search`.

  Evidência: `_templates/v8/yamls/core/trecho_layout.yaml:1-26`.
- CORE-TRE-012 [implementado] Nenhuma view do trecho grava o `search` à mão. As views padrão do CRUD
  gerado bastam, e o `TrechoCrud` do legado perdeu as `CreateView` e `UpdateView` dos FIXME.
  Evidência: `cmj/core/views.py:120-139`.
- CORE-TRE-014 [implementado] O form do trecho enviado vazio, ou sem uma relação obrigatória, volta
  com os erros dos campos, sem erro do servidor. A causa era do legado: o `CmjCleanMixin.clean()`
  lia pelo nome os campos do `unique_together`, e a relação obrigatória ainda vazia (o
  `municipio`) levantava `RelatedObjectDoesNotExist`; ele passa a ler o valor guardado (o id). A
  regra de unicidade com valor nulo não muda para os models que ainda dependem dele, e a do trecho
  passou à CORE-TRE-015. Evidência: `cmj/mixins.py:318-341`.
- CORE-TRE-015 [implementado] Só existe um trecho para cada combinação de município, região,
  distrito, bairro, logradouro, tipo, lado e números, e o campo vazio conta como valor. A regra é
  uma `UniqueConstraint` com `nulls_distinct=False`, no lugar do `unique_together` com o
  `CmjCleanMixin`. O banco a garante (`UNIQUE NULLS NOT DISTINCT`, migration `0012` do `core`), e
  ela vale também na validação: o form do v8 recusa com o erro do form, e a API gerada com 400,
  pelo validador que o DRF tira da restrição. Evidência: `cmj/core/models.py:598-617`,
  `cmj/core/migrations/0012_alter_trecho_unique_together_and_more.py:1-35`.
- CORE-TRE-013 [implementado] A rota do `TrechoCrud` fica comentada, com o comentário padrão de
  migração. Os dois links do v2018 para a tela do trecho, no menu da direita e nas tabelas
  auxiliares, apontam para a tela do v8 e só aparecem com a troca de portal (D2). Evidência:
  `cmj/core/urls.py:155-157`, `_templates/v2018/base_menu_right.html:57-58`,
  `_templates/v2018/cmj_sistema.html:10-11`.

## Requisitos de segurança

- CORE-TRE-020 [implementado] As telas exigem as permissões que o legado exigia, as do model
  (`core.list_trecho`, `detail_`, `add_`, `change_`, `delete_`). Anônimo vai ao login, e quem só
  consulta não cria nem altera. Item da varredura: 1. Evidência: `autocrud/autocrud.py:297-308`.
- CORE-TRE-021 [implementado] Sem a troca de portal, nenhuma página do v2018 quebra pela rota
  retirada, nem mostra link para tela que não responde. Item da varredura: 1. Evidência:
  `_templates/v2018/base_menu_right.html:58`, `_templates/v2018/cmj_sistema.html:11`.
- CORE-TRE-022 [implementado] A busca textual não monta SQL com o texto. As palavras vão como
  parâmetro do `LIKE`, e `%` e `_` valem como texto, não como curinga. Item da varredura: 4.
  Evidência: `cmj/mixins.py:526-533`.

Itens 2, 3, 5, 6 e 7 da varredura: a tela mostra o que o layout cita, sem dado pessoal; não há
arquivo; o `update` do `search` não passa pela auditoria, como todo índice; e a única configuração
nova é a base dos filtersets do CRUD gerado, sem segredo.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-11-27).

## Dúvidas

- D1. Caminhos das telas. Decisão do responsável (2026-11-27): caminhos próprios do v8,
  `/sistema/core/trecho/` e os demais, ao lado dos do legado.
- D2. A rota do legado. Decisão do responsável (2026-11-27): comentar a rota do `TrechoCrud` com
  um comentário padronizado de migração, e mostrar os links do v2018 só com a troca de portal.
  Consequência registrada: sem o cookie, ninguém tem a tela do trecho até a virada, nem os
  operadores de contatos, que tinham lista e detalhe.
- D3. O padrão de busca. Decisão do responsável (2026-11-27): o da `EmendaLoa` (índice GIN trigram e
  palavras no `search`) é o padrão para o `search` do `CmjSearchMixin`, na forma corrigida:
  índice sobre `UPPER(search)` e palavras sem acento no Python, para o índice ser usado. A
  `EmendaLoa` fica como está até a LOA ser migrada.
- D5. O `CmjCleanMixin` no Django 5.2. Pergunta do responsável (2026-11-27): o `clean` ainda faz
  sentido? O motivo sim, a forma não. O Django e o PostgreSQL ainda tratam valores nulos como
  diferentes no `unique_together`, e o `clean` os conta como iguais. Mas, desde o Django 5.0, a
  `UniqueConstraint` com `nulls_distinct=False` faz isso no banco e na validação, inclusive
  contra o que não passa pelo `clean`: no banco de dev, o `cerimonial.Contato` tem 115 grupos
  duplicados com nulo, apesar do `clean`. Decisão do responsável (2026-11-27): trocar pelo
  `Trecho` (CORE-TRE-015), e os demais depois.
- D4. Os FIXME. Pergunta do responsável (2026-11-27): eles ainda são necessários? A regra é, porque
  sem ela o CEP sai do `search` e a busca de endereço por CEP do cerimonial deixa de achar o
  trecho. Decisão do responsável: corrigir o `save` do `CmjSearchMixin` (CORE-TRE-001 e 002),
  e aí as views dos FIXME deixam de ser necessárias.

## Fora do escopo

- O índice e o filtro da `EmendaLoa` no padrão corrigido (D3).
- A mesma troca da CORE-TRE-015 em `cerimonial.Contato`, que antes precisa de uma decisão sobre
  os 115 grupos duplicados; depois dele, o `CmjCleanMixin` pode sair (D5). A de `base.Metadata` e
  `diarios.VinculoDocDiarioOficial` está em `docs/specs/core/unicidade.md`.
- Os selects de município (5.595), CEP (1.704) e logradouro (822), com todas as opções, como no
  legado; um campo com busca fica para depois.
- O título "Base de Cep's e Endereços" da lista do legado: o v8 usa o plural do model.
- Refazer o `search` quando muda um registro relacionado, como o nome do bairro ou o número do
  CEP.
