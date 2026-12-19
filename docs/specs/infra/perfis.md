# Infra: perfis de implantação

Status: implementado (a chave, a peça que a lê, o que cada perfil entrega na carga, os módulos
opcionais, o perfil `publico`, as rotas, as saídas externas, as telas, as contas e a fumaça do
`isolado`) e acordado (a tela do Draft no v6, sem testes, e a variável no compose)
Última verificação: 2026-12-14 (branch `arq-perfil-isolado`, sobre o commit `a611e1648`)
Código principal: `cmj/settings/perfil.py`, `cmj/settings/apps.py`, `cmj/settings/auth.py`,
`cmj/settings/frontend.py`, `cmj/settings/middleware.py`, `cmj/settings/project.py`,
`cmj/settings/drf.py`, `cmj/settings/email.py`, `cmj/celery.py`, `cmj/asgi.py`, `cmj/urls.py`,
`cmj/urls_isolado.py`, `cmj/core/services/s_saidas_externas.py`, `cmj/core/services/s_habilitacao_conta.py`, `cmj/core/management/commands/conta_habilitar.py`, `cmj/core/views_entrada.py`, `cmj/core/views_acesso_negado.py`, `_templates/isolado/base.html`, `_frontend/v6/src/stores/AuthStore.js`, `_frontend/v6/src/routers/index.js`, `cmj/videos/apps.py`, `cmj/api/views.py`,
`cmj/globalrules/map_rules.py`, `cmj/haystack.py`, `cmj/context_processors.py`
Testes: `cmj/core/tests/test_perfil.py`, `cmj/core/tests/test_perfil_publico.py` (só roda no `publico`),
`cmj/core/tests/test_perfil_isolado.py`, `cmj/core/tests/test_saidas_externas.py`,
`cmj/core/tests/test_rede_social.py`, `cmj/core/tests/test_recaptcha.py`,
`cmj/core/tests/test_habilitacao_conta.py`,
`cmj/core/tests/test_arquitetura_modulos.py`, `cmj/core/tests/test_celery_nos.py`,
`cmj/arq/tests/test_modulo_opcional.py`,
`cmj/core/tests/test_telas_isolado.py`, `cmj/arq/tests/test_telas_isolado.py`,
`cmj/arq/tests/test_fumaca_isolado.py` (só roda no `isolado`), `cmj/core/tests/test_vigia_de_rede.py`
Quando ler: Antes de mexer em `cmj/settings/perfil.py`, usar algo do arq fora dele, renomear
middleware, backend de login ou WebSocket, ou mudar rota de login, usuários, auditoria ou `/v6/`.

O mesmo repositório atende dois servidores: o portal público, sem o `cmj/arq`, e um servidor numa
rede sem internet, só com login, Draft e arq. O perfil de implantação diz o que cada um põe no ar.

## Escopo

A variável `PERFIL_DE_IMPLANTACAO`, a peça que a lê (`cmj/settings/perfil.py`) e o que ela decide na
carga do Django: apps, rotas, middlewares, login, pastas de templates, conexões do Solr, agenda do
beat, tarefas agendadas ao subir, rotas de WebSocket, endereço do site, hosts aceitos e o que o servidor
procura fora dele. Também o que
cada módulo opcional acrescenta ao portal e o que muda sem ele. Os nós do Celery de cada servidor
ficam nos scripts de subida ([celery.md](celery.md)), e não na peça.

| | `completo` | `publico` | `isolado` |
| --- | --- | --- | --- |
| Onde | desenvolvimento, testes e CI; a produção até a troca | portal público | servidor da rede interna |
| Apps | todos | todos menos `cmj.arq` | todos |
| Rotas | o portal inteiro | o portal sem as do arq | lista própria (INFRA-PRF-036) |
| Login | senha e Google | senha e Google | só senha |
| Troca de portal (v8) | sim | sim | não |
| Agenda do beat | painel, cms e transferegov | a mesma | vazia |
| Tarefas agendadas ao subir | busca no YouTube | a mesma | nenhuma |
| Endereço, hosts aceitos e `SECRET_KEY` | padrão do portal | o mesmo | obrigatórios no ambiente |
| Contas por comando (`conta_habilitar`) | não | não | sim |
| WebSocket | core, painel e chat | o mesmo | só o do core |
| E-mail, rede social, IA, YouTube, reCAPTCHA e S3 | conforme as chaves do ambiente | o mesmo | nenhum, com ou sem chaves |
| Solr | `cmj` e `arq` | só `cmj` | `cmj`, vazio, e `arq` |
| Regras do grupo do arq | sim | não | sim |
| Templates | os do portal | os do portal | os próprios antes dos do v2018, com cabeçalho, menu e login próprios |

## Regras

### A chave

- INFRA-PRF-001 [implementado] O perfil vem da variável `PERFIL_DE_IMPLANTACAO`, lida do ambiente ou,
  na falta dela, do `.env`, com os valores `completo`, `publico` e `isolado`. Sem ela nos dois, vale
  `completo`. Evidência: `cmj/settings/perfil.py::PERFIS`,
  `cmj/settings/perfil.py::EscolhaDoPerfil`.
