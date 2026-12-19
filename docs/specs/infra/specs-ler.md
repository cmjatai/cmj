# Infra: leitura e manutenção das specs

Status: implementado
Última verificação: 2026-12-18 (branch `infra-specs-manutencao`, sobre o commit
`16b991c50`)
Código principal: `cmj/core/services/s_specs_ler.py`,
`cmj/core/services/s_specs_manutencao.py`, `cmj/core/management/commands/specs_ler.py`,
`cmj/core/management/commands/specs_check.py`
Testes: `cmj/core/tests/test_specs_ler.py`, `cmj/core/tests/test_specs_manutencao.py`
Quando ler: Antes de mexer no `specs_ler`, no relatório de manutenção ou no formato de regra,
dúvida e cabeçalho das specs.

O comando `specs_ler` imprime só as regras das specs que interessam a uma tarefa, para ninguém
precisar abrir a spec inteira. Para a manutenção, há um relatório das specs desatualizadas ou
grandes demais e a folha de acordo, com as regras que um branch criou ou alterou.

```text
s_specs_ler.py [ALVO ...] [--diff [--base BRANCH] [--novas]] [--spec CAMINHO]
               [--busca TEXTO [--area ÁREA]] [--indice [ÁREA]] [--evidencias] [--json]
s_specs_manutencao.py                          (ou: manage.py specs_check --frescor)
```

Medição de 2026-12-18, nas regras que valem para um arquivo contra as specs inteiras que as contêm:
`cmj/cms/services/s_capa_videos.py`, 1.067 palavras de 11.089;
`cmj/loa/services/s_emendaloa.py`, 3.112 de 33.057; `cmj/utils/genia/chat.py`, 129 de 1.016.

## Escopo

Serviço `cmj/core/services/s_specs_ler.py`, no `cmj.core`, ao lado do `s_specs_check.py`, de quem
reusa a leitura das specs, e do `s_testes_alcance.py`, de quem reusa o grafo das specs e o diff do
branch. O relatório de manutenção fica no `cmj/core/services/s_specs_manutencao.py`, ao lado. Só
usam a biblioteca padrão. Pontos de entrada: `python manage.py specs_ler`,
`python manage.py specs_check --frescor` e a execução direta do arquivo de cada serviço.

"Regra em vigor" é a que não é `[retirada]` nem risco `-SEG-`.

## Regras

Modos:

- INFRA-LER-001 [implementado] Vale um modo por chamada: alvos, `--diff`, `--spec`, `--busca` ou
  `--indice`.
  Nenhum ou mais de um dá a mensagem de uso e código 2. O código é 0 também quando nada é achado
  para um arquivo ou uma busca. Evidência:
  `cmj/core/services/s_specs_ler.py::ServicoDeLeitura._conferir`,
  `cmj/core/services/s_specs_ler.py::LinhaDeComando.saida`.
- INFRA-LER-002 [implementado] O alvo que casa inteiro com o formato de um ID é um ID; qualquer
  outro é um arquivo, em caminho relativo à raiz do repositório. Podem vir misturados: saem
  primeiro os arquivos, depois os IDs. Evidência:
  `cmj/core/services/s_specs_ler.py::ServicoDeLeitura._consultas`.
- INFRA-LER-003 [implementado] Por arquivo, saem as regras em vigor com evidência em algum dos
  arquivos, agrupadas por spec, em ordem de caminho da spec e, dentro dela, na ordem do arquivo.
  Uma regra citada por dois arquivos sai uma vez. Evidência:
  `cmj/core/services/s_specs_ler.py::em_vigor`,
  `cmj/core/services/s_specs_ler.py::PorArquivo.consultar`.
- INFRA-LER-004 [implementado] A spec que tem o arquivo no `Código principal:` sem regra que o cite
  sai numa linha só, e o arquivo que nenhuma spec cita, na linha
  "nenhuma spec cita `<arquivo>`". Evidência:
  `cmj/core/services/s_specs_ler.py::PorArquivo.consultar`,
  `cmj/core/services/s_specs_ler.py::FormatoDeTexto._bloco`.
- INFRA-LER-005 [implementado] Por ID, sai a regra, com qualquer marcador, e depois as dúvidas da
  mesma spec que o texto dela cita, cada uma inteira, com a evidência que tiver. ID que não existe
  dá código 1, depois de impressos os que existem. Evidência:
  `cmj/core/services/s_specs_ler.py::PorId.consultar`,
  `cmj/core/services/s_specs_ler.py::ArquivoDeSpec.duvidas_citadas`,
  `cmj/core/services/s_specs_ler.py::ServicoDeLeitura.ler`.
