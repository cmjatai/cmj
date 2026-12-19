# Core: assinatura de PDF pelo plugin java

Status: implementado
Última verificação: 2026-12-15 (branch `materia-homologar-sp-sv`, sobre o commit `459312acd`)
Código principal: `cmj/core/services/s_assinatura_pdf.py`, `sapl/sessao/tasks.py`,
`sapl/sessao/views/__init__.py`, `sapl/protocoloadm/views.py`, `sapl/materia/models.py`,
`sapl/materia/services/s_homologacao_lote.py`, `cmj/core/views.py`
Testes: `cmj/core/tests/test_assinatura_pdf.py`, `sapl/sessao/tests/test_selo_votacao.py`,
`sapl/protocoloadm/tests/test_selo_protocolo.py`, `sapl/materia/tests/test_homologar_materia.py`,
`sapl/materia/tests/test_homologar_protocolo_selo.py`, `sapl/materia/tests/test_homologar_autores.py`,
`sapl/materia/tests/test_homologar_votacoes_view.py`, `sapl/materia/tests/test_homologar_lote.py`
Quando ler: Antes de mexer em qualquer selo ou no plugin java de assinatura.

Como o sistema chama o plugin java de assinatura (`scripts/java/PluginSignPortalCMJ`) para gravar
um selo assinado num PDF (protocolo, deliberação do plenário e certidão de publicação) e como
confere o que o plugin gravou antes de dar o selo por feito.

## Escopo

Um serviço em `cmj/core/services/s_assinatura_pdf.py`, chamado por todos os pontos que rodam o
plugin: a task do selo de votação, o link manual do selo de votação na sessão, o protocolo pela
tela de homologação do protocolo, o protocolo pela matéria (`MateriaLegislativa.homologar`) e a
certidão de publicação. Antes, cada ponto montava a linha de comando, rodava o plugin pelo
`PluginSignMixin` e gravava o selo no `metadata` sem conferir o resultado, e a saída do plugin
se perdia. O `PluginSignMixin` (`cmj/mixins.py`) ficou só com o caminho do jar.

O que o plugin faz, visto por execução local com o jar do repositório e certificado de teste
(o código-fonte não está no repositório):

- abre o PDF em modo incremental e força a compressão (`compression`) por reflexão. Quando o
  valor contraria o tipo das seções de referências cruzadas do arquivo (tabela clássica ou
  stream), a seção anexada fica de outro tipo, e o próprio iText passa a tratar o arquivo como
  defeituoso;
- na assinatura seguinte, o modo incremental é recusado, e o plugin cai numa terceira tentativa
  que reescreve o arquivo inteiro: as assinaturas anteriores deixam de valer, e, com compressão,
  o catálogo sai marcado como livre e o arquivo não abre. Em outra combinação, todas as
  tentativas falham e o arquivo fica sem o selo;
- engole as exceções e termina sem erro; no erro, deixa a sobra `<arquivo>.new`.

Originais com todas as seções do mesmo tipo e compressão coerente com esse tipo recebem os
selos em modo incremental, um depois do outro, sem defeito.

## Regras

- CORE-ASS-001 [implementado] Todo selo do plugin passa pelo serviço: a task e o link manual do selo
  de votação, o protocolo pela tela de homologação e pela matéria, e a certidão de publicação
  (D1). Evidência: `sapl/sessao/tasks.py:134`, `sapl/sessao/views/__init__.py:1529`, `sapl/protocoloadm/views.py:1845`, `sapl/materia/models.py:781`, `cmj/core/views.py:443`.
- CORE-ASS-002 [implementado] A compressão é decidida pelo arquivo que o plugin vai ler: o serviço
  segue as seções de referências cruzadas a partir do último `startxref`; todas tabelas, sem
  compressão; todas streams, com compressão. O parâmetro `compression` das URLs e o
  `sign_compression` do autor deixam de influir (D2). Evidência: `cmj/core/services/s_assinatura_pdf.py:48`, `cmj/core/services/s_assinatura_pdf.py:95`, `cmj/core/services/s_assinatura_pdf.py:335`.
- CORE-ASS-003 [implementado] Arquivo com seções de tipos diferentes, ou cuja cadeia de seções não se
  lê, não é assinado: o plugin não roda, o arquivo não muda e o resultado é falha, com o motivo
  (D3). Evidência: `cmj/core/services/s_assinatura_pdf.py:89`, `cmj/core/services/s_assinatura_pdf.py:329`.
- CORE-ASS-004 [implementado] Depois do plugin, a assinatura só é confirmada se o arquivo gravado
  começa com os bytes do arquivo lido, é maior que ele, tem uma seção a mais, do mesmo tipo das
  outras, e abre com o mesmo número de páginas, maior que zero. Evidência: `cmj/core/services/s_assinatura_pdf.py:131`, `cmj/core/services/s_assinatura_pdf.py:136`.
