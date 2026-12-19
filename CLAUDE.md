# PortalCMJ

Portal legislativo da Câmara Municipal de Jataí-GO. Monolito Django 5.2 (Python 3.12) com
PostgreSQL 18 + pgvector, SAPL modificado (`sapl/`), apps próprios (`cmj/`), API REST gerada
automaticamente (`autoapi/`) e três frontends Vue (`_frontend/`).
Serviços: Redis (cache, broker, Channels), Solr 9.5 (Haystack), Celery + beat, Daphne (WebSocket).

CI (`.github/workflows/ci.yml`, GitHub Actions, em push e PR para o `master`): `specs_check` e
testes do v8 e do v2018 (`npm test`); no push, também a tag de versão
(`docs/specs/infra/versionamento.md`). Não roda pytest, lint nem build: o resto da validação é
local.

## Comandos

Rode Python no host, com o virtualenv do projeto ativo. Ele alcança os serviços do compose pelas
portas publicadas. Docker exige `sudo`.

```bash
# Ambiente completo: serviços, backend e os três frontends em modo dev
sudo docker compose -f docker/docker-compose-dev.yaml up --build -d

# Django
python manage.py check
python manage.py makemigrations --check --dry-run   # sempre antes de criar migration
python manage.py makemigrations <app_label>
python manage.py migrate                            # em dev não roda ao subir o container
python manage.py runserver 0.0.0.0:9098             # backend no host (porta do launch.json)
python manage.py specs_check                        # consistência das specs com testes e código
python cmj/core/services/s_specs_ler.py <arquivo|ID>...  # regras das specs que valem para o arquivo, ou a regra do ID (sem Django)
python manage.py testes_alcance                     # até onde testar: os comandos de teste da tarefa, pelo diff

# Testes (config em pyproject.toml: --no-migrations --reuse-db)
python -m pytest caminho/do/teste.py
python -m pytest caminho/do/teste.py::test_nome
python -m pytest caminho --create-db                # se mudou model e a última execução foi interrompida
python -m pytest caminho -n auto                    # em paralelo (pytest-xdist)
python -m pytest -m "not slow"
PERFIL_DE_IMPLANTACAO=publico python -m pytest cmj/core/tests/test_perfil_publico.py  # sem o arq
# fumaça do perfil isolado: as variáveis que ele exige estão em docs/backend/convencoes.md

# Formatação Python: só nos arquivos alterados
python -m black <arquivos>
python -m isort --profile black <arquivos>

# Frontend (o compose já mantém os dev servers no ar; v8 e v2018 têm testes automatizados)
cd _frontend/v6    && npm run dev | build | lint | format
cd _frontend/v8    && npm run dev | build | lint | format | test
cd _frontend/v2018 && npm run serve | build | lint | test
```

`npm run lint` altera arquivos nos três frontends (autofix).
`uupdev.sh`, `rdev.sh` e `ddev.sh` são locais e ignorados pelo git: não dependa deles.

| Serviço | Porta no host |
| --- | --- |
| Backend no container `cmj` | 9099 → 9000 |
| Vite (v6) / Vite (v8) / Webpack (v2018) | 5173 / 5174 / 8080 |
| PostgreSQL | 5433 |
| Redis / Solr (só em 127.0.0.1) | 6379 / 8983 |
| Prometheus / Grafana (só em 127.0.0.1) | 9090 / 3000 |

Produção simulada (imagem da produção, isolada do dev, só localhost, com a mídia do dev):
`sudo docker/prodsim/up.sh` (aceita `--green` e `--no-build`), `smoke.sh`, `midia.sh`,
`db-from-dev.sh` e `down.sh`. Portal em `https://localhost:8443`, Grafana em 3001 e Prometheus em
9091. Detalhes, e o deploy blue/green da produção (`docker/deploy.sh`), em
`docs/backend/monitoramento.md`.

Servidor do arq (perfil `isolado`, na rede interna, build por `git clone`): `sudo docker/arq/up.sh`
(aceita `--no-build`) e `down.sh`, com os valores do servidor em `docker/arq/compose.env`, que o
primeiro `up.sh` cria do exemplo (`docs/specs/infra/servidor-arq.md`).

## Até onde testar

Antes de rodar teste, rode `python manage.py testes_alcance`: ele lê o diff do branch e as specs e
imprime os comandos de cada degrau, com o motivo de cada alvo (`docs/specs/infra/testes.md`).

| Degrau | Quando | Repetição |
| --- | --- | --- |
| 0. Estático: `check`, migrations, `specs_check`, black e isort | sempre | livre |
| 1. Foco: o teste da regra em mãos | durante a edição | livre; é o único que se repete |
| 2. Regras tocadas: o que o comando lista | no fim de cada parte, antes do commit | uma vez |
| 3. Largo: a suíte de referência | só com gatilho no diff ou a pedido | uma vez por branch, antes do squash, em segundo plano |

- O que o comando não lista não roda. Se falta um teste, corrija a ligação na spec (evidência da
  regra, `Código principal:` ou `Testes:`) em vez de rodar por fora.
- Os degraus 2 e 3 não são laço de edição: depois de uma falha, corrija com o degrau 1 e rode de
  novo só o que falhou.
- Falha do degrau 3 cujo rastro não passa por arquivo do diff não é investigada: anote o teste e
  avise.
- Merge do `master` no branch não reabre degraus: só o degrau 2 dos arquivos com conflito
  resolvido à mão.
- Guarde a saída inteira num arquivo e leia uma vez: sem `-q` a mais (o `addopts` já tem um) e sem
  cortar com `tail`.
