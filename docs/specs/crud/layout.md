# CRUD gerado: layout version 3 e conteúdo padrão das telas

Status: implementado
Última verificação: 2026-11-27 (commit `0387c7b3b`, mais as mudanças desta spec)
Código principal: `autocrud/layouts.py`, `autocrud/model_fields.py`, `autocrud/autocrud.py`,
`cmj/settings/drf.py`
Testes: `autocrud/test_autocrud_layout.py`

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
  `campo:largura` (`sapl/crispy_layout_mixin.py:537-567`).
- **Version 2:** grupos de colunas → fieldsets → colunas → linhas. Grupo e coluna são chaves com
  classes CSS do Bootstrap; um número no fim da chave diferencia chaves repetidas (`col-12 1`,
  `col-12 2`) (`sapl/crispy_layout_mixin.py:568-593`, `_templates/v2018/loa/layouts.yaml:111-140`).
- **Chaves por tela:** 227 chaves; 168 são nomes de model, e as outras são variações por tela
  (`<Model>Detail`, `<Model>Create`, `<Model>Update`).
- **Nomes que não são campo editável:** 36 chaves de model citam nomes assim. São campos extras de
  forms próprios, relações reversas (`despesa_set`), exibição com função
  (`campo|fk_urlize_for_detail`), caminhos (`rel__campo`) e campos não editáveis (`created`).
- **Leitura:** pelo carregador de templates, com `yaml.full_load`
  (`sapl/crispy_layout_mixin.py:528-534`). Qualquer erro vira layout vazio, sem aviso
  (`sapl/crispy_layout_mixin.py:594-595`).

## Formato version 3

Exemplo de `_templates/v8/v8/core/v8_layouts.yaml`:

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

- CRUD-LAY-001 [implementado] O layout de um model é procurado em dois arquivos, nesta ordem
  (D3): primeiro o arquivo próprio do model, `v8/<app_label>/<model_name>_layouts.yaml`, em
  `_templates/v8/v8/<app_label>/`; sem ele, o arquivo geral do app,
  `v8/<app_label>/v8_layouts.yaml`, na mesma pasta, se tiver a chave do model. Existindo o arquivo próprio, só ele vale para o
  model. Ele tem a mesma estrutura do arquivo geral, com a chave do model, para que mover um model
  de um para o outro seja recortar e colar; outra chave nele interrompe a montagem
  (CRUD-LAY-004). Os nomes ficam em `settings.AUTOCRUD["LAYOUT_TEMPLATES"]`, em ordem, com
  `{app_label}` e `{model_name}` trocados pelos do model: o pacote não conhece o v8, e o padrão
  com `{model_name}` é o do arquivo de um model só. Os arquivos ficam dentro de
  `_templates/v8/v8/`, como todo template do v8 (V8-ARQ-003), e não encobrem template nenhum do
  portal nem o `layouts.yaml` do legado.
  Evidência: `autocrud/layouts.py:420-515`, `autocrud/layouts.py:545-583`,
  `cmj/settings/drf.py:59-68`.
- CRUD-LAY-002 [implementado] Cada arquivo é achado pelo carregador de templates do Django, na
  ordem das pastas de templates do projeto (`cmj/settings/frontend.py:18-32`), e o primeiro
  achado vale inteiro. Ele é renderizado como template, sem contexto, e o resultado é lido como
  YAML com o carregador seguro. Evidência: `autocrud/layouts.py:471-487`.
- CRUD-LAY-003 [implementado] O layout é lido na montagem do CRUD (`build_class`), uma vez por
  arquivo em cada montagem, e não a cada requisição; o `customize_crud` usa o layout já lido.
  Mudança no arquivo vale depois de reiniciar o processo. Evidência:
  `autocrud/layouts.py:466-469`, `autocrud/autocrud.py:764-777`.
