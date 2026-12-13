# CMS: o app que vai substituir o sigad

Specs do `cms`, o app novo que vai substituir o CMS atual do portal (`cmj/sigad`) como fonte das
páginas do frontend v8. Nenhuma tem código ainda: todas descrevem o que vai ser construído, com
as regras `[acordado]`, confirmadas pelo responsável em 2026-11-29.
Marcadores, IDs, ligação com testes e varredura de segurança seguem
[`docs/specs/README.md`](../README.md).

| Spec | Prefixo | Assunto |
| --- | --- | --- |
| [modelo.md](./modelo.md) | `CMS-MOD` | Conceitos e registros: seção, endereço, página, bloco, mídia e álbum, navegação e atalho, trilha de rota, destaque, regra de acesso; de onde vem cada dado no sigad |
| [servicos.md](./servicos.md) | `CMS-SRV` | Quando uma página está publicada, a visibilidade que vale dentro da árvore, quem lê e quem grava cada registro, um serviço por model |
| [migrador.md](./migrador.md) | `CMS-MIG` | Cópia repetível do sigad para o `cms`: unidade, detecção de mudança, gravação em lote, o que é normalizado e o que vira divergência |
| [trilhas.md](./trilhas.md) | `CMS-TRI` | Orquestrador de trilhas de todas as telas do v8: registros no banco, regra no serviço, tela administrativa |
| [roteiro.md](./roteiro.md) | `CMS-ROT` | Regras de convivência com o portal atual, lista das partes com o estado de cada uma, abertura ao público e viradas |
| [conferencia.md](./conferencia.md) | `CMS-CNF` | Como cada parte é conferida: testes, conferência de dados, paridade de conteúdo e de acesso, prints e aprovação visual |
| [fundacao.md](./fundacao.md) | `CMS-FUN` | Parte C1: o app sem tela, a política de HTML, o estado de somente leitura, a base dos serviços e os testes de arquitetura |
| [despachante.md](./despachante.md) | `CMS-DSP` | Parte C2: o ponto das rotas da troca de portal que decide se atende o `cms` ou o portal atual |
| [pagina-institucional.md](./pagina-institucional.md) | `CMS-PIN` | Parte C3: os primeiros registros, a cópia das seções e das páginas institucionais e a tela da página no v8 |
| [operacao-migrador.md](./operacao-migrador.md) | `CMS-OPE` | Parte C4: a task periódica na fila `cq_cms`, a trava, o teto, o limite de exclusão e os registros de execução e de divergência |
| [api-acesso.md](./api-acesso.md) | `CMS-API` | Parte C5: o leitor de restritos, a regra de acesso por usuário, o app na API gerada sem model público, os campos reservados e o acesso por perfil |
| [navegacao.md](./navegacao.md) | `CMS-NAV` | Parte C6, primeira etapa: navegação, item e atalho, a cópia do menu, da Transparência, do Acesso Rápido e dos Serviços, a leitura por usuário e a conferência das árvores |
| [noticia.md](./noticia.md) | `CMS-NOT` | Parte D1: a cópia das notícias de texto e imagem, com parlamentares, matérias e apelidos do portal anterior, e a página de notícia no v8, com anterior, próxima e relacionadas |
| [incorporacao.md](./incorporacao.md) | `CMS-INC` | Parte D2: o bloco de incorporação, das partes de vídeo e de áudio, com o `iframe` escrito pela página e isolado |
| [arquivo.md](./arquivo.md) | `CMS-ARQ` | Parte D3: o bloco de arquivo, que aponta a mídia e aparece como cartão com link para o arquivo |
| [galeria.md](./galeria.md) | `CMS-GAL` | Parte D4: o bloco de galeria, com itens que citam mídias, o álbum interno do acervo e a grade de miniaturas |
| [listagem.md](./listagem.md) | `CMS-LIS` | Parte D5: a lista paginada das notícias de uma seção sem capa, com a marca de listagem |
| [subsite.md](./subsite.md) | `CMS-SUB` | Parte D6: a seção com cara própria, com moldura (faixa de capa e tema de lista fechada), miolo e notícias relacionadas; a moldura é reaproveitável pela página de parlamentar |
| [menu-do-site.md](./menu-do-site.md) | `CMS-MEN` | Parte D7: o menu geral do site como fonte do menu principal do v8, por uma porta de menu, com cache por geração e grupo de leitura e o item da página atual pela trilha |
| [mapa-do-site.md](./mapa-do-site.md) | `CMS-MAP` | Parte D8: o mapa do site derivado das navegações, com o menu geral como base, a Transparência e os Serviços pendurados nele e o Acesso Rápido como bloco a mais |
| [albuns.md](./albuns.md) | `CMS-ALB` | Parte D9: os documentos de galeria como páginas de álbum e a lista paginada dos álbuns de todo o portal |
| [audios.md](./audios.md) | `CMS-AUD` | Parte D11: as páginas de áudio e a da rádio, com o player no formato de áudio, e a lista dos áudios pela listagem de seção |
| [acervo.md](./acervo.md) | `CMS-ACV` | Parte D12: o Banco de Imagens inteiro como álbuns e mídias, o grupo `CMS - Acervo` e a tela interna do acervo |
| [parlamentar.md](./parlamentar.md) | `CMS-PAR` | Parte D13, implementada e aprovada: a página do parlamentar na moldura de subsite, com a ficha e as notícias ligadas a ele |
| [parlamentares.md](./parlamentares.md) | `CMS-PLS` | Fora do escopo do `cms` desde 2026-12-05 (era a D14), guardada como referência para a reformulação de `sapl/parlamentares`: o que caberia ao `cms` na lista de parlamentares (endereço, porta do link e trilha); a tela é do sistema legislativo, em `docs/specs/parlamentares/lista-por-legislatura.md` |
| [transparencia.md](./transparencia.md) | `CMS-TRA` | Parte D15, implementada e aprovada: a tela das seções de Transparência (Transparência, Serviços, Acesso Rápido, Institucional e categorias), com a busca |
| [acesso-informacao.md](./acesso-informacao.md) | `CMS-AIN` | Parte D16, implementada e aprovada: o painel de Acesso à Informação no shell do v8, de uma navegação própria |
| [acesso-rapido.md](./acesso-rapido.md) | `CMS-ARS` | Parte D17, implementada e aprovada: o bloco de Acesso Rápido, em abas, na página dele e, depois, na capa |
| [pacote-galeria.md](./pacote-galeria.md) | `CMS-PAC` | Parte D24, implementada e aprovada: o pacote das fotos da galeria e do álbum do acervo, guardado, com limites, e o contêiner de arquivos |
| [apelidos-erros.md](./apelidos-erros.md) | `CMS-APE` | Parte D25, implementada e aprovada: páginas 404 e 403 do v8, apelidos e redirecionamentos, metatags e endereço curto, em três fatias |
| [capa-destaques.md](./capa-destaques.md) | `CMS-CAP` | Parte E1, implementada e aprovada: os destaques da capa, copiados das caixas de publicação |
| [capa-parlamentares.md](./capa-parlamentares.md) | `CMS-CPL` | Parte E2, implementada e aprovada: o bloco das notícias dos parlamentares na capa, uma por parlamentar em exercício |
| [capa-videos.md](./capa-videos.md) | `CMS-CVI` | Parte E3, implementada e aprovada: os blocos da transmissão ao vivo e da "TV Câmara" na capa, das páginas de vídeo, sem player |
| [capa-sessoes.md](./capa-sessoes.md) | `CMS-CSE` | Parte E4, implementada e aprovada: o bloco "Sessões em Destaque" da capa, com as sessões da quinzena lidas do sistema legislativo |
| [capa-solucoes.md](./capa-solucoes.md) | `CMS-CSO` | Implementada em 2026-12-12, a pedido do responsável e fora do roteiro: as duas últimas seções da capa, "Soluções da Câmara" (AssinaLegis e Transferências Federais) e "Soluções de Terceiros", com o conteúdo fixo no código |
| [popups.md](./popups.md) | `CMS-POP` | Fora do escopo do `cms` desde 2026-12-05 (era a E5): o popup não será migrado; guardada como referência do levantamento |
| [midia.md](./midia.md) | `CMS-MID` | Parte D23: a entrega do arquivo e das miniaturas pelo `cms`, com conferência de leitura a cada pedido, local interno do servidor web e geração de miniatura por task |
| [videos.md](./videos.md) | `CMS-VID` | Parte D10: as páginas de vídeo, com os dados lidos do registro do vídeo do canal, e a lista paginada dos vídeos de cada seção |