- Em sessão de ajustes pedidos um a um, os degraus 2 e 3 ficam para o fim.
- A suíte inteira do projeto não roda: os testes antigos, fora das specs, têm falhas conhecidas.

## Mapa do projeto

| Caminho | Conteúdo |
| --- | --- |
| `cmj/settings/` | Settings por tema; `project.py` agrega, `apps.py` tem `SAPL_APPS` e `CMJ_APPS`, `perfil.py` escolhe o que vale no servidor |
| `cmj/urls.py` | `ROOT_URLCONF` (`sapl/urls.py` não é usado). Com a troca de portal, as rotas saem de `cmj/v8/urls_raiz.py`, que inclui este. O perfil `isolado` tem as suas, em `cmj/urls_isolado.py`, uma lista explícita |
| `cmj/mixins.py`, `cmj/utils/` | Mixins de models e views, relatórios (`utils_report.py`), PDF, IA (`genia`) |
| `cmj/middleware/` | Middlewares próprios, entre eles o `EndpointRestrictionMiddleware` |
| `cmj/core` | `User`, auditoria, áreas de trabalho, OCR, rotas `/v6/` e `/app/` |
| `cmj/sigad` | CMS em uso no portal; `PathView` captura as URLs não tratadas |
| `cmj/cms` | CMS que vai substituir o sigad como fonte das páginas do v8: modelo, migrador, despachante, trilhas |
| `cmj/arq`, `cmj/diarios` | Arquivo documental, diários oficiais |
| `cmj/draft` | Draft, a oficina de PDFs. O viewset está em `cmj/api/views_draft.py`, e a tela, no v6, em `modules/draft`. O arq importa o Draft, nunca o contrário |
| `cmj/loa` | LOA e emendas; `models/m_*`, `views/v_*`, `services/s_*` |
| `cmj/painelset` | Painéis e cronômetros de sessão, em tempo real |
| `cmj/search` | Busca, embeddings e chat RAG |
| `cmj/transferegov` | Réplica local dos dados abertos do Transferegov, com telas no v8 |
| `cmj/zoneamento` | Zonas urbanas da Lei 3.068/2010: texto vigente, desenho de cada uma e o mapa no v8 |
| `cmj/agenda`, `cerimonial`, `ouvidoria`, `videos`, `dashboard` | Módulos do portal |
| `cmj/v8` | Lado Django do v8: rotas `^v8/` (`urls.py`), páginas nos caminhos do portal (`urls_raiz.py`), troca de portal (`middleware.py`), adaptador do CRUD gerado (`autocrud.py`), views, tags e `services/s_*`; sem models |
| `cmj/api/` | `views_<app>.py`, `loa/`, serializers e filtros da API (`urls.py` está vazio) |
| `cmj/globalrules`, `sapl/rules` | Grupos e permissões (`map_rules.py`) |
| `sapl/crud/base.py` | `Crud`, `CrudAux`, `MasterDetailCrud` |
| `sapl/materia`, `sessao`, `norma`, `parlamentares`, `comissoes`, `protocoloadm`, `compilacao`, `audiencia`, `painel`, `base`, `redireciona_urls` | Núcleo legislativo |
| `sapl/api/urls.py` | Rotas `/api/` de SAPL **e** CMJ, schema e autenticação |
| `autoapi/` | Geração de ViewSets, serializers e filtros por model |
| `autobase/` | Base comum dos geradores: contrato do serviço do model (`ServicoDoModel`) e resolução de classes configuradas |
| `autocrud/` | Geração de CRUD por model, só para o v8 (views, rotas por app, forms e filterset do layout version 3, valores das telas) |
| `_templates/v2018/<app_label>/` | Templates Django e `layouts.yaml` (a maioria do HTML) |
| `_templates/v8/yamls/<app_label>/` | Layout version 3 do CRUD gerado: um arquivo por model, `<model_name>_layout.yaml` |
| `_templates/v8/v8/autocrud/` | Telas do CRUD gerado no v8; parciais em `_templates/v8/v8/partials/autocrud/` |
| `_templates/v6/` | Shell do v6 (`base_v6.html`) e do painel (`painelset/app_vue_painel.html`) |
| `_templates/v8/` | `base_v8.html` na raiz; em `v8/`, layouts, shell, parciais e páginas (cms, transferegov, zoneamento, demonstração, design system) |
| `_templates/vs/` | Só entra com `TEMPLATE_MODE=vs` |
| `_frontend/v6/` | Vue 3, Vite, Pinia, Bootstrap 5, bootstrap-vue-next |
| `_frontend/v8/` | Vue 3, Vite 8, Pinia, Reka UI, Tailwind v4; híbrido com o Django, por ilhas e zonas SPA |
| `_frontend/v2018/` | Vue 2, Vue CLI/Webpack, Vuex, BootstrapVue |
| `docker/` | Compose, Dockerfiles, `start*.sh`, nginx, `gunicorn.conf.py`, `deploy.sh`, `prodsim/`, `arq/`, Prometheus e Grafana |
| `solr/` | Configsets `cmj_configset` e `arq_configset` |

Fora de uso: `cmj/legacy_cep`, `cmj/checklist` e `sapl/lexml` não estão em `INSTALLED_APPS`, e
`_templates/v2018/zolds/` não é referenciado. `sapl/relatorios` também não está em
`INSTALLED_APPS`, mas suas URLs e templates são usados.

## Convenções do backend

