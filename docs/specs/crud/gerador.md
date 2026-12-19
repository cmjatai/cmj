# CRUD gerado: registro, montagem e customização das views

Status: implementado
Última verificação: 2026-11-28 (commit `c5631ac51`, mais as mudanças desta spec)
Código principal: `autocrud/autocrud.py`
Testes: `autocrud/tests/test_autocrud.py`, `autocrud/tests/test_autocrud_customizacao.py`
Quando ler: Antes de montar ou customizar o CRUD gerado de um model (registro e `customize_crud`).

Como o CRUD gerado (`autocrud`) de um model nasce e como ele é customizado: o registro
(`AutoCrudConstructor`), o contêiner das cinco views (`CrudType`) e o `customize_crud`. É a
irmã da [api/gerador.md](../api/gerador.md) no lado das telas. O conteúdo das telas (layout,
forms e busca padrão) está em [layout.md](./layout.md) (`CRUD-LAY`), e as telas do v8, em
[telas-v8.md](./telas-v8.md) (`CRUD-TEL`).

Até o commit `2b7f8b570`, a view declarada no `customize_crud` já era combinada com a montada,
mas o AutoCrud calculava, no lugar dela, o form, o filterset, o template e a URL de sucesso: um
`form_class`, `fields`, `filterset_class`, `filterset_fields`, `template_name` ou `success_url`
declarado na view era ignorado sem aviso. Esta spec registra a customização como ela era e a
mudança que faz cada view do contêiner se comportar como uma view do Django (D1).

## Escopo

- **Pacote genérico (`autocrud/`):** `AutoCrudConstructor` (`build_class`, `get_urls`,
  `get_crud_for_model`), `CrudBuilder` (`build` e `extend`), `ViewDeclarations`, as views base
  (`CrudBaseMixin`, `CrudFormViewMixin`, `CrudListView`, `CrudDeleteView`) e o
  `customize_crud`.
- **Legado tocado:** nenhum. A customização vale para o `Trecho` (`cmj/core/views.py`), o único
  model no CRUD gerado.

## Regras

### Registro e rotas

- CRUD-GER-001 [implementado] O `build_class` monta o CRUD de cada model e o guarda no registro:
  o contêiner, com o model, e as cinco views, cada uma com o model e o contêiner a que pertence.
  As rotas saem do contêiner registrado na hora do `get_urls`, então uma customização feita
  depois do `build_class` chega às URLs. Evidência: `autocrud/autocrud.py::AutoCrudConstructor`,
  `autocrud/autocrud.py::CrudType`.

### Customização

- CRUD-GER-002 [implementado] O `customize_crud(Model)` estende o CRUD registrado com a classe
  decorada e põe o resultado no registro: o contêiner novo herda da classe decorada e do montado,
  e cada view declarada é combinada com a montada correspondente, com o que foi declarado na
  frente. Toda view, declarada ou não, aponta para o contêiner novo, e nenhuma classe que já
  estava no registro é alterada. Evidência: `autocrud/autocrud.py::CrudBuilder`,
  `autocrud/autocrud.py:1018-1044`.
- CRUD-GER-003 [implementado] A view declarada pode herdar, como no `Crud` do legado
  (`class CreateView(Crud.CreateView)`): da view genérica do tipo do CRUD
  (`class CreateView(CrudType.CreateView)`) ou da view montada do model
  (`AutoCrudConstructor.get_crud_for_model(M).ListView`). A classe decorada pode herdar do tipo
  do CRUD (`class _Trecho(CrudType)`), e o que ela herda dele não conta como declaração.
  Evidência: `autocrud/autocrud.py::CrudBuilder`.
- CRUD-GER-004 [implementado] Os atributos que pertencem ao contêiner (`public`, `help_topic`,
  `url_prefix`, `form_class`, `filterset_class`, `BaseMixin`) chegam às views sem que elas sejam
  montadas de novo: as views os leem do contêiner na hora da requisição. Evidência:
  `autocrud/autocrud.py::CrudBaseMixin`, `autocrud/autocrud.py:1018-1044`.
- CRUD-GER-005 [implementado] Dois `customize_crud` do mesmo model se acumulam: o segundo
  estende o resultado do primeiro. Evidência: `autocrud/autocrud.py::CrudBuilder`.
- CRUD-GER-006 [implementado] `<View> = None` na classe decorada tira a ação do CRUD e a rota
  dela. Evidência: `autocrud/autocrud.py::CrudBuilder`, `autocrud/autocrud.py::CrudType`.

### A view declarada é uma view do Django

- CRUD-GER-007 [implementado] Na view declarada vale qualquer atributo ou método de uma view
  genérica do Django, e ele vence o do CRUD montado. Método que chama `super()` segue para a view
  montada e para a base do CRUD. As regras 008 a 011 tratam do que o CRUD calcula no lugar da
  view. Evidência: `autocrud/autocrud.py::CrudBuilder`.