- INFRA-PRF-002 [implementado] Qualquer outro valor impede a subida, inclusive o vazio e o nome
  escrito com maiúscula, acento ou espaço: nenhum processo carrega as settings, e a mensagem diz os
  valores aceitos. Um erro de digitação no valor não vira `completo`; no nome da variável, sim, porque
  ela conta como ausente. No deploy, com a variável no compose (INFRA-PRF-006), a cor nova não
  responde ao `/ready/`, e a que está no ar continua. Evidência:
  `cmj/settings/perfil.py::EscolhaDoPerfil.perfil`, `docker/deploy.sh:183-198`.
- INFRA-PRF-003 [implementado] O perfil é escolhido uma vez, na importação das settings. Só as
  settings, o `cmj/celery.py` e o `cmj/asgi.py` o consultam: nenhuma view, signal ou task o testa.
  Quem roda depois da carga lê o valor que as settings já trazem pronto: `MODULOS_ATIVOS`,
  `NOME_DO_PERFIL`, `TAREFAS_DA_SUBIDA`, `REDES_SOCIAIS`, `SAIDAS_EXTERNAS`, `CONTAS_POR_COMANDO` e as
  chaves dos serviços. Evidência: `cmj/settings/perfil.py::PERFIL`, `cmj/celery.py:47`,
  `cmj/asgi.py::ROTAS_DE_WEBSOCKET`.
- INFRA-PRF-004 [implementado] Cada lista continua escrita inteira no arquivo de sempre, e o perfil
  entrega o recorte dela. O recorte que cita um item que a lista não tem impede a subida: renomear um
  middleware não o devolve ao perfil que o retira. Evidência: `cmj/settings/perfil.py::Recorte`,
  `cmj/settings/apps.py::CMJ_APPS`, `cmj/settings/auth.py::AUTHENTICATION_BACKENDS`,
  `cmj/settings/middleware.py::MIDDLEWARE`, `cmj/settings/project.py::HAYSTACK_CONNECTIONS`.
- INFRA-PRF-005 [implementado] Módulo opcional é o app que pode faltar num perfil. O catálogo diz, só
  em texto, o que sai das settings junto com ele e o que ele acrescenta ao portal (INFRA-PRF-007). Tem
  um, o `arq`: o app `cmj.arq` e a conexão `cmjarq` do Solr. A setting `MODULOS_ATIVOS` diz quais o
  perfil tem. Evidência: `cmj/settings/perfil.py:84-125`,
  `cmj/settings/perfil.py::PerfilDeImplantacao`, `cmj/settings/apps.py::MODULOS_ATIVOS`.
- INFRA-PRF-006 [acordado] No servidor, a variável fica no bloco `environment` do compose, versionado,
  com o valor por extenso, e não no `.env` do volume `cmj_data`. As duas cores leem esse arquivo, e
  todo processo novo o relê, como os nós do Celery que o deploy religa: um valor errado ali atingiria
  também a cor que está no ar. Evidência: a criar.
- INFRA-PRF-007 [implementado] Nenhum módulo comum importa o app de um módulo opcional, nem os arquivos
  de fora dele que o catálogo cita. O nome em texto só aparece onde o módulo pode faltar: nas listas das
  settings, no catálogo, no nome da task que já está nas filas (ARQ-DFT-147), nas migrations que tiraram o
  Draft do arq e na exclusão de usuário do admin. Nos templates comuns, só no menu do arq. Cada ponto
  percorre o `MODULOS_ATIVOS` e importa, pelo caminho que o catálogo dá, o que o módulo acrescenta: as
  rotas de tela, antes das do CMS; os viewsets e os serializers da API; as regras do grupo; os models
  indexados e a conexão deles; a contagem do comando `bi`; a indexação por ano, com o campo de data que
  o índice informa; e a seção da página de números. Com o módulo, o resultado é o de antes de ele ser
  opcional. Evidência: `cmj/urls.py::urlpatterns_all`, `cmj/api/views.py:42-43`,
  `cmj/settings/drf.py::AUTOAPI`, `cmj/globalrules/map_rules.py::rules_patterns`,
  `cmj/haystack.py:30-41`, `cmj/core/management/commands/bi.py::Command.contagens_dos_modulos`,
  `cmj/core/management/commands/update_index_by_year.py::Command.models_dos_modulos`,
  `cmj/core/views_estatisticas.py::get_numeros`.
- INFRA-PRF-008 [implementado] `/api/version` informa o nome do perfil, em `perfil`, e os módulos
  opcionais do servidor, em `modulos`, também a quem não entrou: o frontend é um só e precisa saber o
  que mostrar. Evidência: `cmj/api/views.py::AppVersionView.get`.
- INFRA-PRF-009 [implementado] O pytest roda no perfil que a variável pede, e cada perfil tem o próprio
  banco de teste: o nome de sempre no `completo`, e com o perfil no fim nos outros, também quando o nome
  vem de `DATABASE_TEST_NAME`. A pasta de um módulo que o perfil não tem fica fora da coleta, e teste de
  outra pasta não importa o módulo. O que só vale no `publico` é pulado nos demais, e há marcadores para
  o que só vale no `isolado` (INFRA-PRF-074) e para o que ele não tem (INFRA-PRF-078). Evidência:
  `cmj/settings/perfil.py::PerfilDeImplantacao.banco_de_teste`, `cmj/settings/project.py:106-113`,
  `conftest.py::collect_ignore_glob`.