- CORE-ASS-005 [implementado] Assinatura não confirmada: o arquivo gravado volta ao conteúdo que tinha
  antes, por troca atômica na mesma pasta, a sobra `<arquivo>.new` é apagada, e o log registra,
  em nível de erro, o motivo e a saída do plugin (D4). Evidência: `cmj/core/services/s_assinatura_pdf.py:168`, `cmj/core/services/s_assinatura_pdf.py:176`, `cmj/core/services/s_assinatura_pdf.py:343`, `cmj/core/services/s_assinatura_pdf.py:351`, `cmj/core/services/s_assinatura_pdf.py:351`.
- CORE-ASS-006 [implementado] No protocolo refeito a partir do original (`recreate`), o plugin lê o
  original e grava no arquivo do registro: a conferência compara com o original, e a restauração
  devolve ao arquivo do registro o conteúdo que ele tinha. Evidência: `cmj/core/services/s_assinatura_pdf.py:336`, `cmj/core/services/s_assinatura_pdf.py:337`.
- CORE-ASS-007 [implementado] Quem chama só grava o selo no `metadata` (e, na votação, o
  `selo_votacao`) com a assinatura confirmada, e o `compression` registrado é o usado.
  Evidência: `sapl/sessao/tasks.py:135`, `sapl/sessao/tasks.py:146`, `sapl/sessao/views/__init__.py:1533`, `sapl/protocoloadm/views.py:1854`, `sapl/materia/models.py:791`, `cmj/core/views.py:443`.
- CORE-ASS-008 [implementado] Na task do selo de votação, a falha numa votação interrompe as votações
  seguintes da mesma matéria, porque a posição de cada selo depende da ordem; elas ficam sem selo,
  para reenvio. Evidência: `sapl/sessao/tasks.py:41`, `sapl/sessao/tasks.py:136`.
- CORE-ASS-009 [implementado] O protocolo refeito só zera o `selo_votacao` das votações e o
  `metadata['selos']` depois de confirmado, e o `homologar` da matéria só reaplica os selos de
  votação depois de confirmado (D5). Evidência: `sapl/protocoloadm/views.py:1858`, `sapl/materia/models.py:800`, `sapl/materia/models.py:803`.
- CORE-ASS-010 [implementado] Nas telas (link manual do selo, protocolo e certidão), a falha aparece ao
  operador como mensagem de erro; na task, só no log (D6). Evidência: `sapl/sessao/views/__init__.py:1612`, `sapl/protocoloadm/views.py:1877`, `sapl/materia/views.py:3010`, `cmj/core/views.py:729`.
- CORE-ASS-011 [implementado] O botão Homologar da matéria (`MateriaLegislativa.homologar`) faz o que
  o SP e o SV da ordem do dia fazem juntos. Para o superusuário (`refazer=True`) refaz tudo a partir
  do original: zera `metadata['selos']` e o `selo_votacao` das votações, recria as autorias dos
  assinantes, grava o selo de protocolo e reaplica os selos de votação. Para os demais só completa o
  que falta: cria o protocolo só se a matéria não tem, grava o selo de protocolo só se não está no
  `metadata` (mantendo os selos de votação), vincula o autor só se a autoria não existe (sem
  apagar nem duplicar) e reaplica só os selos de votação ainda não gravados. O parâmetro
  `original2copia` da URL não influi. Evidência: `sapl/materia/models.py:660`, `sapl/materia/models.py:690`, `sapl/materia/models.py:747`, `sapl/materia/models.py:785`, `sapl/materia/models.py:800`, `sapl/materia/views.py:3005`.
- CORE-ASS-012 [implementado] Votação no expediente não gera selo de votação: a task ignora o
  registro que não é da ordem do dia, e o selo de uma votação da ordem não é acionado por ele.
  Evidência: `sapl/sessao/tasks.py:45`.
- CORE-ASS-013 [implementado] No homologar, a falha do selo de votação volta ao operador como mensagem
  de erro, sem desfazer o protocolo e o selo de protocolo já confirmados. Evidência: `sapl/sessao/tasks.py:137`, `sapl/materia/models.py:801`, `sapl/materia/views.py:3010`.
- CORE-ASS-014 [implementado] Protocolo existente sem `timestamp` (informado à mão) não interrompe o
  homologar: vale a data do protocolo, e sem ela a data de apresentação da matéria fica como está.
  Evidência: `sapl/materia/models.py:729`, `sapl/materia/models.py:733`.
- CORE-ASS-015 [implementado] O command `materia_homologar_lote --usuario <username> --tipo-id <id>
  --ano <ano> [--numero <n>] [--executar]` homologa em lote as matérias do filtro com a permissão do
  usuário: superusuário refaz tudo (`refazer=True`), os demais só completam o que falta (CORE-ASS-011).
  Sem `--executar` só lista; usuário inexistente, inativo ou sem `materia.add_materialegislativa` não
  roda nada; a falha ou o erro de uma matéria não interrompe as seguintes e o command termina com
  erro se houve algum. Evidência: `sapl/materia/services/s_homologacao_lote.py:56`, `sapl/materia/management/commands/materia_homologar_lote.py:27`.

