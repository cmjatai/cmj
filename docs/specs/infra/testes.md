# Infra: até onde testar

Status: implementado (o comando, o alcance calculado e a seleção por regra) e acordado (as regras de
processo, INFRA-TST-030 a 036, que não têm teste)
Última verificação: 2026-12-18 (branch `infra-specs-evidencia-simbolo`, sobre o commit `12245d41e`)
Código principal: `cmj/core/services/s_testes_alcance.py`, `cmj/core/services/testes_alcance.toml`,
`cmj/core/management/commands/testes_alcance.py`, `conftest.py`
Testes: `cmj/core/tests/test_testes_alcance.py`
Quando ler: Antes de mexer no `conftest.py` da raiz, criar gatilho ou escrever teste que varre o
código inteiro, que entra nas sentinelas.

Uma tarefa roda os testes que têm ligação com o que ela alterou, e para ali. A ligação não é
julgamento da sessão: o comando `testes_alcance` a calcula a partir do diff do branch e do grafo que
as specs já guardam e o `specs_check` confere, do arquivo de código à regra (pelo arquivo da
evidência e pelo `Código principal:`) e da regra ao teste (por `pytest.mark.spec` e pelo
`Testes:`).

Os testes se organizam em quatro degraus:

| Degrau | Quando | Alcance | Repetição |
| --- | --- | --- | --- |
| 0. Estático | sempre | `check`, checagem de migrations, `specs_check`, black e isort | livre |
| 1. Foco | durante a edição | o teste da regra em mãos | livre; é o único que se repete |
| 2. Regras tocadas | no fim de cada parte, antes do commit | o que o comando calcula | uma vez por parte |
| 3. Largo | só com gatilho no diff ou a pedido | a suíte de referência | uma vez por branch, antes do squash |

## Escopo

Serviço `cmj/core/services/s_testes_alcance.py`, no `cmj.core`, ao lado do `s_specs_check.py`, de
quem reusa a leitura das specs e dos marcadores. Só usa a biblioteca padrão. Pontos de entrada: o
comando `python manage.py testes_alcance`, a execução direta do arquivo do serviço e a opção
`--spec-id` do pytest, no `conftest.py` da raiz. A configuração do que não vem das specs (gatilhos
do degrau 3, sentinelas, variável de ambiente de um teste, o que é documento ou saída de build)
fica em `cmj/core/services/testes_alcance.toml`.

Medição que motivou a spec, nos registros das sessões de 2026-12-05 a 14: 650 execuções de pytest
somaram 12,6 horas de espera, e 7,4 delas foram em execuções de dois ou mais apps, várias repetidas
como laço de edição.

Aferição de 2026-12-14: o que o comando lista hoje para os arquivos de seis commits já publicados,
cada um o squash de uma tarefa inteira. A contagem é de funções de teste, sem os casos de
`parametrize`.

| Commit | Arquivos fora de `dist/` | Degrau 2 | Os mesmos arquivos de teste, inteiros | Degrau 3 |
| --- | --- | --- | --- | --- |
| `bd261812b` (compilação) | 6 | 20 | 20 | não roda |
| `4bbd78877` (LOA, devolução) | 9 | 162 | 400 | não roda |
| `c6950596b` (contas e token) | 52 | 233 | 574 | não roda |
| `f2d7c47b1` (capa do v8) | 77 | 226 e o Vitest do v8 | 384 | não roda |
| `9d85ff393` (pesquisa de documentos) | 61 | 370 e os testes do v8 e do v2018 | 717 | não roda |
| `2a8de873d` (perfis de implantação) | 98 | 387 | 1.162 | gatilhos `conftest.py` e `cmj/settings/perfil.py` |

A aferição é de antes das sentinelas (INFRA-TST-022), que somam poucos testes a cada degrau 2.

O CI não muda: continua rodando o `specs_check` e os testes do v8 e do v2018.

## Regras

O comando:

