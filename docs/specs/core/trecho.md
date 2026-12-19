# Core: Trecho no CRUD gerado do v8

Status: implementado
Última verificação: 2026-11-28 (commit `95ebdb72a`, mais as mudanças desta spec)
Código principal: `cmj/mixins.py`, `cmj/core/models.py`, `cmj/core/forms.py`, `cmj/core/views.py`,
`cmj/core/urls.py`, `cmj/urls.py`, `cmj/v8/urls_raiz.py`,
`_templates/v8/yamls/core/trecho_layout.yaml`,
`_templates/v2018/base_menu_right.html`, `_templates/v2018/cmj_sistema.html`, `cmj/settings/drf.py`
Testes: `cmj/core/tests/test_cmj_search_mixin.py`, `cmj/core/tests/test_trecho_v8.py`
Quando ler: Antes de mexer na busca de endereços ou na `BuscaTextual`, ou de migrar outro CRUD do
legado.

O trecho de logradouro ganha as telas do CRUD gerado do v8 (`docs/specs/crud/layout.md` e
`docs/specs/crud/telas-v8.md`), que convivem com as do CRUD do legado (`TrechoCrud`, um
`CrudAux`): o legado continua em `/sistema/core/trecho`, e o v8 responde em
`/admin/core/trecho`, só com a troca de portal (D6). Na migração, a regra que os dois FIXME do
legado cuidavam, o CEP dentro do `search`, foi para o `CmjSearchMixin`, e a busca textual no
`search` ganhou um padrão para todo model com o mixin.

## Escopo

- **Pontos de entrada:**
  - as telas do trecho no v8, em `/admin/core/trecho`, só com a troca de portal;
  - as telas do legado, em `/sistema/core/trecho`, com e sem a troca de portal;
  - a busca de endereços do cerimonial (`/api/enderecos.json`, `TrechoJsonSearchView`);
  - os links do v2018 para a tela do trecho.
- **Legado tocado:**
  - o `save` do `CmjSearchMixin`;
  - o `fields_search`, o `Meta.indexes` e a unicidade do `Trecho`, com as migrations `0011` e
    `0012` do `core`;
  - o `CmjCleanMixin`, que deixou de levantar erro do servidor com relação obrigatória vazia;
  - o `TrechoCrud`, que perde as `CreateView` e `UpdateView` próprias e continua no ar;
  - o admin do Django, que sai de `/admin/` para `/django-admin/` (CRUD-TEL-047), e o link do
    v2018 para ele em `_templates/v2018/sistema.html`;
  - o `TrechoJsonSearchView` e dois templates do v2018;
  - o auxiliar `paginas()` dos testes de templates do v8, com a ressalva na V8-TPL-050.

### O que o legado fazia, por leitura do código e verificação local no banco de dev (2026-11-27)

- **Os FIXME:** depois de gravar, as `CreateView` e `UpdateView` do `TrechoCrud` gravavam
  `search = str(trecho)`, já com os CEPs, que são muitos-para-muitos.
  - O `save` do `CmjSearchMixin` lia o `"cep"` do `fields_search` como o texto do manager,
    `core.Cep.None`.
  - Os 1.688 trechos com CEP tinham o número no `search`, e só por causa dos FIXME.
- **A busca da listagem:** o campo `q` dividia o texto em palavras sem acento e exigia todas no
  `search` (`sapl/crud/base.py::CrudListView.get_queryset`). O `TrechoJsonSearchView` fazia o mesmo.
- **As permissões:** o `CrudAux` declara `base.view_tabelas_auxiliares`, mas as views do trecho só
  exigiam as do model, `core.<ação>_trecho`.
- **O padrão da `EmendaLoa`:** índice GIN trigram sobre `search`
  (`cmj/loa/models/m_emendaloa.py::EmendaLoa.Meta`) e filtro `search__unaccent__icontains`
  (`cmj/loa/forms/f_emendaloa.py::EmendaLoaFilterSet.filter_search`). O filtro compara
  `UPPER(UNACCENT(search))`, e o `EXPLAIN` no banco de dev é `Seq Scan`: o índice não é usado.