- **Telas CRUD**: use `sapl.crud.base`. `Crud.build(Model, "help")`, `CrudAux.build(...)` para
  tabelas auxiliares (exige `base.view_tabelas_auxiliares`), `MasterDetailCrud` para pai-filho.
  CRUD do legado que ganha o CRUD gerado do v8: os dois convivem. A rota do legado continua no
  `urls.py` do app, com um comentário acima que começa por `# CRUD GERADO NO V8: <app>.<Model>.`
  (exemplo em `cmj/core/urls.py`); a nova entra no `cmj/v8/urls_raiz.py`, sob `^admin/<app_label>/`,
  e só responde com a troca de portal (`docs/specs/crud/telas-v8.md`; o admin do Django fica em
  `/django-admin/`); e o link do menu do v2018 leva ao v8 com `request.v8_portal` e ao legado sem
  ele, marcado por um `{% comment %}` com o mesmo começo. A tela de tabelas auxiliares
  (`cmj_sistema.html`) aponta só para o legado.
- **Formulários de CRUD**: os campos vêm de `_templates/v2018/<app_label>/layouts.yaml`. Model novo
  em CRUD precisa de entrada nesse arquivo. O CRUD gerado (`autocrud`) usa a version 3, em
  `_templates/v8/yamls/<app_label>/<model_name>_layout.yaml`, um arquivo por model
  (`docs/specs/crud/layout.md`), e tem layout padrão para model sem arquivo.
- **URLs**: `app_name = AppConfig.name`, logo o namespace é `sapl.materia` ou `cmj.loa`. Use
  `re_path` e registre o módulo em `cmj/urls.py`, antes de `cmj.sigad.urls`.
- **Apps**: `AppConfig` com `name` (`cmj.x`) e `label` (`x`); registre em `SAPL_APPS` ou `CMJ_APPS`.
  Exceção: `cmj.api` tem o label `cmj_api`, porque `api` é do `sapl.api`.
- **Models**: `CmjModelMixin` dá `created`/`modified` e chama `clean()` no `save()`.
  `CmjAuditoriaModelMixin` acrescenta `owner`/`modifier`. Unicidade que conta o campo vazio como
  valor: `UniqueConstraint(..., nulls_distinct=False)` no `Meta.constraints`, que o banco garante,
  e não `unique_together` com o `CmjCleanMixin`, que ainda faz isso só pelo `Contato`
  (`docs/specs/core/unicidade.md`).
- **Busca no banco**: `CmjSearchMixin` preenche `search` a partir de `fields_search`, que aceita
  campo, `rel__campo`, relação múltipla (refeita quando ela muda) ou método `hook_*`. Busca Solr é
  outro mecanismo, descrito abaixo. A busca textual padrão no `search` é a `BuscaTextual`
  (`cmj/mixins.py`): palavras sem acento, todas exigidas, servidas por um índice
  `GinIndex(OpClass(Upper("search"), name="gin_trgm_ops"))` no `Meta` do model. A LOA ainda usa
  o padrão antigo (`unaccent`; `EmendaLoa` e `RegistroAjusteLoa` com índice sem uso, `Despesa` e
  `Empenho` sem índice) até ser migrada (`docs/specs/core/trecho.md`).
- **Permissões**: radicais `RP_LIST`, `RP_DETAIL`, `RP_ADD`, `RP_CHANGE`, `RP_DELETE`. Grupos em
  `cmj/globalrules/map_rules.py` ou `sapl/rules/map_rules.py`, aplicados no `post_migrate`.
  CRUD público usa `public = [RP_LIST, RP_DETAIL]`. O terceiro elemento da regra no `map_rules`
  torna o model público na API e no WebSocket, sem depender do `public` do CRUD: os dois têm de
  concordar.
- **API** (`docs/specs/api/`):
  - `ApiViewSetConstrutor.build_class` gera `/api/<app_label>/<model>/` para os apps ou models
    informados. Personalize com `@customize(Model)` em `cmj/api/views_<app>.py`,
    `cmj/api/loa/views/` ou `sapl/api/views_<app>.py`. Módulo novo entra em `import_modules` de
    `cmj/api/views.py` ou de `sapl/api/views.py`.
  - Os módulos de serializers e de filtersets não importam `sapl.api.views`. Interrompem a
    inicialização: módulo configurado que não importa ou que é lido pela metade, e classe achada
    pelo nome com `Meta.model` de outro app.
  - Serializers herdam `CmjSerializerMixin`. Campo que não pode sair para todos é retirado na
    classe do serializer (`get_fields`), não no viewset: `expand` e as actions usam a classe, e
    filtro e ordenação gerados só valem para campo que o serializer entrega ao usuário.
  - O `CmjSerializerMixin` já aplica a todas as rotas: num model com o par `ip` e `user` (quem fez
    o registro), os dois só saem para superusuário, assim como as chaves de armazenamento dentro
    de `metadata` (`s3_aws`, `s3_cmj`, `locaweb`); as demais relações com o model de usuário só
    saem para quem tem `list_` do model; `owner` e `modifier` são preenchidos pelo servidor nas
    gravações, sem aceitar valor do cliente.
  - A visibilidade dos registros de um model fica no `get_queryset` do viewset, com a regra numa
    classe de serviço do app (exemplo: `sapl/compilacao/services/s_visibilidade.py`); o `expand`
    e as actions de arquivo consultam esse ponto, e o canal de sincronização por WebSocket manda
    o aviso desses models sem o conteúdo do registro.
  - `get_all=true` só devolve a lista inteira até `API_GET_ALL_MAX_ITEMS` (2.000) para quem não
    tem `list_` do model: tela pública que use `get_all` precisa filtrar por um registro pai.
    `expand` aceita até 8 caminhos por requisição; acima disso a resposta é 400.
  - O model de usuário e o registro de auditoria não têm rota (`core/user`, `core/auditlog`):
    contas, senhas, grupos e permissões ficam nas telas de usuário, e a auditoria, na tela de
    pesquisa. A auditoria não guarda o campo `password` (`AuditoriaService`).