- INFRA-TST-001 [implementado] O comando calcula o alcance para os arquivos que o branch alterou:
  os commits desde o ponto comum com a base (`--base`, padrão `master`; se o nome só existe no
  remoto, vale `origin/<base>`), as alterações sem commit e os arquivos novos. Roda pelo
  `manage.py` e também direto, sem Django nem dependência do projeto. Evidência:
  `cmj/core/services/s_testes_alcance.py::DiffDoBranch`,
  `cmj/core/management/commands/testes_alcance.py::Command.handle`,
  `cmj/core/services/s_testes_alcance.py::LinhaDeComando.principal`.
- INFRA-TST-002 [implementado] A saída traz os quatro degraus em ordem, com os comandos prontos de
  cada um e, para cada alvo, a ligação que o trouxe (`teste <- regras <- arquivo do diff`).
  `--json` dá a mesma informação em JSON, e `--arquivos` calcula para uma lista de arquivos no
  lugar do diff. Evidência: `cmj/core/services/s_testes_alcance.py::RelatorioDoPlano`,
  `cmj/core/services/s_testes_alcance.py::LinhaDeComando`.
- INFRA-TST-003 [implementado] O degrau 0 traz: `manage.py check` quando o diff tem arquivo que não
  é documento nem saída de build; `makemigrations --check --dry-run` quando toca model ou
  migration; `specs_check` quando toca spec, arquivo de teste ou arquivo citado em spec; black e
  isort nos arquivos Python alterados que existem. Evidência:
  `cmj/core/services/s_testes_alcance.py::MontadorDoPlano`.
- INFRA-TST-004 [implementado] O degrau 1 sai sempre como modelo de chamada do teste em mãos: o
  comando não escolhe esse teste. Evidência:
  `cmj/core/services/s_testes_alcance.py::RelatorioDoPlano`,
  `cmj/core/services/s_testes_alcance.py::RelatorioDoPlano._degrau`.

O alcance do degrau 2, por arquivo do diff:

- INFRA-TST-005 [implementado] Arquivo de teste Python alterado ou novo roda inteiro. Arquivo de
  teste removido não vira alvo. Evidência: `cmj/core/services/s_testes_alcance.py::ArquivoDeTeste`.
- INFRA-TST-006 [implementado] Arquivo de uma pasta `tests/` que não é teste (dado, fixture, módulo
  de apoio) roda os testes da mesma pasta que o citam pelo nome. O `conftest.py` de uma pasta de
  testes roda a pasta. Evidência: `cmj/core/services/s_testes_alcance.py::ApoioDeTeste`.
- INFRA-TST-007 [implementado] Arquivo citado na evidência de regras em vigor, por símbolo ou por
  linha, roda só os testes ligados a essas regras, e não os arquivos de teste inteiros: a chamada
  leva `--spec-id` com os IDs. Regra `[retirada]` e risco `-SEG-` não ligam arquivo a teste.
  Evidência:
  `cmj/core/services/s_testes_alcance.py::CodigoPelasSpecs._pelas_regras`,
  `cmj/core/services/s_testes_alcance.py::GrafoDasSpecs._carregar_specs`.
- INFRA-TST-008 [implementado] Quando nenhuma regra que cita o arquivo tem teste ligado, rodam os
  `Testes:` das specs que têm o arquivo no `Código principal:`, seja pelo nome, pela pasta ou por
  padrão com `*`. Arquivo de `_frontend/` não usa esse caminho: roda os testes do frontend dele e
  os das regras que o citam. Evidência:
  `cmj/core/services/s_testes_alcance.py::CodigoPelasSpecs._pelo_cabecalho`,
  `cmj/core/services/s_testes_alcance.py::GrafoDasSpecs.specs_do_codigo`.
- INFRA-TST-009 [implementado] Sem teste pelas regras nem pelo cabeçalho, o arquivo Python roda os
  arquivos de teste do mesmo app que importam o módulo, lidos pela árvore sintática. Teste de outro
  app que importa o módulo fica fora. Evidência:
  `cmj/core/services/s_testes_alcance.py::CodigoPelasSpecs._pelos_importadores`,
  `cmj/core/services/s_testes_alcance.py::ImportadoresDoModulo`.