### Perfil `completo`

- INFRA-PRF-010 [implementado] O `completo` não recorta nada: as listas saem como foram escritas,
  com todos os módulos. Um retrato tirado antes de os perfis existirem
  (`cmj/core/tests/retrato_perfil_completo.json`) guarda os apps, o `ROOT_URLCONF`, os middlewares,
  os backends de login, os templates, as conexões do Solr, a agenda do beat, os módulos de
  serializers da API, o endereço do site, os hosts aceitos, as origens confiáveis, as tarefas
  agendadas ao subir, o destino de quem sai, o envio de e-mail, as chaves dos serviços de fora, com
  valores de teste, as redes sociais e se há contas por comando, e confere que nada disso sumiu, mudou de valor nem
  trocou de ordem. O que entra depois não é diferença, exceto nos índices que uma conexão do Solr
  exclui. A setting que passar a depender do perfil entra no retrato antes da mudança, com o valor
  que tinha. Evidência: `cmj/settings/perfil.py::PerfilDeImplantacao`,
  `cmj/settings/perfil.py::PERFIS`.

### Perfil `publico`

- INFRA-PRF-020 [implementado] As settings do `publico` são as do `completo` sem o app `cmj.arq`, sem
  a conexão `cmjarq` do Solr e sem os serializers do arq. O Draft, que é outro app, fica. Evidência:
  `cmj/settings/perfil.py::PERFIS`.
- INFRA-PRF-021 [implementado] O `publico` sobe sem importar o arq: as telas de `/arqadmin/` e as
  rotas `/api/arq/` do módulo respondem 404, e as regras de acesso do grupo do arq não são
  carregadas. O endereço das telas cai no CMS, que não tem página nele. Evidência:
  `cmj/urls.py::urlpatterns_all`, `cmj/api/views.py:42-43`,
  `cmj/globalrules/map_rules.py::rules_patterns`, `sapl/api/urls.py:18-21`.
- INFRA-PRF-022 [implementado] Sem o módulo, o menu não mostra o ARQ nem ao superusuário, que tem
  toda permissão, até a de um app ausente: os templates recebem `modulos`, e o menu o confere antes da
  permissão. O link do Draft no menu direito continua. A página de estatísticas não traz a seção do arq
  nem soma a contagem que o comando `bi` guardou dele, como a de qualquer app que o servidor não tem,
  e os comandos que o contam ou indexam rodam sem ele. Evidência:
  `cmj/context_processors.py::modulos`, `_templates/v2018/navbar/navbar_restrict_arq.yaml:2`,
  `cmj/core/views.py::BiView.get_global`, `cmj/core/views_estatisticas.py::get_numeros`,
  `cmj/core/management/commands/bi.py::Command.contagens_dos_modulos`,
  `cmj/core/management/commands/update_index_by_year.py::Command.models_dos_modulos`.
- INFRA-PRF-023 [implementado] Trocar o perfil não altera o banco. O grupo do arq que ele já tem
  conserva usuários e permissões, inclusive as do Draft: o `post_migrate` só refaz os grupos das regras
  carregadas. As tabelas do arq também ficam, até a remoção, que é à parte. Evidência:
  `cmj/globalrules/apps.py::signal_post_migrate_update_groups_cmj.Rules._config_group`,
  `cmj/globalrules/apps.py::signal_post_migrate_update_groups_cmj.Rules.update_groups`.

### Perfil `isolado`

- INFRA-PRF-030 [implementado] O `isolado` tem todos os apps instalados, com o arq, e o
  `ROOT_URLCONF` dele é `cmj.urls_isolado`. Evidência: `cmj/settings/perfil.py::PERFIS`,
  `cmj/settings/project.py::ROOT_URLCONF`.
- INFRA-PRF-031 [implementado] No `isolado`, a troca de portal por cookie e o tratamento de erro do
  login social não estão entre os middlewares. Evidência: `cmj/settings/perfil.py::PERFIS`.
- INFRA-PRF-032 [implementado] No `isolado`, o único login é por e-mail e senha. Evidência:
  `cmj/settings/perfil.py::PERFIS`.
- INFRA-PRF-033 [implementado] No `isolado`, o projeto não entrega tarefa periódica ao beat, que fica
  só com a limpeza de resultados do próprio Celery. O beat não apaga as tarefas que o banco já
  guardava de outro perfil: o banco do `isolado` nasce novo. Evidência:
  `cmj/settings/perfil.py::PERFIS`, `cmj/celery.py:47`,
  `cmj/settings/project.py::CELERY_BEAT_SCHEDULER`.
- INFRA-PRF-034 [implementado] No `isolado`, o único WebSocket é o do core: sem o do painel e sem o
  do chat, cujos módulos nem são importados. Evidência: `cmj/settings/perfil.py::PERFIS`,
  `cmj/asgi.py:25-41`.
- INFRA-PRF-035 [implementado] No `isolado`, a pasta `_templates/isolado/` é lida antes das pastas do
  v2018, inclusive da que o `TEMPLATE_MODE` acrescenta. Evidência: `cmj/settings/perfil.py::PERFIS`,
  `cmj/settings/frontend.py::front_version`.