- **Celery**: toda task nova declara `queue=`: `cq_arq`, `cq_core`, `cq_videos`, `cq_base`,
  `cq_painelset`, `cq_cms` ou `cq_ia`. A fila padrão, `celery`, só recebe a task do
  `celery_haystack`. Fila nova exige alterar os `docker/start*.sh`. Código que roda ao carregar o
  Django (`ready()`) não faz `inspect` nem `ping` no processo principal de um worker: isso deixa
  um só filho do pool recebendo tarefas (`docs/specs/infra/celery.md`).
- **Solr**: índices só em `cmj/search/search_indexes.py` e `cmj/arq/search_indexes.py`. Model novo
  entra também em `MODELS_SOLR_DEFAULT` de `cmj/haystack.py`; o do arq, em `models_no_solr` do
  catálogo de `cmj/settings/perfil.py`.
- **WebSocket**: `consumers.py` e `routing.py` em `core`, `painelset` e `search`, somados em `cmj/asgi.py`.
- **Camadas**: no legado, a lógica fica em views, models, forms e signals; não a mova sem pedido.
  Funcionalidade nova concentra a regra de negócio em `<app>/services/s_*.py`, no app mais
  adequado, e views, API, forms e frontend fazem só o essencial. Regra de um model vai no serviço
  dele (`Model.service`, `docs/specs/servico/contrato.md`), que a API gerada e o CRUD gerado
  aplicam sem customização. Detalhes na skill `spec-nova`.
- **Classes e padrões de projeto**: código Python novo ou refatorado não cria funções soltas nos
  módulos, nem closures que montam classes dentro de métodos. Planeje antes e organize em classes
  com o padrão consagrado que melhor encaixa no problema, entre todos os catalogados (GoF, padrões
  de arquitetura e de domínio); Registry, Builder, Strategy, Template Method, Decorator, Null
  Object, Repository e Value Object são exemplos, não a lista permitida. Cada classe tem uma
  responsabilidade, e o desenho proposto diz o padrão de cada uma. Desacople: a classe recebe as
  colaboradoras de que depende no construtor (injeção de dependência), e quem lê settings, arquivo
  ou banco é uma peça própria e trocável; um `from_settings()` monta a configuração padrão.
  Exceções: o que o Django ou o pytest exigem como função (teste, fixture, template tag, filtro,
  migration). Não refatore o legado sem pedido.
- **Testes**: os testes Python de cada app ficam na pasta `tests/` dele (`<app>/tests/test_*.py`),
  nunca soltos no app nem num `tests.py`. Pasta `tests/` nova leva `__init__.py`.
- **Ambiente**: leia variáveis com `config` de `cmj/settings/zenv.py`. Chave ou endereço de serviço
  de fora do servidor, com `PERFIL.saidas_externas.chave`; command que fala com um deles herda de
  `ComandoDeSaidaExterna` (`docs/specs/infra/perfis.md`).
- **Estilo Python**: black (padrão, sem config no repo) e isort com `--profile black`.

## Convenções do frontend

O **v8** recebe o código novo: é a arquitetura híbrida que vai substituir o v6 e o v2018. Leia
`docs/frontend/v8.md` antes de mexer nele. O v6 e o v2018 ficam em manutenção até serem extintos:
não ganham módulo nem entrada novos, e o v2018 não migra para Vue 3 nem Pinia. Funcionalidade nova
que complementa uma tela do v6 ou do v2018 pode ser feita nela quando for urgente e a migração não
couber no prazo.

| | v6 | v2018 |
| --- | --- | --- |
| Rota Django | `/v6/<slug>` → `base_v6.html` | `/app/<slug>` → `app_vue_v2018.html` |
| Integração | `django_vite` | `webpack_loader` |
| Alias | `~@/` | `@/` |
| Componente | `<script setup>` | Options API |
| Estado | `useSyncStore`, `useAuthStore`, `useMessageStore` | Vuex |
| EventBus | `inject('EventBus')` | `import { EventBus } from '@/event-bus'` |
| HTTP | `Resources.Utils.fetch({ app, model, id })` | `Resources.Utils.getModel(app, model, id)` |

- **v8**: o Django renderiza a página e o Vue entra em ilhas (`{% v8_island %}`) e zonas SPA, com
  um único app montado em `#cmj-v8-app`. O HTML do Django não é compilado como template Vue. Usa o
  alias `~@/` e `<script setup>`. Drawers, modals e toasts vêm de `~@/overlays/`, e toda
  requisição passa por `~@/http/client`. Não tem Bootstrap, jQuery nem axios. As rotas ficam em
  `cmj/v8/urls.py`, sob `^v8/`, e tudo o que o v8 cria responde em `/v8/...`. A exceção são as
  páginas migradas: com a troca de portal (cookie `v8_portal`, que só o superusuário e os
  grupos "Testadores do V8" e "Zoneamento - Gestão" emitem), elas respondem nos caminhos do portal,
  por `cmj/v8/urls_raiz.py` (`docs/specs/v8/portal.md`). Assim já respondem as telas do cms, do transferegov, do zoneamento e do
  CRUD gerado, além da demonstração e do design system (`/v8/ds/`, com temas nomeados e componentes base
  sobre o Reka UI).