- INFRA-TST-010 [implementado] Arquivo que nenhum desses caminhos alcança deixa o degrau 2 sem
  alvo, o que não é erro, e aparece no relatório em "Sem teste ligado". Evidência:
  `cmj/core/services/s_testes_alcance.py::Classificacao.de`,
  `cmj/core/services/s_testes_alcance.py::RelatorioDoPlano.texto`.
- INFRA-TST-011 [implementado] Arquivo de `_frontend/v8/` ou de `_templates/v8/` pede o Vitest
  inteiro do v8, uma vez, além dos testes Python das regras que o citam. Evidência:
  `cmj/core/services/s_testes_alcance.py::FrontendV8`.
- INFRA-TST-012 [implementado] Arquivo de `_frontend/v2018/` pede os testes do v2018. Arquivo do
  v6 não pede teste de frontend, porque o v6 não tem testes, e não aparece como arquivo sem teste;
  roda teste Python só quando uma regra o cita. Evidência:
  `cmj/core/services/s_testes_alcance.py:559-579`.
- INFRA-TST-013 [implementado] Documento (`docs/`, `*.md`) e saída de build ou arquivo gerado
  (`dist/`, `package-lock.json`, `collected_static/`) não pedem teste nem aparecem como arquivo sem
  teste. Evidência: `cmj/core/services/s_testes_alcance.py::SaidaDeBuild`,
  `cmj/core/services/s_testes_alcance.py::Documento`, `cmj/core/services/testes_alcance.toml:9-19`.
- INFRA-TST-022 [implementado] Os testes sentinela, que varrem o código atrás de uma regra de
  arquitetura, rodam no degrau 2 quando o diff tem arquivo dos caminhos que a configuração liga a
  cada um, mesmo sem ligação pelas specs. Documento e saída de build não os disparam. A sentinela
  é um arquivo de teste ou um teste dele (`arquivo::teste`); a que já roda pelo arquivo inteiro ou
  pela pasta não se repete, e a de arquivo que o checkout não tem fica fora. Ela não conta como
  teste ligado ao arquivo que a disparou. Evidência:
  `cmj/core/services/s_testes_alcance.py::SentinelasDoDiff`,
  `cmj/core/services/s_testes_alcance.py::MontadorDoPlano._coberto`,
  `cmj/core/services/testes_alcance.toml:64-104`.

A forma das chamadas:

- INFRA-TST-014 [implementado] Os arquivos de teste que rodam inteiros saem numa chamada e os
  cortados por regra, em outra, com a união dos IDs. Arquivo que entra inteiro por um caminho não é
  cortado por outro, e arquivo de uma pasta já listada não se repete, salvo o que tem ambiente próprio
  (INFRA-TST-015). Evidência:
  `cmj/core/services/s_testes_alcance.py::MontadorDoPlano.regras_tocadas`.
- INFRA-TST-015 [implementado] Arquivo de teste que só roda num ambiente, como o de um perfil de
  implantação, é declarado na configuração e sai em chamada própria, com as variáveis do ambiente à
  frente do comando. Cada ambiente tem nome e traz todas as variáveis de que precisa: o `isolado` leva
  as que o perfil exige. A configuração só aceita `NOME=valor` simples, separados por um espaço, e
  recusa ambiente que ela não define. Evidência:
  `cmj/core/services/s_testes_alcance.py::MontadorDoPlano._ambiente`,
  `cmj/core/services/s_testes_alcance.py::Ambiente`,
  `cmj/core/services/s_testes_alcance.py::ConfiguracaoDoAlcance`,
  `cmj/core/services/testes_alcance.toml:21-37`, `cmj/core/services/testes_alcance.toml:112-115`.
- INFRA-TST-016 [implementado] Toda chamada de pytest sai com `-rfE` e sem `-q`, que o `addopts` já
  tem. `-n auto` só entra a partir do número de arquivos da configuração ou quando o alvo é uma
  pasta. Evidência: `cmj/core/services/s_testes_alcance.py::MontadorDoPlano`,
  `cmj/core/services/testes_alcance.toml:6`.

