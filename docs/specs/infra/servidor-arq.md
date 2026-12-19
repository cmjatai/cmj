# Infra: servidor do arq

Status: implementado
Última verificação: 2026-12-15 (commit `f20a88432`)
Código principal: `docker/docker-compose-arq.yaml`, `docker/arq/_comum.sh`, `docker/arq/up.sh`, `docker/arq/down.sh`, `docker/arq/gen-cert.sh`, `docker/arq/nginx-front.conf.template`, `docker/arq/compose.env.example`, `docker/arq/cmj.env.example`
Testes: `cmj/core/tests/test_servidor_arq.py`
Quando ler: Antes de mexer em `docker/arq/` ou no `docker/docker-compose-arq.yaml`.

## Visão geral

O arq roda num servidor próprio, na rede interna, com o perfil de implantação `isolado`
(`docs/specs/infra/perfis.md`): login, Draft e arq. O servidor faz o build da imagem a partir de um
`git clone` do repositório e sobe com `sudo docker/arq/up.sh`. O alvo é o arq funcionar com o que ele
precisa: aplicação, banco, Redis, Solr e um nginx na frente, com TLS.

Os valores do servidor (nome, IP, faixa da rede interna, pasta da mídia) ficam em
`docker/arq/compose.env`, fora do repositório.

## Regras

- INFRA-SRV-001 [implementado] O compose sobe cinco serviços: a aplicação, com
  `PERFIL_DE_IMPLANTACAO=isolado` escrito no `environment` e a coleção do arq no Solr; o banco, o
  Redis e o Solr, com os nomes de serviço da produção; e o front. Todos voltam sozinhos quando o
  servidor religa. Evidência: `docker/docker-compose-arq.yaml:61`,
  `docker/docker-compose-arq.yaml:58`.
- INFRA-SRV-002 [implementado] Só o front publica porta no servidor (HTTP e HTTPS). Banco, Redis,
  Solr e aplicação só se alcançam pela rede do compose. Evidência:
  `docker/docker-compose-arq.yaml:100`.
- INFRA-SRV-003 [implementado] O porte parte reduzido: 2 workers do gunicorn, os nós `geral` e `ocr`
  do Celery (as filas que o perfil usa), sem beat, e 1 GiB de heap no Solr. Workers, nós e heap
  mudam no `compose.env` (`docs/specs/infra/celery.md`, INFRA-CEL-011). Evidência:
  `docker/docker-compose-arq.yaml:71`, `docker/docker-compose-arq.yaml:42`.
- INFRA-SRV-004 [implementado] Sem o `docker/arq/compose.env`, qualquer script da pasta o cria a
  partir do exemplo, pede o preenchimento e termina sem chamar o docker. Evidência:
  `docker/arq/_comum.sh:15`.
- INFRA-SRV-005 [implementado] O `up.sh` cria o `.env` da aplicação (`docker/arq/cmj.env`) na
  primeira subida: `SECRET_KEY` gerada ali, `BASE_URL` com `https://`, o nome e a porta quando ela
  não é a 443, e `ALLOWED_HOSTS` com o nome e o IP, no formato que o perfil exige (INFRA-PRF-038). O
  arquivo que já existe não é trocado. Evidência: `docker/arq/up.sh:15`,
  `docker/arq/_comum.sh:31`.
- INFRA-SRV-006 [implementado] O certificado do front é autoassinado, vale para o nome e o IP do
  servidor (só o IP, quando o nome é o próprio IP) e só é gerado de novo com `gen-cert.sh --force`.
  Evidência: `docker/arq/gen-cert.sh:13`, `docker/arq/gen-cert.sh:7`.
- INFRA-SRV-007 [implementado] O front informa à aplicação o IP da estação em `X-Real-IP`, nas telas,
  na API e no WebSocket. A requisição feita do próprio servidor chega pelo gateway da rede do
  docker, que a `ARQ_REDE_INTERNA` não pode conter (INFRA-ARQ-014): ela conta como vinda do IP do
  servidor na rede interna. Evidência: `docker/arq/nginx-front.conf.template:7`.
- INFRA-SRV-008 [implementado] Com a mídia numa pasta do servidor (`ARQ_MIDIA_DIR`), o `up.sh` não
  sobe se a pasta não existe: o docker criaria uma vazia no lugar do disco que não montou.
  Evidência: `docker/arq/up.sh:28`.
- INFRA-SRV-009 [implementado] O `compose.env`, o `cmj.env` e a pasta `certs/` não entram no
  repositório (`.gitignore`) nem na imagem (`.dockerignore`). Evidência:
  `docker/arq/compose.env.example:2`.

## Fora do escopo

- Carga do banco e da mídia da produção, virada e backup: partes seguintes desta frente.
- Endurecimento do servidor (firewall, saída negada, CA interna, pacote de imagens sem internet):
  fora do alvo por decisão do responsável em 2026-12-15.
- As regras do perfil `isolado`, em `docs/specs/infra/perfis.md`.
