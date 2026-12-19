# CRUD gerado: layout version 3 e conteúdo padrão das telas

Status: implementado
Última verificação: 2026-11-27 (commit `0387c7b3b`, mais as mudanças desta spec)
Código principal: `autocrud/layouts.py`, `autocrud/model_fields.py`, `autocrud/autocrud.py`,
`cmj/settings/drf.py`
Testes: `autocrud/tests/test_autocrud_layout.py`
Quando ler: Antes de montar ou customizar o CRUD gerado de um model ou de escrever um layout version
3.

O CRUD gerado (`autocrud`) só é usado com o v8 (`_templates/v8` e `_frontend/v8`). Esta spec
cria a version 3 dos layouts, que descreve, por model, o conteúdo de cada tela do CRUD gerado: a
busca e a tabela da listagem, o detalhe e os forms de criação e de alteração. Do layout, o gerador
monta os campos de cada form, os filtros da busca e as colunas da tabela. O HTML fica com os
templates do v8, numa etapa seguinte.

Antes desta spec, o form padrão tinha todos os campos editáveis do model, sem ordem nem
agrupamento, e o filterset padrão não tinha filtro nenhum (commit `0387c7b3b`).

## Escopo

- **Pacote:** `autocrud/`, genérico, sem importar `sapl` nem `cmj`. A regra de negócio (escolhas,
  valores iniciais, validação, gravação) continua no serviço do model
  (`docs/specs/servico/contrato.md`).
- **Pontos de entrada:** as cinco views do CRUD gerado. A listagem passa a herdar o `FilterView`
  do django-filter. Nenhuma rota nova.
- **Legado tocado:** nenhum. Os `layouts.yaml` do legado (versões 1 e 2, em `_templates/v2018`)
  não mudam, e o `autocrud` não os lê.

### Versões 1 e 2 do legado, por leitura do código e levantamento local (2026-11-27)

- **Version 1:** cada chave tem fieldsets (legenda → linhas), e cada linha tem células
  `campo:largura` (`sapl/crispy_layout_mixin.py::read_layout_from_yaml`).
- **Version 2:** grupos de colunas → fieldsets → colunas → linhas. Grupo e coluna são chaves com
  classes CSS do Bootstrap; um número no fim da chave diferencia chaves repetidas (`col-12 1`,
  `col-12 2`) (`sapl/crispy_layout_mixin.py::read_layout_from_yaml`,
  `_templates/v2018/loa/layouts.yaml:111-140`).
- **Chaves por tela:** 227 chaves; 168 são nomes de model, e as outras são variações por tela
  (`<Model>Detail`, `<Model>Create`, `<Model>Update`).
- **Nomes que não são campo editável:** 36 chaves de model citam nomes assim. São campos extras de
  forms próprios, relações reversas (`despesa_set`), exibição com função
  (`campo|fk_urlize_for_detail`), caminhos (`rel__campo`) e campos não editáveis (`created`).
- **Leitura:** pelo carregador de templates, com `yaml.full_load`
  (`sapl/crispy_layout_mixin.py::read_yaml_from_file`). Qualquer erro vira layout vazio, sem aviso
  (`sapl/crispy_layout_mixin.py::read_layout_from_yaml`).

## Formato version 3

Exemplo de `_templates/v8/yamls/core/bairro_layout.yaml`:

```yaml
{% load i18n %}
Bairro:
  version: 3
  ListView:
    busca:
      12:
        {% trans 'Pesquisar' %}:
          12:
          - nome__icontains:8 codigo
    tabela:
    - nome
    - codigo
    - outros_nomes
  DetailView:
    12:
      {% trans 'Bairro' %}:
        6 1:
        - nome
        6 2:
        - codigo
        12:
        - outros_nomes
  UpdateView:
    12:
      {% trans 'Bairro' %}:
        12:
        - nome
        - outros_nomes
```

Sem `CreateView`, a criação usa o `DetailView`. A alteração tem o próprio diagrama.

## Regras

### Arquivo e leitura