- INFRA-PRF-036 [implementado] As rotas do `isolado` são uma lista explícita, em `cmj/urls_isolado.py`:

  | O que é | Endereços |
  | --- | --- |
  | Entrada | `/` (INFRA-PRF-040), `/login/`, `/logout/` |
  | Conta e apoio | `/user/edit/`, `/sistema/usuario`, `/sistema/auditlog/`, `/django-admin/` |
  | Draft e arq | `/v6/`, `/arqadmin/` |
  | API | `/api/` (INFRA-PRF-041) |
  | Operação | `/health/`, `/ready/`, `/version/`, `/metrics` |

  O resto responde 404, e o `cmj/urls.py`, do portal, não é importado. Ficam fora também as rotas de
  recuperar senha e do login social, a mídia pública (a foto do perfil não aparece), o service
  worker e a página `/app/` do v2018. Sem entrar, as telas levam ao login e a API responde 401. A do
  Draft abre, como no portal, e só a API dela recusa (ARQ-DFT-003). A de criar classe do arq sem
  classe pai responde 500, também como no portal. O admin do Django segue sem os models do arq, como
  no portal (INFRA-ARQ-020). Evidência: `cmj/urls_isolado.py::urlpatterns`.
- INFRA-PRF-037 [implementado] O `isolado` não procura serviço algum fora dele: sem envio de e-mail,
  rede social, IA, YouTube, reCAPTCHA nem S3, mesmo com as chaves no ambiente (INFRA-PRF-046 a 051).
  Evidência: `cmj/settings/perfil.py::SaidasExternas`, `cmj/settings/perfil.py::PERFIS`.
- INFRA-PRF-038 [implementado] No `isolado`, `BASE_URL` (o endereço do site, com o protocolo) e
  `ALLOWED_HOSTS` (os hosts aceitos, separados por vírgula) são obrigatórias no ambiente. O perfil
  não sobe se faltar uma delas ou se ela estiver mal formada, e a mensagem diz qual e o formato:
  `BASE_URL` é só `https://` e host, sem barra no fim, porque o CSRF a compara com a origem que o
  navegador manda; `ALLOWED_HOSTS` não aceita protocolo nem `*`. Nenhum valor do portal público
  entra: os hosts aceitos são só os do ambiente, e a única origem confiável é o `BASE_URL`. Quem
  consulta as rotas de operação de dentro do servidor usa outro host (`127.0.0.1`, o nome do
  container), que também precisa estar em `ALLOWED_HOSTS`: fora dela, a resposta é 400. Nos outros
  perfis, `ALLOWED_HOSTS` é opcional e só acrescenta à lista, que já aceita qualquer host.
  Evidência: `cmj/settings/perfil.py::VariavelExigida`, `cmj/settings/perfil.py::PERFIS`,
  `cmj/settings/perfil.py::EscolhaDoPerfil.conferir_ambiente`, `cmj/settings/project.py:35-44`.
- INFRA-PRF-039 [implementado] As contas do `isolado` são criadas nele ou chegam importadas, sem senha e
  inativas. Nos dois casos a senha é definida lá, no servidor (INFRA-PRF-063) ou na tela de usuários, e a
  conta não entra no grupo de login social. O `createsuperuser` do Django, que a poria nele, não é o caminho
  lá. Não há recuperação de senha por e-mail. Evidência:
  `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta.habilitar`,
  `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta.nova`,
  `cmj/core/views_auth.py::UserCrud.CreateView`.
- INFRA-PRF-040 [implementado] A raiz do `isolado` encaminha cada um para onde ele trabalha, porque
  entrar, sair e o "Ver o site" do admin levam a ela. Nos outros perfis, sair mostra a página de
  sessão encerrada. A raiz leva: sem login, para a tela de entrar; com a permissão da tela inicial
  de um módulo opcional, para essa tela (no arq, a lista de classes, com `arq.view_arqclasse`); os
  demais, para o Draft. O catálogo diz a tela e a permissão de cada módulo. A permissão só escolhe o
  destino: cada tela confere a dela. Evidência:
  `cmj/core/views_entrada.py::EntradaView.get_redirect_url`, `cmj/settings/perfil.py::MODULOS`,
  `cmj/settings/perfil.py::PERFIS`, `cmj/settings/project.py::LOGOUT_REDIRECT_URL`.
- INFRA-PRF-041 [implementado] A API do `isolado` tem as rotas geradas do Draft e dos módulos
  opcionais, a raiz que as lista, `/api/version`, `/api/auth/session`, `/api/auth/token` e
  `/api/recriar-token/<id>`, que a tela de usuários chama. Não tem o esquema nem as páginas do
  Swagger e do Redoc, que carregam arquivos de fora do servidor. Os viewsets dos outros apps são
  montados, como no portal, mas sem rota. Evidência: `cmj/urls_isolado.py:45-57`,
  `autoapi/autoapi.py::ApiViewSetConstrutor.router`.
- INFRA-PRF-042 [implementado] As rotas do `cmj.core` e da API que o `isolado` tem são as do portal,
  com a mesma view e o mesmo nome, escolhidas pelo texto do padrão. Padrão que o portal não tem mais
  e app sem viewset registrado impedem a subida: mudar uma delas não a tira do `isolado` em
  silêncio. Evidência: `cmj/urls_isolado.py:20-41`,
  `autoapi/autoapi.py::ApiViewSetConstrutor.built_sets_for`.
