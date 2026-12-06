# CRUD gerado: telas do v8

Status: implementado
Última verificação: 2026-11-28 (commit `d3615d240`, mais as mudanças desta spec)
Código principal: `autocrud/autocrud.py`, `autocrud/values.py`, `autocrud/widgets.py`,
`autocrud/layouts.py`, `cmj/v8/autocrud.py`, `cmj/v8/autocrud_exibicao.py`,
`cmj/v8/services/s_autocrud.py`,
`cmj/v8/urls_raiz.py`, `cmj/urls.py`, `cmj/middleware/breadcrumb.py`, `_templates/v8/v8/autocrud/`,
`_templates/v8/v8/partials/autocrud/`
Testes: `cmj/v8/tests/test_autocrud.py`, `cmj/v8/tests/test_autocrud_exibicao.py`

As cinco telas do CRUD gerado (`autocrud`) no v8: listagem com busca e tabela, detalhe, criação,
alteração e exclusão. Elas desenham o layout version 3 (`docs/specs/crud/layout.md`) com o design
system do v8, em páginas Django sem Vue: tudo funciona sem JavaScript, e o v8 só acrescenta os
gatilhos que já tem, como os toasts das mensagens.

Até o commit `7d9aa24fa`, as views do `autocrud` procuravam os nomes padrão das views genéricas do
Django e não tinham template nenhum no projeto, e a montagem de teste do `Cep` respondia sem o
cookie, em `/sistema/autocrud/`, pelo `cmj/core/urls.py`. Depois desta spec, o `Cep` saiu da
montagem e o primeiro model migrado foi o `Trecho` (`docs/specs/core/trecho.md`).

## Escopo

- **Pacote genérico (`autocrud/`):** nomes de template próprios, rotas terminadas em `/` por
  padrão, paginação padrão, mensagens de sucesso, ações permitidas ao usuário, valores do detalhe e
  da tabela e widgets nativos de data e hora. Continua sem importar `sapl` nem `cmj`, e não impõe
  prefixo de rota.
- **Adaptador do v8 (`cmj/v8/autocrud.py`):** o tipo de CRUD do projeto, injetado por
  `settings.AUTOCRUD["CRUD_TYPE"]`, dá às views a variável `v8` (título e trilha), cache privado e
  as páginas 403 e 404 do v8, e aponta para os templates em `_templates/v8/v8/autocrud/`. Título e
  trilha vêm do `cmj/v8/services/s_autocrud.py`, que não recebe a requisição (V8-ARQ-014). Nada nele
  é específico de model.
- **Templates:** `_templates/v8/v8/autocrud/`, um por tela, e as parciais do diagrama, do campo, do
  valor, do form e da paginação em `_templates/v8/v8/partials/autocrud/`.
- **CSS:** a grade de 12 colunas, `.v8-grade`, o cabeçalho da página com as ações na mesma linha,
  `.v8-pagina-cabecalho`, e as barras de ações à direita, `.v8-barra-acoes-fim`, dos dois lados,
  `.v8-barra-acoes-direita`, e ao centro, `.v8-barra-acoes-centro`, no `componentes.css` do tema
  oficial, com amostra na vitrine (V8-DS-007). Ela só aparece em produção depois do rebuild do v8, que fica com o
  responsável.
- **Pontos de entrada:** as cinco views do CRUD gerado, montadas no conjunto de rotas da troca de
  portal (`cmj/v8/urls_raiz.py`), nos prefixos que o responsável desenha (D1).
- **Legado e v8 tocados:**
  - o `BreadCrumbMiddleware`, que reescrevia o contexto de toda `TemplateResponse` fora de `/api/`
    e fazia até seis consultas por página (`cmj/utils/__init__.py:571-616`), passa a ignorar as
    páginas do v8 (CRUD-TEL-006); o comentário de `cmj/v8/views.py:6-7` foi atualizado;
  - os nomes padrão das views genéricas colidem com templates do v2018, como
    `_templates/v2018/core/trecho_filter.html`; o CRUD gerado não os usa (CRUD-TEL-005);
  - a troca de portal: o `cmj/v8/urls_raiz.py` tem as rotas do CRUD gerado antes do
    `include(cmj.urls)`, e a V8-PORTAL-002 ganhou a ressalva das páginas migradas;
  - a montagem de teste do `Cep` saiu do `cmj/core/urls.py` e foi para o `urls_raiz`; hoje a
    montagem é a do `Trecho`, em `/admin/core/`;
  - o admin do Django, que saiu de `/admin/` para `/django-admin/` (CRUD-TEL-047);
  - as regras V8-ARQ-013 (URL terminada em `/`) e V8-ARQ-066 (página só com `GET` e `HEAD`) valem
    para as rotas de `cmj/v8/urls.py` e para as views de página do v8, e não alcançam as views do
    CRUD gerado, que gravam por `POST` (D3);
  - o teste da V8-ARQ-069 procurava `ocr` em qualquer ponto do código do `cmj/v8`, e `autocrud`
    contém essas letras; ele passou a procurar o termo no começo de palavra, e a regra não mudou
    (`cmj/v8/tests/test_arquitetura.py:598-608`).

