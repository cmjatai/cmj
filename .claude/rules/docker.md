---
paths:
  - "docker/**"
  - "solr/**"
  - ".github/**"
---

# Docker

Produção simulada (imagem da produção, isolada do dev, só localhost, com a mídia do dev):
`sudo docker/prodsim/up.sh` (aceita `--green` e `--no-build`), `smoke.sh`, `midia.sh`,
`db-from-dev.sh` e `down.sh`. Portal em `https://localhost:8443`, Grafana em 3001 e Prometheus em
9091. Detalhes, e o deploy blue/green da produção (`docker/deploy.sh`), em
`docs/backend/monitoramento.md`.

Servidor do arq (perfil `isolado`, na rede interna, build por `git clone`): `sudo docker/arq/up.sh`
(aceita `--no-build`) e `down.sh`, com os valores do servidor em `docker/arq/compose.env`, que o
primeiro `up.sh` cria do exemplo (`docs/specs/infra/servidor-arq.md`).

- **IP do cliente**: a aplicação lê `X-Real-IP`. O nginx do container o define nos três blocos de
  proxy (telas, API e WebSocket) e só aceita o valor do proxy da frente em conexão local ou
  privada (`real_ip_header`). Não redefina o cabeçalho num bloco só.