- CRUD-GER-008 [implementado] O `form_class` ou o `fields` declarado na `CreateView` ou na
  `UpdateView` vale só para a ação dela. O `form_class` do contêiner vale para as duas. Com
  `fields`, o form é o padrão (`GLOBAL_FORM_MIXIN`) com esses campos, como no Django, e não o do
  contêiner. Seja qual for a origem, o form passa pela montagem do CRUD (mixins do contrato e do
  layout, `Meta.model` e diagrama da ação, CRUD-LAY-013) e é montado no `customize_crud`, não a
  cada requisição. A declaração na view vence a do contêiner, também quando vem de uma
  customização anterior. Evidência: `autocrud/autocrud.py:724-750`,
  `autocrud/autocrud.py::CrudBuilder`, `autocrud/autocrud.py::ModelClassFactory`.
- CRUD-GER-009 [implementado] O `filterset_class` ou o `filterset_fields` declarado na `ListView`
  vale para a busca, com a regra da CRUD-GER-008: `filterset_fields` dá o filterset padrão
  (`GLOBAL_FILTERSET_MIXIN`) com esses filtros, e o resultado passa pela montagem do CRUD (mixins
  do contrato e do layout). `filterset_class = None` é o filterset padrão do layout, como no
  Django, e não a listagem sem busca: quem decide se há busca é o layout. Evidência:
  `autocrud/autocrud.py:724-750`, `autocrud/autocrud.py::CrudBuilder`,
  `autocrud/autocrud.py::CrudListView`.
- CRUD-GER-010 [implementado] O `template_name` declarado na view vence os nomes do CRUD gerado
  (CRUD-TEL-005). Evidência: `autocrud/autocrud.py::CrudBaseMixin.get_template_names`.
- CRUD-GER-011 [implementado] O `success_url` declarado na criação, na alteração ou na exclusão
  vence a URL calculada, formatado com os campos do registro, como no Django
  (`"/feito/{id}/"`). Evidência: `autocrud/autocrud.py::CrudFormViewMixin.get_success_url`,
  `autocrud/autocrud.py::CrudDeleteView`.
- CRUD-GER-012 [implementado] A view que declara `form_class` e `fields`, ou `filterset_class` e
  `filterset_fields`, interrompe a montagem com `ImproperlyConfigured`, como o Django recusa
  `form_class` com `fields`. Evidência: `autocrud/autocrud.py:724-750`.
- CRUD-GER-013 [implementado] O form e o filterset próprios de um model só entram por declaração
  no `customize_crud`, no contêiner ou na view. O gerador não procura classe pelo nome
  (`<Model>Form`, `<Model>FilterSet`) em módulo nenhum, e `DEFAULT_FORM_MODULE` e
  `DEFAULT_FILTER_MODULE` em `settings.AUTOCRUD` não valem. Sem declaração, vale a base global
  (`GLOBAL_FORM_MIXIN`, `GLOBAL_FILTERSET_MIXIN`) montada do layout (D1). Evidência:
  `autocrud/autocrud.py::CrudBuilder.from_settings`.

## Requisitos de segurança

- CRUD-GER-020 [implementado] A customização não abre a permissão: a view declarada, simples ou
  herdada, continua com a base do CRUD, que confere os radicais `RP_*` da ação, o `public` do
  contêiner e o `pode` do serviço. Anônimo vai para o login, e usuário sem permissão recebe 403
  nas cinco telas e no envio dos forms. Itens da varredura: 1. Evidência:
  `autocrud/autocrud.py::CrudBuilder`, `autocrud/autocrud.py::CrudBaseMixin`.

Itens 2 a 7 da varredura:

- **2:** um form do legado com o nome do model não entra sozinho no CRUD gerado (CRUD-GER-013).
  O form e o filterset declarados são de quem declara, como o form próprio da
  CRUD-LAY-013. Os campos deles não passam pelo filtro dos campos que o servidor preenche
  (CRUD-LAY-024) nem das relações com o model de usuário (CRUD-LAY-021), e a revisão é humana:
  `fields = [..., "ip"]` deixa o cliente mandar o IP de quem registrou.
- **3, 5 e 6:** nada novo. O `success_url` e o `template_name` vêm do código, nunca da
  requisição, então não abrem redirecionamento nem template escolhido pelo cliente.
- **4 e 7:** a montagem do form e do filterset acontece no `customize_crud`, uma vez, e não a
  cada requisição.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-11-28).

## Dúvidas

- D1. Customização das views. Ao testar um form próprio do `Trecho` com `class CreateView:
  form_class = TrechoForm`, o form não era usado. Decisão do responsável (2026-11-28): as views
  do contêiner são customizáveis, todas elas, como no legado, tratadas como views do Django,
  com qualquer atributo ou método e com herança. Antes disso, o responsável recusou ligar o
  `DEFAULT_FORM_MODULE` e desfez a busca do form pelo nome no `forms.py` do app: com ela, o form
  do legado com o nome convencional entraria sozinho, com os campos ocultos dele (o
  `TramitacaoForm` traz `ip` e `user`). Depois, também por decisão do responsável (2026-11-28),
  a busca pelo nome saiu do `autocrud`, para o form e para o filterset: form e filterset
  próprios só por declaração (CRUD-GER-013).
- D2. Convenções. Decisão do responsável (2026-11-28), na confirmação do desenho: `fields` e
  `filterset_fields` partem da base padrão, como no Django; `filterset_class = None` é o
  filterset padrão; o par declarado junto interrompe a montagem; `template_name` e `success_url`
  declarados vencem.

## Fora do escopo

- Base comum de registro entre o `autoapi` e o `autocrud`.