- INFRA-PRF-043 [implementado] `TAREFAS_DA_SUBIDA` diz que tarefas o portal agenda sozinho ao subir,
  fora do beat: hoje, a busca no YouTube. No `isolado`, nenhuma, e o broker nem é consultado.
  Evidência: `cmj/settings/project.py::TAREFAS_DA_SUBIDA`, `cmj/settings/perfil.py::PERFIS`,
  `cmj/videos/apps.py::AppConfig.ready`.
- INFRA-PRF-044 [implementado] Montar as rotas do `isolado` não consulta o banco, nem os tipos de
  conteúdo que o portal consulta (INFRA-GUN-003). Evidência: `cmj/urls_isolado.py:34-69`.
- INFRA-PRF-045 [implementado] As respostas de erro do `isolado` são as do portal: 429 para o
  excesso de tentativas em `/login/` e no login da API (API-AUTH-001), 403 para a falta de permissão
  de quem entrou e a página 500 com o código do erro (INFRA-ERR-007). Muda o que a falta de permissão
  mostra nas telas (INFRA-PRF-056). Evidência: `cmj/urls_isolado.py:73-74`,
  `cmj/core/views_acesso_negado.py::PaginaDeAcessoNegado`.

### Telas do `isolado`

- INFRA-PRF-052 [implementado] As telas do v2018 (login, usuários, auditoria, meu perfil e as dos
  módulos opcionais) usam, no `isolado`, a base de `_templates/isolado/`: cabeçalho com o brasão, o
  nome de quem entrou, "Meu Perfil" e "Sair"; o menu (INFRA-PRF-054); e um rodapé curto. Não há barra
  lateral, menu do site, popups, busca do portal, trilha, aviso de cookies, VLibras nem Analytics. A
  base tem todos os blocks da do portal, porque as telas os preenchem, e nada do `base.html` do
  portal muda. Evidência: `_templates/isolado/base.html:1-140`,
  `_templates/isolado/base_header.html:1-37`.
- INFRA-PRF-053 [implementado] O HTML das telas do `isolado`, do admin do Django e das páginas de erro
  não cita endereço de outro servidor, nem quando um campo traz um: na tela de detalhe, o texto que o
  portal trocaria por áudio, vídeo, YouTube ou Facebook continua texto. O título da página, os avisos e
  o nome do registro na confirmação de exclusão saem como texto: quem quer marcação a entrega pronta,
  com o que veio de alguém já escapado, como fazem as telas do arq. Evidência:
  `_templates/isolado/base.html:63-74`,
  `_templates/isolado/crud/confirm_delete.html:9-10`,
  `_templates/isolado/crud/detail_column_widget.html:1-16`,
  `cmj/arq/views.py::ArqClasseParentMixin.title`, `cmj/arq/views.py::ArqDocDetailView`,
  `_templates/v2018/arq/search.html:90`.
- INFRA-PRF-054 [implementado] O menu do `isolado` só aparece a quem entrou, e cada item, a quem tem a
  permissão da tela: o menu do módulo opcional, o mesmo do portal; o Draft (`draft.list_draft`);
  Usuários (`core.list_user`); Auditoria (`base.list_appconfig`); e Administração, o admin do Django,
  a quem é da equipe. A página de um endereço que não existe também o mostra. Evidência:
  `_templates/isolado/navbar_principal.html:1-32`, `cmj/core/templatetags/menus.py::nav_run`.
- INFRA-PRF-055 [implementado] A tela de entrar do `isolado` pede só o e-mail e a senha, sem o botão do
  Google, o texto do primeiro acesso nem "Esqueci minha senha": ela diz que quem administra o sistema
  define outra senha. Evidência: `_templates/isolado/core/user/login_portlet.html:1-29`.
- INFRA-PRF-056 [implementado] No `isolado`, o endereço que não existe abre uma página com o caminho para
  o início. A falta de permissão de quem entrou também, com o motivo, quando a tela o dá. As duas têm o
  menu de quem entrou. Quem não entrou e recebe a recusa vai para o login, com o endereço pedido, sem o
  motivo: a classe arquivada e a aberta respondem igual. A recusa que vem antes de se saber quem é o
  usuário segue com o texto do portal. Evidência: `_templates/isolado/404.html:1-12`,
  `_templates/isolado/403.html:1-12`,
  `cmj/core/views_acesso_negado.py::PaginaDeAcessoNegado.__call__`.
- INFRA-PRF-057 [implementado] Abrir as telas do `isolado` não põe a conta no grupo de login social.
  No portal, é o menu que o faz, ao perguntar se a conta só tem esse grupo. Evidência:
  `_templates/isolado/navbar_principal.html:2`, `cmj/core/models.py::User`.
- INFRA-PRF-058 [implementado] No `isolado`, os templates não recebem os dados do login social nem o
  resultado da conferência do servidor de e-mail, que deixa de ser feita a cada tela. Evidência:
  `cmj/settings/perfil.py::PERFIS`, `cmj/settings/frontend.py::TEMPLATES`.

### Contas do `isolado`