- CRUD-LAY-004 [implementado] Arquivo que não se lê (template ou YAML inválido, ou que não é um
  mapa), chave do arquivo do app que não é model do app, chave de model sem `version: 3`, chave
  desconhecida ou conteúdo fora do formato interrompe a montagem com `ImproperlyConfigured`, com o
  arquivo e o caminho das chaves na mensagem. Evidência: `autocrud/layouts.py:233-245`,
  `autocrud/layouts.py:256-270`, `autocrud/layouts.py:340-393`, `autocrud/layouts.py:471-515`.

### Chave do model

- CRUD-LAY-005 [implementado] Cada model tem uma chave só, sem variação por tela: o nome da classe
  do model. Dentro dela ficam `version: 3` e as chaves das views do contêiner: `ListView`,
  `DetailView`, `CreateView` e `UpdateView`. Outra chave dentro da do model interrompe a montagem
  (CRUD-LAY-004). Evidência: `autocrud/layouts.py:248-270`.
- CRUD-LAY-006 [implementado] Sem `CreateView` ou sem `UpdateView`, a tela usa o diagrama do
  `DetailView`. Evidência: `autocrud/layouts.py:262-270`.
- CRUD-LAY-007 [implementado] O `ListView` tem duas partes: `busca`, o diagrama do form de
  filtros, e `tabela`, as colunas da listagem. Evidência: `autocrud/layouts.py:272-281`.

### Diagrama

- CRUD-LAY-008 [implementado] O diagrama do detalhe, dos forms e da busca tem a estrutura da
  version 2: grupos de colunas, fieldsets, colunas, linhas e células. Grupo e coluna são chaves
  cuja primeira palavra é a largura, de 1 a 12, em vez de uma classe CSS. O resto da chave é livre
  e só diferencia larguras iguais no mesmo nível, nos grupos (`12 1`, `12 2`) e também nas colunas
  de um fieldset (`6 1`, `6 2`). O fieldset é a legenda, texto livre (D2). Evidência:
  `autocrud/layouts.py:289-321`, `autocrud/layouts.py:351-359`.
- CRUD-LAY-019 [implementado] Larguras iguais no mesmo nível são permitidas, diferenciadas pelo
  sufixo: `6 1` e `6 2`, ou `4 1`, `4 2` e `4 3`, dentro de um fieldset como nos grupos. Só a
  mesma chave escrita duas vezes, idêntica (`6:` e de novo `6:` no mesmo fieldset), interrompe a
  montagem, como a CRUD-LAY-004: o YAML comum guardaria só a segunda e perderia a primeira coluna
  sem aviso. Evidência: `autocrud/layouts.py:396-417`.
- CRUD-LAY-009 [implementado] A célula é `nome`, `nome:N` ou `nome|funcao:N`, com N de 1 a 12.
  Numa linha, as células sem largura dividem igualmente o que falta para 12, com no mínimo 1; a
  linha restrita a menos células distribui de novo. A função só vale para a exibição no detalhe e
  na tabela. Evidência: `autocrud/layouts.py:77-120`, `autocrud/layouts.py:340-349`.
- CRUD-LAY-010 [implementado] O layout chega às telas como estrutura neutra, sem marcação nem
  classe CSS: o detalhe leva o seu diagrama ao contexto (`layout`), os forms e o filterset levam o
  deles no atributo `layout`, e a listagem leva a tabela (`table`). O desenho em HTML fica com os
  templates do v8 (D1). Evidência: `autocrud/autocrud.py:398-432`,
  `autocrud/autocrud.py:129-145`, `autocrud/autocrud.py:174-187`.

### Forms de criação e alteração

- CRUD-LAY-011 [implementado] Cada uma das duas views tem o seu form padrão, montado do diagrama
  dela, quando o CRUD não tem form com `Meta.fields` ou `Meta.exclude` próprios (no
  `customize_crud`, ou achado pelo nome `<Model>Form`). Os campos são os nomes do diagrama que
  são campos editáveis do model, na ordem do diagrama. Os demais nomes ficam fora do form: o
  diagrama do detalhe, usado por padrão, cita relações reversas, caminhos e funções de exibição.
  Evidência: `autocrud/autocrud.py:640-655`, `autocrud/autocrud.py:779-786`,
  `autocrud/autocrud.py:349-350`.