## Por onde começar

- Para continuar a construção: o `roteiro.md` diz qual é a próxima parte e o ciclo de cada uma.
  Cada parte tem uma mini-spec própria, escrita aqui, com prefixo próprio, antes do código.
- Para entender um registro: `modelo.md`, e depois `servicos.md` para quem o lê e quem o grava.
- O comportamento do CMS atual que só existe nos dados está em
  [`docs/specs/sigad/dados.md`](../sigad/dados.md).

## Limites que valem para todas as specs

- O sigad não é refatorado: ele é a fonte até a virada de escrita, e o migrador só o lê.
- O `cms` fica em somente leitura até a virada de escrita. A exceção é a trilha de rota.
- Sem o cookie da troca de portal, nenhuma tela do `cms` responde. Abrir o v8 ao público é
  decisão do responsável, passo a passo (`roteiro.md`, CMS-ROT-020 a 025).
- A API do `cms` é só a gerada, com a regra no serviço do model, e nenhum model nasce público
  nela.
- Mesmos endereços e mesmo conteúdo do portal atual, com o visual do design system do v8.
- A tela pública é legível sem JavaScript. O Vue entra em ilha onde há interação, e a ilha
  pública recebe os dados do Django, sem chamar a API (`roteiro.md`, CMS-ROT-014 a 017).