- INFRA-PRF-063 [implementado] `conta_habilitar <e-mail> --acesso <acesso>`, rodado no próprio servidor,
  liga uma conta que já existe: ativa, define a senha e acrescenta os grupos do acesso. Com `--criar` e
  `--nome`, cria a conta antes. É por ele que entra a primeira pessoa, porque a tela de usuários exige
  quem já tenha entrado. Evidência: `cmj/core/management/commands/conta_habilitar.py::Command`,
  `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta.habilitar`.
- INFRA-PRF-064 [implementado] Criar e habilitar não se confundem: sem `--criar`, o e-mail que não existe é
  recusado; com ele, o que já existe também. A comparação ignora maiúsculas, e a conta encontrada mantém
  o e-mail como está gravado. Evidência:
  `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta`,
  `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta._com_email`.
- INFRA-PRF-065 [implementado] Os acessos são `draft`, com o grupo "Usuário do Draft", e o nome de cada
  módulo opcional do servidor, com os grupos das regras dele; o do arq já inclui o Draft. Grupo que o
  banco ainda não tem é recusa, e não um grupo novo e sem permissão. Evidência:
  `cmj/core/services/s_habilitacao_conta.py:32-65`.
- INFRA-PRF-066 [implementado] A conta habilitada sai do grupo de login social, se estiver nele. Os outros
  grupos e as permissões que ela já tinha ficam, e o comando mostra os grupos no fim. Evidência:
  `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta.habilitar`,
  `cmj/core/management/commands/conta_habilitar.py::Command.habilitar`.
- INFRA-PRF-067 [implementado] Só com `--superusuario` a conta vira superusuário e da equipe, que é quem abre
  o admin do Django. Sem a opção, o comando não dá nem tira esse poder. Evidência:
  `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta.habilitar`.
- INFRA-PRF-068 [implementado] A senha é digitada duas vezes no terminal, sem aparecer, e passa pelas regras
  de senha do portal. Não há opção para ela na linha de comando, que fica no histórico e na lista de
  processos, e sem terminal o comando recusa. A senha não sai em mensagem nem em log. Evidência:
  `cmj/core/management/commands/conta_habilitar.py::SenhaNoTerminal`,
  `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta.habilitar`.
- INFRA-PRF-069 [implementado] A recusa, qualquer que seja, não grava nada: nem a conta, nem a senha, nem
  os grupos. Evidência: `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta.habilitar`.
- INFRA-PRF-070 [implementado] O comando só roda no servidor que administra contas assim, o `isolado`
  (`CONTAS_POR_COMANDO`). Nos outros perfis ele recusa antes de procurar a conta. Evidência:
  `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta.exigir_servidor`,
  `cmj/settings/perfil.py::PERFIS`, `cmj/settings/project.py:212-214`.
- INFRA-PRF-071 [implementado] No `isolado`, `SECRET_KEY` também é obrigatória no ambiente, com 50
  caracteres ou mais, ao menos 5 diferentes, sem espaço e sem o começo `django-insecure-`. Ela é gerada no servidor, e não a
  do portal: a subida não tem como conferir isso. A mensagem de recusa não mostra o valor. Evidência:
  `cmj/settings/perfil.py::PERFIS`, `cmj/settings/project.py::SECRET_KEY`.
- INFRA-PRF-072 [implementado] O `isolado` só é servido por HTTPS: `BASE_URL` com `http://` impede a subida, e,
  fora do `DEBUG`, o navegador só devolve o cookie da sessão por HTTPS. Evidência:
  `cmj/settings/perfil.py::PERFIS`, `cmj/settings/project.py::SESSION_COOKIE_SECURE`.

- INFRA-PRF-073 [implementado] A conta habilitada recebe um token da API novo, e o que ela tinha deixa
  de valer junto com a senha. Evidência:
  `cmj/core/services/s_habilitacao_conta.py::HabilitacaoDeConta.habilitar`,
  `cmj/core/services/s_token_api.py::TokenDaApi.trocar`.

### Tela do Draft no v6

O v6 não tem testes automatizados: o comportamento dele foi conferido no navegador, com os dois perfis.

- INFRA-PRF-059 [acordado] No `isolado`, o v6 só chama `/api/version`, a API de login e a do Draft: não
  pede o cadastro da casa nem as normas em destaque, não abre o WebSocket de sincronização, que é do
  painel, e não registra o service worker, que esse servidor não entrega. A foto de quem tem uma é
  pedida, e não aparece (INFRA-PRF-036). Evidência: `_frontend/v6/src/App.vue:24`,
  `_frontend/v6/src/modules/root/Brand.vue:49`,
  `_frontend/v6/src/main.js:74-75`.
- INFRA-PRF-060 [acordado] No `isolado`, o cabeçalho do v6 traz o brasão e o nome da Câmara escritos no
  código, o menu tem só "Início", que leva à raiz (INFRA-PRF-040), e "Draft", e não há a coluna das
  normas em destaque. Evidência: `_frontend/v6/src/modules/root/Brand.vue:35-39`,
  `_frontend/v6/src/modules/root/SideLeft.vue:201-212`,
  `_frontend/v6/src/modules/root/RootPage.vue:59-62`.
