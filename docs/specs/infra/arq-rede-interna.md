# Infra: arq e auditoria só na rede interna

Status: implementado
Última verificação: 2026-12-13 (sobre o commit `2dc8cfa13`)
Código principal: `docker/nginx/cmj_docker.conf`, `docker/start.sh`,
`cmj/core/services/s_arq_rede_interna.py`, `cmj/core/services/s_exclusao_usuario.py`,
`cmj/arq/admin.py`, `cmj/core/admin.py`, `cmj/core/views_auth.py`, `_templates/v2018/base.html`
Testes: `cmj/arq/tests/test_rede_interna.py`, `cmj/core/tests/test_exclusao_usuario.py`,
`cmj/arq/tests/test_exclusao_usuario.py`
Quando ler: Antes de criar rota que mostre dado do arq ou de mexer na exclusão de usuário ou nos
`location` do `cmj_docker.conf`.

O `cmj/arq` guarda documentos administrativos que só interessam a quem trabalha na Câmara. O nginx do
container só entrega as telas e a API dele, e as telas de auditoria, a quem chega de uma lista de
faixas de rede definida no servidor. As telas do arq e as de auditoria também não mandam endereço
nem título ao Google Analytics, e a exclusão de um usuário não mostra os registros dele.

## Escopo

As telas em `/arqadmin/`, a API em `/api/arq/`, as duas telas de auditoria (`/sistema/auditlog/` e
`/django-admin/core/auditlog/`), os models do arq no admin do Django, a exclusão de usuário, no
admin e em `/sistema/usuario/<pk>/delete`, e o Google Analytics do `base.html` do v2018. A classe que
monta a lista fica em `cmj/core/services/`, ao lado da `s_versao.py`, e roda como script na subida do
container, sem Django.

## Regras

### Rotas restritas

- INFRA-ARQ-001 [implementado] As telas do arq, tudo o que começa por `/arqadmin/`, só respondem a
  cliente de uma faixa da lista. Evidência: `docker/nginx/cmj_docker.conf:131-135`.
- INFRA-ARQ-002 [implementado] Na API, tudo o que começa por `/api/arq/` segue a mesma restrição: rota
  nova do arq nasce restrita. O Draft, que é público, fica em `/api/draft/` (ARQ-DFT-148). Evidência:
  `docker/nginx/cmj_docker.conf:137-141`.
- INFRA-ARQ-003 [implementado] As telas de auditoria, `/sistema/auditlog/` e
  `/django-admin/core/auditlog/`, seguem a mesma restrição. O resto de `/sistema/` e do
  `/django-admin/` não: a administração continua acessível de fora, com login. Evidência:
  `docker/nginx/cmj_docker.conf:143-153`.
- INFRA-ARQ-004 [implementado] Quem está fora da lista recebe 403 do nginx, e a requisição não chega
  à aplicação. Quem está na lista passa pelo login e pelas permissões de sempre. Evidência:
  `docker/nginx/cmj_docker.conf:131-153`.
- INFRA-ARQ-005 [implementado] O endereço comparado é o do cliente, resolvido pelo `real_ip` a
  partir do proxy da frente (API-AUTH-009). Os blocos restritos não definem cabeçalho: entregam a
  requisição aos mesmos blocos de proxy das outras rotas. Evidência:
  `docker/nginx/cmj_docker.conf:20-26`, `docker/nginx/cmj_docker.conf:125-153`.
- INFRA-ARQ-006 [implementado] O nginx responde 400, em qualquer rota, a caminho com segmento `..`,
  também codificado, ou com caractere de controle. Ele escolhe o bloco pelo caminho já resolvido e
  entrega à aplicação o endereço como veio: com a recusa, os dois leem o mesmo. Nos parâmetros, o
  `..` é aceito. Evidência: `docker/nginx/cmj_docker.conf:28-34`.

### Lista de faixas

- INFRA-ARQ-010 [implementado] A lista vem da variável `ARQ_REDE_INTERNA`, no ambiente do servidor:
  endereços ou faixas CIDR, IPv4 ou IPv6, separados por vírgula ou espaço. O `start.sh` a transforma
  no arquivo que o nginx inclui. O repositório não traz faixa nenhuma. A variável é fixada na criação
  do container: mudança nela vale no próximo `docker/deploy.sh`, e não num `docker restart`.
  Evidência:
  `cmj/core/services/s_arq_rede_interna.py::RedeInternaDoArq.from_ambiente`,
  `cmj/core/services/s_arq_rede_interna.py::ListaDeFaixas.para_o_nginx`, `docker/start.sh:116-118`,
  `docker/docker-compose.yaml:83`, `docker/docker-compose.yaml:123`, `docker/.env.example:31-35`.
- INFRA-ARQ-011 [implementado] Sem a variável, ou sem nenhuma faixa válida nela, as rotas restritas
  respondem 403 a todos. A imagem já traz o arquivo vazio. Evidência:
  `cmj/core/services/s_arq_rede_interna.py:108-123`, `docker/Dockerfile:56-57`.
- INFRA-ARQ-012 [implementado] Entrada que não é endereço nem faixa é ignorada, com aviso no log da
  subida, e as válidas continuam valendo. Evidência:
  `cmj/core/services/s_arq_rede_interna.py::RegraDeFaixa.conferir`,
  `cmj/core/services/s_arq_rede_interna.py::RedeInternaDoArq.gravar`.
