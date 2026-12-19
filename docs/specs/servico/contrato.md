# Serviço do model: contrato

Status: implementado nas etapas 1 (CRUD gerado) e 2 (API gerada)
Última verificação: 2026-11-27 (commit `46bd34de6`)
Código principal: `autobase/`, `autocrud/autocrud.py`, `autoapi/autoapi.py`,
`cmj/api/serializers.py`, `cmj/core/services/s_model.py`, `cmj/settings/drf.py`
Testes: `autobase/tests/test_autobase.py`, `autocrud/tests/test_autocrud_servico.py`,
`autoapi/tests/test_autoapi_servico.py`, `cmj/core/tests/test_s_model.py`
Quando ler: Antes de criar o serviço de um model ou de mexer em `autobase` e `autocrud`.

A regra de negócio de um model fica num só lugar, o serviço do model, e serve a qualquer
interface: o CRUD gerado (`autocrud`), a API gerada (`autoapi`) e o form do legado. Para que os
geradores apliquem a regra sem `@customize` nem `customize_crud`, o serviço segue um contrato:
um conjunto fixo de métodos, com nomes e assinaturas conhecidos.

Hoje cada serviço tem métodos de nomes próprios. A API da emenda, por exemplo, precisa de
`@customize` para chamar `visiveis` e `validar_alteracao`, e converte o erro à mão. Esta spec
nasce das dúvidas D17 a D21 do crud8, encerrado sem merge (commit `96661564c`); a D17 (o serviço
mora no app do model) já estava decidida.

## Escopo

- **Contrato:** a classe base dos serviços, o serviço nulo para model sem serviço e a ligação do
  serviço ao model.
- **Pontos de entrada, em etapas:**
  1. CRUD gerado (`autocrud/autocrud.py`): listagem, detalhe, criação, alteração e exclusão.
     Feita.
  2. API gerada (`autoapi/autoapi.py`): `get_queryset`, validação do serializer, gravação,
     exclusão, `expand`, resposta condicional e os WebSockets, que dependem do
     `restricts_queryset`. Feita; mudou as specs `docs/specs/api/gerador.md` (API-GER-044),
     `docs/specs/api/serializacao.md` (API-SER-026 e 033) e `docs/specs/api/acesso.md`.
  3. Form do legado de cada model, quando o model for migrado (D17).
- **Legado tocado:**
  - os serviços da LOA, que aderem ao contrato quando o model deles for migrado; até lá, os
    geradores os tratam como model sem serviço, porque não herdam da base;
  - o `CmjSerializerMixin`, que deixou de preencher `owner` e `modifier`: isso passou ao
    serviço (SRV-CTR-029);
  - o `restricts_queryset` do `autoapi` (SRV-CTR-026).

## Regras

### Forma

- SRV-CTR-001 [implementado] O serviço de um model é o atributo de classe `service` do model,
  instância de uma classe que herda da base do contrato. Toda interface o alcança por
  `Model.service` ou pelo objeto. Um `service` que não herda da base, como os da LOA, não adere
  ao contrato. Evidência: `autobase/services.py::ResolvedorDeServico.servico`.
- SRV-CTR-002 [implementado] A base implementa cada método do contrato com o comportamento
  padrão. Um serviço que não sobrescreve nada se comporta como um model sem serviço: todos os
  registros, nenhuma restrição, nenhuma recusa. Evidência: `autobase/services.py::ServicoDoModel`.
- SRV-CTR-003 [implementado] Para um model sem `service` que adira ao contrato, os geradores
  usam o serviço nulo, ligado ao model: a camada do projeto apontada nas settings
  (SRV-CTR-015) ou, sem essa configuração, a base genérica. Serviço global que não herda da base
  interrompe a montagem. O gerador tem um caminho só, sem `if` para o caso sem serviço.
  Evidência: `autobase/services.py::ResolvedorDeServico`, `autocrud/autocrud.py::CrudType`.
- SRV-CTR-004 [implementado] O serviço não guarda estado. Cada método recebe o usuário e o
  objeto como argumentos, nunca a requisição, o form ou o serializer. O usuário vem primeiro.
  Evidência: `autobase/services.py::ServicoDoModel`.