- INFRA-PRF-061 [acordado] No `isolado`, `/v6/` e as telas do v6 que são do portal levam a `/v6/draft`,
  pelo endereço ou por um link da própria tela. Tela nova do v6 só abre nele se a rota disser. Endereço
  que o v6 não conhece mostra a página de não encontrado. Evidência:
  `_frontend/v6/src/routers/index.js:158-163`, `_frontend/v6/src/routers/index.js:83`.
- INFRA-PRF-062 [implementado] O Django escreve o perfil na página do v6 e na do painel, em
  `data-perfil`: o `dist/` é o mesmo em todos os servidores, e o v6 sabe o que mostrar antes da primeira
  chamada, sem esperar o `/api/version`. Página sem o perfil conta como do portal. Evidência:
  `_templates/v6/base_v6.html:3`, `cmj/context_processors.py::nome_do_perfil`,
  `_frontend/v6/src/stores/AuthStore.js:7`, `_frontend/v6/src/stores/AuthStore.js:12-14`.

### Saídas externas

- INFRA-PRF-046 [implementado] Toda credencial de serviço de fora do servidor, e o endereço que vem
  com ela, passam pelo perfil: as chaves do Telegram, do Google, do Gemini, do Hugging Face, do S3 e do
  login social, e o servidor, o usuário e a senha do e-mail. No `isolado`, o ambiente nem é lido, e cada uma fica
  vazia, inclusive a que tem padrão escrito nas settings. A `SECRET_KEY` e as do certificado com que o
  servidor assina os PDFs não são de serviço externo e continuam lidas, assim como o endereço da API
  do Transferegov, que é pública e não tem chave (INFRA-PRF-051). Uma chave ou um endereço novo lido
  sem o perfil reprova o teste. Evidência: `cmj/settings/perfil.py::SaidasExternas.chave`,
  `cmj/settings/auth.py::_chave_externa`, `cmj/settings/email.py::EMAIL_HOST`,
  `cmj/settings/email.py:10-13`.
- INFRA-PRF-047 [implementado] No `isolado`, o backend de e-mail é o que não envia: quem manda uma
  mensagem segue sem erro, e a mensagem se perde. A conferência do servidor de e-mail também não sai,
  e responde que ele está disponível. Evidência: `cmj/settings/perfil.py::SaidasExternas.email`,
  `cmj/settings/email.py::EMAIL_BACKEND`.
- INFRA-PRF-048 [implementado] `REDES_SOCIAIS` diz as redes em que o servidor publica: as que têm
  chave. Hoje, só o Telegram. Sem a rede, salvar uma matéria ou um documento do site não marca o
  envio no registro nem enfileira a tarefa, e a tarefa que já estiver na fila não publica. O endereço
  do site (`BASE_URL`) não entra na decisão. Evidência: `cmj/settings/auth.py::REDES_SOCIAIS`,
  `cmj/core/signals_functions.py::redesocial_post_function`,
  `cmj/core/tasks.py::task_send_rede_social`.
- INFRA-PRF-049 [implementado] Sem a chave do serviço, o portal não o consulta, em perfil nenhum: a
  resposta do reCAPTCHA conta como não confirmada, e a busca no YouTube termina sem gravar nada. A IA
  já recusa sem a dela (GENIA-BASE-001). Evidência: `cmj/mixins.py::recaptcha_confirmado`,
  `cmj/videos/functions.py::pull_youtube_metadata_video`, `cmj/videos/functions.py::pull_youtube`.
- INFRA-PRF-050 [implementado] No servidor sem saída externa (`SAIDAS_EXTERNAS` falsa, no `isolado`),
  os commands que falam com um serviço de fora recusam rodar, com uma mensagem, antes de fazer
  qualquer coisa: `s3_backup`, `s3_restore`, `scrap`, `scrap_sigep`, `scrap_centi`,
  `sync_embeddings` e `transferegov_coletar`. O `avaliar_rag` roda, porque só um dos modos dele usa a
  IA, que recusa sem a chave. O S3 precisa da recusa além da chave vazia, porque o cliente dele procura
  credenciais no ambiente por conta própria. Command novo que importe um cliente de rede e não
  recuse reprova o teste; o que chega à rede por um serviço do app não é percebido. Evidência:
  `cmj/core/services/s_saidas_externas.py::ComandoDeSaidaExterna`,
  `cmj/settings/project.py::SAIDAS_EXTERNAS`.
- INFRA-PRF-051 [implementado] No `isolado`, o intervalo da coleta do Transferegov é zero, qualquer que
  seja o do ambiente. A coleta não tem chave que a desligue: sem intervalo, ela não entra na agenda, e
  a tarefa que alguém agende pelo admin do Django responde "desligada", sem procurar a API. Evidência:
  `cmj/settings/perfil.py::SaidasExternas.intervalo`,
  `cmj/settings/transferegov.py::TRANSFEREGOV_COLETA_INTERVALO`,
  `cmj/transferegov/tasks/t_coleta.py::ExecucaoPelaTask.executar`.

### Testes do `isolado`

- INFRA-PRF-074 [implementado] O teste marcado com `perfil_isolado` só roda num pytest do perfil
  `isolado`, que pede no ambiente as variáveis que o perfil exige. Nos outros ele é pulado, e o motivo
  diz o comando. Evidência: `conftest.py::MarcadoresDoPerfil`, `pyproject.toml:41`.
