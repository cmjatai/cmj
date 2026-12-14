# Infra: perfis de implantação

Status: implementado (a chave, a peça que a lê, o que cada perfil entrega na carga, os módulos
opcionais e o perfil `publico`) e acordado (o que falta para o `isolado` subir)
Última verificação: 2026-12-13 (branch `arq-perfil-publico`, sobre o commit `baba0bf7a`)
Código principal: `cmj/settings/perfil.py`, `cmj/settings/apps.py`, `cmj/settings/auth.py`,
`cmj/settings/frontend.py`, `cmj/settings/middleware.py`, `cmj/settings/project.py`,
`cmj/settings/drf.py`, `cmj/celery.py`, `cmj/asgi.py`, `cmj/urls.py`, `cmj/api/views.py`,
`cmj/globalrules/map_rules.py`, `cmj/haystack.py`, `cmj/context_processors.py`
Testes: `cmj/core/tests/test_perfil.py`, `cmj/core/tests/test_perfil_publico.py` (só roda no `publico`),
`cmj/core/tests/test_arquitetura_modulos.py`, `cmj/arq/tests/test_modulo_opcional.py`

O mesmo repositório atende dois servidores: o portal público, sem o `cmj/arq`, e um servidor numa
rede sem internet, só com login, Draft e arq. O perfil de implantação diz o que cada um põe no ar.

## Escopo

A variável `PERFIL_DE_IMPLANTACAO`, a peça que a lê (`cmj/settings/perfil.py`) e o que ela decide na
carga do Django: apps, rotas, middlewares, login, pastas de templates, conexões do Solr, agenda do
beat e rotas de WebSocket. Também o que cada módulo opcional acrescenta ao portal e o que muda sem ele.
Os nós do Celery de cada servidor ficam nos scripts de subida
([celery.md](celery.md)), e não na peça.

| | `completo` | `publico` | `isolado` |
| --- | --- | --- | --- |
| Onde | desenvolvimento, testes e CI; a produção até a troca | portal público | servidor da rede interna |
| Apps | todos | todos menos `cmj.arq` | todos |
| Rotas | o portal inteiro | o portal sem as do arq | lista própria |
| Login | senha e Google | senha e Google | só senha |
| Troca de portal (v8) | sim | sim | não |
| Agenda do beat | painel, cms e transferegov | a mesma | vazia |
| WebSocket | core, painel e chat | o mesmo | só o do core |
| Solr | `cmj` e `arq` | só `cmj` | `cmj`, vazio, e `arq` |
| Regras do grupo do arq | sim | não | sim |
| Templates | os do portal | os do portal | os próprios antes dos do v2018 |

## Regras

### A chave

- INFRA-PRF-001 [implementado] O perfil vem da variável `PERFIL_DE_IMPLANTACAO`, lida do ambiente ou,
  na falta dela, do `.env`, com os valores `completo`, `publico` e `isolado`. Sem ela nos dois, vale
  `completo`. Evidência: `cmj/settings/perfil.py:163-178`, `cmj/settings/perfil.py:184-196`.
- INFRA-PRF-002 [implementado] Qualquer outro valor impede a subida, inclusive o vazio e o nome
  escrito com maiúscula, acento ou espaço: nenhum processo carrega as settings, e a mensagem diz os
  valores aceitos. Um erro de digitação no valor não vira `completo`; no nome da variável, sim, porque
  ela conta como ausente. No deploy, com a variável no compose (INFRA-PRF-006), a cor nova não
  responde ao `/ready/`, e a que está no ar continua. Evidência: `cmj/settings/perfil.py:197-201`,
  `docker/deploy.sh:140-157`.
- INFRA-PRF-003 [implementado] O perfil é escolhido uma vez, na importação das settings. Só as
  settings, o `cmj/celery.py` e o `cmj/asgi.py` o consultam: nenhuma view, signal ou task o testa.
  Quem roda depois da carga lê o valor que as settings já trazem pronto: `MODULOS_ATIVOS` e
  `NOME_DO_PERFIL`.
  Evidência: `cmj/settings/perfil.py:205`, `cmj/celery.py:47`, `cmj/asgi.py:25`.