- Componente **novo** no v6 e no v8 segue a ordem de seções em `<script setup>`: `// 1. Imports`,
  `// 2. Composables`, `// 3. Props & Emits`, `// 4. State & Refs`, `// 5. Computed Properties`,
  `// 6. Watchers`, `// 7. Events & Lifecycle Hooks`, `// 8. Functions`. Não reordene os existentes.
- No v6 e no v2018, `_` (lodash) e `$` são globais injetados. No v8 só `_`: não há jQuery nem
  Bootstrap. No v6 a injeção não cobre `src/routers/`.
- Cache sincronizado: `data_cache?.<app>_<model>?.[id]`, preenchido por `fetchSync`.
- No v2018 só `store__sync` tem namespace. `store__auth`, `store__message` e `store__online` são
  globais: use `mapGetters` e `mapActions(['sendMessage'])`.
- Remova listeners do EventBus ao desmontar o componente.

## Armadilhas do legado

- **Ordem das URLs importa**: quase tudo é incluído com prefixo vazio e `cmj.sigad.urls` é o
  catch-all final. `APPEND_SLASH = False`: a barra final precisa bater com o padrão.
- **`_templates/v8` é consultado antes de `_templates/v2018`**: um arquivo como `base.html` ou
  `404.html` na raiz dele encobre o do portal. Template do v8 vai em `_templates/v8/v8/` (só o
  `base_v8.html` fica na raiz); os layouts do CRUD gerado, em `_templates/v8/yamls/`, que nenhuma
  outra pasta tem.
- **Signals globais** escutam todos os models: auditoria (`post_save` e `post_delete`), rede
  social, extração de arquivos assinados (não no save parcial sem arquivo nem `metadata`),
  sincronização por WebSocket, invalidação de caches e a sanitização de todo `TextField` dos apps
  do projeto no `pre_save` (`sapl/sanitize.py`).
  `QuerySet.update()` e `bulk_*` não disparam signals nem atualizam `search`.
- **Testes sem banco falham**: a fixture autouse de `conftest.py` acessa o banco, e teste sem
  `django_db` termina com `Database access not allowed`.
- **Views SQL não existem nos testes**: `--no-migrations` ignora `RunSQL`, o que afeta os models
  `managed = False` em `sapl/materia/models.py` e `cmj/loa/models/m_financeiro_orcamento.py`.
- **Banco de teste**: o `conftest.py` o apaga no fim de toda execução, apesar do `--reuse-db`. Só a
  execução interrompida o deixa para trás, e a seguinte o reaproveita: se um model mudou, use
  `--create-db`. Ele é por checkout: `test_cmj` no principal e `test_cmj_<nome>` em cada worktree de
  `cmj.worktrees/<nome>` (`DATABASE_TEST_NAME` sobrescreve). Fora do perfil `completo`, o nome ganha o do perfil
  (`test_cmj__publico`).
- **Testes ignorados**: veja `collect_ignore_glob` em `conftest.py`.
- **Cache em DEBUG é `DummyCache`**: locks com `cache.add` sempre passam e nada fica em cache.
- **Host x container**: fora do container, alguns fluxos executam a função da task de forma
  síncrona em vez de enfileirar (`FOLDER_DEBUG_CONTAINER`).
- **`dev-webpack-stats.json` velho** faz o Django apontar para o Webpack em :8080 mesmo com ele
  desligado. Com o dev server parado, remova esse arquivo.
- **`DJANGO_VITE_DEV_MODE` vale para v6 e v8 juntos, e só com `DEBUG`**: ligada, o Django aponta
  para os dev servers em 5173 e 5174; desligada, lê os `dist/`, e mudança em `src/` só aparece após
  build.
- **`dist/` é versionado** nos três frontends e vai para a imagem de produção. O branch de uma
  tarefa completa inclui o rebuild dos três frontends (`npm run build`; o `prebuild` incrementa a
  versão) e entra no `master` num commit só (squash): cada push no `master` gera uma tag de versão
  (`docs/specs/infra/versionamento.md`), e a versão tem de trazer o código e o `dist/` dele juntos.
- **`package-lock.json` é versionado** nos três frontends, e o CI instala o v8 e o v2018 com
  `npm ci` (o v6 não passa pelo CI). O rebuild regenera o lock. Commit que muda um `package.json`
  leva o lock junto.
- **`.npmrc` com `min-release-age=7`** nos três frontends: o npm recusa versão publicada há menos
  de 7 dias. `rm package-lock.json && npm install` não atualiza o que já está em `node_modules`;
  para renovar versões use `npm update`.
- **Produção roda `migrate` ao subir** (`docker/start.sh`), com containers blue e green.
  Prefira migrations compatíveis com a versão ainda em execução.
- **IP do cliente**: a aplicação lê `X-Real-IP`. O nginx do container o define nos três blocos de
  proxy (telas, API e WebSocket) e só aceita o valor do proxy da frente em conexão local ou
  privada (`real_ip_header`). Não redefina o cabeçalho num bloco só.
- **Settings ignoradas**: `USE_SOLR` e `SOLR_COLLECTION` são fixas em `project.py`. O `SOLR_URL` vem
  do ambiente, com o padrão de `cmjsolr` (no host, com `DEBUG`, `localhost`).
- **`requirements/dev-requirements.txt`** fixa versões de `pandas` diferentes de `requirements.txt`.

## O que não fazer

- Não edite migrations já commitadas nem escreva migration à mão. Gere com `makemigrations`; para
  dados ou SQL, parta de `makemigrations --empty <app_label>`.
