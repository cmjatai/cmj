# CMS: migrador do sigad

Status: acordado (confirmado pelo responsável em 2026-11-29; nada implementado)
Última verificação: 2026-11-29 (commit `d712477f7`)
Código principal: a criar, no app novo cmj/cms
Testes: `cmj/cms/tests/test_capa.py`
Quando ler: Antes de mexer na cópia do sigad para o `cms`, na detecção de mudança, na normalização
ou nas divergências.

O migrador copia o conteúdo do CMS atual (`cmj/sigad`) para os registros do `cms` descritos em
`modelo.md`. Ele roda muitas vezes: até a virada de escrita o sigad é a fonte, a redação continua
editando nele, e o migrador leva cada mudança para o `cms`. Esta spec diz o que é uma unidade de
cópia, como a mudança é detectada, como a gravação é feita, o que é normalizado no caminho e o
que acontece com o que não cabe no modelo novo.

Todas as regras são `[acordado]`, confirmadas pelo responsável em 2026-11-29, e nenhuma existe no
código. As nove dúvidas foram decididas pelo responsável em 2026-11-29, e as regras estão na opção
escolhida. Os números vêm de `dados.md` e de medições feitas em 2026-11-29 no banco de
desenvolvimento, com a sessão em somente leitura.

## Escopo

- App que recebe o migrador: `cmj.cms`, num pacote próprio dentro do app.
- Pontos de entrada planejados: o command `cms_migrar` e uma task periódica. Não há rota HTTP.
- Legado tocado: `cmj/celery.py` (agendamento da task) e `docker/start.sh` e
  `docker/start-dev.sh` (fila nova `cq_cms`, D2). O sigad e o app de vídeos são só lidos.
- Decisões já tomadas pelo responsável (2026-11-28 e 29): migrador repetível, com o sigad como
  fonte e o `cms` em somente leitura até a virada; o Banco de Imagens é interno; e as decisões de
  `modelo.md` e de `servicos.md` que esta spec aplica, citadas em cada regra.

## Por que a gravação é em lote

Três sinais do projeto escutam a gravação de qualquer model e agiriam sobre os registros do
`cms` a cada `save()`:

- o saneamento de todo campo de texto, que tira a marcação de campo não registrado
  (`sapl/base/signals.py::signal_sanitize_textfields_pre_save_signal`);
- a auditoria, que grava uma linha por registro salvo (`cmj/core/signals.py::signal_post_auditlog`),
  cerca de 300 mil na carga inicial;
- a leitura de assinaturas de model com arquivo, que abre o arquivo
  (`cmj/core/signals_functions.py:263`), num armazenamento que é remoto.

A gravação em lote não dispara sinais. Por isso o migrador faz ele mesmo, e de forma explícita, o
que precisa ser feito: sanear o HTML, validar e preencher datas e dono.

## Conceitos

| Conceito | O que é |
| --- | --- |
| Agregado | A página inteira na origem: documento raiz, contêineres, partes, mídias e versões das partes, referências e relações |
| Impressão digital de origem | Resumo, calculado no banco, de todas as linhas de um agregado |
| Projeção | O que o transformador gravaria no `cms` para um agregado |
| Versão do transformador | Número que muda quando o código passa a gerar uma projeção diferente |
| Execução | Uma rodada do migrador, com registro de início, fim, contagens e resultado |
| Divergência | Caso da origem que não cabe no modelo novo e pede decisão ou correção de alguém |
| Acerto | Mudança de dado decidida pelo responsável, aplicada sempre do mesmo jeito |
| Geração | Número que avança quando uma execução grava; entra na chave dos caches do `cms` |

## Regras

### Princípios

- CMS-MIG-001 [acordado] O migrador só grava em tabelas do `cms`. No sigad, no app de vídeos e
  nos demais apps ele só lê. Evidência: a criar.
- CMS-MIG-002 [acordado] Rodar de novo sem mudança na origem não grava nada no `cms`.
  Evidência: a criar.