- CRUD-LAY-001 [implementado] Cada model tem o seu arquivo de layout, e só esse formato é lido
  (D3): `yamls/<app_label>/<model_name>_layout.yaml`, isto é,
  `_templates/v8/yamls/<app_label>/<model_name>_layout.yaml`. Não há arquivo geral do app. A
  única chave do arquivo é a do model; outra chave interrompe a montagem (CRUD-LAY-004). O nome
  vem de `settings.AUTOCRUD["LAYOUT_TEMPLATE"]`, com `{app_label}` e `{model_name}` trocados
  pelos do model: o pacote não conhece o v8, e um nome sem `{model_name}` interrompe a montagem.
  Nenhuma outra pasta de templates tem `yamls/`, então o arquivo não encobre template nenhum do
  portal nem o `layouts.yaml` do legado (V8-ARQ-003). Evidência: `autocrud/layouts.py::LayoutFile`,
  `autocrud/layouts.py::LayoutSource`, `cmj/settings/drf.py::AUTOCRUD`.
- CRUD-LAY-002 [implementado] Cada arquivo é achado pelo carregador de templates do Django, na
  ordem das pastas de templates do projeto (`cmj/settings/frontend.py::front_version`), e o primeiro
  achado vale inteiro. Ele é renderizado como template, sem contexto, e o resultado é lido como YAML
  com o carregador seguro. Evidência: `autocrud/layouts.py::LayoutFile.read`.
- CRUD-LAY-003 [implementado] O layout é lido na montagem do CRUD (`build_class`), uma vez por
  arquivo em cada montagem, e não a cada requisição; o `customize_crud` usa o layout já lido.
  Mudança no arquivo vale depois de reiniciar o processo. Evidência:
  `autocrud/layouts.py::LayoutFile.content`, `autocrud/autocrud.py::CrudBuilder`.
- CRUD-LAY-004 [implementado] Arquivo que não se lê (template ou YAML inválido, ou que não é um
  mapa), chave que não é a do model, chave de model sem `version: 3`, chave desconhecida ou
  conteúdo fora do formato interrompe a montagem com `ImproperlyConfigured`, com o arquivo e o
  caminho das chaves na mensagem. Evidência: `autocrud/layouts.py::LayoutPath`,
  `autocrud/layouts.py::LayoutParser.parse`, `autocrud/layouts.py::LayoutParser`,
  `autocrud/layouts.py::LayoutFile`.

### Chave do model

- CRUD-LAY-005 [implementado] Cada model tem uma chave só, sem variação por tela: o nome da classe
  do model. Dentro dela ficam `version: 3` e as chaves das views do contêiner: `ListView`,
  `DetailView`, `CreateView` e `UpdateView`. Outra chave dentro da do model interrompe a montagem
  (CRUD-LAY-004). Evidência: `autocrud/layouts.py::LayoutParser`.
- CRUD-LAY-006 [implementado] Sem `CreateView` ou sem `UpdateView`, a tela usa o diagrama do
  `DetailView`. Evidência: `autocrud/layouts.py::LayoutParser.parse`.
- CRUD-LAY-007 [implementado] O `ListView` tem duas partes: `busca`, o diagrama do form de
  filtros, e `tabela`, as colunas da listagem. Evidência:
  `autocrud/layouts.py::LayoutParser.listing`.

### Diagrama

- CRUD-LAY-008 [implementado] O diagrama do detalhe, dos forms e da busca tem a estrutura da
  version 2: grupos de colunas, fieldsets, colunas, linhas e células. Grupo e coluna são chaves
  cuja primeira palavra é a largura, de 1 a 12, em vez de uma classe CSS. O resto da chave é livre
  e só diferencia larguras iguais no mesmo nível, nos grupos (`12 1`, `12 2`) e também nas colunas
  de um fieldset (`6 1`, `6 2`). O fieldset é a legenda, texto livre (D2). Evidência:
  `autocrud/layouts.py::LayoutParser`, `autocrud/layouts.py::LayoutParser.width`.