## Regras

### Integração com o v8

- CRUD-TEL-001 [implementado] As rotas do CRUD gerado ficam no `cmj/v8/urls_raiz.py`, antes do
  `include(cmj.urls)`: só respondem com o cookie `v8_portal` válido, e sem ele o legado continua
  respondendo nos mesmos caminhos. O prefixo de cada app ou model é escrito ali pelo responsável,
  e o gerador não impõe nenhum (D1). Caminho igual ao de uma página do legado leva, com o cookie, à
  tela do v8. Evidência: `cmj/v8/urls_raiz.py:21-116`.
- CRUD-TEL-007 [implementado] O namespace das rotas do CRUD gerado é `autocrud:<app_label>`,
  separado dos namespaces do legado: o `reverse` de um nome do legado devolve o mesmo caminho com e
  sem o cookie. Evidência: `cmj/v8/urls_raiz.py:28-113`.
- CRUD-TEL-047 [implementado] O admin do Django responde em `/django-admin/`, e `/admin/` não é
  dele: `/admin/<app_label>/` é o prefixo das telas do CRUD gerado de um model cujo CRUD do legado
  continua no ar, para os dois não disputarem o caminho com o cookie. Sem o cookie, `/admin/` não
  é tela nenhuma (D8). Com o cookie, `/admin`, sem a barra, é a página de administração do v8
  (`docs/specs/v8/portal.md`, V8-PORTAL-013). Evidência: `cmj/urls.py:70-72`, `cmj/v8/urls_raiz.py:25-33`.
- CRUD-TEL-002 [implementado] Por padrão, as rotas não terminam em `/`, como as do `Crud` do
  legado: a lista responde no prefixo do model (`<model_name>` ou o `url_prefix`), e as demais
  telas em `/novo`, `/<pk>`, `/<pk>/editar` e `/<pk>/apagar`. Com `APPEND_SLASH = False`, o
  caminho com a barra final não é tela do CRUD gerado (D9). O regex de cada tela continua trocável
  pelo `customize_crud`.
  Evidência: `autocrud/autocrud.py:400-470`.
- CRUD-TEL-003 [implementado] O tipo de CRUD vem de `settings.AUTOCRUD["CRUD_TYPE"]`; no projeto, o
  do v8. Classe que não herda de `CrudType` interrompe a montagem. Evidência:
  `autocrud/autocrud.py:819-830`, `cmj/settings/drf.py:59-67`.
- CRUD-TEL-004 [implementado] As telas usam o layout `app_sidebar`, recebem a variável `v8` com o
  título, os níveis da trilha que a tela conhece (a lista, o registro e a ação; onde a lista se
  pendura vem do registro de trilha, `docs/specs/cms/trilhas.md`, CMS-TRI-020), o contexto do contêiner, que dá a
  sidebar (CRUD-TEL-048), e o item ativo `<app_label>-<model_name>` (`docs/specs/v8/shell.md`, V8-SHELL-006), e
  respondem com `Cache-Control: private` e o cookie do CSRF, como as páginas do v8. Evidência: `cmj/v8/autocrud.py:34-42`,
  `cmj/v8/views.py:291-301`, `cmj/v8/services/s_autocrud.py:12-47`.
