# Infra: memória dos workers do gunicorn

Status: implementado
Última verificação: 2026-12-09 (branch `memoria-processos`, sobre o commit `c1210f806`)
Código principal: `docker/gunicorn.conf.py`, `cmj/core/services/s_gunicorn.py`, `cmj/core/forms.py`,
`cmj/search/forms.py`, `sapl/materia/dashboards.py`
Testes: `cmj/core/tests/test_gunicorn.py`
Quando ler: Antes de mexer em `docker/gunicorn.conf.py` ou de criar formulário com escolhas vindas
do banco.

O que o mestre do gunicorn faz, com `--preload`, para que os workers criados por fork continuem
compartilhando com ele a memória da carga do Django, e o que o código importado pelas rotas não
pode fazer por causa disso.

## Escopo

Os hooks do gunicorn em `docker/gunicorn.conf.py` (`when_ready` e `pre_fork`), uma classe de
serviço em `cmj/core/services/` chamada por eles, e as listas de escolha do legado que eram
calculadas ao importar os módulos alcançados pelas rotas: anos com matéria na busca
(`cmj/search/forms.py`) e no dashboard (`sapl/materia/dashboards.py`), anos com norma na busca
(`cmj/search/forms.py`) e usuários no filtro da auditoria (`cmj/core/forms.py`). O número de
workers (`GUNICORN_WORKERS`, `docs/specs/infra/celery.md`) e o `--max-requests` ficam em
`docker/start_gunicorn.sh` e não mudam aqui.

## Regras

- INFRA-GUN-001 [implementado] Antes de cada fork, o mestre congela os objetos do Python
  (`gc.freeze()`): o coletor de lixo dos workers não os percorre e não os copia, e as páginas de
  memória da carga continuam compartilhadas com o mestre. Vale também para o worker que substitui um
  reciclado pelo `--max-requests`. Evidência: `docker/gunicorn.conf.py::pre_fork`,
  `cmj/core/services/s_gunicorn.py::MestreDoGunicorn.congelar_objetos`.
- INFRA-GUN-002 [implementado] Com `--preload`, o mestre monta as rotas no `when_ready`, antes de fechar
  as conexões e antes do primeiro fork: o urlconf, a API gerada e os filtros chegam prontos aos
  workers, em vez de cada worker montá-los na primeira requisição. A conexão com o banco aberta
  nessa montagem é fechada logo depois, com as da carga. Evidência:
  `docker/gunicorn.conf.py::when_ready`,
  `cmj/core/services/s_gunicorn.py::MestreDoGunicorn.montar_rotas`.
- INFRA-GUN-003 [implementado] Montar as rotas não consulta o banco, exceto os tipos de conteúdo do
  formulário de tipo de proposição, que só mudam com migration, e a migration chega com o deploy,
  que sobe a cor de novo. O que fosse consultado ali ficaria congelado no mestre até a cor
  reiniciar. Verificado pelas consultas feitas ao montar as rotas num processo à parte. Evidência:
  `sapl/materia/forms.py::TipoProposicaoForm`.
- INFRA-GUN-004 [implementado] As escolhas de anos com matéria (busca e dashboard), de anos com norma
  (busca) e de usuários (filtro da auditoria) são calculadas ao montar o formulário: ano e usuário
  novos aparecem na próxima tela, sem esperar a cor reiniciar. Evidência:
  `cmj/search/forms.py::MateriaSearchForm`, `sapl/materia/dashboards.py::MateriaFilterSet`,
  `cmj/search/forms.py::NormaSearchForm.__init__`, `cmj/core/forms.py::AuditLogFilterSet`.
- INFRA-GUN-005 [implementado] Antes dos forks, o mestre fecha as conexões com o banco e também o
  pool de conexões do psycopg, que a produção usa e a montagem das rotas abre. Fechar só a
  conexão a devolveria ao pool, que ficaria aberto no mestre: cada worker o herdaria sem as threads
  que o mantêm e com o socket do mestre, o mesmo dos outros workers. Evidência:
  `docker/gunicorn.conf.py::when_ready`,
  `cmj/core/services/s_gunicorn.py::MestreDoGunicorn.fechar_conexoes_do_banco`.

## Requisitos de segurança

Nenhum ponto de entrada novo. As listas de INFRA-GUN-004 mostram o mesmo conteúdo de antes, nas
mesmas telas e para os mesmos usuários; muda só o momento em que são calculadas. Custo: a busca de
matérias e a de normas são públicas, e cada formulário montado passa a consultar os anos (~6 ms e
~2 ms no banco de desenvolvimento, com a cópia da produção), consulta menor do que a própria busca
feita na mesma requisição.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-09).

## Dúvidas

- D1. Montar as rotas no mestre congela até a cor reiniciar as listas que o legado calculava ao
  importar os formulários (hoje cada worker as refazia ao ser reciclado, a cada ~20 min). Opções:
  só `gc.freeze()`; rotas no mestre aceitando as listas congeladas; rotas no mestre com as listas
  calculadas ao montar o formulário. Recomendação: a terceira. Decisão (2026-12-09): a terceira.

## Decisões

- 2026-12-09: a cor ativa chegou a 10,9 GiB de memória anônima no expediente, perto do teto de
  13 GiB, e os 12 workers do gunicorn somavam 4,24 GiB de PSS, dos quais 4,13 privados: o
  `--preload` quase não economizava. Medição com o gunicorn no host, 4 workers, banco de
  desenvolvimento e a mesma carga de 519 requisições (memória privada por worker; PSS do mestre e
  dos workers somados): como antes, 273 MiB e 1.362 MiB; só `gc.freeze()`, 204 e 1.087; só as
  rotas no mestre, 237 e 1.339; os dois juntos, 79 e 685. Uma medida sem a outra ganha pouco:
  sem o congelamento, o coletor de lixo do worker copia o que o mestre montou; sem as rotas, o
  worker monta sozinho quase tudo o que usa. Desligar o coletor de lixo durante a carga não ganhou
  nada além do `gc.freeze()` e ficou de fora.
- 2026-12-09: na produção simulada (`DEBUG=False`), a primeira versão, que só fechava a conexão,
  passou no `smoke.sh` e falhou sob carga: com 4 requisições em paralelo, respostas 500 e esperas
  de 30 s, o tempo limite do pool. Reproduzido no host com o pool ligado (73 respostas 500 em 173;
  o master, nas mesmas condições, nenhuma) e corrigido pela INFRA-GUN-005. Os testes rodam sem o
  pool; o da INFRA-GUN-005 liga o pool num processo à parte.

## Fora do escopo

- Número de workers do gunicorn e `--max-requests` (API-CUS-012).
- O mesmo congelamento no processo principal de cada nó do Celery, antes de o pool criar os
  filhos: fica para depois da medição do gunicorn na produção.