- CRUD-LAY-019 [implementado] Larguras iguais no mesmo nível são permitidas, diferenciadas pelo
  sufixo: `6 1` e `6 2`, ou `4 1`, `4 2` e `4 3`, dentro de um fieldset como nos grupos. Só a
  mesma chave escrita duas vezes, idêntica (`6:` e de novo `6:` no mesmo fieldset), interrompe a
  montagem, como a CRUD-LAY-004: o YAML comum guardaria só a segunda e perderia a primeira coluna
  sem aviso. Evidência: `autocrud/layouts.py::UniqueKeyLoader`.
- CRUD-LAY-009 [implementado] A célula é `nome`, `nome:N` ou `nome|funcao:N`, com N de 1 a 12.
  Numa linha, as células sem largura dividem igualmente o que falta para 12, com no mínimo 1; a
  linha restrita a menos células distribui de novo. A função só vale para a exibição no detalhe e
  na tabela. Evidência: `autocrud/layouts.py:76-119`, `autocrud/layouts.py::LayoutParser.cell`.
- CRUD-LAY-010 [implementado] O layout chega às telas como estrutura neutra, sem marcação nem
  classe CSS: o detalhe leva o seu diagrama ao contexto (`layout`), os forms e o filterset levam o
  deles no atributo `layout`, e a listagem leva a tabela (`table`). O desenho em HTML fica com os
  templates do v8 (D1). Evidência: `autocrud/autocrud.py:414-448`,
  `autocrud/autocrud.py::LayoutFormMixin`, `autocrud/autocrud.py::LayoutFilterSetMixin`.

### Forms de criação e alteração

- CRUD-LAY-011 [implementado] Cada uma das duas views tem o seu form padrão, montado do diagrama
  dela, quando o CRUD não tem form com `Meta.fields` ou `Meta.exclude` próprios (no
  `customize_crud`, no contêiner ou na view). Os campos são os nomes do diagrama que
  são campos editáveis do model, na ordem do diagrama. Os demais nomes ficam fora do form: o
  diagrama do detalhe, usado por padrão, cita relações reversas, caminhos e funções de exibição.
  Evidência: `autocrud/autocrud.py:666-681`, `autocrud/autocrud.py::CrudBuilder`,
  `autocrud/autocrud.py::CrudFormViewMixin.get_form_class`.
- CRUD-LAY-012 [implementado] O form leva o diagrama da view restrito aos campos visíveis que ele
  tem: linha, coluna, fieldset ou grupo que fica vazio sai. Campo visível do form que o diagrama
  não cita entra no fim, num fieldset sem legenda, um por linha, para que nenhum campo fique sem
  desenho. Evidência: `autocrud/layouts.py::Diagram.adjusted_to`,
  `autocrud/autocrud.py::LayoutFormMixin`.
- CRUD-LAY-013 [implementado] Form próprio (declarado no `customize_crud`) também recebe
  o diagrama da view, inclusive para os campos extras que ele declara. Se o form define o próprio
  layout, no atributo `layout` da classe ou no `__init__`, fica com ele, e o arquivo não vale para
  esse form, como o `layout_key = None` do legado, que dispensa o `layouts.yaml` e monta o form no
  `__init__` (36 usos em `sapl/` e `cmj/`, como em
  `sapl/materia/views.py::AssuntoMateriaCrud.CreateView`). Evidência:
  `autocrud/autocrud.py::LayoutFormMixin`, `autocrud/autocrud.py::CrudBuilder`.

### Listagem

- CRUD-LAY-014 [implementado] A listagem herda o `FilterView` do django-filter. O filterset é o
  do contêiner, aplicado aos registros visíveis (SRV-CTR-020), com os dados da query string. Com
  filtro inválido, a lista sai vazia. O filterset vai ao contexto como `filter`. Evidência:
  `autocrud/autocrud.py::CrudListView`.