- INFRA-LER-006 [implementado] Por spec (`--spec`), saem o título, o parágrafo do cabeçalho e, na
  ordem do arquivo, os títulos `##` e `###` que têm regra em vigor abaixo, com essas regras. O
  caminho vale com ou sem `docs/specs/`. Evidência: `cmj/core/services/s_specs_ler.py::PorSpec`,
  `cmj/core/services/s_specs_ler.py::ArquivoDeSpec`,
  `cmj/core/services/s_specs_ler.py::PorSpec._spec`.
- INFRA-LER-007 [implementado] Por texto (`--busca`), saem as regras em vigor cujo texto, sem a
  evidência, contém todas as palavras pedidas, como trecho, sem contar caixa nem acento. `--area`
  limita a uma pasta de `docs/specs`. Evidência: `cmj/core/services/s_specs_ler.py::PorTexto`,
  `cmj/core/services/s_specs_ler.py::PorTexto._normalizar`.
- INFRA-LER-008 [implementado] Com mais de 20 regras achadas pela busca, cada uma sai numa linha:
  ID, marcador e a primeira frase, cortada em 160 caracteres. Evidência:
  `cmj/core/services/s_specs_ler.py::PorTexto.consultar`,
  `cmj/core/services/s_specs_ler.py::PorTexto._linha`.
- INFRA-LER-009 [implementado] `--diff` usa os arquivos que o `testes_alcance` usaria: o diff do
  branch desde `--base` (padrão `master`), com o que está sem commit e os arquivos novos
  (INFRA-TST-001). Base que não existe dá código 2. Evidência:
  `cmj/core/services/s_specs_ler.py::ServicoDeLeitura._consultas`,
  `cmj/core/services/s_specs_ler.py::ServicoDeLeitura.from_settings`.
- INFRA-LER-030 [implementado] O índice (`--indice [ÁREA]`) dá uma linha por spec, em ordem de
  caminho: `<área>/<spec>.md: <título>. Quando ler: <frase>`. A área que tem `README.md` abre com
  `<área>/README.md: índice e roteiro da área`. Evidência:
  `cmj/core/services/s_specs_ler.py::Indice`,
  `cmj/core/services/s_specs_ler.py::FormatoDeTexto._entrada`.
- INFRA-LER-031 [implementado] No índice, área sem spec responde com uma linha, e `--json` dá `indice`,
  com `arquivo`, `titulo` e `quando_ler` de cada linha. Evidência:
  `cmj/core/services/s_specs_ler.py::Indice.consultar`,
  `cmj/core/services/s_specs_ler.py::FormatoJson.formatar`.

Saída:

- INFRA-LER-010 [implementado] O texto da regra sai como está na spec, linha a linha, sem resumo e
  sem quebrar de novo. Da primeira linha sai o `- ` do item de lista, e a regra em linha de tabela
  sai com as células separadas por espaço, sem as barras. Evidência:
  `cmj/core/services/s_specs_ler.py::TextoDaRegra.formatado`.
- INFRA-LER-011 [implementado] Sem `--evidencias`, saem do texto o rótulo `Evidência:` ou
  `Evidências:` e a lista de evidências que o segue, até o ponto final dela. O que vier depois
  fica, e a evidência citada no meio da frase, sem o rótulo, também. Evidência:
  `cmj/core/services/s_specs_ler.py::SemEvidencia`.
- INFRA-LER-012 [implementado] Por arquivo, por spec e por texto, cada spec abre com
  "`<spec>`: N de M regras", em que M são as regras em vigor dela, e fecha com
  "Outras K regras: --spec `<spec>`" quando K é maior que zero. O rodapé traz specs, regras,
  palavras impressas das regras e a soma das palavras dos arquivos inteiros das specs listadas,
  com ponto no milhar. A consulta por ID não tem contagem nem rodapé. Evidência:
  `cmj/core/services/s_specs_ler.py::FormatoDeTexto`.
- INFRA-LER-013 [implementado] `--json` dá `specs` (`arquivo`, `regras_em_vigor`,
  `so_codigo_principal` e `regras`, cada uma com `id`, `marcadores` e `texto`), `duvidas` (`spec`,
  `numero` e `texto`), `palavras` e `palavras_das_specs`. Evidência:
  `cmj/core/services/s_specs_ler.py::FormatoJson`.