- SRV-CTR-005 [implementado] O serviço conhece o model a que pertence (`service.model`). A
  ligação é feita quando o atributo é declarado na classe do model (`__set_name__`), sem a
  instância única por `__new__` dos serviços da LOA
  (`cmj/loa/services/s_emendaloa.py::EmendaLoaService.__new__`). Evidência:
  `autobase/services.py::ServicoDoModel.__set_name__`.

### Métodos

O conjunto, os nomes e as assinaturas foram decididos na D3; o `pode`, na D4; e o `validar` e o
`salvar`, na D5.

- SRV-CTR-006 [implementado] `visiveis(usuario, queryset)` devolve os registros que o usuário
  alcança. Padrão: o queryset inteiro. Evidência: `autobase/services.py::ServicoDoModel.visiveis`,
  `autocrud/autocrud.py::CrudBaseMixin.get_queryset`.
- SRV-CTR-007 [implementado] `pode(usuario, acao, obj=None)` diz se o usuário pode fazer a ação
  (`list`, `detail`, `create`, `update`, `delete`) com o registro, ou com o model quando não há
  registro. Ele só restringe: a rota continua exigindo a permissão do model, e o `pode` é
  perguntado depois dela. Padrão: permite. O serviço nunca amplia o acesso; conceder além da
  permissão do model, se um dia for preciso, entra como método novo com padrão "não concede"
  (D4). Evidência: `autobase/services.py::ServicoDoModel.pode`,
  `autocrud/autocrud.py::CrudBaseMixin`.
- SRV-CTR-008 [implementado] `opcoes(usuario, campo, queryset)` devolve as escolhas de um campo
  de relação, pelo nome do campo. Padrão: o queryset recebido. Evidência:
  `autobase/services.py::ServicoDoModel.opcoes`,
  `autocrud/autocrud.py::ServicoFormMixin.restringir_opcoes`.
- SRV-CTR-009 [implementado] `iniciais(usuario)` devolve, num dicionário, os valores iniciais de
  um registro novo. Padrão: nenhum. O nome não é `novo` porque o método não cria nada.
  Evidência: `autobase/services.py::ServicoDoModel.iniciais`,
  `autocrud/autocrud.py::CrudCreateView.get_initial`.
- SRV-CTR-010 [implementado] `validar(usuario, obj, relacoes, criando)` recusa a gravação
  levantando `ValidationError`. Padrão: não recusa nada. `obj` é o objeto com os dados já
  aplicados, ainda não salvo; `relacoes` é um dicionário `{campo_muitos_para_muitos:
  [objetos]}`; e `criando` é verdadeiro na criação. Ele roda no form e no serializer, para o erro
  aparecer no campo (SRV-CTR-017 e 018). Evidência: `autobase/services.py::ServicoDoModel.validar`,
  `autocrud/autocrud.py::ServicoFormMixin._post_clean`.
- SRV-CTR-011 [implementado] `salvar(usuario, obj, relacoes, criando)` roda o `validar` de novo,
  grava o objeto e devolve o objeto. Com relações muitos-para-muitos a gravar, objeto e relações
  vão numa transação. Sem elas, a gravação é só a do model, sem transação, como no autocommit
  do legado: os sinais do `save` (a invalidação do cache do cartão da LOA, por exemplo) rodam
  depois de o registro estar gravado, e nenhum bloqueio fica preso até o fim do `save` (o
  `update_disponibilidades` da emenda, por exemplo). A nova validação cobre quem grava fora de
  form e serializer, como task e command. O CRUD mostra um erro levantado no `salvar` como erro
  de campo, igual ao do `validar`; a API, com resposta 400 (SRV-CTR-030). Evidência:
  `autobase/services.py::ServicoDoModel.salvar`,
  `autocrud/autocrud.py::CrudFormViewMixin.form_valid`.
- SRV-CTR-012 [implementado] `excluir(usuario, obj)` exclui o registro. Padrão: `obj.delete()`.
  Evidência: `autobase/services.py::ServicoDoModel.excluir`, `autocrud/autocrud.py::CrudDeleteView`.

### Como form e serializer chegam ao serviço