- CRUD-LAY-015 [implementado] O filterset padrão, quando o CRUD não tem filterset com
  `Meta.fields` ou `Meta.exclude` próprios, tem um filtro para cada nome da busca que segue o
  formato do django-filter: `campo` (igualdade) ou `campo__lookup` (`nome__icontains`), também
  através de relações (`bairro__nome__icontains`). Um nome que não corresponde a campo e lookup do
  model fica fora dos filtros gerados: pode ser filtro declarado num filterset próprio (D6).
  Evidência: `autocrud/model_fields.py::FilterNames`, `autocrud/autocrud.py:698-711`.
- CRUD-LAY-016 [implementado] O filterset leva o diagrama da busca restrito aos filtros que o form
  dele tem, com a regra da CRUD-LAY-012. Filterset próprio que define o próprio layout fica com
  ele, como o form da CRUD-LAY-013. Evidência: `autocrud/autocrud.py::LayoutFilterSetMixin`.
- CRUD-LAY-017 [implementado] A tabela é a lista das colunas, na ordem do layout. Uma coluna com
  mais de um nome mostra os campos na mesma célula. O nome pode ser campo, caminho (`rel__campo`)
  ou atributo do registro, com função de exibição opcional (`nome|funcao`). A listagem leva as
  colunas ao contexto (D5). Evidência: `autocrud/layouts.py:177-187`,
  `autocrud/layouts.py::LayoutParser.table`, `autocrud/autocrud.py::CrudListView.get_context_data`.

### Model sem layout

- CRUD-LAY-018 [implementado] Sem arquivo próprio e sem a chave do model no arquivo do app, vale
  o layout padrão (D4): o detalhe tem os campos editáveis do model que não são relação com o model
  de usuário, num fieldset com o nome do model, um por linha; criação e alteração usam esse
  diagrama; a busca não tem filtros; e a tabela tem uma coluna, com o registro (`__str__`). Num
  layout escrito, a parte ausente ou vazia (`ListView`, `busca`, `tabela` ou `DetailView`) usa a
  parte correspondente do padrão. Evidência: `autocrud/layouts.py::DefaultLayoutFactory`,
  `autocrud/layouts.py::LayoutParser.part`.

## Requisitos de segurança

- CRUD-LAY-020 [implementado] A criação e a alteração só gravam os campos do form. Valor enviado
  para campo que o form não tem (`owner`, `modifier`, campo não editável, campo fora do diagrama)
  é ignorado. Item da varredura: 1. Evidência: `autocrud/autocrud.py::FormFactory`.
- CRUD-LAY-021 [implementado] Sem layout, nenhuma tela oferece relação com o model de usuário:
  quem pode criar, alterar ou listar não recebe a lista de usuários. Com layout, a relação só entra
  se o layout a citar. Item da varredura: 2. Evidência:
  `autocrud/layouts.py::DefaultLayoutFactory.build`,
  `autocrud/model_fields.py::ModelFields.is_user_relation`.
- CRUD-LAY-022 [implementado] As escolhas de todo campo de relação, nos forms e nos filtros da
  busca, passam pelo `opcoes` do serviço com o usuário da requisição (SRV-CTR-023), para que uma
  busca pública não liste registros de outro model que o serviço restringe (D7). Item da
  varredura: 2. Evidência: `autocrud/autocrud.py::ServicoFilterSetMixin`,
  `autocrud/autocrud.py::ServicoFormMixin.restringir_opcoes`.
- CRUD-LAY-023 [implementado] O arquivo e a chave do layout vêm do model e das settings, nunca da
  requisição, e o YAML é lido com o carregador seguro, que não cria objetos Python. Item da
  varredura: 4. Evidência: `autocrud/layouts.py::UniqueKeyLoader`,
  `autocrud/layouts.py::LayoutFile.name_for`.
- CRUD-LAY-024 [implementado] Os campos que o servidor preenche, listados em
  `settings.AUTOCRUD["SERVER_FIELDS"]` (no projeto, `ip` e `search`), nunca entram no detalhe, nos
  forms de criação e alteração nem na tabela, com layout escrito ou padrão: o cliente não forja o
  IP de quem registrou, e uma tela pública não o mostra. A busca pode citá-los, e
  `search__icontains` dá a busca textual dos models com `CmjSearchMixin` (D8). Itens da varredura:
  1 e 2. Evidência: `autocrud/layouts.py::ModelLayout.without_server_fields`,
  `autocrud/layouts.py::LayoutSource.layout_for`, `cmj/settings/drf.py:61-75`.

