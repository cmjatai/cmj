# CMS: galeria na página

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `33e6e75aa`)
Código principal: `cmj/cms/models/m_midia.py`, `cmj/cms/models/m_pagina.py`,
`cmj/cms/migrador/`, `cmj/cms/services/s_pagina_tela.py`,
`_templates/v8/v8/partials/cms/blocos.html`
Testes: `cmj/cms/tests/test_galeria.py`
Quando ler: Antes de mexer no bloco de galeria, no álbum interno do acervo ou na grade de
miniaturas.

Esta é a mini-spec da parte D4 do `roteiro.md`. No portal atual, a galeria de uma notícia é uma
parte que cita imagens: quase todas são do Banco de Imagens, e algumas, de outras notícias. No
`cms` ela vira um bloco de galeria, com itens ordenados que citam mídias, e as imagens citadas
do Banco de Imagens passam a existir como mídias de um álbum, que é interno. Com isso entram no
v8 as últimas notícias e páginas que estavam esperando.

As três dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada, e
todas as regras estão implementadas, com teste. As regras gerais estão em `modelo.md`, CMS-MOD-040, 053 e
054, em `migrador.md`, CMS-MIG-068, 080 a 083 e 091, e em `servicos.md`, CMS-SRV-036 e 037. Os
números vêm de medição feita em 2026-11-29 no banco de desenvolvimento, com a sessão em somente
leitura.

## O que os dados mostram

Nas notícias e nas páginas institucionais há 411 partes de galeria, em 404 documentos, com
10.322 citações de 10.258 imagens diferentes:

| De onde é a imagem citada | Imagens |
| --- | --- |
| Banco de Imagens, em 401 dos 768 álbuns | 10.184 |
| Outra notícia | 74 |

A galeria tem 20 imagens na mediana e 123 na maior; 2 não citam nenhuma. Só 32 citações têm
título ou descrição próprios. Das imagens citadas, 3.336 são restritas no Banco de Imagens: é a
citação por uma página pública que as torna públicas. O Banco de Imagens tem 60.316 imagens ao
todo.

As 405 páginas ainda adiadas têm todas galeria: esta parte as destrava.

## Escopo

- App que recebe o código: `cmj.cms`. Registros novos em `models/`: `Album` e `ItemDeGaleria`,
  e a ligação da mídia com o álbum. A cópia fica no pacote do migrador; a exibição, numa parcial
  de `_templates/v8/v8/partials/cms/`.
- Pontos de entrada planejados: o endereço da notícia e o da página, que já existem; o command e
  a task do migrador; e as rotas geradas `/api/cms/<model>/` dos dois registros novos, que
  entram com o app, sem model público.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (grade da galeria, que pede
  rebuild do v8, deixado para o final) e `sapl/sanitize.py` (campos de HTML novos no saneamento
  global). O sigad é só lido.
- Fica para depois: a lista de galerias e a página de álbum pública (D9); o Banco de Imagens
  como tela interna, com o restante dos álbuns (D12); a entrega da imagem pelo `cms` (D23); o
  pacote de arquivos da galeria (D24).

## Regras

### Registros

- CMS-GAL-001 [implementado] A parte cria `Album` e `ItemDeGaleria`, com os campos de `modelo.md`,
  CMS-MOD-040 e 053, e dá à mídia o álbum a que ela pertence e a ordem dela nele. Uma mídia
  pertence a no máximo um álbum.
  Evidência: `cmj/cms/models/m_midia.py::Album`, `cmj/cms/models/m_pagina.py::ItemDeGaleria`,
  `cmj/cms/models/m_midia.py::Midia`.
- CMS-GAL-002 [implementado] O banco garante que a ordem não se repete dentro do bloco, e o
  registro recusa item em bloco que não é do tipo galeria.
  Evidência: `cmj/cms/models/m_pagina.py::ItemDeGaleria.Meta`,
  `cmj/cms/models/m_pagina.py::ItemDeGaleria.clean`.
- CMS-GAL-003 [implementado] Os campos de HTML dos dois registros estão declarados no registro de
  campos de texto do `cms` e no saneamento global.
  Evidência: `cmj/cms/services/s_html.py::CAMPOS_DE_TEXTO`, `sapl/sanitize.py::RICH_TEXT_FIELDS`.

### Cópia

- CMS-GAL-010 [implementado] Passa a ser copiada a notícia ou a página que tem galeria: nenhuma
  página dos tipos notícia e página fica adiada por causa do tipo de uma parte.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem`.
- CMS-GAL-011 [implementado] A parte de galeria vira bloco de galeria, com o título e a descrição
  dela, e cada citação vira um item, na ordem, com o título, a descrição e o autor próprios.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-GAL-012 [implementado] A imagem citada do Banco de Imagens vira mídia do álbum dela, com as
  versões e o caminho do arquivo. O álbum é criado com o título, a descrição, a data e a seção do
  documento de origem. Nesta parte só são copiadas as imagens que alguma galeria cita. A imagem de álbum privado vem sem o álbum
  (`acervo.md`, CMS-ACV-004).
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-GAL-013 [implementado] A imagem citada de outra notícia aponta a mídia dessa imagem, sem
  álbum, criada se ainda não existir.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-GAL-014 [implementado] O endereço de cada citação vira um caminho que aponta a mídia: é o
  endereço em que a imagem daquela galeria abre hoje.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-GAL-015 [implementado] A citação cuja imagem não tem mídia com arquivo não vira item e sai
  como divergência. A galeria que fica sem nenhum item não vira bloco, e também sai como
  divergência.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina.galeria`.