O degrau 3:

- INFRA-TST-017 [implementado] O degrau 3 só sai quando o diff tem arquivo da lista fechada de
  gatilhos da configuração (configuração do pytest, versão de dependência, perfil de implantação e
  nós de base) ou quando é pedido com `--largo`. O relatório nomeia o arquivo e o motivo; sem
  gatilho, diz que o degrau não roda. Evidência:
  `cmj/core/services/s_testes_alcance.py::GatilhosDoLargo.disparados`,
  `cmj/core/services/s_testes_alcance.py::MontadorDoPlano`,
  `cmj/core/services/testes_alcance.toml:41-62`.
- INFRA-TST-018 [implementado] A suíte de referência do degrau 3 são os arquivos de teste Python do
  `Testes:` de todas as specs, com `-n auto`. Os arquivos de uma pasta viram a pasta quando todos os
  testes dela estão na suíte. Teste que nenhuma spec cita fica fora. Evidência:
  `cmj/core/services/s_testes_alcance.py::GrafoDasSpecs.suite_de_referencia`,
  `cmj/core/services/s_testes_alcance.py::MontadorDoPlano._compactada`.
- INFRA-TST-019 [implementado] Gatilho que declara ambientes, como o do perfil de implantação,
  repete a suíte de referência em cada um, além da execução no ambiente corrente. O ambiente pode
  dizer que parte da suíte vale nele: no `isolado`, que não tem as rotas do portal, são os testes de
  `cmj/core`, `cmj/arq`, `cmj/draft`, `cmj/api`, `cmj/middleware` e do processo isolado. Evidência:
  `cmj/core/services/s_testes_alcance.py::MontadorDoPlano.largo`,
  `cmj/core/services/s_testes_alcance.py::Ambiente.parte_da`,
  `cmj/core/services/testes_alcance.toml:26-37`, `cmj/core/services/testes_alcance.toml:49-52`.
- INFRA-TST-020 [implementado] Arquivo de teste e arquivo de pasta de testes nunca são gatilho,
  ainda que o caminho case com um padrão da lista. Evidência:
  `cmj/core/services/s_testes_alcance.py::GatilhosDoLargo.disparados`.

A seleção por regra:

- INFRA-TST-021 [implementado] Com `--spec-id ID[,ID...]`, o pytest só mantém na coleta os testes
  ligados a um dos IDs por `pytest.mark.spec`, no teste, na classe ou no arquivo; os demais saem
  como desselecionados. Sem a opção, a coleta não muda. Evidência: `conftest.py::SelecaoPorRegra`,
  `conftest.py::pytest_addoption`, `conftest.py::pytest_collection_modifyitems`.

O processo (regras para quem executa a tarefa, escritas no `CLAUDE.md`):

- INFRA-TST-030 [acordado] O que o comando não lista não roda. Quem acha que falta um teste corrige
  a ligação na spec (evidência da regra, `Código principal:` ou `Testes:`), e não roda por fora.
  Evidência: `CLAUDE.md:77-78`.
- INFRA-TST-031 [acordado] Os degraus 2 e 3 não são laço de edição: depois de uma falha, a correção
  usa o degrau 1 e só o que falhou roda de novo. Evidência: `CLAUDE.md:79-80`.
- INFRA-TST-032 [acordado] Falha do degrau 3 cujo rastro não passa por arquivo do diff não é
  investigada: o teste é anotado e o responsável, avisado. Evidência: `CLAUDE.md:81-82`.
- INFRA-TST-033 [acordado] Merge do `master` no branch não reabre degraus: só o degrau 2 dos
  arquivos com conflito resolvido à mão. Evidência: `CLAUDE.md:83-84`.
- INFRA-TST-034 [acordado] A saída de uma execução é guardada inteira num arquivo e lida uma vez,
  sem `-q` a mais e sem corte. Evidência: `CLAUDE.md:85-86`.
- INFRA-TST-035 [acordado] Em sessão de ajustes pedidos um a um, os degraus 2 e 3 ficam para o fim.
  Evidência: `CLAUDE.md:87`.