- CMS-MIG-003 [acordado] O migrador só roda com o `cms` em somente leitura (`servicos.md`,
  CMS-SRV-002 e 003). Depois da virada de escrita ele recusa a execução. Evidência: a criar.
- CMS-MIG-004 [acordado] O migrador só altera e exclui registro que tem origem. Registro criado
  no próprio `cms` nunca é tocado. Evidência: a criar.
- CMS-MIG-005 [acordado] O migrador não lê, copia, move, gera nem apaga arquivo no
  armazenamento: copia só o caminho do arquivo. Evidência: a criar.
- CMS-MIG-006 [acordado] O migrador não se comunica com serviço externo. O que ele precisa de um
  vídeo do canal vem do registro já guardado no app de vídeos. Evidência: a criar.

### Unidade e identidade

- CMS-MIG-010 [acordado] A unidade de cópia de conteúdo é o agregado. Ele é gravado inteiro numa
  transação, ou não é gravado. Evidência: a criar.
- CMS-MIG-011 [acordado] O álbum do Banco de Imagens, com as imagens dele, também é um agregado.
  Classe, caixa de publicação, relação entre classes e regra são copiadas registro a registro.
  Evidência: a criar.
- CMS-MIG-012 [acordado] O registro de destino é achado pelo model e pelo id da origem, nunca
  pelo título nem pelo endereço. Evidência: a criar.

### Detecção de mudança

- CMS-MIG-020 [acordado] A impressão digital de origem é calculada no banco, sobre as linhas do
  agregado, sem os campos que não migram. O agregado cuja impressão difere da guardada é
  candidato. Evidência: a criar.
- CMS-MIG-021 [acordado] O candidato é transformado, e a impressão digital da projeção, que
  inclui a versão do transformador, decide a gravação: igual à guardada, nada é gravado no
  conteúdo. Evidência: a criar.
- CMS-MIG-022 [acordado] A impressão digital guardada é a do estado que foi lido e transformado:
  as linhas de um lote e as impressões delas são lidas no mesmo instantâneo do banco.
  Evidência: a criar.
- CMS-MIG-023 [acordado] O registro de destino cuja origem não existe mais é excluído, com o que
  depende dele. Evidência: a criar.
- CMS-MIG-024 [acordado] A execução que excluiria mais páginas do que o limite configurado não
  exclui nenhuma, registra o fato e segue com as demais mudanças. A exclusão acima do limite só
  acontece pelo command, com opção explícita. Evidência: a criar.
- CMS-MIG-025 [acordado] A versão do transformador em vigor fica gravada no banco. Uma execução
  de código com versão menor não grava: registra o fato e termina. Evidência: a criar.

### Ordem

- CMS-MIG-030 [acordado] A primeira passada copia, nesta ordem, as seções, com o pai antes da
  filha, os álbuns e as mídias, e as páginas com os blocos e os caminhos. Evidência: a criar.
- CMS-MIG-031 [acordado] A segunda passada copia o que aponta para registros da primeira: itens
  de galeria, capa de seção, seções relacionadas, destaques, navegações, atalhos e regras de
  acesso. Evidência: a criar.
- CMS-MIG-032 [acordado] A ligação com um registro que ainda não está no destino não interrompe
  a execução: fica sem ser feita, vira divergência e é tentada de novo na execução seguinte.
  Evidência: a criar.

### Gravação

- CMS-MIG-040 [acordado] A gravação é em lote, sem `save()` por registro, de modo que os sinais
  globais não agem sobre os registros do `cms`. Evidência: a criar.
- CMS-MIG-041 [acordado] O migrador aplica por conta própria o que o `save()` e os serviços
  aplicariam: a política de HTML, a regra de publicada, a visibilidade efetiva e a validação de
  endereço, pelas mesmas classes dos serviços (`servicos.md`, CMS-SRV-004). Evidência: a criar.
- CMS-MIG-042 [acordado] O registro migrado recebe o dono e a data de criação da origem. Quem
  alterou por último fica vazio. Evidência: a criar.
