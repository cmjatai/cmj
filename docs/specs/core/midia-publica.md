# Core: rota pública de mídia

Status: implementado
Última verificação: 2026-12-12 (branch `core-midia-publica`, sobre o commit `49414695e`)
Código principal: `cmj/core/services/s_midia_publica.py`, `cmj/core/views.py` (`MediaPublicView`),
`cmj/core/urls.py`, `docker/nginx/cmj_docker.conf`
Testes: `cmj/core/tests/test_midia_publica.py`
Quando ler: Antes de mexer na rota pública `/media/` ou no `X-Accel-Redirect`.

`/media/<caminho>` entrega, sem login, os arquivos públicos da mídia: logotipo, fotografias e
miniaturas. Na produção, a aplicação só confere o caminho e indica um local interno do nginx, que
manda os bytes. Esta spec diz que caminhos a rota aceita e como eles chegam ao nginx.

## Escopo

A `MediaPublicView` e o `CaminhoDeMidia`, que concentra a regra. A entrega dos arquivos de um
registro pela API, com a permissão de cada um, está em `docs/specs/api/arquivos.md`, e a mídia do
cms, em `docs/specs/cms/midia.md`.

## Regras

- CORE-MID-001 [implementado] O caminho aceito é entregue pelo nginx, no local interno
  `/mediaredirect/`. O cabeçalho `X-Accel-Redirect` leva o caminho codificado, porque o nginx o
  decodifica: assim ele abre exatamente o caminho que a aplicação conferiu, inclusive com espaço,
  acento, `?`, `#` ou `%` no nome. Com `DEBUG`, o Django lê e devolve o arquivo. Evidência:
  `cmj/core/services/s_midia_publica.py:49-53`, `cmj/core/views.py:996-997`,
  `cmj/core/views.py:1016`, `docker/nginx/cmj_docker.conf:81-88`.
- CORE-MID-002 [implementado] Caminho que contém `private` responde 404, sem indicar arquivo. É a
  pasta dos arquivos que só saem pela API ou pela tela do registro, depois da permissão. Evidência:
  `cmj/core/services/s_midia_publica.py:41-47`, `cmj/core/views.py:992-994`, `sapl/utils.py:1020`,
  `cmj/draft/models.py:93`.
- CORE-MID-003 [implementado] A rota só aceita caminho de leitura única, e responde 404 aos demais:
  o que ainda muda ao ser decodificado, o que tem `..` como trecho inteiro e o que tem barra
  invertida ou caractere de controle. Vale também com `DEBUG`. Nome com `..` no meio, como
  `ata..pdf`, é aceito. (executado) Em 2026-12-12, no banco de desenvolvimento, nenhum dos 174.420
  arquivos registrados tinha `%` no nome, e 676 tinham `..` dentro do nome. Evidência:
  `cmj/core/services/s_midia_publica.py:21-30`, `cmj/core/views.py:992-994`.
- CORE-MID-004 [implementado] A cópia original de um arquivo, guardada numa pasta paralela de
  prefixo `original__`, responde 404 nesta rota, mesmo que o arquivo seja público. Ela só sai pela
  API, para o superusuário (API-ARQ-011). Nome de arquivo com `original__` no meio é aceito.
  Evidência: `cmj/core/services/s_midia_publica.py:32-39`, `cmj/core/views.py:992-994`,
  `sapl/utils.py:267-277`, `sapl/utils.py:288-290`.

## Requisitos de segurança

- Ponto de entrada único, por GET, sem login: não grava nem recebe nada além do caminho.
- A conferência e a entrega usam o mesmo caminho (CORE-MID-001 e 003).
- A rota não decide permissão de registro: o que depende de permissão fica na pasta privada e sai
  por outra rota (CORE-MID-002), e a cópia original segue a permissão da API (CORE-MID-004).

## Dúvidas

Nenhuma dúvida em aberto.

## Fora do escopo

- Onde cada model grava os arquivos (`upload_to`) e quais deles são públicos.
- A configuração do proxy da frente da produção, que fica fora do repositório.
