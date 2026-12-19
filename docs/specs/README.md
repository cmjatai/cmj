# Specs do PortalCMJ

Cada arquivo descreve uma capacidade: `docs/specs/<dominio>/<capacidade>.md`. Specs de comportamento
existente nascem com a skill `spec-legado`; specs de funcionalidade nova, com a skill `spec-nova`.
Este arquivo reúne as convenções comuns às duas, inclusive a varredura de segurança.

## Cabeçalho

```markdown
# <Domínio>: <capacidade>

Status: observado | desejado | acordado | implementado (ou combinação, explicada em uma linha)
Última verificação: AAAA-MM-DD (commit `<hash>`)
Código principal: `<caminhos>`
Testes: `<caminhos>` ou nenhum
Quando ler: Antes de <o que se vai fazer>.
```

`Quando ler:` é obrigatório e é o último campo: uma frase de até 30 palavras, que começa por
"Antes de" ou "Ao" e diz o gatilho, sem resumir a spec. É o que o índice mostra (seção Leitura).

## Marcadores

Regras:

- `[observado]`: veio da leitura do código. Não é regra de negócio aprovada.
- `[desejado]`: ainda não existe no código.
- `[acordado]`: confirmado explicitamente pelo responsável. Só mude para `[acordado]` com essa
  confirmação.
- `[implementado]`: foi acordado e tem teste.
- `[retirada]`: não vale mais. A entrada fica na spec, com uma frase: `Substituída por <ID>.` ou
  `Removida: <motivo>.` Não exige evidência, e nenhum teste ou código aponta para ela.

Uma regra `[observado]` pode ter teste de caracterização. Uma regra `[acordado]` com teste passa a
`[implementado]`.

Riscos de segurança (`-SEG-`):

- `[observado]`: por leitura do código.
- `[confirmado]`: por verificação local sem escrita.
- Não há marcador de corrigido: risco sanado sai da spec, conforme `Publicação`.

## IDs

- Prefixo do domínio e da capacidade, como `LOA-FASE-001`. Riscos usam o mesmo prefixo com `-SEG-`,
  como `PREFIXO-SEG-001`. Cada spec usa um prefixo só, e cada prefixo pertence a uma spec.
- `PREFIXO` é reservado para exemplos neste arquivo e nas skills.
- IDs são estáveis: nunca reutilize nem renumere. Regra que deixa de valer recebe `[retirada]`;
  não a apague. IDs `-SEG-` apagados não são reutilizados no
  mesmo branch.
- Cada regra e cada risco descrevem um comportamento verificável e têm ao menos uma evidência.
- A evidência em arquivo Python cita o símbolo, que não muda quando o código se desloca:
  `caminho.py::Classe.metodo`, `caminho.py::funcao`, `caminho.py::Classe` ou `caminho.py::NOME`
  (atribuição do módulo). O aninhado se junta por ponto, como em `Classe.Meta`. Nos demais arquivos
  (HTML, Vue, JS, CSS, YAML, shell), e no trecho Python fora de qualquer símbolo, ela cita a linha:
  `caminho.html:12` ou `caminho.html:12-20`. Escreva sempre o caminho inteiro, desde a raiz.
- Todo risco Crítico ou Alto aponta para uma dúvida `D<n>` que pede a decisão de correção.
- Diga como cada conclusão foi obtida quando não houve execução, por exemplo "por leitura do código".

## Ligação com os testes

Cada teste aponta a regra que cobre com `@pytest.mark.spec("<ID>")` (marcador registrado em
`pyproject.toml`). Para um arquivo inteiro: `pytestmark = [pytest.mark.spec("<ID>")]`.

O `python manage.py testes_alcance` usa essas ligações para dizer até onde uma tarefa testa
(`docs/specs/infra/testes.md`): o arquivo da evidência da regra (com símbolo ou com linha), o
`Código principal:` e o `Testes:` do cabeçalho decidem que testes rodam quando um arquivo muda.
Evidência ou cabeçalho desatualizado deixa o teste fora do alcance.

## Checagem

`python manage.py specs_check` cruza as specs com os testes e com as referências a IDs no
repositório. Use `--spec docs/specs/<dominio>/<capacidade>.md` para ver só os achados de uma spec. O
comando termina com código 1 se houver achado, e uma spec só está pronta sem achados. O CI
(`.github/workflows/ci.yml`) roda a mesma checagem em cada push e PR para o `master`, com
`python cmj/core/services/s_specs_check.py`, sem Django nem dependências.