## Requisitos de segurança

- CORE-ASS-020 [implementado] Os pontos de entrada mantêm as permissões de hoje, e o serviço não abre
  caminho novo: a task recebe ids do banco; os links da sessão, da matéria e do protocolo e a
  certidão continuam com as permissões atuais. Item da varredura: 1. Evidência: `sapl/sessao/views/__init__.py:1604`, `sapl/protocoloadm/views.py:1869`, `sapl/materia/views.py:2999`, `sapl/sessao/services/s_selo_votacao.py:76`.
- CORE-ASS-021 [implementado] O serviço só lê e grava os caminhos dos campos de arquivo dos registros,
  nunca um caminho da requisição. A sobra apagada é o caminho do arquivo mais `.new`, e o
  temporário da troca atômica é criado na mesma pasta, com nome aleatório. Item da varredura: 3.
  Evidência: `cmj/core/services/s_assinatura_pdf.py:155`, `cmj/core/services/s_assinatura_pdf.py:168`, `cmj/core/services/s_assinatura_pdf.py:181`.
- CORE-ASS-022 [implementado] Os argumentos chegam ao plugin como lista, sem shell e sem divisão de
  texto: aspas e espaços em títulos e epígrafes não mudam a posição dos argumentos. Item da
  varredura: 4. Evidência: `cmj/core/services/s_assinatura_pdf.py:255`, `cmj/core/services/s_assinatura_pdf.py:272`.
- CORE-ASS-023 [implementado] O log de falha traz o motivo e a saída do plugin, e a linha de comando
  registrada continua com a senha do certificado trocada por `***` (como SESSAO-SELO-022). Item
  da varredura: 5. Evidência: `cmj/core/services/s_assinatura_pdf.py:270`, `cmj/core/services/s_assinatura_pdf.py:284`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-11).

## Dúvidas

- D1. Pontos de entrada. Além do protocolo e do selo de votação, a certidão de publicação chama
  o mesmo plugin, com compressão ligada por padrão. Recomendação: os cinco pontos passam pelo
  serviço. Decisão (2026-12-11): na recomendação.
- D2. Critério da compressão. Recomendação: o tipo das seções do arquivo decide, e os links da
  sessão SPcc/SPsc e SVcc/SVsc, que hoje escolhem a compressão, viram SP e SV. O campo
  `sign_compression` do autor fica, sem efeito. Decisão (2026-12-11): na recomendação.
- D3. Arquivo que já tem seções de tipos diferentes, deixado por um protocolo anterior. O plugin
  o reescreveria, e a conferência o restauraria. Recomendação: não rodar o plugin e registrar no
  log que o protocolo precisa ser refeito a partir do original. Consequência: o próximo selo de
  votação desses arquivos falha até o protocolo ser refeito. Decisão (2026-12-11): na recomendação.
- D4. Falha da conferência. Recomendação: restaurar, apagar a sobra, registrar no log e não tentar
  de novo, porque a falha se repete com o mesmo arquivo. Decisão (2026-12-11): na recomendação.
- D5. Protocolo refeito que falha. Hoje os selos das votações são zerados antes de o plugin rodar.
  Recomendação: zerar só depois de confirmado, porque o arquivo restaurado ainda tem os selos.
  Decisão (2026-12-11): na recomendação.
- D6. Aviso ao operador. Recomendação: mensagem de erro nas telas e log na task, sem alerta novo.
  Decisão (2026-12-11): na recomendação.
- D7. Spec. Recomendação: esta spec para o serviço comum; na spec do selo de votação,
  SESSAO-SELO-007 perde o "sem compressão" e SESSAO-SELO-008 passa a gravar só com a assinatura
  confirmada. Decisão (2026-12-11): na recomendação.
- D8. Teste com o plugin real. Recomendação: além dos testes do serviço com plugin simulado, um
  teste marcado `slow` roda o jar sobre PDFs mínimos, com certificado de teste gerado no próprio
  teste, e é pulado onde não houver `java`. Decisão (2026-12-11): na recomendação.

## Fora do escopo

- Corrigir o plugin java: a compressão por reflexão no modo incremental, a regravação completa como
  recurso e a sobra `.new` deixada no erro.
- Levantar e recuperar os PDFs já afetados.
- Remover o campo `sign_compression` do autor.
- Trava por arquivo fora da task do selo de votação (SESSAO-SELO-010).
- Os links que aplicam selo e protocolo gravam por GET (`sapl/sessao/views/__init__.py:1617`,
  `sapl/protocoloadm/views.py:1899`, `sapl/materia/views.py:2998`): fora do recorte.