- CMS-MIG-043 [acordado] A data de última alteração da página é, na primeira cópia, a data de
  publicação ou, sem ela, a de criação; depois, o instante em que o migrador gravou uma mudança
  de conteúdo. Evidência: a criar.
- CMS-MIG-044 [acordado] A execução que grava avança a geração do conteúdo. A que não grava não
  avança. Evidência: a criar.
- CMS-MIG-045 [acordado] O estado de envio à rede social é copiado, e o migrador nunca provoca
  envio. Evidência: a criar.

### Seções e navegação

- CMS-MIG-050 [acordado] A classe estrutural, de conteúdo ou mista vira seção, menos as de
  título `__`. São 270. Evidência: a criar.
- CMS-MIG-051 [acordado] A classe de redirecionamento não vira seção. A de endereço vira atalho,
  com um caminho de redirecionamento no endereço dela. A de view não é copiada a cada execução:
  ela dá origem a um registro de trilha na carga inicial das trilhas, que roda por pedido
  (`trilhas.md`, CMS-TRI-050 a 052). Evidência: a criar.
- CMS-MIG-052 [acordado] As páginas de uma classe de redirecionamento vão para a seção mais
  próxima acima dela, com o mesmo endereço. São 7 páginas, em 3 classes (SIGAD-DAD-024). Sem
  seção acima, vão para a seção a que a classe redireciona (`videos.md`, CMS-VID-005).
  Evidência: a criar.
- CMS-MIG-053 [acordado] A seção recebe a visibilidade da classe. Os acertos decididos ficam
  numa lista só, por endereço: `galerias`, `old`, `old/sessoes` e
  `old/sessoes/sessoes-plenarias` migram como seções públicas (`servicos.md`, D2), e também
  `radio-cmj` (`audios.md`, CMS-AUD-003).
  Evidência: a criar.
- CMS-MIG-054 [acordado] A classe não pública marcada para o menu, o mapa do site ou a
  Transparência vira item de navegação inativo (`servicos.md`, D8). Evidência: a criar.
- CMS-MIG-055 [acordado] O destino que guarda o endereço completo do portal em produção vira
  caminho relativo (SIGAD-DAD-022). Evidência: a criar.
- CMS-MIG-056 [acordado] O estilo livre guardado em 2 classes não é copiado. A seção de subsite
  migra com o tema da lista fechada que o acerto decidido dá ao endereço dela (`subsite.md`,
  CMS-SUB-002); a que não tem tema próprio migra com o padrão e sai como divergência.
  Evidência: a criar.

### Páginas e blocos

- CMS-MIG-060 [acordado] O documento raiz que não é álbum do Banco de Imagens vira página, com o
  tipo, a visibilidade, as datas de publicação e a marca de listagem da origem.
  Evidência: a criar.
- CMS-MIG-061 [acordado] A página pública que fica sob seção de visibilidade efetiva restrita
  mantém a visibilidade da origem no registro e sai como divergência: é a seção que a esconde
  (`servicos.md`, CMS-SRV-022). Depois dos acertos de CMS-MIG-053 são 30 páginas.
  Evidência: a criar.
- CMS-MIG-062 [acordado] A página de vídeo do espelho do canal aponta o registro do vídeo, achado
  pelo vínculo de vídeo do documento. O endereço, as datas, o título e a descrição vêm do sigad;
  os dados do vídeo não são copiados (`videos.md`, CMS-VID-003 e D1). Evidência: a criar.
- CMS-MIG-063 [acordado] O texto guardado no documento raiz vira o primeiro bloco de texto, e o
  que está em markdown é convertido para HTML antes do saneamento (`modelo.md`, D9).
  Evidência: a criar.
- CMS-MIG-064 [acordado] O contêiner não vira registro. Os blocos seguem a ordem do contêiner e,
  dentro dele, a da parte, e recebem a largura do contêiner. Evidência: a criar.