- SRV-CTR-017 [implementado] O form recebe o usuário e o serviço da view, por
  `get_form_kwargs`, e chama o `validar` no `_post_clean`, depois de o Django montar a instância
  com os dados, só se os campos estiverem válidos e só quando o serviço tem `validar` próprio:
  sem ele, o `validar` padrão roda uma vez, no `salvar`. O erro em dicionário vai para os campos,
  e o de um campo que o form não tem vai para os erros gerais. O CRUD gerado junta o mixin do
  contrato a qualquer form que use: o padrão ou o declarado no `customize_crud`, no contêiner
  ou na view. Evidência: `autocrud/autocrud.py::ServicoFormMixin`,
  `autocrud/autocrud.py::CrudFormViewMixin.get_form_kwargs`,
  `autocrud/autocrud.py::ModelClassFactory.build`, `autocrud/autocrud.py::FormFactory`.
- SRV-CTR-018 [implementado] O serializer pega o usuário da requisição no próprio contexto e
  chama o `validar` depois da sua própria validação (`run_validation`, que roda o `validate` de
  um serializer customizado antes), com uma cópia da instância com os dados aplicados (uma
  instância nova, na criação). Só os campos do model entram na cópia. Cópia e `validar` só
  acontecem quando o serviço tem `validar` próprio (`sobrescreve`); sem ele, o `validar` padrão
  roda uma vez, no `salvar`, e nenhum model sem serviço próprio paga pela cópia nem depende dela.
  Sem requisição, o usuário é `None` e conta como anônimo. O mixin do contrato é a base do `AutoapiSerializerMixin`
  (SRV-CTR-031). Evidência: `autoapi/autoapi.py::ServicoSerializerMixin`,
  `autoapi/autoapi.py::ServicoSerializerMixin.objeto_com_os_dados`,
  `autobase/services.py::ServicoDoModel.sobrescreve`.

### Recusa

- SRV-CTR-013 [implementado] A recusa é `django.core.exceptions.ValidationError`, com um
  dicionário `{campo: mensagem}` quando o erro é de um campo. O CRUD mostra o erro no campo
  (SRV-CTR-017), e a API o devolve com o campo, com resposta 400 (D5). A emenda, que ainda não
  adere ao contrato, achata o erro com `e.messages` e perde o campo
  (`cmj/api/loa/views/emendaloa.py::EmendaLoaViewSet.perform_update`). Evidência:
  `autocrud/autocrud.py::ServicoFormMixin.adicionar_erros`,
  `autoapi/autoapi.py::ServicoSerializerMixin`.

### Auditoria

- SRV-CTR-014 [implementado] Em model com `owner` e `modifier` apontando para o usuário, o
  `salvar` da camada do projeto preenche `owner` na criação e `modifier` em toda gravação, com o
  usuário recebido. Um `owner` vindo do cliente não vale: na alteração, fica o gravado. Na API, o
  serializer ainda mantém os dois só de leitura
  (`cmj/api/serializers.py::CmjSerializerMixin.get_extra_kwargs`). Evidência:
  `cmj/core/services/s_model.py::CmjServicoDoModel`.

### Onde mora

- SRV-CTR-015 [implementado] A base genérica fica num pacote novo, compartilhado pelo `autoapi`
  e pelo `autocrud` (`autobase/`), sem importar nada de `sapl` nem de `cmj`. A camada do
  projeto fica em `cmj/core/services/s_model.py`, herda da base genérica e acrescenta o que é do
  projeto, como a auditoria (SRV-CTR-014). Os geradores a recebem pelo caminho em
  `settings.AUTOBASE["GLOBAL_SERVICE"]`. Evidência: `cmj/settings/drf.py:56-60`,
  `autobase/services.py::ResolvedorDeServico.from_settings`.
- SRV-CTR-016 [implementado] Os métodos do contrato têm nomes em português, como os serviços do
  domínio. Evidência: `autobase/services.py::ServicoDoModel`.

## Requisitos de segurança

Etapa 1, CRUD gerado:

- SRV-CTR-020 [implementado] A listagem mostra só os registros de `visiveis`. Item da
  varredura: 1. Evidência: `autocrud/autocrud.py::CrudBaseMixin.get_queryset`.
- SRV-CTR-021 [implementado] Detalhe, alteração e exclusão de um registro fora de `visiveis`
  respondem 404, como se ele não existisse. Item da varredura: 1. Evidência:
  `autocrud/autocrud.py::CrudBaseMixin`.