- Se o `--dry-run` mostrar mudanças alheias à tarefa, avise em vez de incluí-las.
- Não leia nem commite `.env`, `security.json`, `*.pfx` ou credenciais.
- Não use `DATABASE_URL_PRD` nem suba `docker/docker-compose.yaml` sem pedido explícito.
- Não execute sem pedido: `restore_cmj_dev.sh` e `docker/restore-db.sh` (apagam o banco),
  `s3_restore`.
- Não rode `npm run build` nem commite `dist/` sem pedido.
- Não escreva teste nem script que comunique com API externa (Telegram, YouTube, S3 pelo `boto3`,
  `google.genai`), nem com chave vazia: troque o cliente por mock. O `conftest.py` troca o envio
  da rede social por um que não faz nada (`_rede_social_nao_envia_nos_testes`) e barra, em todo
  `pytest`, a conexão por socket Python a destino que não seja local, de rede privada ou host das
  settings (banco, Redis, Solr) (`vigia_de_rede`): o teste que tenta é reprovado, mesmo que o
  código engula o erro. A única exceção é o teste de contrato com a API do Transferegov, que só
  roda com `-m transferegov_api_real` (`docs/specs/transferegov/coleta.md`). Na fumaça do perfil
  `isolado`, nem a rede privada passa. Script fora do `pytest` não tem essa proteção.
- Não edite `collected_static/`, `__notebooks_private/`, `cmj/legacy_cep/`.
- Não reformate arquivos inteiros fora do escopo da tarefa.

## Documentação

Leitura das specs: não abra a spec inteira para trabalhar. Antes de alterar um arquivo,
`python cmj/core/services/s_specs_ler.py <arquivos>` imprime só as regras que o citam; para um ID
citado, passe o ID; para procurar por assunto, `--busca "palavras"`. A spec inteira só é aberta por
quem vai escrevê-la ou alterá-la.

Specs em `docs/specs/`. Leia `docs/specs/README.md` (cabeçalho, marcadores, IDs, ligação com os
testes, `specs_check`, varredura de segurança, publicação) antes de criar ou alterar uma spec.
Skills: `spec-legado` para comportamento existente, `spec-nova` para funcionalidade nova. Tutorial
(`docs/tutorials/README.md`) explica e não define regra: as regras ficam nas specs; para
implementar no v8, use `docs/frontend/v8.md` e as specs, não o tutorial de `frontend/v8`.

Guias:

- `docs/backend/convencoes.md`: exemplos de CRUD, mixins, URLs, API, permissões, Celery, Solr,
  testes e novo app.
- `docs/backend/monitoramento.md`: Prometheus, Grafana e exporters, métricas em modo
  multiprocess, endpoints de operação, deploy e produção simulada. Antes de mexer em `docker/`, no
  `/metrics` ou no `EndpointRestrictionMiddleware`.
- `docs/frontend/v8.md`: modo de tela, layouts e blocks, tags e atributos do Django, composables,
  CSS e testes. Antes de mexer em `_frontend/v8`, `_templates/v8` ou `cmj/v8`.
- `docs/frontend/v6.md` e `docs/frontend/v2018.md`: stores, `Resources.Utils`, rotas, padrões e
  testes.
- `docs/commands/ocrmypdf_command.md`: command `ocrmypdf`.
- `docs/tutorials/rag/README.md`: índice do chat RAG (`01` a `08`). Antes de mexer em `cmj/search`.

Specs de infraestrutura, plataforma e geradores, em `docs/specs/` (as regras da parte que
for alterar saem pelo `specs_ler`):

- `infra/endpoints-operacao.md`: quem alcança `/metrics`, `/health/`, `/ready/`, `/version/` e
  `/nginx_status`.
- `infra/arq-rede-interna.md`: rotas do arq e da auditoria que o nginx só entrega às faixas de
  `ARQ_REDE_INTERNA`, arq fora do admin do Django, exclusão de usuário que só conta os registros dele
  e Google Analytics só para anônimo. Antes de criar rota que mostre dado do arq, mexer na exclusão
  de usuário ou nos `location` do `cmj_docker.conf`.
- `infra/celery.md`: nós, filas e processos do Celery na produção e no dev, nomes do exporter,
  `ready()` no worker, alerta de fila parada, nós religados no deploy e as variáveis da subida do
  container (`CELERY_NOS`, `CELERY_BEAT`, `GUNICORN_WORKERS`, `ESPERA_DO_BANCO_URL`, `SOLR_URL`), que
  sem valor dão a subida da produção. Antes de mexer nos `docker/start*.sh` ou criar fila.
- `infra/perfis.md`: perfis de implantação (`PERFIL_DE_IMPLANTACAO`: `completo`, `publico`,
  `isolado`), o que cada um entrega na carga e módulo opcional. As listas das settings, do
  `cmj/celery.py` e do `cmj/asgi.py` seguem inteiras, e o perfil entrega o recorte. O arq é módulo
  opcional: código comum não importa `cmj.arq`, percorre `settings.MODULOS_ATIVOS` (nos templates,
  `modulos.arq`), e o que é dele fica em módulo próprio, citado no catálogo; teste que o importa fica em
  `cmj/arq/tests`. O `cmj/core/tests/test_arquitetura_modulos.py` reprova o contrário. O `isolado` só
  responde nas rotas de `cmj/urls_isolado.py`, exige `BASE_URL`, `ALLOWED_HOSTS` e `SECRET_KEY` no
  ambiente e não procura serviço externo algum, mesmo com as chaves no ambiente. As contas dele são
  criadas e habilitadas por `conta_habilitar`, que só roda nele. A fumaça dele
  (`cmj/arq/tests/test_fumaca_isolado.py`) só aceita três tarefas na fila e rede só com o próprio
  servidor. Marcadores: `perfil_isolado` (só roda nele) e `portal` (teste de tela ou rota que ele não
  tem). Antes de mexer em
  `cmj/settings/perfil.py`, de usar algo do arq fora dele, de renomear middleware, backend de login ou
  rota de WebSocket, ou de mudar o padrão de uma rota de login, usuários, auditoria ou `/v6/`.