- CMS-MIG-065 [acordado] O título do contêiner passa ao primeiro bloco dele que não tenha título.
  Quando o primeiro bloco já tem título, ou o contêiner não tem bloco, o título vira um bloco
  só de título, antes dos demais, e nada se perde. Hoje são 18 e 1. Mudança decidida pelo
  responsável em 2026-11-29, na conferência da página institucional: antes o título não era
  copiado. Evidência: a criar.
- CMS-MIG-066 [acordado] A parte de vídeo ou de áudio vira bloco de incorporação, com o endereço
  tirado do código de incorporação ou do vínculo de vídeo. Sem os dois, não vira bloco e sai
  como divergência. Hoje são 10. Evidência: a criar.
- CMS-MIG-067 [acordado] A parte de imagem ou de arquivo vira bloco que aponta a mídia dela. Sem
  mídia, não vira bloco e sai como divergência. Hoje são 3. Evidência: a criar.
- CMS-MIG-068 [acordado] A parte de galeria vira bloco de galeria, e cada referência dela vira um
  item, com a ordem, o título e a descrição próprios. Evidência: a criar.
- CMS-MIG-069 [acordado] As relações da página com parlamentares, matérias e classes são
  copiadas. A relação com classe que não virou seção sai como divergência. Evidência: a criar.

### HTML

- CMS-MIG-070 [acordado] Todo HTML copiado, de bloco de texto e de descrição, passa pela política
  de HTML do `cms` antes de ser gravado. Título é copiado como texto, sem marcação.
  Evidência: a criar.
- CMS-MIG-071 [acordado] Do estilo embutido só o alinhamento do texto é mantido, e as classes de
  estilo da origem são descartadas. Evidência: a criar.
- CMS-MIG-072 [acordado] A imagem embutida no texto com endereço relativo que não leva a nenhuma
  mídia é retirada. Hoje são 284, em 56 páginas de 2008 a 2011, todas já sem imagem. A de
  endereço externo é mantida. Evidência: a criar.

### Mídia e Banco de Imagens

- CMS-MIG-080 [acordado] O álbum do Banco de Imagens vira álbum, e as imagens dele viram mídias
  do álbum, com a ordem. A visibilidade de álbum e de imagem não é copiada: o acervo é interno.
  Evidência: a criar.
- CMS-MIG-081 [acordado] A mídia de parte que não é do Banco de Imagens vira mídia sem álbum.
  Evidência: a criar.
- CMS-MIG-082 [acordado] Da versão de mídia são copiados o caminho do arquivo, o tipo do
  conteúdo, quem enviou e a data. O `metadata` da versão não é copiado (SIGAD-DAD-093).
  Evidência: a criar.
- CMS-MIG-083 [acordado] A versão sem arquivo não migra, e a mídia que ficaria sem versão também
  não. Os casos saem como divergência. Hoje são 5 versões. Evidência: a criar.
- CMS-MIG-084 [acordado] A mídia sem documento não migra. Hoje são 650 (SIGAD-DAD-092).
  Evidência: a criar.

### Endereços

- CMS-MIG-090 [acordado] O endereço da classe e o do documento raiz são copiados como estão,
  para o caminho canônico da seção e da página. O migrador nunca recalcula endereço a partir do
  título. Evidência: a criar.
- CMS-MIG-091 [acordado] O endereço de cada parte de imagem ou de arquivo e o de cada referência
  viram caminhos que apontam a mídia (`modelo.md`, D6). Evidência: a criar.
- CMS-MIG-092 [acordado] O endereço do portal anterior vira apelido da página, em 7.840 casos, ou
  caminho da mídia, em 33.657 (SIGAD-DAD-073). Evidência: a criar.
- CMS-MIG-093 [acordado] Contêiner, parte de texto, de vídeo, de áudio e de galeria não têm
  página, e o endereço deles não migra. O endereço do álbum também não. Evidência: a criar.