## Regras

### Busca do `CmjSearchMixin`

- CORE-TRE-001 [implementado] Relação múltipla citada no `fields_search` entra no `search` pelos
  seus itens, como os números de CEP do trecho, e não pelo texto do manager. Evidência:
  `cmj/mixins.py::CmjSearchMixin`.
- CORE-TRE-002 [implementado] Quando a relação muda, por qualquer lado, o `search` do registro é
  refeito, porque o `save` roda antes dela na criação e antes da nova na alteração. A gravação é
  só do `search`, por `update`, sem os signals do `save`. Evidência: `cmj/mixins.py:447-486`.
- CORE-TRE-003 [implementado] O `fields_search` do trecho inclui a UF do município, que o
  `str(trecho)` dos FIXME trazia. Evidência: `cmj/core/models.py::Trecho.fields_search`.
- CORE-TRE-004 [implementado] A busca textual padrão no `search` divide o texto em palavras, tira
  os acentos e exige cada palavra. Detalhes:
  - a comparação é `UPPER(search) LIKE`, e o índice trigram do model é sobre `UPPER(search)`,
    para o banco usá-lo;
  - no CRUD gerado, a busca que cita `search`, num model com `CmjSearchMixin`, usa esse filtro;
  - vale para todo model com o mixin, e a `EmendaLoa` fica com o padrão antigo até a LOA ser
    migrada (D3).

  Evidência: `cmj/mixins.py:489-509`, `cmj/core/forms.py:183-207`,
  `cmj/core/models.py::Trecho.Meta`, `cmj/settings/drf.py::AUTOCRUD`.
- CORE-TRE-005 [implementado] A busca de endereços do cerimonial usa a mesma busca textual.
  Evidência: `cmj/core/views.py::TrechoJsonSearchView.get_queryset`.

### Telas

- CORE-TRE-010 [implementado] As telas do trecho no v8 são as do CRUD gerado, nos caminhos
  próprios do v8 (`/admin/core/trecho`, `/novo`, `/<pk>`, `/<pk>/editar`, `/<pk>/apagar`), só
  com a troca de portal, nos nomes `autocrud:core:trecho_*` (D1 e D6). Evidência: `cmj/v8/urls_raiz.py:32-43`.
- CORE-TRE-011 [implementado] O layout version 3 do trecho tem:
  - a tabela com as colunas do `list_field_names` do legado: tipo e logradouro na mesma célula,
    bairro, município e CEP;
  - o detalhe e os forms com o layout do legado;
  - a busca pelo `search`.

  Evidência: `_templates/v8/yamls/core/trecho_layout.yaml:1-26`.
- CORE-TRE-012 [implementado] Nenhuma view do trecho grava o `search` à mão. As views padrão do CRUD
  gerado e as do `CrudAux` bastam, e o `TrechoCrud` do legado perdeu as `CreateView` e
  `UpdateView` dos FIXME.
  Evidência: `cmj/core/views.py::TrechoCrud`.
- CORE-TRE-014 [implementado] O form do trecho enviado vazio, ou sem uma relação obrigatória, volta
  com os erros dos campos, sem erro do servidor. A causa era do legado: o `CmjCleanMixin.clean()`
  lia pelo nome os campos do `unique_together`, e a relação obrigatória ainda vazia (o
  `municipio`) levantava `RelatedObjectDoesNotExist`; ele passa a ler o valor guardado (o id). A
  regra de unicidade com valor nulo não muda para os models que ainda dependem dele, e a do trecho
  passou à CORE-TRE-015. Evidência: `cmj/mixins.py::CmjCleanMixin.clean`.