- `infra/solr.md`: subida do Solr no container: formato e senha do `SOLR_URL` (que não vai em linha
  de comando nem no log), `security.json` no ZooKeeper embutido e a subida que para quando ele não é
  gravado. Antes de mexer no `docker/solr_cli.py` ou no `docker/wait-for-solr.sh`.
- `infra/gunicorn.md`: rotas montadas e `gc.freeze()` no mestre antes dos forks; por que o código
  importado pelas rotas não consulta o banco. Antes de mexer em `docker/gunicorn.conf.py` ou criar
  formulário com escolhas vindas do banco.
- `infra/erros-500.md`: página 500 independente (renderizada sem `request`), com o código do erro
  que leva às linhas de log, id da requisição em todo log e contagem das respostas no primeiro
  middleware, que o alerta de 5xx lê. Antes de mexer no `500.html`, no `LOGGING`, na ordem dos
  middlewares ou no alerta de 5xx.
- `infra/servidor-arq.md`: servidor do arq: compose do perfil `isolado` numa cor só
  (`docker/docker-compose-arq.yaml`), scripts de `docker/arq/`, front com certificado autoassinado e
  o IP que o acesso do próprio servidor leva. Antes de mexer em `docker/arq/` ou nesse compose.
- `infra/testes.md`: até onde testar. Degraus, alcance calculado pelo diff e pelo grafo das specs
  (`testes_alcance`), gatilhos do degrau largo e sentinelas (`cmj/core/services/testes_alcance.toml`)
  e a opção `--spec-id` do pytest. Antes de mexer no `conftest.py` da raiz, de criar gatilho ou de
  escrever teste que varre o código inteiro (ele entra na lista de sentinelas).
- `infra/specs-ler.md`: comando `specs_ler`, que imprime só as regras por arquivo, ID, spec ou
  texto. Antes de mexer em `s_specs_ler.py` ou no formato de regra e dúvida das specs.
- `infra/versionamento.md`: versão do backend (`vAAAA.MM.N`, `PORTALCMJ_VERSION`, tag do CI) e dos
  frontends (`<frontend>.AAAA.MM.N`, pelo `prebuild`, no service worker).
- `api/login.md`: login pela API (`/api/auth/session`, `/api/auth/token`) e CSRF, limite de
  tentativas de toda entrada por senha (`LimiteDeLogin`), inclusive a do admin do Django
  (`AdminDoPortal`), e quem vê e renova o token de uma conta (`TokenDaApi`). Antes de criar outra
  entrada por senha.
- `api/` (as outras seis): `gerador.md` (registro, `@customize`, rotas, `Last-Modified`),
  `acesso.md` (permissões, anônimo, visibilidade), `serializacao.md` (campos, `expand`, `include`,
  `exclude`), `filtros.md`, `paginacao-custo.md` (`get_all`, medições, uso nos frontends) e
  `arquivos.md` (`ResponseFileMixin`, renderers). Todas antes de expor um model novo na API.
- `servico/contrato.md`: contrato do serviço do model (`Model.service`), serviço nulo, camada do
  projeto (`cmj/core/services/s_model.py`). Antes de criar o serviço de um model ou mexer em
  `autobase` e `autocrud`.
- `crud/gerador.md` (registro e `customize_crud`), `crud/layout.md` (layout version 3) e
  `crud/telas-v8.md` (rotas no `urls_raiz`, `cmj/v8/autocrud.py`, templates, valores, ações e
  acesso). Antes de montar ou customizar o CRUD gerado de um model.
- `core/trecho.md`: `Trecho` no CRUD gerado, `BuscaTextual` e `search` com relação múltipla.
  Antes de mexer na busca de endereços ou migrar outro CRUD do legado.
- `core/contas.md`: conta de superusuário só administrada por superusuário (`AlcanceDaConta`), nas
  telas de usuário, no admin do Django e no token, nome da conta sem marcação (`NomeDaConta`),
  recuperação de senha e tela de login que não corta a senha. Antes de criar outro ponto que altere conta.
- `core/unicidade.md`: `UniqueConstraint(nulls_distinct=False)` no lugar do `CmjCleanMixin`.
- `core/saida-multiformato.md`: exportação CSV, XLSX, JSON e PDF das listas e pesquisas
  (`MultiFormatOutputMixin`).
- `core/extracao-assinaturas.md`: quais saves marcam e enfileiram a extração das assinaturas dos
  arquivos (o save parcial sem arquivo nem `metadata`, como o do login, não). Antes de mexer nos
  signals de extração ou num save com `update_fields` em model com arquivo.
- `core/midia-publica.md`: rota pública `/media/`, que caminhos ela aceita e como eles chegam ao
  nginx (`CaminhoDeMidia`). Antes de mexer nessa rota ou no `X-Accel-Redirect`.
- `core/assinatura-pdf.md`: selos assinados pelo plugin java (protocolo, votação, certidão),
  compressão pelo tipo das seções do arquivo e conferência do que o plugin grava. Antes de mexer
  em qualquer selo ou no plugin.
