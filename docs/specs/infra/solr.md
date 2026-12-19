# Infra: Solr na subida do container

Status: implementado
Última verificação: 2026-12-14 (commit `a50725f90`)
Código principal: `docker/solr_cli.py`, `docker/wait-for-solr.sh`, `docker/start.sh`, `docker/start-dev.sh`
Testes: `cmj/core/tests/test_solr_subida.py`
Quando ler: Antes de mexer no `docker/solr_cli.py` ou no `docker/wait-for-solr.sh`.

## Visão geral

Com `USE_SOLR=True`, a subida do container espera o Solr responder (`wait-for-solr.sh`, até 60
tentativas) e cria o que falta nele (`solr_cli.py`). Com `IS_ZK_EMBEDDED=True`, o `solr_cli.py` grava
antes o `security.json` no ZooKeeper embutido do Solr, com o usuário e a senha do `SOLR_URL`.

## Regras

- INFRA-SOL-001 [implementado] Usuário e senha do `SOLR_URL` são ASCII e aceitam símbolos. O espaço, a
  barra invertida e os que têm papel na URL (`@ : / ? # [ ] %`) vão codificados com `%`, forma que o
  `solr_cli.py`, o `curl` (com `-g`, sem expandir chaves) e o `requests` leem igual. O esquema vale
  em maiúsculas ou minúsculas. Evidência: `docker/solr_cli.py::EnderecoDoSolr`,
  `docker/wait-for-solr.sh:23`.
- INFRA-SOL-002 [implementado] Endereço fora do formato `http(s)://usuario:senha@servidor:porta`
  (usuário e senha opcionais sem o ZooKeeper embutido) é recusado pelo `solr_cli.py` antes de
  qualquer requisição, com mensagem que não repete o endereço; `%` que não é seguido de dois
  hexadecimais também é recusado. O log dos scripts mostra `***` no lugar da senha, e não repete o
  endereço em que ela não é reconhecida. Evidência: `docker/solr_cli.py::EnderecoDoSolr.do_texto`,
  `docker/start.sh:51`.
- INFRA-SOL-003 [implementado] Com o ZooKeeper embutido, o `solr_cli.py` exige usuário e senha, grava
  o `security.json` na porta 9983 do servidor do `SOLR_URL`, com o acesso anônimo bloqueado, e
  confere que o nó existe. Falha em qualquer passo é erro. Evidência:
  `docker/solr_cli.py::BasicAuthDoZkEmbutido`.
- INFRA-SOL-004 [implementado] Na subida da produção, com `IS_ZK_EMBEDDED=True`, o container encerra
  antes do Celery e do nginx quando o endereço é recusado (antes mesmo da espera) ou quando a senha
  não é gravada. A falha na criação das coleções, depois da senha gravada, sai com o código 3 e a
  subida segue. Sem o ZooKeeper embutido, a subida segue. O `start-dev.sh` não encerra. Evidência:
  `docker/start.sh:76`, `docker/start.sh:92`,
  `docker/solr_cli.py:493`.
- INFRA-SOL-005 [implementado] A senha do Solr não vai na linha de comando dos processos da subida: o
  `solr_cli.py` lê o `SOLR_URL` do ambiente, passado só a ele e à espera, e o `wait-for-solr.sh`
  entrega a URL ao `curl` pela entrada padrão. Evidência: `docker/wait-for-solr.sh:23`,
  `docker/start.sh:81`, `docker/solr_cli.py::url`.

## Fora do alcance

- A espera pelo Solr que não responde: a subida segue sem rodar o `solr_cli.py`. Evidência:
  `docker/start.sh:97`.