Itens 3, 5, 6 e 7 da varredura:

- **3:** o form padrão não cria campo de arquivo que o model não tenha. Tipo e tamanho de arquivo
  ficam com os validadores do campo do model, como no legado.
- **5 e 6:** nenhuma saída nova. As configurações novas são os nomes dos arquivos e a lista dos
  campos do servidor (CRUD-LAY-001 e 024), sem segredo.
- **7:** a leitura do layout não acontece por requisição (CRUD-LAY-003).
- **Dados pessoais:** um filtro ou uma coluna só existe se o layout os cita. A busca e a tabela de
  um CRUD com listagem pública não devem citar dado pessoal, nem filtrar por campo de outro model
  através de relação (`owner__email__icontains` permitiria descobrir o e-mail pelo resultado); a
  revisão do layout é humana.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-11-27). O leitor do legado usa `yaml.full_load`
(`sapl/crispy_layout_mixin.py::read_yaml_from_file`), mas lê só arquivos do repositório. O
`autocrud` usa o carregador seguro (CRUD-LAY-023).

## Desenho

Código em classes, sem funções soltas, com as colaboradoras injetadas no construtor
(`CLAUDE.md`, Convenções do backend).

| Classe | Padrão | Papel |
| --- | --- | --- |
| `Diagram`, `Group`, `Fieldset`, `Column`, `Row`, `Cell` | Composite, Value Object | Árvore imutável do diagrama; cada nó sabe dar os nomes que contém e se restringir a um conjunto de nomes |
| `Table`, `TableColumn`, `ListLayout`, `ModelLayout` | Value Object | Tabela, listagem e layout do model, com o diagrama de cada view já resolvido (CRUD-LAY-006) |
| `LayoutParser` | Interpreter | Lê a version 3 de uma chave e monta o layout, ou levanta o erro da CRUD-LAY-004 |
| `LayoutFile` | Repository | Acha e lê o arquivo do model pelo carregador de templates, uma vez por arquivo; recebe o carregador e o leitor de YAML |
| `LayoutSource` | Facade | O layout do model: o do arquivo dele ou, sem arquivo, o padrão (CRUD-LAY-001 e 018) |
| `DefaultLayoutFactory` | Factory Method, Null Object | Layout do model sem chave (CRUD-LAY-018): os geradores têm um caminho só |
| `FilterNameResolver` | Strategy | Separa `campo__lookup` em caminho e lookup pelo `_meta` do model |
| `FormFactory`, `FilterSetFactory` | Strategy | Já existem; passam a receber o diagrama e montar `Meta.fields` dele |
| `LayoutFormMixin`, `LayoutFilterSetMixin` | Template Method | Dão ao form e ao filterset o diagrama restrito aos campos que eles têm |
| `ServicoFilterSetMixin` | Template Method | Restringe as escolhas dos filtros de relação pelo `opcoes` (CRUD-LAY-022) |
| `CrudBuilder` | Builder | Já existe; passa a receber a fonte dos layouts (`LayoutSource`) |

## Dúvidas

- D1. Onde fica o desenho do form. Decisão do responsável (2026-11-27): estrutura neutra. O
  `autocrud` só será usado com `_templates/v8` e `_frontend/v8`, e usa a version 3 do layout,
  estruturada nesta spec: a diagramação interna da version 2, uma chave por model, sem variações,
  e, dentro dela, chaves que espelham as views do CRUD do model (`ListView`, `DetailView`...). O
  `DetailView` é o padrão do `CreateView` e do `UpdateView`. O `ListView` se divide em busca, com
  a estrutura do filtro, e tabela. A `CrudListView` herda também o `FilterView`.