| Código | Achado |
| --- | --- |
| SPEC-DUP | ID definido mais de uma vez |
| SPEC-FMT | ID fora do formato `PREFIXO-NNN`, ou marcador ausente ou inválido |
| SPEC-PREFIXO | Spec com mais de um prefixo, ou prefixo usado em duas specs |
| SPEC-CAB | Falta uma linha do cabeçalho, `Quando ler:` está vazio, ou um caminho de `Código principal:` ou `Testes:` não existe |
| SPEC-EVID | Regra sem evidência `` `arquivo.py::simbolo` `` ou `` `arquivo:linha` `` (exceto `[retirada]` e, com "a criar", `[desejado]` e `[acordado]`), ou evidência em arquivo inexistente, em linha além do fim dele ou em símbolo que ele não tem |
| SPEC-SEG | Risco `-SEG-` no `master`, ou risco Crítico ou Alto sem dúvida `D<n>` existente |
| TEST-ORFAO | Teste ligado a ID que não existe |
| TEST-ARG | `pytest.mark.spec` com argumento que não é string literal |
| TEST-FALTA | Regra `[implementado]` sem teste ligado |
| TEST-STATUS | Teste ligado a regra `[acordado]`, `[desejado]`, `[retirada]` ou a risco `-SEG-` |
| TEST-CAB | Arquivo de teste que liga IDs da spec, mas não está em `Testes:` (arquivo ou diretório) |
| REF-ORFA | Referência a ID inexistente em código, comentário, docstring ou documento |
| REF-RETIRADO | Referência a regra `[retirada]` fora de `docs/specs` |

Como a checagem lê:

- Uma regra é a linha `- ID [marcador]` ou `| ID [marcador] |`, mais as linhas indentadas que a
  seguem. Linhas dentro de blocos de código não contam.
- Nos testes Python vale `pytest.mark.spec("ID", ...)`, lido pela árvore sintática. Nos testes do
  v8 e do v2018 (`_frontend/v8/**/*.spec.js` e `_frontend/v2018/**/*.spec.js`) vale o título que
  começa por `'ID: '` ou `'ID, ID: '`.
- Nas referências, as abreviações `LOA-FASE-056, 057 e 064` e `LOA-EMD-070 a 073` contam com o
  prefixo do ID completo. Num intervalo, só as pontas são checadas. IDs de domínios que não têm spec
  são ignorados.

- O símbolo da evidência é conferido pela árvore sintática do arquivo: `def`, `async def` e `class`,
  inclusive aninhados, e a atribuição do módulo a um nome simples. Nome definido mais de uma vez
  vale se uma das definições existir. Atributo de classe não é símbolo: cite a classe.

A checagem não diz se o símbolo ou a linha citada como evidência ainda mostra o que a regra afirma,
nem se o teste cobre de fato a regra. Isso continua sendo revisão humana.

`python manage.py specs_check --frescor` (ou `python cmj/core/services/s_specs_manutencao.py`) é um
relatório à parte, que não falha nada: as specs cujo `Código principal:` teve commit depois da
`Última verificação` sem que a spec fosse alterada junto, as specs com mais de 2.500 palavras de
regras e as regras com mais de 80, a dividir quando forem alteradas.

## Leitura

`python cmj/core/services/s_specs_ler.py` (ou `python manage.py specs_ler`) imprime só as regras que
interessam, sem a evidência (`--evidencias` a mantém), em cinco modos, e a folha de acordo
(`docs/specs/infra/specs-ler.md`):

| Chamada | O que sai |
| --- | --- |
| `<arquivo>...` ou `<ID>...` | As regras em vigor que citam o arquivo, ou a regra do ID com as dúvidas que ela cita |
| `--diff [--base BRANCH]` | O mesmo para os arquivos que o branch alterou |
| `--diff --novas [--base BRANCH]` | Folha de acordo: só as regras que o branch criou ou alterou, para o responsável confirmar o `[acordado]` |
| `--spec <área>/<capacidade>.md` | As regras em vigor de uma spec, por seção |
| `--busca "palavras" [--area ÁREA]` | As regras em vigor com todas as palavras, sem contar caixa nem acento |
| `--indice [ÁREA]` | Uma linha por spec, com o título e o `Quando ler:` |