- CRUD-LAY-012 [implementado] O form leva o diagrama da view restrito aos campos visíveis que ele
  tem: linha, coluna, fieldset ou grupo que fica vazio sai. Campo visível do form que o diagrama
  não cita entra no fim, num fieldset sem legenda, um por linha, para que nenhum campo fique sem
  desenho. Evidência: `autocrud/layouts.py:165-174`, `autocrud/autocrud.py:129-145`.
- CRUD-LAY-013 [implementado] Form próprio (do `customize_crud` ou achado pelo nome) também recebe
  o diagrama da view, inclusive para os campos extras que ele declara. Se o form define o próprio
  layout, no atributo `layout` da classe ou no `__init__`, fica com ele, e o arquivo não vale para
  esse form, como o `layout_key = None` do legado, que dispensa o `layouts.yaml` e monta o form no
  `__init__` (36 usos em `sapl/` e `cmj/`, como em `sapl/materia/views.py:599`). Evidência:
  `autocrud/autocrud.py:129-145`, `autocrud/autocrud.py:799-823`.

### Listagem

- CRUD-LAY-014 [implementado] A listagem herda o `FilterView` do django-filter. O filterset é o
  do contêiner, aplicado aos registros visíveis (SRV-CTR-020), com os dados da query string. Com
  filtro inválido, a lista sai vazia. O filterset vai ao contexto como `filter`. Evidência:
  `autocrud/autocrud.py:378-414`.
- CRUD-LAY-015 [implementado] O filterset padrão, quando o CRUD não tem filterset com
  `Meta.fields` ou `Meta.exclude` próprios, tem um filtro para cada nome da busca que segue o
  formato do django-filter: `campo` (igualdade) ou `campo__lookup` (`nome__icontains`), também
  através de relações (`bairro__nome__icontains`). Um nome que não corresponde a campo e lookup do
  model fica fora dos filtros gerados: pode ser filtro declarado num filterset próprio (D6).
  Evidência: `autocrud/model_fields.py:42-84`, `autocrud/autocrud.py:669-682`.
- CRUD-LAY-016 [implementado] O filterset leva o diagrama da busca restrito aos filtros que o form
  dele tem, com a regra da CRUD-LAY-012. Filterset próprio que define o próprio layout fica com
  ele, como o form da CRUD-LAY-013. Evidência: `autocrud/autocrud.py:174-187`.
- CRUD-LAY-017 [implementado] A tabela é a lista das colunas, na ordem do layout. Uma coluna com
  mais de um nome mostra os campos na mesma célula. O nome pode ser campo, caminho (`rel__campo`)
  ou atributo do registro, com função de exibição opcional (`nome|funcao`). A listagem leva as
  colunas ao contexto (D5). Evidência: `autocrud/layouts.py:178-188`,
  `autocrud/layouts.py:328-338`, `autocrud/autocrud.py:398-414`.

### Model sem layout

- CRUD-LAY-018 [implementado] Sem arquivo próprio e sem a chave do model no arquivo do app, vale
  o layout padrão (D4): o detalhe tem os campos editáveis do model que não são relação com o model
  de usuário, num fieldset com o nome do model, um por linha; criação e alteração usam esse
  diagrama; a busca não tem filtros; e a tabela tem uma coluna, com o registro (`__str__`). Num
  layout escrito, a parte ausente ou vazia (`ListView`, `busca`, `tabela` ou `DetailView`) usa a
  parte correspondente do padrão. Evidência: `autocrud/layouts.py:518-542`,
  `autocrud/layouts.py:283-287`.

## Requisitos de segurança

- CRUD-LAY-020 [implementado] A criação e a alteração só gravam os campos do form. Valor enviado
  para campo que o form não tem (`owner`, `modifier`, campo não editável, campo fora do diagrama)
  é ignorado. Item da varredura: 1. Evidência: `autocrud/autocrud.py:653-655`.