- D2. Grupo e coluna do diagrama. Decisão do responsável (2026-11-27): a primeira palavra da
  chave é a largura, de 1 a 12, e o template do v8 a converte na classe dele. O sufixo que
  diferencia `12 1` e `12 2` nos grupos vale também nas colunas internas, para diagramação
  idêntica dentro do fieldset (`6 1` e `6 2`; `4 1`, `4 2` e `4 3`), o que a version 2 não
  previa. A mesma chave escrita duas vezes, idêntica, é recusada com aviso na montagem
  (CRUD-LAY-019), também por decisão do responsável.
- D3. Onde fica o arquivo. Decisão do responsável (2026-11-27): no mesmo caminho do legado
  (`<app_label>/`), com outro nome, em duas possibilidades: primeiro
  `_templates/v8/<app_label>/<model_name>_layouts.yaml`; sem esse arquivo próprio, confere se o
  model está no geral do app, `_templates/v8/<app_label>/v8_layouts.yaml` (CRUD-LAY-001). O
  arquivo próprio repete a chave do model, com a mesma estrutura do geral. Revisão na spec das
  telas do v8 (`docs/specs/crud/telas-v8.md`, D2, 2026-11-27): tudo dentro de `_templates/v8/v8`,
  então os dois arquivos ficam em `_templates/v8/v8/<app_label>/`, com os mesmos nomes. Nova
  decisão do responsável (2026-11-27), que substitui as anteriores: só um formato é lido,
  `_templates/v8/yamls/<app_label>/<model_name>_layout.yaml`, e o layout de cada model fica,
  obrigatoriamente, no seu próprio arquivo; não há arquivo geral do app (CRUD-LAY-001).
- D4. Model sem layout. Decisão do responsável (2026-11-27): o layout padrão da CRUD-LAY-018. O
  gerador monta um app inteiro sem exigir layout de cada model; a exigência do `CLAUDE.md` vale
  para o `Crud` do legado.
- D5. Formato da tabela. Decisão do responsável (2026-11-27): lista de colunas, na ordem; uma
  coluna com mais de um nome junta os campos na mesma célula, como as tuplas do
  `list_field_names` do legado (CRUD-LAY-017).
- D6. Nomes da busca. Decisão do responsável (2026-11-27): nomes de filtro do django-filter,
  `campo` ou `campo__lookup`, também por relação, com o mesmo nome na query string
  (CRUD-LAY-015).
- D7. Escolhas dos filtros de relação. Decisão do responsável (2026-11-27): pelo `opcoes` do
  serviço, com o usuário da requisição, como nos forms (CRUD-LAY-022).
- D8. Achado da revisão de segurança do código: o layout padrão levava todo campo editável que não
  é relação com usuário, inclusive o `ip` de quem registrou (8 models do SAPL com o par `ip` e
  `user`, que a API só mostra a superusuário) e o `search` do `CmjSearchMixin`, que o `save`
  recalcula. Decisão do responsável (2026-11-27): lista nas settings, com a observação de que o
  `search` não entra na criação, na alteração nem no detalhe, mas pode ser campo da busca
  (CRUD-LAY-024). A tabela segue o critério do detalhe.

## Fora do escopo

- Templates das telas do v8 e o desenho do layout em HTML: parciais do v8 com as classes do
  design system, ou o diagrama convertido num `Layout` do crispy com um template pack próprio do
  v8. O `crispy-tailwind` não serve: a última versão (1.0.3, fevereiro de 2024) declara só
  Django 4.2 e 5.0, o README diz que está "in its early stages of development", e a marcação dele
  concorre com o design system e os temas do v8 (consulta ao PyPI e ao GitHub em 2026-11-27).
- O que as funções de exibição (`nome|funcao`) fazem, e como um caminho da tabela vira texto.
- Ordenação da listagem e um filtro `q` de busca livre (a busca pode citar `search__icontains`,
  CRUD-LAY-024).
- Layout da exclusão.
- Aviso do `manage.py check` para nome do layout que nenhuma tela usa.
