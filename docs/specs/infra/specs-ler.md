# Infra: leitura das specs

Status: implementado
Última verificação: 2026-12-18 (branch `infra-specs-evidencia-simbolo`, sobre o commit
`12245d41e`)
Código principal: `cmj/core/services/s_specs_ler.py`,
`cmj/core/management/commands/specs_ler.py`
Testes: `cmj/core/tests/test_specs_ler.py`
Quando ler: Antes de mexer em `s_specs_ler.py` ou no formato de regra, dúvida e cabeçalho das specs.

O comando `specs_ler` imprime só as regras das specs que interessam a uma tarefa, para ninguém
precisar abrir a spec inteira.

```text
s_specs_ler.py [ALVO ...] [--diff [--base BRANCH]] [--spec CAMINHO] [--busca TEXTO [--area ÁREA]]
               [--indice [ÁREA]] [--evidencias] [--json]
```

Medição de 2026-12-18, nas regras que valem para um arquivo contra as specs inteiras que as contêm:
`cmj/cms/services/s_capa_videos.py`, 1.067 palavras de 11.089;
`cmj/loa/services/s_emendaloa.py`, 3.112 de 33.057; `cmj/utils/genia/chat.py`, 129 de 1.016.

## Escopo

Serviço `cmj/core/services/s_specs_ler.py`, no `cmj.core`, ao lado do `s_specs_check.py`, de quem
reusa a leitura das specs, e do `s_testes_alcance.py`, de quem reusa o grafo das specs e o diff do
branch. Só usa a biblioteca padrão. Pontos de entrada: `python manage.py specs_ler` e a execução
direta do arquivo do serviço.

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

## Requisitos de segurança

- INFRA-LER-020 [implementado] O comando só lê e imprime: não altera arquivo nem grava cache. Item
  da varredura: 3. Evidência: `cmj/core/services/s_specs_ler.py::LinhaDeComando.principal`.
- INFRA-LER-021 [implementado] O único processo chamado é o `git`, por lista de argumentos e sem
  shell, no `--diff`, e base que começa com `-` é recusada. Item da varredura: 4. Evidência:
  `cmj/core/services/s_specs_ler.py::ServicoDeLeitura.from_settings`,
  `cmj/core/services/s_testes_alcance.py::Git`,
  `cmj/core/services/s_testes_alcance.py::DiffDoBranch._ponto_comum`.
- INFRA-LER-022 [implementado] Argumento não faz o comando ler arquivo fora de `docs/specs`:
  `--spec` que não resolve para uma spec de lá dá código 2, e o alvo de arquivo é só comparado com
  o que as specs citam. Item da varredura: 3. Evidência:
  `cmj/core/services/s_specs_ler.py::PorSpec._spec`,
  `cmj/core/services/s_specs_ler.py::PorArquivo.consultar`.
- INFRA-LER-023 [implementado] Roda sem Django, sem banco e sem dependência do projeto. Item da
  varredura: 6. Evidência: `cmj/core/services/s_specs_ler.py:7-20`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-18): o comando roda só na máquina de quem
desenvolve, sem ponto de entrada web, API, task ou consumer.

## Dúvidas

- D1. Uma spec tem uma entrada só para várias dúvidas, `- D19 a D24.`, e regras que citam as do meio
  do intervalo. Pela leitura de uma entrada por número, elas sairiam em branco. Decisão
  (2026-12-18): a entrada vale para o intervalo inteiro (INFRA-LER-014), sem mudar a outra spec.

## Fora do escopo

- Relatório de frescor.