- SRV-CTR-022 [implementado] Criação, alteração e exclusão exigem a permissão da rota e o `pode`
  do serviço para a ação e o registro. A recusa do `pode` responde 403 e não grava nada; sem a
  permissão da rota, o `pode` nem é perguntado. Item da varredura: 1. Evidência:
  `autocrud/autocrud.py::CrudBaseMixin`.
- SRV-CTR-023 [implementado] As escolhas de um campo de relação no form vêm de `opcoes`. Um valor
  enviado fora delas é recusado pelo form, e não apenas escondido da tela. Item da varredura: 1.
  Evidência: `autocrud/autocrud.py::ServicoFormMixin.restringir_opcoes`.
- SRV-CTR-024 [implementado] O usuário passado ao serviço é sempre o da requisição, nunca um valor
  vindo dos dados enviados. Item da varredura: 1. Evidência: `autocrud/autocrud.py::CrudBaseMixin`,
  `autocrud/autocrud.py::CrudFormViewMixin`.
- SRV-CTR-025 [implementado] A recusa do `validar` devolve o form com os erros, sem gravar nada.
  Item da varredura: 1. Evidência: `autocrud/autocrud.py::ServicoFormMixin._post_clean`.

Etapa 2, API gerada:

- SRV-CTR-026 [implementado] O `restricts_queryset` reconhece o serviço com `visiveis` ou `pode`
  próprios, além do `get_queryset` próprio e do queryset filtrado. Com isso, o `expand`, a
  resposta condicional e os WebSockets não entregam o conteúdo de um registro que o serviço
  esconde pelo `visiveis` ou cuja leitura recusa pelo `pode`: o aviso de sincronização vai sem o
  registro, e o `expand` entrega só o id. O `expand` pergunta o `pode` da lista ao montar a view
  relacionada e o do detalhe a cada registro. Item da varredura: 5. Evidência:
  `autoapi/autoapi.py::ApiViewSetConstrutor.restricts_queryset`,
  `autoapi/autoapi.py::build_expand_view`, `autoapi/autoapi.py::expand_object_is_visible`.
- SRV-CTR-027 [implementado] A API aplica `validar` na validação do serializer, com resposta 400
  e os campos, e `pode` nas cinco ações, como o CRUD: lista e criação sem registro, depois da
  permissão da rota; detalhe, alteração e exclusão com o registro. A recusa do `pode` responde
  403 e não grava nada; sem a permissão da rota, o `pode` nem é perguntado. As actions próprias
  de um viewset (`@action`) não passam pelo `pode` automaticamente (D7). Item da varredura: 1.
  Evidência: `autoapi/autoapi.py::ServicoViewSetMixin`,
  `autoapi/autoapi.py::ServicoSerializerMixin`.
- SRV-CTR-028 [implementado] O viewset gerado aplica `visiveis` no `get_queryset`, em todos os
  métodos: a lista mostra só os registros visíveis, e detalhe, alteração e exclusão de um
  registro fora deles respondem 404, como no CRUD (SRV-CTR-020 e 021). Item da varredura: 1.
  Evidência: `autoapi/autoapi.py::ServicoViewSetMixin.get_queryset`,
  `autoapi/autoapi.py::ApiViewSetConstrutor.ApiViewSet`.

Regras da etapa 2:

- SRV-CTR-029 [implementado] A gravação pela API passa pelo `salvar` do serviço, no lugar do
  `create` e do `update` do `ModelSerializer`, em todos os models cujo serializer deriva do
  `AutoapiSerializerMixin`, inclusive os sem serviço próprio, pelo serviço nulo. A auditoria
  sai do `CmjSerializerMixin` e fica só no serviço (SRV-CTR-014) (D6). Evidência:
  `autoapi/autoapi.py::ServicoSerializerMixin`, `cmj/api/serializers.py::CmjSerializerMixin`.
- SRV-CTR-030 [implementado] Uma recusa levantada na gravação, pelo serviço ou pelo próprio model
  (`CmjModelMixin.save()` chama `clean()`, `cmj/mixins.py::CmjModelMixin.save`), responde 400 com o
  campo, e não erro do servidor. Antes, o `ValidationError` do Django atravessava o DRF sem
  tratamento (verificado em 2026-11-27 com teste provisório, gravação de `RegiaoMunicipal` que
  recusa). Evidência: `autoapi/autoapi.py::ServicoSerializerMixin.gravar_pelo_servico`.