- CMS-MIG-094 [acordado] O caminho que colide com o de outro alvo, que só difere dele em
  maiúsculas, que começa por prefixo reservado ou que está vazio não é gravado. O registro migra
  sem ele, e o caso sai como divergência. O migrador nunca toma o caminho de outro alvo. Hoje
  não há colisão, e um álbum está sem endereço. Evidência: a criar.

### Destaques e regras de acesso

- CMS-MIG-100 [implementado] A caixa de publicação cuja chave alguma tela lê vira destaque, com a
  mesma chave e os documentos na ordem. A caixa sem leitor e a caixa vazia de chave repetida não
  migram (SIGAD-DAD-058 e 059). A caixa de popups deixou de migrar em 2026-12-05, e o destaque
  já copiado de uma chave que sai da lista é apagado (`capa-destaques.md`, CMS-CAP-015).
  Evidência: `cmj/cms/migrador/destaques.py::ChavesDeDestaque`,
  `cmj/cms/migrador/destaques.py::TransformadorDeDestaques`,
  `cmj/cms/migrador/destaques.py::GravadorDeDestaques._excluir`.
- CMS-MIG-101 [acordado] A regra de classe ou de documento que tem usuário vira regra de acesso
  de leitor. A regra só de permissão e a regra posta num álbum não migram. Evidência: a criar.

### Execução

- CMS-MIG-110 [acordado] O command `cms_migrar` faz a carga completa ou a incremental, aceita
  limitar a um tipo de registro ou a uma página, e tem um modo que só relata o que gravaria.
  Evidência: a criar.
- CMS-MIG-111 [acordado] A task periódica faz a cópia incremental, na fila `cq_cms`, com
  intervalo configurável, de um minuto por padrão. Cada execução tem um teto de agregados; o
  que passa do teto fica para a seguinte. Evidência: a criar.
- CMS-MIG-112 [acordado] Só uma execução roda por vez. A trava é do banco, e não do cache, que em
  desenvolvimento não trava. Quem não consegue a trava termina sem erro. Evidência: a criar.
- CMS-MIG-113 [acordado] Cada execução deixa um registro no banco (`modelo.md`, CMS-MOD-095),
  com início, fim, versão do transformador, quantos agregados leu, quantos eram candidatos,
  quantos gravou, quantos excluiu e como terminou. Evidência: a criar.
- CMS-MIG-114 [acordado] A divergência é um registro com o tipo, o model e o id da origem e uma
  frase curta. Ela é única por tipo e origem: não se repete a cada execução e some quando o caso
  deixa de existir. Evidência: a criar.
- CMS-MIG-115 [acordado] A falha na transformação de um agregado não interrompe os demais. O
  agregado fica como estava no destino, e a falha é registrada. Evidência: a criar.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre o command e a task, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-MIG-120 [acordado] O migrador não tem rota HTTP. O command roda no servidor, e a task não
  recebe argumento vindo de usuário: nem caminho de arquivo, nem texto. Item da varredura: 1.
  Evidência: a criar.
- CMS-MIG-121 [acordado] O migrador nunca deixa um registro menos restrito do que a origem. As
  únicas exceções são os acertos de CMS-MIG-053, numa lista fechada, no código, revisável.
  Item da varredura: 1. Evidência: a criar.
- CMS-MIG-122 [acordado] O que tira conteúdo do público vem primeiro: a exclusão e a redução de
  visibilidade de uma execução são gravadas antes das demais mudanças e não dependem do teto de
  agregados. Item da varredura: 1. Evidência: a criar.
- CMS-MIG-123 [acordado] Quando a origem deixou de ser pública, ou deixou de existir, e a
  transformação do agregado falha, a página do destino deixa de ser pública mesmo assim.
  Item da varredura: 1. Evidência: a criar.
- CMS-MIG-124 [acordado] Não são copiados as chaves de armazenamento externo, o resultado da
  leitura de assinaturas nem o registro bruto do portal anterior. O registro de execução, a
  divergência e o log levam só tipo e id: nenhum nome, e-mail ou trecho de conteúdo.
  Item da varredura: 2. Evidência: a criar.