## Varredura de segurança

Escopo: o código que a capacidade toca e a infraestrutura que esse código alcança (arquivos,
volumes, comandos, cache, filas, índices). Não é auditoria do sistema inteiro. Achado fora do
recorte entra com uma evidência e a marca `fora do recorte`, sem aprofundar.

Para cada ponto de entrada (view, action, endpoint da API, consumer, task, command), responda:

1. **Acesso**: o que anônimo, autenticado sem vínculo, usuário de outro autor e operador conseguem
   ler ou gravar? Confira `public = [RP_LIST, RP_DETAIL]`, `permission_classes`, `@action` sem
   permissão própria, GET que altera estado e queryset sem filtro por dono (IDOR).
2. **Dados pela API**: o `autoapi` serializa todos os campos. Há CPF, e-mail, telefone,
   endereço, `owner`, tokens ou campos internos expostos? Algum filtro permite enumerar dados
   pessoais?
3. **Arquivos e volumes**: caminho montado com entrada do usuário, arquivo de mídia servido sem
   checagem, PDF ou relatório que embute arquivo local do servidor, upload sem validar tipo,
   temporário com nome previsível.
4. **Execução no servidor**: `subprocess`, `shell=True`, `os.system`, `eval`, template renderizado
   a partir de texto do usuário, SQL cru com interpolação, `extra()`, `RawSQL`.
5. **Saídas indiretas**: Solr, embeddings ou chat RAG com conteúdo não público, cache com chave que
   não inclui o usuário, consumer WebSocket sem checar `scope["user"]`, signal de rede social
   publicando conteúdo restrito, logs com dados pessoais.
6. **Configuração alcançada**: `config(...)` com default inseguro, `csrf_exempt`, CORS, task Celery
   que recebe caminho ou id e não revalida permissão, volume do compose em que a capacidade grava.
7. **Custo sem limite**: requisição anônima que dispara PDF, IA, OCR ou task cara.

Confirme falhas só no ambiente local e sem escrita. Nunca contra produção.

### Severidade

- **Crítica**: anônimo lê ou grava dado pessoal, lê arquivo do servidor ou executa código.
- **Alta**: autenticado ultrapassa seu escopo, ou anônimo provoca custo ou indisponibilidade.
- **Média**: vazamento de metadado, ou proteção que depende só de configuração.
- **Baixa**: falta de defesa em profundidade.

Crítica e Alta têm entrada completa. Média e Baixa cabem em uma linha:

```markdown
- PREFIXO-SEG-001 [Crítica] [observado] Quem alcança o quê, por qual caminho. Evidência:
  `arquivo.py::simbolo`. Impacto: o que vaza ou quebra. Mitigação existente: qual, ou nenhuma.
  Como foi obtido: leitura ou verificação local. Decisão: D<n>.
```

Sem achados, escreva em `Riscos de segurança` "Nenhum risco encontrado nos itens 1 a 7", com a data.

### Publicação

O repositório é público. Uma spec com risco Crítico ou Alto em aberto é, ela mesma, uma exposição:

- Escreva-a num branch local `<dominio>-<capacidade>`, faça commits só nele e nunca faça push nem
  merge. Avise o usuário de que a spec só pode ir para o `master` junto com a correção.
- Não transcreva valores de segredo, tokens, dados pessoais reais nem payload pronto. Descreva o
  vetor em uma frase.
- Ao confirmar um risco Crítico, avise o usuário imediatamente, sem esperar o fim da spec.
- O registro do risco não chega ao `master`, nem depois de sanado. Antes do squash do branch, apague
  a entrada `-SEG-` e a dúvida ligada a ela, e descreva o comportamento corrigido como regra comum
  `[implementado]`, sem citar a falha anterior. A mensagem do squash também descreve a regra nova,
  não a falha.
- O teste que cobre a correção também vai para o `master`. Dê a ele nome, docstring, comentários e
  mensagens de assert neutros, que descrevam o comportamento esperado e não o ataque. Por exemplo,
  `test_pdf_usa_apenas_arquivos_de_midia_permitidos`, e não
  `test_anonimo_nao_embute_arquivo_do_servidor`.

Requisitos de segurança de funcionalidade nova, escritos antes do código, não são falha em produção:
são regras comuns, sem `-SEG-`, e vão ao `master` normalmente (veja a skill `spec-nova`).