- SRV-CTR-031 [implementado] O contrato entra no serializer pelo `AutoapiSerializerMixin`, base
  de 213 dos 215 serializers da API. Os que não derivam dele (hoje `core.Bi` e `sigad.Documento`)
  seguem como estão; um model que adere ao contrato com serializer fora dele interrompe a
  montagem da API, com erro de configuração, em vez de ter o contrato ignorado (D8). Evidência:
  `autoapi/autoapi.py::ApiViewSetConstrutor`, `autoapi/autoapi.py::AutoapiSerializerMixin`.

Itens 2, 3, 4, 6 e 7 da varredura: o contrato não serializa campos, não toca arquivos, não executa
comandos e não dispara tarefa cara. A única configuração lida é o caminho do serviço global, e um
caminho inválido interrompe a montagem.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-11-27), no código que a etapa 1 toca.

## Dúvidas

- D1. Forma do contrato (D18 do crud8). Opções:
  - (a) classe base com um conjunto fixo de métodos e implementação padrão em cada um; adesão
    por herança; serviço nulo para model sem serviço;
  - (b) base abstrata (`ABC` com `@abstractmethod`), que obriga cada serviço a implementar todos
    os métodos;
  - (c) serviços livres, como hoje, com `@customize` e `customize_crud` em cada interface.

  Recomendação: (a). Na (b), a maioria dos serviços seria feita de métodos vazios, porque a
  maioria dos models não tem regra. Decisão: (a) (responsável, 2026-11-27).
- D2. Onde mora a base e em que língua ficam os nomes dos métodos. Os geradores são genéricos e não
  importam nada de `sapl` nem de `cmj`, mas precisam do serviço nulo. Opções:
  - (a) base genérica num pacote novo, compartilhado pelo `autoapi` e pelo `autocrud` (por exemplo
    `autobase/`, que depois recebe também a base comum dos registros); uma camada do projeto em
    `cmj/core/services/s_model.py` herda dela e acrescenta a auditoria (SRV-CTR-014); nomes em
    português, como os serviços da LOA;
  - (b) a mesma divisão, com os nomes em inglês, como o código dos geradores;
  - (c) tudo em `cmj/core/services/s_model.py`, e os geradores recebem a base por configuração.

  Recomendação: (a). Decisão: (a) (responsável, 2026-11-27).
- D3. Conjunto, nomes e assinaturas dos métodos (SRV-CTR-006 a 012), o serviço sem estado
  (SRV-CTR-004) e a ligação ao model (SRV-CTR-005). Opções: (a) os sete métodos, com `novo`
  renomeado para `iniciais`; (b) só `visiveis`, `pode`, `validar`, `salvar` e `excluir` agora;
  (c) os sete, sem o parâmetro `criando`. Recomendação: (a). Decisão: (a) (responsável,
  2026-11-27). O responsável perguntou como o `clean` do form e o `validate` do serializer
  chegam ao usuário: tratado na D5.
- D4. Como o `pode` se combina com a permissão do model. Hoje a rota do CRUD exige a permissão do
  model (`autocrud/autocrud.py::CrudBaseMixin.get_permission_required`), e a API, a do
  `SaplModelPermissions`. A emenda vai além: concede a criação ao operador de autor sem
  `add_emendaloa`
  (`cmj/api/loa/views/emendaloa.py::EmendaLoaViewSet.EmendaLoaPermission.has_permission`) e
  restringe a edição por fase. Opções:
  - (a) a rota continua exigindo a permissão do model, e o `pode` só restringe, por ação e por
    registro; padrão: permite. O serviço nunca amplia o acesso. Se um dia for preciso conceder
    além da permissão do model, um método novo com padrão "não concede" estende o contrato sem
    quebrá-lo;
  - (b) o `pode` decide sozinho, com padrão igual à permissão do model; a rota passa a perguntar
    ao serviço. O serviço pode ampliar ou restringir, mas a configuração do que é público
    (`public` do CRUD e regras da API) teria de ir para ele;
  - (c) dois métodos: `concede(usuario, acao)`, que pode liberar a rota sem a permissão do model
    (padrão: não concede), e `pode(usuario, acao, obj)`, que restringe por registro (padrão:
    permite). É o desenho da emenda hoje.

  Recomendação: (a). Decisão: (a) (responsável, 2026-11-27).