- CMS-MIG-125 [acordado] O caminho de arquivo copiado é relativo ao armazenamento: o que é
  absoluto ou sobe de pasta não é gravado e sai como divergência. Item da varredura: 3.
  Evidência: a criar.
- CMS-MIG-126 [acordado] Nenhum conteúdo da origem é executado nem montado em consulta. O HTML é
  saneado, o markdown é convertido e depois saneado, e do código de incorporação só é aproveitado
  o endereço, de esquema `http` ou `https`. Item da varredura: 4. Evidência: a criar.
- CMS-MIG-127 [acordado] A cópia não provoca envio à rede social, atualização do índice de busca
  nem aviso de sincronização. O estado de envio copiado impede que a página seja enviada de novo
  depois da virada. Item da varredura: 5. Evidência: a criar.
- CMS-MIG-128 [acordado] Intervalo, teto de agregados e limite de exclusão têm padrão seguro, e o
  migrador recusa rodar fora do estado de somente leitura. Item da varredura: 6.
  Evidência: a criar.
- CMS-MIG-129 [acordado] A carga completa só roda pelo command. A task tem teto por execução e
  fila própria, para não ocupar as filas das outras tarefas do portal. Item da varredura: 7.
  Evidência: a criar.
- CMS-MIG-130 [acordado] Um teste conta as gravações por tabela numa execução e reprova qualquer
  gravação fora das tabelas do `cms`. Item da varredura: 1. Evidência: a criar.

## Desenho

| Peça | Padrão | Papel |
| --- | --- | --- |
| Leitor da origem | Repository | Lê os agregados do sigad num instantâneo, com as impressões digitais calculadas no banco |
| Impressão digital | Value Object | Compara origem com origem e projeção com projeção |
| Transformador de cada tipo de origem | Strategy, Registry | Gera a projeção de uma seção, uma página, um álbum, uma navegação |
| Projeção | Value Object | O que será gravado; sabe a própria impressão digital |
| Lista de acertos | Specification | Os acertos decididos, por endereço (CMS-MIG-053) |
| Normalizador de HTML | Strategy sobre a política de HTML | O que sai do estilo, das classes e das imagens embutidas (CMS-MIG-070 a 072) |
| Plano de gravação | Unit of Work | Junta inserções, alterações e exclusões do lote e ordena as que tiram conteúdo do público primeiro |
| Gravador do destino | Repository | Grava o plano em lote, numa transação |
| Trava de execução | Guarda de recurso, sobre a trava consultiva do banco | Uma execução por vez (CMS-MIG-112) |
| Relator | Collecting Parameter | Recolhe as divergências e as contagens da execução |
| Passadas | Chain of Responsibility | Primeira e segunda passada, cada uma com os tipos que copia |
| Migrador | Facade, com `from_settings()` | Monta as peças e conduz a execução |

O pacote do migrador fica à parte dos serviços e é a única peça do `cms` que importa models do
sigad. Cada peça recebe as colaboradoras no construtor.

## Riscos de segurança

Nenhum: o migrador só lê o legado (2026-11-29).

## Dúvidas

- D1. Tempo entre a edição no sigad e a página no v8. Opções: (a) só a task periódica, com ciclo
  curto, de um minuto por padrão; (b) além dela, um aviso no próprio `cms`, por sinal dos models
  do sigad, que marca a página como pendente na hora. Detectar custa pouco: a impressão digital
  dos 15.833 agregados saiu em 0,03 segundo, e a das 65.658 versões de mídia, em 0,3. Com (a),
  despublicar ou excluir no sigad leva até um ciclo para valer no v8. Recomendação: (a), e medir
  o atraso real antes da virada de leitura; a (b) acrescenta uma gravação a cada `save()` do
  sigad, que regrava milhares de registros de uma vez quando um título de classe muda.
  Decisão (2026-11-29): (a).