- INFRA-TST-036 [acordado] A suíte inteira do projeto não roda: os testes antigos, fora das specs,
  têm falhas conhecidas. Evidência: `CLAUDE.md:88`.

## Requisitos de segurança

- INFRA-TST-040 [implementado] O serviço chama o `git` com lista de argumentos, sem shell, e recusa
  base que começa por `-`, para ela não ser lida como opção. Item da varredura: 4. Evidência:
  `cmj/core/services/s_testes_alcance.py::Git.__call__`,
  `cmj/core/services/s_testes_alcance.py::DiffDoBranch._ponto_comum`.
- INFRA-TST-041 [implementado] O comando só lê e imprime: não executa teste nem outro processo
  além do `git`, e não grava arquivo. Itens da varredura: 3 e 4. Evidência:
  `cmj/core/services/s_testes_alcance.py::ServicoDeAlcance.plano`.
- INFRA-TST-042 [implementado] Nos comandos impressos, cada caminho e a lista de IDs saem com aspas
  de shell quando têm caractere especial: copiar a linha não executa o nome de um arquivo.
  Item da varredura: 4. Evidência: `cmj/core/services/s_testes_alcance.py::MontadorDoPlano._pytest`,
  `cmj/core/services/s_testes_alcance.py::MontadorDoPlano.estaticos`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-14). O comando é local, não tem rota nem lê
requisição, e não alcança banco, mídia nem serviço de fora.

## Dúvidas

- D1. Como o critério chega à sessão. Decisão (usuário, 2026-12-14): um comando calcula o alcance
  pelo diff; a regra escrita sozinha já existia e não bastou.
- D2. Quando roda a execução larga. Decisão (usuário, 2026-12-14): só com gatilho nomeado, de lista
  fechada, ou a pedido; uma vez por branch.
- D3. Arquivo que nenhuma spec cita. Decisão (usuário, 2026-12-14): só os testes do mesmo app que
  importam o módulo.
- D4. Suíte de referência. Decisão (usuário, 2026-12-14): derivada do `Testes:` das specs, sem
  lista mantida à mão. Em 2026-12-14 eram 4.299 dos 4.814 testes coletados; ficam fora os 38
  arquivos de teste antigos que nenhuma spec cita.
- D5. Lista de gatilhos. Decisão (usuário, 2026-12-14): `conftest.py` da raiz, `pyproject.toml`,
  `requirements/`, `cmj/settings/perfil.py`, `cmj/mixins.py`, `sapl/crud/base.py`, `autoapi/`,
  `autobase/` e `cmj/middleware/`. Os demais arquivos muito citados (`map_rules.py`,
  `cmj/v8/views.py`, as outras settings) ficam no degrau 2, cortados por regra.
- D6. Arquivo citado por regras sem teste. Decisão (usuário, 2026-12-14): desce a escada, do
  cabeçalho da spec aos testes que importam o módulo.
- D7. Outros perfis de implantação. Decisão (usuário, 2026-12-14): no degrau 2, só o arquivo de
  teste que a configuração declara; o alcance inteiro em outro perfil só no degrau 3, pelo gatilho
  do perfil. Alteração (2026-12-14): no perfil `isolado`, a suíte inteira não serve: até ser
  interrompida, 367 dos 1.820 testes medidos falharam, porque ele não tem as rotas do portal. Roda só a
  parte dele (INFRA-TST-019).
- D8. Testes que varrem o código inteiro. Na primeira execução do degrau 3, um teste de arquitetura
  reprovou um arquivo novo que nenhuma regra citava: o corte por regra não o alcançava. Decisão
  (usuário, 2026-12-14): lista de sentinelas na configuração, rodadas no degrau 2. Em 2026-12-14
  são sete entradas e 47 testes, que levam cerca de 9 segundos além do custo fixo da chamada.

## Fora do escopo

- O custo fixo de cada chamada do pytest (o banco de teste é recriado a cada execução).
- A medição dos testes lentos e o uso do marcador `slow`.
- A correção dos testes antigos que nenhuma spec cita.
- Testes do v6, que não existem.