- D5. O que o `validar` recebe, quando roda e como o form e o serializer chegam ao usuário.
  Como cada camada recebe o usuário:
  - o serializer tem a requisição no contexto
    (`cmj/api/serializers.py::CmjSerializerMixin.usuario_da_requisicao`), e o DRF converte em 400,
    com os campos, o `ValidationError` do Django levantado dentro do `validate`;
  - o form recebe o usuário da view por `get_form_kwargs`, como os forms da LOA
    (`cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.clean`), e chama o `validar` no `_post_clean`,
    depois de o Django montar a instância com os dados;
  - os geradores juntam um mixin do contrato a qualquer form ou serializer usado (o padrão, o
    achado pelo nome ou o declarado na customização).

  Opções:
  - (a) o `validar` recebe o objeto com os dados aplicados, ainda não salvo, e as relações à
    parte; roda no form e no serializer, para o erro aparecer no campo; e o `salvar` padrão o
    roda de novo, para cobrir task e command, com os geradores mostrando um erro tardio como
    erro de campo;
  - (b) como (a), mas o `salvar` não revalida: quem grava fora de form e serializer chama o
    `validar` antes;
  - (c) o `validar` roda só dentro do `salvar`: form e serializer não o chamam, e os geradores
    convertem o erro da gravação em erro de campo;
  - (d) o `validar` recebe um dicionário com os dados e o objeto atual (nenhum na criação).

  Recomendação: (a). Decisão: (a) (responsável, 2026-11-27).

- D6. Alcance da gravação pela API pelo `salvar` (SRV-CTR-029). Opções:
  - (a) todos os models cujo serializer deriva do `AutoapiSerializerMixin`, inclusive os sem
    serviço próprio, que passam pelo serviço nulo (`CmjServicoDoModel`). É um caminho só
    (SRV-CTR-003). Efeitos: a recusa do model na gravação passa de erro do servidor a 400
    (SRV-CTR-030); a gravação fica numa transação; a auditoria sai do `CmjSerializerMixin` e fica
    só no serviço; a alteração de model com `owner` faz uma consulta a mais;
  - (b) só os models que aderem ao contrato; os demais seguem no `ModelSerializer`, como hoje,
    com um `if` no gerador. Nada muda agora para os 213 models;
  - (c) a API não usa o `salvar`: só o `validar` no `validate`. A orquestração que um serviço
    puser no `salvar` não chega à API.

  Recomendação: (a). Decisão: (a) (responsável, 2026-11-27).
- D7. Onde a API pergunta o `pode` (SRV-CTR-027). Opções:
  - (a) nas cinco ações, como no CRUD: lista e criação na permissão da rota
    (`check_permissions`), e detalhe, alteração e exclusão na permissão do registro
    (`check_object_permissions`);
  - (b) só em PUT, PATCH e DELETE, como a SRV-CTR-027 diz hoje.

  Em ambas, as actions próprias de um viewset (`@action`) não passam pelo `pode`
  automaticamente: elas não são uma das cinco ações do contrato e decidem a própria
  permissão. Recomendação: (a). Decisão: (a) (responsável, 2026-11-27).
- D8. Serializer que não deriva do `AutoapiSerializerMixin` (SRV-CTR-031): hoje o de `core.Bi`
  (`ModelSerializer` puro) e o `DocumentoSerializer`, que tem `create` e `update` próprios.
  Opções:
  - (a) o contrato vale para quem deriva do `AutoapiSerializerMixin`; um model que adere ao
    contrato com serializer fora dele interrompe a montagem da API, com erro de configuração;
  - (b) o gerador junta por cima um mixin só de validação; a gravação desses dois fica como
    está;
  - (c) os dois passam a derivar do `AutoapiSerializerMixin` nesta etapa.

  Recomendação: (a). Decisão: (a) (responsável, 2026-11-27).

## Fora do escopo

- A adesão dos serviços da LOA ao contrato e o fim do `@customize` da emenda: quando o model for
  migrado.
- O conteúdo do form padrão do CRUD (layout do `layouts.yaml`) e os templates.
- A base comum dos registros do `autoapi` e do `autocrud`.