- INFRA-LER-014 [implementado] A dúvida é o trecho que começa na linha do número dela e vai até a
  linha antes da próxima dúvida, do próximo título ou do fim. A entrada `- Da a Db.` vale para
  todos os números do intervalo (D1). Evidência: `cmj/core/services/s_specs_ler.py::ArquivoDeSpec`.
- INFRA-LER-015 [implementado] O comando responde o mesmo pelo `manage.py` e pela execução direta,
  que não carrega o Django. A consulta por arquivo lê as specs, sem ler os testes nem listar os
  arquivos do repositório. Evidência: `cmj/core/management/commands/specs_ler.py::Command.handle`,
  `cmj/core/services/s_specs_ler.py:11-16`,
  `cmj/core/services/s_testes_alcance.py::GrafoDasSpecs.regras_que_citam`.

Casos de borda:

- INFRA-LER-016 [implementado] Rótulo `Evidência:` sem lista de evidências depois dele, por símbolo
  ou por linha ("a criar" ou prosa), fica no texto. Quando há prosa na mesma frase depois da lista,
  sai também o separador que a ligava; o subitem que só tinha a evidência sai com o marcador dele.
  Evidência:
  `cmj/core/services/s_specs_ler.py::SemEvidencia`.
- INFRA-LER-017 [implementado] `--base` sem `--diff`, `--area` sem `--busca` e busca sem palavra são
  erro de uso, com código 2. Evidência:
  `cmj/core/services/s_specs_ler.py::ServicoDeLeitura._conferir`,
  `cmj/core/services/s_specs_ler.py::PorTexto.__init__`.
- INFRA-LER-018 [implementado] Por arquivo, as specs só com o `Código principal:` saem depois das que
  têm regra. Com alvos misturados, o rodapé fecha a parte dos arquivos, antes dos IDs. Busca sem
  regra e diff sem arquivo respondem com uma linha. Na busca com mais de 20 regras, o JSON leva a
  mesma linha do texto. Evidência: `cmj/core/services/s_specs_ler.py::PorArquivo.consultar`,
  `cmj/core/services/s_specs_ler.py::FormatoDeTexto.formatar`,
  `cmj/core/services/s_specs_ler.py::PorTexto.consultar`,
  `cmj/core/services/s_specs_ler.py::ServicoDeLeitura._consultas`.

Folha de acordo:

- INFRA-LER-046 [implementado] `--diff --novas [--base BRANCH]` imprime só as regras que o branch
  criou ou alterou, por spec, com a contagem de cada caso e cada regra precedida de `nova` ou
  `alterada`. Nova é o ID que a spec não tinha na base; alterada, a regra cujo texto sem a
  evidência ou cujo marcador mudou. Mudança só de evidência não conta, e a spec que não existia na
  base tem todas as regras novas. Evidência: `cmj/core/services/s_specs_ler.py::NovasDoBranch`,
  `cmj/core/services/s_specs_ler.py::SpecsNaBase.regras`.
- INFRA-LER-047 [implementado] `--novas` sem `--diff` é erro de uso, com código 2. Sem regra nova
  nem alterada, sai uma linha dizendo isso, com código 0. Evidência:
  `cmj/core/services/s_specs_ler.py::ServicoDeLeitura._conferir`,
  `cmj/core/services/s_specs_ler.py::NovasDoBranch.consultar`.
- INFRA-LER-048 [implementado] Na folha de acordo, a base é o commit de onde o branch saiu, o mesmo
  do `--diff`, e não a ponta dela. Entram as regras de qualquer marcador e os riscos; mudança só de
  quebra de linha não conta, e regra apagada do arquivo não aparece. O rodapé não soma as specs
  inteiras, e o `--json` leva `situacao` em cada regra. Evidência:
  `cmj/core/services/s_specs_ler.py::SpecsNaBase.regras`,
  `cmj/core/services/s_specs_ler.py::NovasDoBranch._conteudo`,
  `cmj/core/services/s_specs_ler.py::FormatoDeTexto._rodape`.

## Relatório de manutenção

Nada dele é achado do `specs_check`: nenhum item falha o CI.

- INFRA-LER-040 [implementado] O relatório sai por `python manage.py specs_check --frescor` e pela
  execução direta do serviço, sempre com código 0. O `specs_check` sem a opção não muda. Evidência:
  `cmj/core/management/commands/specs_check.py::Command.handle`,
  `cmj/core/services/s_specs_manutencao.py::LinhaDeComando.principal`.
- INFRA-LER-041 [implementado] O frescor lista a spec cujo `Código principal:` teve commit depois
  da `Última verificação`, sem contar o commit que também alterou a própria spec (D2). Sai da que
  tem mais commits para a que tem menos, com a data, e a spec sem commit não aparece. Evidência:
  `cmj/core/services/s_specs_manutencao.py::Frescor.consultar`.