- INFRA-PRF-004 [implementado] Cada lista continua escrita inteira no arquivo de sempre, e o perfil
  entrega o recorte dela. O recorte que cita um item que a lista não tem impede a subida: renomear um
  middleware não o devolve ao perfil que o retira. Evidência: `cmj/settings/perfil.py:30-44`,
  `cmj/settings/apps.py:84`, `cmj/settings/auth.py:55`, `cmj/settings/middleware.py:26`,
  `cmj/settings/project.py:165`.
- INFRA-PRF-005 [implementado] Módulo opcional é o app que pode faltar num perfil. O catálogo diz, só
  em texto, o que sai das settings junto com ele e o que ele acrescenta ao portal (INFRA-PRF-007). Tem
  um, o `arq`: o app `cmj.arq` e a conexão `cmjarq` do Solr. A setting `MODULOS_ATIVOS` diz quais o
  perfil tem. Evidência: `cmj/settings/perfil.py:81-117`,
  `cmj/settings/perfil.py:136-152`, `cmj/settings/apps.py:85`.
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
  opcional. Evidência: `cmj/urls.py:81-82`, `cmj/api/views.py:43-44`, `cmj/settings/drf.py:42-50`,
  `cmj/globalrules/map_rules.py:471-476`, `cmj/haystack.py:30-41`,
  `cmj/core/management/commands/bi.py:34-35`,
  `cmj/core/management/commands/update_index_by_year.py:51-63`,
  `cmj/core/views_estatisticas.py:448-450`.
- INFRA-PRF-008 [implementado] `/api/version` informa o nome do perfil, em `perfil`, e os módulos
  opcionais do servidor, em `modulos`, também a quem não entrou: o frontend é um só e precisa saber o
  que mostrar. Evidência: `cmj/api/views.py:66-68`.
- INFRA-PRF-009 [implementado] O pytest roda no perfil que a variável pede, e cada perfil tem o próprio
  banco de teste: o nome de sempre no `completo`, e com o perfil no fim nos outros, também quando o nome
  vem de `DATABASE_TEST_NAME`. A pasta de um módulo que o perfil não tem fica fora da coleta, e teste de
  outra pasta não importa o módulo. O que só vale no `publico` é pulado nos demais. Evidência:
  `cmj/settings/perfil.py:154-160`, `cmj/settings/project.py:99-106`, `conftest.py:17-24`.

### Perfil `completo`

- INFRA-PRF-010 [implementado] O `completo` não recorta nada: as listas saem como foram escritas, com
  todos os módulos. Um retrato tirado antes de os perfis existirem
  (`cmj/core/tests/retrato_perfil_completo.json`) guarda os apps, o `ROOT_URLCONF`, os middlewares, os
  backends de login, os templates, as conexões do Solr, a agenda do beat e os módulos de serializers
  da API, e confere que nada disso
  sumiu, mudou de valor nem trocou de ordem. O que entra depois não é diferença, exceto nos índices
  que uma conexão do Solr exclui. A setting que passar a depender do perfil entra no retrato antes da
  mudança, com o valor que tinha. Evidência: `cmj/settings/perfil.py:125-134`,
  `cmj/settings/perfil.py:164`.

### Perfil `publico`

- INFRA-PRF-020 [implementado] As settings do `publico` são as do `completo` sem o app `cmj.arq`, sem
  a conexão `cmjarq` do Solr e sem os serializers do arq. O Draft, que é outro app, fica. Evidência:
  `cmj/settings/perfil.py:165`.
- INFRA-PRF-021 [implementado] O `publico` sobe sem importar o arq: as telas de `/arqadmin/` e as
  rotas `/api/arq/` do módulo respondem 404, e as regras de acesso do grupo do arq não são
  carregadas. O endereço das telas cai no CMS, que não tem página nele. Evidência: `cmj/urls.py:81-82`,
  `cmj/api/views.py:43-44`, `cmj/globalrules/map_rules.py:471-476`, `sapl/api/urls.py:18-21`.
- INFRA-PRF-022 [implementado] Sem o módulo, o menu não mostra o ARQ nem ao superusuário, que tem
  toda permissão, até a de um app ausente: os templates recebem `modulos`, e o menu o confere antes da
  permissão. O link do Draft no menu direito continua. A página de estatísticas não traz a seção do arq
  nem soma a contagem que o comando `bi` guardou dele, como a de qualquer app que o servidor não tem,
  e os comandos que o contam ou indexam rodam sem ele. Evidência: `cmj/context_processors.py:21-24`,
  `_templates/v2018/navbar/navbar_restrict_arq.yaml:2`, `cmj/core/views.py:877-888`,
  `cmj/core/views_estatisticas.py:448-450`, `cmj/core/management/commands/bi.py:34-35`,
  `cmj/core/management/commands/update_index_by_year.py:51-63`.