- CRUD-TEL-048 [implementado] O contexto da variável `v8`, que escolhe a árvore do menu da sidebar,
  é o atributo `contexto` do contêiner do CRUD, lido pela view na hora da requisição, como os
  demais atributos dele (CRUD-GER-004). O padrão, do `V8CrudType`, é o da Administração; o CRUD de
  outro contexto declara o dele no `customize_crud`, e a declaração vale só para as telas desse
  contêiner. O `contexto` tem de ser uma chave do registro `MENUS` do `cmj/v8/services/s_menu.py`:
  o que não é interrompe a montagem das rotas com `ImproperlyConfigured`, que diz o model, o
  contexto declarado e os registrados. O item ativo não muda com o contexto. Evidência:
  `cmj/v8/autocrud.py:34-42`, `cmj/v8/autocrud.py:55-74`, `cmj/v8/services/s_menu.py:125-130`.
- CRUD-TEL-005 [implementado] Os templates de uma tela são procurados em
  `<template_dir>/<app_label>/<model_name>/<ação>.html` e depois em `<template_dir>/<ação>.html`,
  nunca pelos nomes padrão das views genéricas do Django. A view que declara `template_name` fica
  com ele (CRUD-GER-010). No v8, `template_dir` é `v8/autocrud`. Evidência:
  `autocrud/autocrud.py:326-337`, `cmj/v8/autocrud.py:45-54`.
- CRUD-TEL-006 [implementado] O `BreadCrumbMiddleware` não atua nas páginas do v8, que são as
  respostas com a variável `v8` no contexto, em qualquer caminho: não reescreve o contexto nem
  consulta o banco. As páginas do legado continuam com ele, com e sem o cookie. Evidência:
  `cmj/middleware/breadcrumb.py:26-29`.

### Telas

- CRUD-TEL-010 [implementado] A listagem abre com o título e, na mesma linha, à direita, o botão
  "Adicionar" quando o usuário pode criar; em tela estreita o botão desce para a linha de baixo.
  Seguem o form da busca, desenhado pelo diagrama da busca, com "Limpar" e "Filtrar", nesta ordem,
  alinhados à direita no fim do último fieldset (sem fieldset, depois do diagrama); a tabela com as
  colunas do layout; e a paginação. A primeira coluna leva ao detalhe quando o usuário pode ver o
  detalhe. Sem registros, a tabela diz que nada foi encontrado (D10). Evidência:
  `_templates/v8/v8/autocrud/list.html:1-46`, `_templates/v8/v8/partials/autocrud/acoes_busca.html:1-5`,
  `_templates/v8/v8/partials/autocrud/diagrama_campos.html:20`,
  `_frontend/v8/src/css/temas/oficial/componentes.css:14-25`,
  `_frontend/v8/src/css/temas/oficial/componentes.css:253-260`, `autocrud/autocrud.py:414-430`,
  `autocrud/values.py:220-243`.
- CRUD-TEL-011 [implementado] A listagem tem 20 registros por página. Página inexistente responde
  404. Os links da paginação mantêm a busca. Evidência: `autocrud/autocrud.py:402`,
  `_templates/v8/v8/partials/autocrud/paginacao.html:1-9`.
- CRUD-TEL-012 [implementado] O detalhe mostra, entre o título e o diagrama, a barra de ações como
  no legado: "Voltar para a lista" à esquerda e, na ponta direita, "Editar" e "Excluir", nesta
  ordem, cada um quando o usuário pode fazer a ação com o registro. Depois vem o diagrama do
  detalhe, com rótulo e valor de cada célula (D10). Evidência:
  `_templates/v8/v8/autocrud/detail.html:1-17`,
  `_frontend/v8/src/css/temas/oficial/componentes.css:264-270`, `autocrud/autocrud.py:441-448`.
- CRUD-TEL-013 [implementado] Criação e alteração mostram o form desenhado pelo diagrama da tela,
  com o rótulo, a ajuda e os erros de cada campo, os erros gerais no topo, "Cancelar" à esquerda e
  "Salvar" na ponta direita (D10). Evidência: `_templates/v8/v8/partials/autocrud/form.html:1-17`,
  `_templates/v8/v8/partials/autocrud/campo.html:1-8`.
- CRUD-TEL-014 [implementado] A exclusão pede confirmação num form `POST`, logo depois do aviso,
  com "Cancelar" e "Excluir" centralizados, e mostra o registro abaixo (D10); só o envio exclui.
  Evidência: `_templates/v8/v8/autocrud/delete.html:1-22`,
  `_frontend/v8/src/css/temas/oficial/componentes.css:273-275`.
- CRUD-TEL-015 [implementado] Criar, alterar e excluir deixam uma mensagem de sucesso, que o v8
  mostra como toast na página seguinte. Evidência: `autocrud/autocrud.py:367-380`,
  `autocrud/autocrud.py:472-495`.