- INFRA-ARQ-013 [implementado] Faixa mais larga que `/8` em IPv4 ou `/32` em IPv6 é recusada, com
  aviso. Evidência: `cmj/core/services/s_arq_rede_interna.py::RegraDeFaixa.conferir`.
- INFRA-ARQ-014 [implementado] Faixa que cruza a rede do próprio container é recusada, com aviso:
  sem o cabeçalho do proxy da frente, o endereço visto pelo nginx é o do gateway dessa rede, e todo
  visitante pareceria interno. Evidência:
  `cmj/core/services/s_arq_rede_interna.py::RedesDoContainer`,
  `cmj/core/services/s_arq_rede_interna.py::RegraDeFaixa.conferir`.
- INFRA-ARQ-015 [implementado] A lista é esvaziada antes de ser refeita a cada subida. Uma falha ao
  montá-la deixa as rotas restritas fechadas e não impede o resto do portal de subir. Evidência:
  `cmj/core/services/s_arq_rede_interna.py::RedeInternaDoArq.gravar`,
  `cmj/core/services/s_arq_rede_interna.py:125-129`, `docker/start.sh:116-118`.

### Admin do Django

- INFRA-ARQ-020 [implementado] Nenhum model do arq está no admin do Django. Classes e documentos são
  cadastrados pelas telas de `/arqadmin/`, inclusive a classe raiz. Toda classe aberta mostra os
  documentos dela e os botões de adicionar, um a um e em lote: o campo `can_arqdoc` não condiciona
  mais a tela. Evidência: `cmj/arq/admin.py:1-2`.

### Exclusão de usuário

Documento e classe do arq e Draft protegem o usuário a que estão ligados: ele não pode ser excluído.
Os outros registros com dono, do portal todo, fazem o mesmo.

- INFRA-ARQ-021 [implementado] A exclusão de usuário no admin informa quantos registros do arq e do
  Draft a impedem, por tipo, sem título nem descrição. Evidência:
  `cmj/core/admin.py::UserAdmin.get_deleted_objects`,
  `cmj/core/services/s_exclusao_usuario.py::RegistrosProtegidos.resumir`.
- INFRA-ARQ-022 [implementado] Em `/sistema/usuario/<pk>/delete`, o usuário com registros protegidos
  não é excluído, e a tela volta à confirmação com a quantidade de cada tipo, de qualquer app, sem
  título nem descrição. Vale para o POST da tela e para o método HTTP DELETE. Evidência:
  `cmj/core/views_auth.py::UserCrud.DeleteView`.
- INFRA-ARQ-023 [implementado] O log da recusa leva os ids de quem pediu e de quem seria excluído e
  a quantidade de cada tipo. O `ProtectedError` do Django, que traz o título dos registros no texto,
  não chega ao log. Evidência: `cmj/core/services/s_exclusao_usuario.py:81-115`.
- INFRA-ARQ-024 [implementado] A quantidade vem de contagens no banco, antes da exclusão, sem carregar
  os registros: há conta com centenas de milhares. O registro ligado duas vezes ao usuário, como dono
  e como último a alterar, conta uma vez. Se a contagem não achar nada e o Django recusar, como
  quando o registro protege outro que sairia junto com o usuário, a resposta é a mesma, com a
  contagem tirada da recusa. Evidência:
  `cmj/core/services/s_exclusao_usuario.py::RegistrosProtegidos`,
  `cmj/core/services/s_exclusao_usuario.py::ExclusaoDeUsuario._excluir_ou_impedimentos`.

### Google Analytics

- INFRA-ARQ-030 [implementado] O Google Analytics só é carregado para visitante anônimo, fora do
  `DEBUG`. Evidência: `_templates/v2018/base.html:165-166`.
- INFRA-ARQ-031 [implementado] A tela de login não o carrega: o endereço dela leva, em `next`, o da
  página pedida. Evidência: `_templates/v2018/core/user/login.html:11-12`.
- INFRA-ARQ-032 [implementado] A página anterior informada ao Analytics, quando é do próprio portal,
  é só o endereço do site, sem caminho nem parâmetros. A de outro site segue como o navegador a
  informa. Evidência: `_templates/v2018/base.html:201-205`.

## Conferência de ponta a ponta

O `docker/prodsim/smoke.sh` confere as regras 001 a 006, 010 e 014 na imagem da produção, com uma faixa
fictícia: negado de fora, pelo gateway do docker e com cabeçalho de IP forjado; entregue à aplicação
para quem está na faixa; Draft e resto da administração abertos; faixa da rede do container recusada.
Da 006, só o segmento `..`: o caractere de controle fica com o teste. O roteiro do deploy está em
`docs/backend/monitoramento.md`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-13) no que esta spec cobre.

## Dúvidas

Nenhuma em aberto. Decididas pelo responsável em 2026-12-13: resposta 403; auditoria restrita, com o
resto de `/sistema/` e do `/django-admin/` aberto; arq fora do admin; Analytics fora do login.

## Fora do escopo

- O Draft (`/v6/draft`, o endereço anterior `/v6/arq/draft` e `/api/draft/`), que continua público, com
  login ([draft.md](../draft/draft.md)).
- O proxy da frente da produção e o fail2ban.
- O tratamento do `ProtectedError` nas outras telas do CRUD genérico (`sapl/crud/base.py`).
- O ambiente de desenvolvimento, em que o `runserver` responde sem o nginx do container.