- CMS-GAL-016 [implementado] A mídia que deixa de ser citada por qualquer bloco e por qualquer item
  é apagada do `cms` quando não é de álbum; a de álbum fica. O arquivo nunca é tocado.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-GAL-017 [implementado] A mudança numa imagem citada, ou no álbum dela, é percebida na origem
  e leva a página que a cita a ser transformada de novo.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem.digitais`.

### Leitura

- CMS-GAL-020 [implementado] A mídia é lida por quem lê alguma página que a cita, num bloco ou num
  item de galeria (`servicos.md`, CMS-SRV-036). A imagem restrita do acervo que uma página
  pública cita é lida por qualquer pessoa.
  Evidência: `cmj/cms/services/s_leitura.py:140`.
- CMS-GAL-021 [implementado] O item de galeria segue a página do bloco dele. O álbum é interno: é
  lido pelo superusuário e por quem tem a permissão de listar álbuns, que nenhum grupo recebe
  nesta parte.
  Evidência: `cmj/cms/services/s_leitura.py:160`, `cmj/cms/services/s_leitura.py:168`.

### Exibição

- CMS-GAL-030 [implementado] O bloco de galeria aparece como uma grade de miniaturas, na ordem dos
  itens. Cada miniatura leva à imagem grande, no endereço da citação, e tem como texto
  alternativo e legenda o título do item ou, sem ele, o da mídia, com o autor do item ou o
  crédito da mídia.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:38`,
  `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina._itens_de_galeria`.
- CMS-GAL-031 [implementado] As miniaturas carregam sob demanda, e a página é legível e navegável
  sem JavaScript.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:30`.
- CMS-GAL-032 [implementado] O título e a descrição da galeria aparecem acima da grade. O item cuja
  mídia não tem endereço não é exibido.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:33`,
  `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina._itens_de_galeria`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre a cópia, a leitura e a exibição, pelos sete itens da
varredura de `docs/specs/README.md`.

- CMS-GAL-040 [implementado] A imagem do acervo só chega a quem lê uma página que a cita: o álbum,
  as outras imagens dele e a mídia sem citação não aparecem em página nenhuma nem na API para
  quem não consulta o acervo. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_leitura.py:140`, `cmj/cms/services/s_leitura.py:168`.
- CMS-GAL-041 [implementado] A galeria de uma página que o usuário não lê não entrega nem os
  endereços das imagens. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_leitura.py:160`.
- CMS-GAL-042 [implementado] O endereço de cada imagem é montado do caminho gravado e de uma largura
  de lista fechada; o caminho do arquivo no armazenamento não aparece. Item da varredura: 3.
  Evidência: `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina._itens_de_galeria`,
  `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina`.
- CMS-GAL-043 [implementado] Títulos e autores saem com escape, e as descrições, pela tag de
  conteúdo do `cms`. Item da varredura: 4.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:38`.
- CMS-GAL-044 [implementado] A página faz um número fixo de consultas, que não cresce com o número
  de galerias nem de imagens. A cópia de uma galeria grande é feita em lote.
  Item da varredura: 7.
  Evidência: `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina._itens_de_galeria`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-GAL-045 [implementado] Nenhum dos registros novos é público na API. Item da varredura: 2.
  Evidência: `cmj/api/views_cms.py:11`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `Album`, `ItemDeGaleria` | models | | O álbum interno e a citação ordenada de uma mídia |
| Leitura das citações | migrador | Repository | As citações de cada galeria, com a imagem, a mídia e as versões, e o álbum de origem |
| Transformação da galeria | migrador | Strategy | Parte de galeria para o bloco, os itens, as mídias e os álbuns |
| Gravação da galeria | migrador | Repository | Álbuns, mídias e itens em lote, achados pela origem |
| `ItemPronto` da galeria | serviços | Value Object | Miniatura, imagem grande, texto alternativo e legenda |
| Serviço do álbum e do item | serviços | Contrato do serviço do model | Leitura pelo acervo e pela página |

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Quanto do Banco de Imagens copiar agora (CMS-GAL-012). Opções: (a) só as 10.184 imagens
  que alguma galeria cita, com os 401 álbuns delas; as outras 50 mil vêm na D12, com a tela
  interna do acervo; (b) os 768 álbuns inteiros, com as 60.316 imagens e as versões e os
  caminhos delas. Recomendação: (a): é o que as páginas precisam, e a cópia fica cerca de seis
  vezes menor. Decisão (2026-11-29): (a).
- D2. Como a galeria aparece (CMS-GAL-030 e 031). Hoje é um visualizador, com a imagem grande e
  a tira de miniaturas, que depende de JavaScript. Opções: (a) nesta parte, uma grade de
  miniaturas em HTML, em que cada uma abre a imagem grande; o visualizador, como ilha do Vue,
  fica para a parte D9, das galerias; (b) fazer já a ilha do visualizador, o que acrescenta
  componente do Vue, testes do frontend e rebuild. Recomendação: (a). Decisão (2026-11-29): (a).
- D3. Textos do item (CMS-GAL-030). Hoje o título e a descrição exibidos em cada imagem vêm, na
  falta dos da citação, dos da imagem, depois dos da galeria e por fim dos da notícia. Opções:
  (a) o do item ou, sem ele, o da mídia; o título da galeria aparece uma vez, acima da grade;
  (b) a cadeia inteira de hoje, que repete o título da notícia em cada imagem sem texto.
  Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Página de galeria pública, lista de álbuns e Banco de Imagens como tela.
- Entrega da imagem e geração de miniaturas pelo `cms`: continuam com o portal atual.
- Pacote de arquivos da galeria.
- Envio de imagem: o `cms` está em somente leitura.