- CRUD-TEL-016 [implementado] O diagrama vira uma grade de 12 colunas: grupo, coluna e célula
  ocupam a largura do layout, e em tela estreita tudo fica em uma coluna. No form, o fieldset vira
  `<fieldset>`, com `<legend>` quando tem legenda; no detalhe, um cartão com título e, abaixo dele,
  o mesmo espaço do fieldset do form. Evidência:
  `_templates/v8/v8/partials/autocrud/diagrama_campos.html:1-25`,
  `_templates/v8/v8/partials/autocrud/diagrama_valores.html:1-28`,
  `_frontend/v8/src/css/temas/oficial/componentes.css:304-363`.
- CRUD-TEL-017 [implementado] No form padrão e nos filtros gerados da busca, campo de data, de data
  e hora e de hora usa o tipo nativo do HTML (`date`, `datetime-local`, `time`), com o valor em
  ISO. Form ou filterset próprio mantém os widgets que declarar (D4). Evidência:
  `autocrud/widgets.py:19-61`, `autocrud/autocrud.py:683-695`, `autocrud/autocrud.py:713-721`.

- CRUD-TEL-018 [implementado] Os campos dos forms e da busca saem com a classe de entrada do
  design system, a de `settings.AUTOCRUD["INPUT_CLASS"]` (no projeto, `v8-entrada`). Ela vale
  para texto, número, data, seleção, seleção múltipla e área de texto, e assim o select fica
  igual ao da vitrine. A classe se soma à que um form ou filterset próprio declara. Caixa de
  marcação, rádio, arquivo e campo oculto ficam sem ela (D7). Evidência:
  `autocrud/widgets.py:64-88`, `autocrud/autocrud.py:144-150`, `autocrud/autocrud.py:188-194`,
  `autocrud/autocrud.py:809`, `cmj/settings/drf.py:66`.

### Valores do detalhe e da tabela

- CRUD-TEL-020 [implementado] Cada célula vira um rótulo e um valor. O nome pode ser campo, caminho
  (`rel__campo`), atributo ou propriedade do registro, ou `__str__`; método do registro não é
  chamado (CRUD-TEL-046). Caminho que passa por valor vazio dá valor vazio. O rótulo é o
  `verbose_name` do último campo, o plural do model numa relação reversa, ou o nome do model em
  `__str__`. Evidência: `autocrud/values.py:73-99`, `autocrud/values.py:181-190`.
- CRUD-TEL-021 [implementado] O valor sai pelo tipo: o texto da escolha num campo com `choices`,
  "Sim" ou "Não" num booleano, data e hora no formato do v8, a lista dos registros numa relação
  múltipla (até 20, com reticências), o registro relacionado pelo texto dele e o arquivo como link
  para ele. Evidência: `autocrud/values.py:114-165`,
  `_templates/v8/v8/partials/autocrud/valor.html:1`.
- CRUD-TEL-022 [implementado] Em `nome|funcao`, o valor vem do método `exibir_<funcao>(obj, nome)`
  do contêiner, declarado no `customize_crud`. Função que o contêiner não tem interrompe a montagem
  das rotas (D5). Evidência: `autocrud/values.py:101-112`, `autocrud/autocrud.py:566-585`,
  `autocrud/autocrud.py:600-612`.

### Ações

- CRUD-TEL-030 [implementado] As views dizem ao template quais ações o usuário pode fazer, pelas
  mesmas regras que as protegem: a view existe, o usuário tem a permissão (ou a ação é pública) e o
  `pode` do serviço permite, com o registro quando há um. O link de cada linha da tabela usa só a
  permissão do model, e a view do detalhe confere o resto. Esconder o botão não substitui a
  conferência da view. Evidência: `autocrud/autocrud.py:202-249`, `autocrud/autocrud.py:339-350`.

## Requisitos de segurança

- CRUD-TEL-040 [implementado] Anônimo sem ação pública é levado ao login com o retorno para a
  página pedida; autenticado sem permissão recebe a página 403 do v8; registro que o serviço
  esconde responde a página 404 do v8, que não repete o caminho pedido. Item da varredura: 1.
  Evidência: `cmj/v8/views.py:279-285`.