- CORE-TRE-015 [implementado] Só existe um trecho para cada combinação de município, região,
  distrito, bairro, logradouro, tipo, lado e números, e o campo vazio conta como valor. A regra é
  uma `UniqueConstraint` com `nulls_distinct=False`, no lugar do `unique_together` com o
  `CmjCleanMixin`. O banco a garante (`UNIQUE NULLS NOT DISTINCT`, migration `0012` do `core`), e
  ela vale também na validação: o form do v8 recusa com o erro do form, e a API gerada com 400,
  pelo validador que o DRF tira da restrição. Evidência: `cmj/core/models.py::Trecho.Meta`,
  `cmj/core/migrations/0012_alter_trecho_unique_together_and_more.py:1-35`.
- CORE-TRE-013 [implementado] A rota do `TrechoCrud` continua no ar, em `/sistema/core/trecho`,
  com e sem a troca de portal, e o comentário padrão dela aponta as telas do v8. O link do menu da
  direita do v2018 leva à tela do v8 com a troca de portal e à do legado sem ela; o das tabelas
  auxiliares leva só ao legado (D6). Evidência:
  `cmj/core/urls.py::urlpatterns`, `_templates/v2018/base_menu_right.html:57-58`,
  `_templates/v2018/cmj_sistema.html:10`.

## Requisitos de segurança

- CORE-TRE-020 [implementado] As telas exigem as permissões que o legado exigia, as do model
  (`core.list_trecho`, `detail_`, `add_`, `change_`, `delete_`). Anônimo vai ao login, e quem só
  consulta não cria nem altera. Item da varredura: 1. Evidência:
  `autocrud/autocrud.py::CrudBaseMixin`.
- CORE-TRE-021 [implementado] Sem a troca de portal, nenhuma página do v2018 mostra link para
  tela que não responde: o link vai ao legado, e o caminho do v8 não é tela nenhuma. Item da
  varredura: 1. Evidência:
  `_templates/v2018/base_menu_right.html:58`, `_templates/v2018/cmj_sistema.html:10`.
- CORE-TRE-022 [implementado] A busca textual não monta SQL com o texto. As palavras vão como
  parâmetro do `LIKE`, e `%` e `_` valem como texto, não como curinga. Item da varredura: 4.
  Evidência: `cmj/mixins.py::BuscaTextual`.

Itens 2, 3, 5, 6 e 7 da varredura: a tela mostra o que o layout cita, sem dado pessoal; não há
arquivo; o `update` do `search` não passa pela auditoria, como todo índice; e a única configuração
nova é a base dos filtersets do CRUD gerado, sem segredo.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-11-27).

## Dúvidas

- D1. Caminhos das telas. Decisão do responsável (2026-11-27): caminhos próprios do v8,
  `/sistema/core/trecho/` e os demais, ao lado dos do legado. Revista pela D6: `/admin/core/trecho`.
- D2. A rota do legado. Decisão do responsável (2026-11-27): comentar a rota do `TrechoCrud` com
  um comentário padronizado de migração, e mostrar os links do v2018 só com a troca de portal.
  Consequência registrada: sem o cookie, ninguém tem a tela do trecho até a virada, nem os
  operadores de contatos, que tinham lista e detalhe. Revertida pela D6 (2026-11-28).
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
- D6. A convivência com o legado. Decisão do responsável (2026-11-28): reverter a D2 e manter o
  `TrechoCrud` no ar. Com o cookie, o caminho do v8 (`/sistema/core/trecho/`) e o do legado
  disputavam o mesmo espaço; para resolver, o admin do Django sai de `/admin/` para
  `/django-admin/`, e as telas do v8 vão para `/admin/core/trecho`, sob o prefixo `/admin/core/`, que vale também para
  os próximos CRUDs do legado que ganharem o CRUD gerado (CRUD-TEL-047). O link do menu da direita
  do v2018 leva ao v8 com a troca de portal e ao legado sem ela; a tela de tabelas auxiliares fica
  só com o legado, por decisão do responsável no mesmo dia (CORE-TRE-013).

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