- D2. Fila da task. Opções: (a) fila nova `cq_cms`, com um trabalhador, o que pede uma linha em
  `docker/start.sh` e em `docker/start-dev.sh`; (b) a fila `cq_core`, que hoje tem dois
  trabalhadores e leva o envio à rede social. Recomendação: (a): o `cms` terá outras tasks, e a
  cópia não atrasa as do resto do portal. Decisão (2026-11-29): (a). O responsável autorizou a
  criação da fila `cq_cms`, com a alteração dos dois scripts, na parte do roteiro que cria a
  task.
- D3. Data de última alteração da página migrada (CMS-MIG-043). O sigad não guarda essa data no
  documento. Opções: (a) na primeira cópia, a data de publicação ou de criação; depois, o
  instante em que o migrador gravou uma mudança de conteúdo; (b) ler a data no registro de
  auditoria, que no banco de desenvolvimento está vazio e não pode ser testado. Recomendação:
  (a). Decisão (2026-11-29): (a).
- D4. Normalização do HTML (CMS-MIG-071 e 072). Opções: (a) do estilo embutido fica só o
  alinhamento, e as classes de estilo saem; (b) estilo e classes são copiados como estão. Nas
  8.787 partes de texto há 9.279 declarações de tamanho de letra, 7.129 de alinhamento e menos de
  500 de todo o resto; a classe mais comum, com 3.107 usos, é resto de texto colado de editor de
  documentos. Com (a), textos antigos perdem tamanho de letra e margens próprios e passam a ter
  os do design system; as 96 tabelas ficam. Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Página pública sob seção restrita (CMS-MIG-061). A D2 de `servicos.md` diz que as 30
  páginas "migram restritas". Opções: (a) a página guarda a visibilidade da origem, pública, e é
  a seção restrita que a esconde; o caso sai como divergência; (b) o migrador grava a página
  como restrita. Para o público o efeito é o mesmo. Com (a), reabrir a seção devolve as páginas
  sem outro acerto, e o migrador não altera um dado que a redação escolheu. Recomendação: (a),
  com o texto da D2 de `servicos.md` ajustado. Decisão (2026-11-29): (a).
- D6. Mídia sem documento (CMS-MIG-084). São 650, o estado em que fica a mídia de documento
  excluído. Opções: (a) não migram; (b) migram como mídia sem álbum, que ninguém do público lê.
  Recomendação: (a): nenhuma página as usa, e o arquivo continua onde está.
  Decisão (2026-11-29): (a).
- D7. Páginas em classe de redirecionamento (CMS-MIG-052). São 7 páginas públicas em 3 classes
  que redirecionam e por isso nunca as listam. Opções: (a) vão para a seção mais próxima acima,
  com o mesmo endereço; (b) a classe vira também seção, além de atalho. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D8. Onde fica o relatório (CMS-MIG-113 e 114). Opções: (a) dois registros no banco, execução e
  divergência, que depois ganham tela de operador pelo CRUD gerado; (b) só a saída do command e
  o log. Recomendação: (a): a divergência precisa ser vista por quem corrige o dado, e não só por
  quem lê o log. Decisão (2026-11-29): (a).
- D9. Limite de exclusão por execução (CMS-MIG-024). Opções: (a) 5% das páginas, cerca de 790
  hoje; acima disso a execução não exclui, e a exclusão é feita pelo command, com opção
  explícita; (b) sem limite. Recomendação: (a): protege o destino de uma leitura vazia ou
  parcial da origem. Decisão (2026-11-29): (a).

## Fora do escopo

- O que cada registro guarda e o que o banco garante: `modelo.md`.
- Quem lê e quem grava depois da virada: `servicos.md`.
- Atualização do índice de busca e envio à rede social a partir do `cms`: a parte de integrações
  do `roteiro.md`.
- O serviço que cria a página de cada vídeo depois da virada de escrita: a parte de escritores
  externos do `roteiro.md`.
- Miniaturas e entrega de arquivo: a parte de mídia do `roteiro.md`.
- Grupos e usuários: o migrador não cria conta nem altera grupo.