- CRUD-LAY-021 [implementado] Sem layout, nenhuma tela oferece relação com o model de usuário:
  quem pode criar, alterar ou listar não recebe a lista de usuários. Com layout, a relação só entra
  se o layout a citar. Item da varredura: 2. Evidência: `autocrud/layouts.py:530-542`,
  `autocrud/model_fields.py:34-39`.
- CRUD-LAY-022 [implementado] As escolhas de todo campo de relação, nos forms e nos filtros da
  busca, passam pelo `opcoes` do serviço com o usuário da requisição (SRV-CTR-023), para que uma
  busca pública não liste registros de outro model que o serviço restringe (D7). Item da
  varredura: 2. Evidência: `autocrud/autocrud.py:153-171`, `autocrud/autocrud.py:93-96`.
- CRUD-LAY-023 [implementado] O arquivo e a chave do layout vêm do model e das settings, nunca da
  requisição, e o YAML é lido com o carregador seguro, que não cria objetos Python. Item da
  varredura: 4. Evidência: `autocrud/layouts.py:396-417`, `autocrud/layouts.py:444-448`.
- CRUD-LAY-024 [implementado] Os campos que o servidor preenche, listados em
  `settings.AUTOCRUD["SERVER_FIELDS"]` (no projeto, `ip` e `search`), nunca entram no detalhe, nos
  forms de criação e alteração nem na tabela, com layout escrito ou padrão: o cliente não forja o
  IP de quem registrou, e uma tela pública não o mostra. A busca pode citá-los, e
  `search__icontains` dá a busca textual dos models com `CmjSearchMixin` (D8). Itens da varredura:
  1 e 2. Evidência: `autocrud/layouts.py:214-229`, `autocrud/layouts.py:573-574`,
  `cmj/settings/drf.py:53-68`.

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
(`sapl/crispy_layout_mixin.py:534`), mas lê só arquivos do repositório. O `autocrud` usa o
carregador seguro (CRUD-LAY-023).

## Desenho

Código em classes, sem funções soltas, com as colaboradoras injetadas no construtor
(`CLAUDE.md`, Convenções do backend).

| Classe | Padrão | Papel |
| --- | --- | --- |
| `Diagram`, `Group`, `Fieldset`, `Column`, `Row`, `Cell` | Composite, Value Object | Árvore imutável do diagrama; cada nó sabe dar os nomes que contém e se restringir a um conjunto de nomes |
| `Table`, `TableColumn`, `ListLayout`, `ModelLayout` | Value Object | Tabela, listagem e layout do model, com o diagrama de cada view já resolvido (CRUD-LAY-006) |
| `LayoutParser` | Interpreter | Lê a version 3 de uma chave e monta o layout, ou levanta o erro da CRUD-LAY-004 |
| `TemplateLayoutSource` | Repository | Acha e lê um arquivo pelo carregador de templates, uma vez por arquivo; recebe o carregador e o leitor de YAML |
| `LayoutSourceChain` | Chain of Responsibility | Pergunta ao arquivo do model e depois ao do app (CRUD-LAY-001); sem layout, entrega o padrão |
| `DefaultLayoutFactory` | Factory Method, Null Object | Layout do model sem chave (CRUD-LAY-018): os geradores têm um caminho só |
| `FilterNameResolver` | Strategy | Separa `campo__lookup` em caminho e lookup pelo `_meta` do model |
| `FormFactory`, `FilterSetFactory` | Strategy | Já existem; passam a receber o diagrama e montar `Meta.fields` dele |
| `LayoutFormMixin`, `LayoutFilterSetMixin` | Template Method | Dão ao form e ao filterset o diagrama restrito aos campos que eles têm |
| `ServicoFilterSetMixin` | Template Method | Restringe as escolhas dos filtros de relação pelo `opcoes` (CRUD-LAY-022) |
| `CrudBuilder` | Builder | Já existe; passa a receber a cadeia de layouts (`LayoutSourceChain`) |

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
  então os dois arquivos ficam em `_templates/v8/v8/<app_label>/`, com os mesmos nomes.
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