- CRUD-TEL-041 [implementado] Criação, alteração e exclusão gravam só por `POST` com CSRF. `GET` só
  mostra a tela; a exclusão por `GET` não exclui. Item da varredura: 1. Evidência:
  `autocrud/autocrud.py:467-495`, `_templates/v8/v8/partials/autocrud/form.html:1-2`.
- CRUD-TEL-042 [implementado] Todo valor de registro e da busca sai escapado. Só uma função de
  exibição pode devolver marcação, e só por `format_html`, escapando o que vem do registro. A
  única exceção é a função `markdown` do `ExibicaoDoLegadoMixin`, que mostra a marcação gerada do
  texto do registro (D11): tudo o que ela devolve passa antes pela política `rich` do
  `sapl/sanitize.py`, a lista de tags, atributos e esquemas de endereço permitidos, que tira
  `<script>`, `<style>`, manipulador de evento e endereço `javascript:`; o HTML que o texto traz
  fora do trecho em markdown passa pela mesma política. Item da varredura: 4. Evidência:
  `autocrud/values.py:101-112`, `autocrud/values.py:192-195`,
  `cmj/v8/autocrud_exibicao.py:114-123`, `cmj/v8/autocrud_exibicao.py:165-170`,
  `sapl/sanitize.py:253-277`.
- CRUD-TEL-043 [implementado] O template, o layout da página e os textos da trilha vêm da
  declaração do CRUD, nunca da requisição. Item da varredura: 4. Evidência:
  `autocrud/autocrud.py:326-337`, `cmj/v8/services/s_autocrud.py:32-47`.
- CRUD-TEL-044 [implementado] A listagem nunca devolve mais que uma página de registros, nem com
  parâmetro na query string. Item da varredura: 7. Evidência: `autocrud/autocrud.py:401-402`.
- CRUD-TEL-045 [implementado] As telas respondem com `Cache-Control: private`, e nenhum cache guarda
  a página de um usuário para outro. Item da varredura: 5. Evidência: `cmj/v8/views.py:296-301`.
- CRUD-TEL-046 [implementado] Nome do layout nunca chama método do registro: um `delete` ou outro
  método citado no detalhe ou na tabela sai vazio, sem ser executado. O que precisa de código vai
  numa função de exibição. Achado no desenho do código; item da varredura: 4. Evidência:
  `autocrud/values.py:133-135`.

Itens 2, 3 e 6 da varredura:

- **2:** a tela mostra só o que o layout cita (CRUD-LAY-017 e 024); caminho através de relação
  (`owner__email`) e relação reversa mostram dado de outro model sem passar pelo serviço dele, e a
  revisão do layout é humana.
- **3:** arquivo sai como link para a URL do próprio campo; a tela não lê nem embute arquivo.
- **6:** a única configuração nova é o tipo de CRUD (CRUD-TEL-003), sem segredo.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-11-27).

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `CrudBaseMixin.get_template_names` | `autocrud/autocrud.py` | Template Method | Nomes da CRUD-TEL-005 |
| `CrudActions` | `autocrud/autocrud.py` | Strategy | Ações permitidas ao usuário, com e sem registro (CRUD-TEL-030) |
| `ValuePresenter`, `Value`, `TableRow` | `autocrud/values.py` | Strategy, Value Object | Rótulo, valor e tipo de cada célula (CRUD-TEL-020 a 022) |
| `ValueBinder`, `FieldBinder` | `autocrud/values.py` | Strategy | Ligam cada célula do diagrama ao valor ou ao campo, pelo `with_cells` do Composite |
| `TablePresenter` | `autocrud/values.py` | Strategy | Cabeçalhos e linhas da tabela |
| `NativeInputs` | `autocrud/widgets.py` | Strategy | Widgets nativos de data e hora (CRUD-TEL-017) |
| `RespostaV8Mixin` | `cmj/v8/views.py` | Adapter | 403 e 404 do v8, variável `v8` no contexto, cookie do CSRF, trilha e cache privado, para qualquer view genérica |
| `V8CrudType`, `V8CrudMixin` | `cmj/v8/autocrud.py` | Adapter | Sobre o `RespostaV8Mixin`: monta a variável `v8` do CRUD gerado; `template_dir`; `contexto` do menu, conferido na montagem das rotas (CRUD-TEL-048) |
| `TelasDoCrud` | `cmj/v8/services/s_autocrud.py` | Service | Título e trilha de cada tela, sem a requisição |
| `ExibicaoDoLegadoMixin` | `cmj/v8/autocrud_exibicao.py` | Adapter | As funções de exibição dos layouts do legado (`fk_urlize_for_detail`, `m2m_urlize_for_detail` e `markdown`) no contrato da CRUD-TEL-022 |
| `LinkDoRegistro` | `cmj/v8/autocrud_exibicao.py` | Strategy | Endereço da tela de detalhe de um registro: a do CRUD gerado, a do legado ou nenhuma |
| `TextoEmMarkdown` | `cmj/v8/autocrud_exibicao.py` | Strategy | Marcação de um texto em markdown, sempre pela política `rich` do sanitizador (CRUD-TEL-042) |
| `.v8-grade` | `componentes.css` do oficial | | Grade de 12 colunas do diagrama |
| `.v8-pagina-cabecalho` | `componentes.css` do oficial | | Título e ações na mesma linha (CRUD-TEL-010) |
| `.v8-barra-acoes-fim`, `.v8-barra-acoes-direita`, `.v8-barra-acoes-centro` | `componentes.css` do oficial | | Ações à direita, dos dois lados e ao centro (CRUD-TEL-010, 012, 013 e 014) |