- INFRA-LER-042 [implementado] A contagem parte do hash da `Última verificação` quando o git o
  conhece e ele é ancestral do `HEAD`; senão, parte do fim do dia da data. Evidência:
  `cmj/core/services/s_specs_manutencao.py::Frescor._faixa`,
  `cmj/core/services/s_specs_manutencao.py::Frescor._ancestral`.
- INFRA-LER-043 [implementado] O tamanho lista a regra em vigor com mais de 80 palavras, sem a
  evidência, e a spec com mais de 2.500 na visão de contrato. Evidência:
  `cmj/core/services/s_specs_manutencao.py::Tamanho`.
- INFRA-LER-044 [implementado] No frescor, valem o primeiro hash e a primeira data do campo, e os
  caminhos do `Código principal:` como o `testes_alcance` os lê; a spec sem caminho não entra. A
  spec sem data nem hash válido sai numa linha própria. Se o git falhar, o frescor diz que não foi
  calculado e o tamanho sai assim mesmo. Evidência:
  `cmj/core/services/s_specs_manutencao.py::Frescor`,
  `cmj/core/services/s_specs_manutencao.py::RelatorioDeManutencao._frescor`,
  `cmj/core/services/s_testes_alcance.py::GrafoDasSpecs.codigo_principal`.
- INFRA-LER-045 [implementado] No tamanho saem primeiro as specs e depois as regras, da maior para a
  menor, e a spec conta o mesmo que o rodapé do `--spec`. `--frescor` com `--spec` ou `--json` é
  erro de uso. Evidência: `cmj/core/services/s_specs_manutencao.py::Tamanho.consultar`,
  `cmj/core/management/commands/specs_check.py::Command.handle`.

## Requisitos de segurança

- INFRA-LER-020 [implementado] O comando só lê e imprime: não altera arquivo nem grava cache. Item
  da varredura: 3. Evidência: `cmj/core/services/s_specs_ler.py::LinhaDeComando.principal`.
- INFRA-LER-021 [implementado] O único processo chamado é o `git`, por lista de argumentos e sem
  shell, no `--diff`, e base que começa com `-` é recusada. Item da varredura: 4. Evidência:
  `cmj/core/services/s_specs_ler.py::ServicoDeLeitura.from_settings`,
  `cmj/core/services/s_testes_alcance.py::Git`,
  `cmj/core/services/s_testes_alcance.py::DiffDoBranch.ponto_comum`.
- INFRA-LER-022 [implementado] Argumento não faz o comando ler arquivo fora de `docs/specs`:
  `--spec` que não resolve para uma spec de lá dá código 2, e o alvo de arquivo é só comparado com
  o que as specs citam. Item da varredura: 3. Evidência:
  `cmj/core/services/s_specs_ler.py::PorSpec._spec`,
  `cmj/core/services/s_specs_ler.py::PorArquivo.consultar`.
- INFRA-LER-023 [implementado] Roda sem Django, sem banco e sem dependência do projeto. Item da
  varredura: 6. Evidência: `cmj/core/services/s_specs_ler.py:7-20`.
- INFRA-LER-049 [implementado] O relatório e a folha de acordo só leem, e o `git` é chamado por
  lista de argumentos, sem shell. Itens da varredura: 3 e 4. Evidência:
  `cmj/core/services/s_testes_alcance.py::Git`,
  `cmj/core/services/s_specs_manutencao.py::Frescor._commits`,
  `cmj/core/services/s_specs_ler.py::SpecsNaBase.regras`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-18): o comando roda só na máquina de quem
desenvolve, sem ponto de entrada web, API, task ou consumer.

## Dúvidas

- D1. Uma spec tem uma entrada só para várias dúvidas, `- D19 a D24.`, e regras que citam as do meio
  do intervalo. Pela leitura de uma entrada por número, elas sairiam em branco. Decisão
  (2026-12-18): a entrada vale para o intervalo inteiro (INFRA-LER-014), sem mudar a outra spec.

- D2. Contando todo commit no `Código principal:` depois da `Última verificação`, o frescor
  listava 100 das 124 specs: o hash da linha é o do commit anterior ao squash, e o próprio commit
  que atualizou spec e código contava como atraso. Decisão (2026-12-18): o commit que altera a
  spec não conta.

## Fora do escopo

- Falhar o CI por frescor ou tamanho.
- Dividir ou corrigir as specs que o relatório aponta.