- INFRA-PRF-023 [implementado] Trocar o perfil não altera o banco. O grupo do arq que ele já tem
  conserva usuários e permissões, inclusive as do Draft: o `post_migrate` só refaz os grupos das regras
  carregadas. As tabelas do arq também ficam, até a remoção, que é à parte. Evidência:
  `cmj/globalrules/apps.py:54-66`, `cmj/globalrules/apps.py:78-81`.

### Perfil `isolado`

- INFRA-PRF-030 [implementado] O `isolado` tem todos os apps instalados, com o arq, e o
  `ROOT_URLCONF` dele é `cmj.urls_isolado`. Evidência: `cmj/settings/perfil.py:166-168`,
  `cmj/settings/project.py:58`.
- INFRA-PRF-031 [implementado] No `isolado`, a troca de portal por cookie e o tratamento de erro do
  login social não estão entre os middlewares. Evidência: `cmj/settings/perfil.py:169-172`.
- INFRA-PRF-032 [implementado] No `isolado`, o único login é por e-mail e senha. Evidência:
  `cmj/settings/perfil.py:173`.
- INFRA-PRF-033 [implementado] No `isolado`, o projeto não entrega tarefa periódica ao beat, que fica
  só com a limpeza de resultados do próprio Celery. O beat não apaga as tarefas que o banco já
  guardava de outro perfil: o banco do `isolado` nasce novo. Evidência:
  `cmj/settings/perfil.py:175`, `cmj/celery.py:47`, `cmj/settings/project.py:185`.
- INFRA-PRF-034 [implementado] No `isolado`, o único WebSocket é o do core: sem o do painel e sem o
  do chat, cujos módulos nem são importados. Evidência: `cmj/settings/perfil.py:176`,
  `cmj/asgi.py:25-41`.
- INFRA-PRF-035 [implementado] No `isolado`, a pasta `_templates/isolado/` é lida antes das pastas do
  v2018, inclusive da que o `TEMPLATE_MODE` acrescenta. Evidência: `cmj/settings/perfil.py:174`,
  `cmj/settings/frontend.py:25-36`.
- INFRA-PRF-036 [acordado] As rotas do `isolado` são uma lista explícita: entrar, sair, meu perfil,
  usuários, auditoria, `/django-admin/`, `/v6/` (Draft), `/arqadmin/`, saúde, versão, métricas e a
  API só do arq, do Draft, do login e da versão. O resto responde 404. O admin do Django segue sem os
  models do arq, como no portal (INFRA-ARQ-020). Enquanto a lista não existe, o perfil não sobe.
  Evidência: a criar.
- INFRA-PRF-037 [acordado] O `isolado` não chama nada fora dele: sem envio de e-mail, rede social,
  IA, YouTube, reCAPTCHA nem S3, mesmo com as chaves no ambiente. Evidência: a criar.
- INFRA-PRF-038 [acordado] O endereço do site, os hosts aceitos e as origens confiáveis do `isolado`
  vêm do ambiente dele, sem os valores do portal público como padrão. Evidência: a criar.
- INFRA-PRF-039 [acordado] As contas do `isolado` são criadas nele, com senha definida lá e sem o
  grupo de login social. Não há recuperação de senha por e-mail. Evidência: a criar.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-13): a peça não cria ponto de entrada, e o perfil só
retira. O `/api/version` passa a dizer a qualquer um o nome do perfil e os módulos (INFRA-PRF-008), o
que já se deduz do código, que é público, e das respostas das rotas.

## Dúvidas

- D1. Os models do arq saíram do admin do Django (INFRA-ARQ-020). Eles voltam no perfil `isolado`?
  Opções: não voltam, e o que as telas não fazem (classe raiz, `can_arqdoc`) continua pela API; ou
  voltam só nesse perfil. Recomendação: não voltam. Decisão (2026-12-13):
  não voltam.

## Fora do escopo

- O compose, o TLS, o backup e a atualização do servidor isolado.
- A remoção, do servidor público, do que o arq deixou no banco e nos arquivos.