- `genia/README.md`: índice das specs de `cmj/utils/genia` (cliente e cotas, chat, embeddings,
  classificação, similaridade, ementa de emenda coletiva). Antes de criar ou alterar serviço de IA.
- `v8/README.md` e `v2018/README.md`: índices das specs de cada frontend. A do v2018, antes de
  mexer em `vue.config.js`, nas entradas ou em `_frontend/v2018/tests`.

Specs de domínio, em `docs/specs/` (as regras da parte que for alterar saem pelo `specs_ler`):

- `sigad/dados.md`: lógica do sigad que só existe nos dados (separador e item sem link do menu,
  redirecionamentos, trilha das telas de fora do CMS, PNTP, Acesso Rápido, registros citados por
  id ou endereço). Antes de mexer em menus, trilha, PNTP ou no que dependa de uma classe específica.
- `cms/README.md`: índice do `cms` (modelo, serviços, migrador, trilhas, roteiro, conferência e
  mini-specs das partes implementadas). O `roteiro.md` diz a próxima parte, e o `trilhas.md`, de
  onde vem a trilha de toda tela migrada para o v8. Antes de criar ou mexer em `cmj/cms`.
- `transferegov/README.md`: índice do `transferegov`, réplica dos dados abertos sobre os municípios
  monitorados, começando por Jataí. O `roteiro.md` diz o que foi feito e o que está sob decisão.
  Antes de criar ou mexer em `cmj/transferegov`.
- `zoneamento/README.md`: índice do `zoneamento`, o mapa das zonas urbanas. O `roteiro.md` diz a
  próxima parte, e o `dados.md`, de onde vem cada desenho, a carga (`zoneamento_carregar`) e a
  conferência. O `atualizacao.md` é o envio do desenho da Prefeitura pela Administração, da leitura à
  publicação e à volta, a conferência das zonas com a lei e o cadastro de tipos e zonas. Antes de mexer em `cmj/zoneamento`, mudar um perímetro ou tirar o conversor de
  DWG (LibreDWG) da imagem base.
- `loa/fases-emenda.md` (fases da emenda), `loa/edicao-emenda.md` (criação e edição da emenda, API
  e autosave), `loa/edicao-agrupamento.md` (agrupamento, registros contábeis, emendas coletivas e
  autosave).
- `loa/crud-loa.md`: `LoaCrud`, os três resumos do detalhe (parlamentar, unidade, entidade) e
  `LoaService.update_disponibilidades`.
- `loa/listagem-emendas.md`: listagem das emendas, filtros, cache do cartão, exportação em PDF e
  XLSX, registro em lote das proposições (duas etapas, Celery) e dependências do v2018.
- `loa/prestacao-contas-tela.md` (rota `/loa/<pk>/prestacaoconta`, reCAPTCHA, `?print=True`,
  `InfoFilterMixin`), `loa/prestacao-contas-consulta.md` (`PrestacaoContaService` e as actions
  `prestacaoconta_*`: o cálculo dos valores fica no serviço, não no frontend) e
  `loa/prestacao-contas-painel.md` (painel Vue no v2018, `modules/loa/pcl`).
- `sessao/selo-votacao.md`: selo de votação no PDF da matéria (espera de 10 minutos, substituição
  do pendente, cancelamento, posição, trava por matéria, log do plugin java). Antes de mexer no
  registro de votação ou no selo.
- `draft/draft.md`: Draft, a oficina de PDFs em `/v6/draft`: envio e conversão, edição de páginas,
  PDF/A pela fila `cq_arq`, prazo de 30 dias (`draft_clear`) e o processo isolado que roda o
  LibreOffice (`cmj/utils/processo_isolado.py`). Antes de mexer em `Draft`, `DraftMidia` ou em
  conversão de documento, ou de mudar o nome das tabelas e da task, que ainda são os do arq. O arq
  não tem spec própria, só a do acesso pela rede (`infra/arq-rede-interna.md`).
- `parlamentares/lista-por-legislatura.md`: tela `/parlamentar` (`PathParlamentarView`, em
  `cmj/sigad/views.py`). No portal atual só vale o presidente no meio da Mesa Diretora, pela marca
  do cargo (PARL-LEG-040); o resto descreve a tela nova, adiada. Antes de mexer na Mesa dessa tela.
- `painelset/ativacao.md`: regra `activates` das visões de painel e o catálogo fechado do que ela pode
  consultar (`cmj/painelset/services/s_ativacao.py`). Antes de criar condição nova para uma visão ou
  mexer na tarefa que troca a visão no ar.
- `protocoloadm/pesquisa-documentos.md`: pesquisa de documentos administrativos em `/doc`, por
  processo (`sapl/protocoloadm/services/s_pesquisa.py`).
- `protocoloadm/acesso-documentos.md`: regra única de quem alcança um documento administrativo
  (`DocumentoAdministrativo.service`). Antes de mexer em qualquer tela, rota da API ou índice que
  entregue documento administrativo.
- `protocoloadm/grupos-de-tipos.md`: grupos de tipos de documento administrativo por área de
  trabalho. Antes de mexer no cadastro de tipos ou nos selects agrupados da pesquisa.

## A confirmar

- Setup do zero: o `.env` do dev (`cmj/.env`) não tem modelo; `docker/.env.example` é do compose
  do servidor, e `docker/prodsim/cmj.env.example`, da produção simulada. `DATABASE_URL_DEV` é
  obrigatória com `DEBUG=True`.
- Execução do `pytest` dentro do container `cmj`: os Dockerfiles não instalam
  `requirements/test-requirements.txt`. Só o host foi verificado.