## Dúvidas

- D1. Onde ficam as rotas. Contexto do responsável (2026-11-27): a regra "tudo do v8 responde em
  `/v8/`" é anterior à troca de portal por cookie assinado, e ele quer autonomia para desenhar os
  prefixos pensando nas janelas anônimas, principalmente no núcleo do processo legislativo.
  Decisão do responsável (2026-11-27): o gerador não impõe prefixo; as rotas entram no
  `cmj/v8/urls_raiz.py`, antes do `include(cmj.urls)`, com os prefixos escritos ali, e só
  respondem com o cookie, o que permite conferir as telas públicas como anônimo nos caminhos
  definitivos e chegar à virada sem mudar caminho. Namespace próprio, `autocrud:<app_label>`
  (CRUD-TEL-001, 002 e 007). A V8-PORTAL-002 ganha a ressalva das páginas migradas.
- D2. A V8-ARQ-003 diz que a raiz de `_templates/v8/` só tem `base_v8.html`, e a D3 da spec do
  layout pôs os layouts em `_templates/v8/<app_label>/`. Decisão do responsável (2026-11-27): fazer
  tudo dentro de `_templates/v8/v8`. Os layouts vão para `_templates/v8/v8/<app_label>/`, com os
  mesmos nomes de arquivo, e a V8-ARQ-003 fica como está. Revisão do responsável, no mesmo dia:
  um arquivo por model, em `_templates/v8/yamls/<app_label>/<model_name>_layout.yaml`
  (CRUD-LAY-001), e a V8-ARQ-003 passou a admitir a pasta `yamls/` na raiz de `_templates/v8/`.
- D6. O `BreadCrumbMiddleware` no v8. Pergunta do responsável (2026-11-27): dá para desativá-lo no
  v8? Sim. Com as telas do CRUD gerado em caminhos do portal (D1), o critério não pode ser o
  caminho: ele passa a ignorar as respostas com a variável `v8` no contexto, que só as páginas do
  v8 têm (CRUD-TEL-006). As páginas do v8 já o evitavam pelo `render`; as telas do CRUD gerado
  podem seguir com a `TemplateResponse` das views genéricas.
- D3. Gravação por `POST`. Resolvida pela D1 (2026-11-27): as views do CRUD gerado não são views
  de página do v8 nem rotas de `cmj/v8/urls.py`, então a V8-ARQ-066 não as alcança. Criação,
  alteração e exclusão recebem o `POST`, com CSRF, na mesma URL do form, como no Django
  (CRUD-TEL-041).
- D4. Campos de data e hora. Decisão do responsável (2026-11-27): tipos nativos do HTML (`date`,
  `datetime-local`, `time`), com o valor em ISO, no form padrão e nos filtros gerados da busca;
  form ou filterset próprio mantém os seus widgets (CRUD-TEL-017). Os componentes Vue do v8
  (`SeletorData`) ficam fora, pelo mínimo de Vue.
- D7. O select das telas. Pesquisa de 2026-11-27: o select do AutoCrud saía sem classe e pegava a
  regra de elemento sem classe (`elementos.css`), mais baixa e de raio menor que o
  `select.v8-entrada` da vitrine. Decisão do responsável (2026-11-27): a classe de entrada nos
  widgets (CRUD-TEL-018), somada à que o form já declara. O `SelecaoBusca`, componente Vue, não é
  o padrão fixo: pede JavaScript, recebe todas as opções na página e não tem estado de erro; fica
  como opção para listas grandes.