- INFRA-PRF-075 [implementado] No teste marcado, o vigia de rede do pytest só deixa passar o próprio
  servidor: o loopback e o banco, o Redis e o Solr das settings, pelo endereço configurado ou pelo que
  o nome deles resolve. Outra máquina da rede privada, que os demais testes alcançam, é barrada, e a
  tentativa reprova o teste ainda que o código engula o erro. Nele, o vigia confere também três funções
  de socket que não confere nos demais (`sendmsg`, `gethostbyaddr` e `getnameinfo`). O vigia só vê os sockets do Python: o
  que sai de um processo à parte, como o conversor de PDF, quem barra é a rede do servidor. Evidência:
  `conftest.py::VigiaDeRede.so_o_servidor`, `conftest.py::VigiaDeRede`,
  `conftest.py::MarcadoresDoPerfil.alcance`.
- INFRA-PRF-076 [implementado] A fumaça faz, com as settings do perfil, o trabalho de quem opera o arq:
  entra pela tela, por HTTPS e com o CSRF conferido; troca a senha e sai; cria um draft, envia um PDF,
  gira e exclui página, converte para PDF/A e exclui o draft; cria, altera e exclui classe; e leva o
  arquivo do draft a um documento, altera e o exclui. A pesquisa do arq é feita por um superusuário,
  porque a tela ainda recusa o operador, como no portal. Nenhum e-mail sai, e a única coleção procurada
  no Solr é a do arq. O Solr é de mentira, e a conversão é a de verdade. Não cobre os
  documentos do LibreOffice nem o navegador. Evidência:
  `cmj/arq/tests/test_fumaca_isolado.py::servidor`, `cmj/arq/tests/servidor_isolado.py:19-140`.
- INFRA-PRF-077 [implementado] O trabalho no Draft, no arq e nas contas, pelas telas, só enfileira três
  tarefas: a conversão para PDF/A
  (`cq_arq`), a extração das assinaturas (`cq_core`), que salvar uma conta também pede, e a indexação no
  Solr (`celery`). Outra tarefa, ou uma delas em outra fila, reprova a fumaça: uma fila que os nós desse
  servidor não consomem ficaria parada. Ficam fora da regra a limpeza de resultados do beat
  (INFRA-PRF-033) e o que se grave ou dispare pelo admin do Django. Evidência:
  `cmj/arq/tests/test_fumaca_isolado.py:33-34`,
  `cmj/draft/tasks.py::task_ocrmypdf`, `cmj/core/tasks.py::signed_files_extraction`.
- INFRA-PRF-078 [implementado] O teste marcado com `portal` usa tela ou rota que só o portal tem, e é
  pulado num pytest do `isolado`. O marcador só é preciso nos testes que o degrau largo roda nesse perfil
  (INFRA-TST-019): nos apps que ele não põe no ar, as rotas respondem 404 e a suíte não roda. Evidência:
  `conftest.py::MarcadoresDoPerfil.pular`, `cmj/core/services/testes_alcance.toml:26-37`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-13): a peça não cria ponto de entrada, e o perfil
só retira. A varredura foi refeita em 2026-12-14 sobre as rotas do `isolado`: elas são as do portal,
com as permissões de lá, e a raiz só encaminha. As saídas externas (INFRA-PRF-046 a 051) só retiram: o
perfil esvazia as chaves e nenhum ponto de entrada novo aparece. O `conta_habilitar` (INFRA-PRF-063 a
070 e 073) só atende quem já roda comandos no servidor, e nenhuma rota o chama. O `/api/version` passa a dizer a qualquer um o nome
do perfil e os módulos (INFRA-PRF-008), o que já se deduz do código, que é público, e das respostas
das rotas.

## Dúvidas

- D1. Os models do arq saíram do admin do Django (INFRA-ARQ-020). Eles voltam no perfil `isolado`?
  Opções: não voltam, e o que as telas não fazem (classe raiz, `can_arqdoc`) continua pela API; ou
  voltam só nesse perfil. Recomendação: não voltam. Decisão (2026-12-13):
  não voltam.
- D2. O que responde em `/` no `isolado`? A lista aprovada não a trazia, e entrar e sair levam a ela.
  Opções: encaminhar pelo acesso; sempre para o Draft; página própria com atalhos. Recomendação:
  encaminhar pelo acesso. Decisão (2026-12-13): encaminhar pelo acesso (INFRA-PRF-040).
- D3. As telas de criar e editar usuário chamam `/api/recriar-token/<id>`, que a lista aprovada não
  trazia. Opções: incluir a rota; deixá-la fora e dar à tela um template sem o botão. Recomendação:
  incluir. Decisão (2026-12-13): incluir (INFRA-PRF-041).

## Fora do escopo

- De onde os frontends tiram fontes e ícones: do próprio portal, em todos os perfis (V2018-EST-017,
  em [estrutura.md](../v2018/estrutura.md)).
- O bloqueio de saída na rede do servidor, que vale também para o que não é código do portal.
- O tamanho mínimo da senha e a troca dela de tempos em tempos: valem as regras do portal.
- O compose, o TLS, o backup e a atualização do servidor isolado.
- A remoção, do servidor público, do que o arq deixou no banco e nos arquivos.