- D5. Funções de exibição. Decisão do responsável (2026-11-27): métodos `exibir_<funcao>(self, obj,
  nome)` do contêiner, declarados no `customize_crud` do model, que devolvem texto, escapado na
  tela, ou `format_html`; função citada no layout que o contêiner não tem interrompe a montagem.
  As comuns a vários models entram como mixin do contêiner (CRUD-TEL-022).
- D8. O CRUD do legado no ar ao lado do gerado. Decisão do responsável (2026-11-28), ao manter o
  `TrechoCrud` (D6 de `docs/specs/core/trecho.md`): o admin do Django vai para `/django-admin/`, e
  `/admin/<app_label>/` fica para as telas do CRUD gerado que convivem com as do legado
  (CRUD-TEL-047). Quem guardou `/admin/` recebe 404, que conta para o bloqueio de IP do proxy da
  frente.
- D9. A barra final. Decisão do responsável (2026-11-28): as rotas do CRUD gerado deixam de
  terminar em `/`, para seguir o `Crud` do legado (`/sistema/core/trecho`), enquanto o CRUD gerado
  só tem o `Trecho` (CRUD-TEL-002). A API gerada continua com a barra final; a avaliação de mudar
  o padrão dela fica fora desta spec. As rotas de `cmj/v8/urls.py` seguem a V8-ARQ-013.
- D10. Posição dos botões. Decisão do responsável (2026-11-28), para o padrão de todo CRUD gerado:
  na listagem, "Adicionar" na linha do título, à direita (flex com `space-between`), e "Limpar" e
  "Filtrar", nesta ordem, dentro do quadro da busca, no canto inferior direito; na criação e na
  alteração, "Cancelar" à esquerda e "Salvar" na ponta direita, e na exclusão "Cancelar" e
  "Excluir" centralizados, logo depois do aviso e antes do registro; no detalhe, a barra antes dos
  cartões, com "Voltar para a lista" à esquerda e "Editar" e "Excluir" à direita, como no detalhe
  do legado, a que o usuário está acostumado; e espaço entre os cartões do detalhe.
- D11. A função `markdown` do legado. Decisão do responsável (2026-12-06): ela entra no
  `ExibicaoDoLegadoMixin`, com a saída passando pelo `sanitize_html(rich=True)`, e a CRUD-TEL-042
  abre essa única exceção ao `format_html`. No legado a função é a `markdown` de
  `sapl/crispy_layout_mixin.py:445-470`, e duas células a usam, as duas no campo `equipe` do
  parlamentar (`_templates/v2018/parlamentares/layouts.yaml:41`). Os textos de hoje trazem o
  markdown entre `[[[[` e `]]]]`, e parte deles dentro de um `<div>` com classe, precedido de um
  `<style>`: no v8 o `<style>` não sai, e a aparência vem do tema. Os atributos `class` e `style`
  continuam permitidos, como em todo campo de texto rico do projeto.

## Fora do escopo

- Ilhas e componentes Vue nas telas, seleção em lote e ordenação por coluna. O `SelecaoBusca`
  como ilha para listas grandes pede antes envio no form nativo coberto (V8-CMP-006), estado de
  erro e uma ilha genérica; listas enormes, como a de municípios, pedem opções restritas pelo
  `opcoes` do serviço ou busca no servidor (D7).
- Item do menu do v8 para cada CRUD.
- Os prefixos definitivos de cada app: ficam com o responsável, no `urls_raiz`.
- Rebuild do v8.
- Retirar o `BreadCrumbMiddleware`. Pergunta do responsável (2026-11-27): ele só serve à trilha?
  Não: a tag `breadcrumb` (`cmj/core/templatetags/menus.py:18-60`) já calcula a trilha sozinha
  quando o contexto não a traz, e o título e o subtítulo, desenhados depois dela, continuariam
  certos; mas o middleware também monta o sufixo do `<title>`, desenhado antes da tag
  (`_templates/v2018/base.html:12`), e sem ele o `<title>` das páginas do legado mudaria. Para
  retirá-lo, o sufixo precisa sair da tag ou de outro ponto que rode antes do `<head>`.
