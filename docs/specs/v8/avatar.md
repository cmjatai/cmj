# v8: avatar de pessoa

Status: implementado; aprovado pelo responsável em 2026-12-05. As dúvidas foram decididas no
mesmo dia, todas na recomendação
Última verificação: 2026-12-05 (commit `18915f082`)
Código principal: `cmj/v8/services/s_avatar.py`, `cmj/v8/templatetags/v8_tags.py`,
`_templates/v8/v8/partials/avatar.html`, `_frontend/v8/src/componentes/Avatar.vue`
Testes: `cmj/v8/tests/test_avatar.py`, `_frontend/v8/tests/componentes/estrutura.spec.js`
Quando ler: Antes de mexer no avatar de pessoa no v8.

O avatar é a imagem que representa uma pessoa: o vereador nas notícias, na capa e na página
dele, o usuário no menu do topo, e o que vier depois. Até esta spec, cada tela do v8 o desenhava
de um jeito, e as telas do `cms` usavam o arquivo original da fotografia, sem recorte nem
redução. Esta spec define um avatar só para o v8: a mesma marcação e o mesmo CSS em todo lugar,
o tamanho escolhido pelo lugar de uso e a imagem tirada de uma fonte por tipo de pessoa.

## Como é hoje

| Onde | Marcação e CSS | Imagem | Sem imagem |
| --- | --- | --- | --- |
| Componente `Avatar` do design system (`componentes.md`) | `.v8-avatar-base`, tamanhos `sm`, `md` e `lg` (`estrutura.css`) | a recebida | iniciais do nome |
| Menu do usuário no topo (`shell.md`, V8-SHELL-024) | `<img class="v8-avatar">`, 2rem (`shell.css`) | miniatura de 128 px com o recorte do usuário | nada |
| Parlamentares ligados à notícia, cartão da listagem, capa (E2) | `<img>` dentro de `data-cms="parlamentares"`, 3rem (`elementos.css`) | arquivo original | só o nome |
| Faixa da página do parlamentar (`parlamentar.md`, CMS-PAR-011) | `<img data-cms="fotografia">`, 6rem com contorno (`elementos.css`) | arquivo original | ícone de pessoa |

A fotografia de um parlamentar medida no banco de desenvolvimento tem 4,7 MB no arquivo original
e 9,4 KB na variação recortada de 256 px que a API já entrega
(`/api/parlamentares/parlamentar/<id>/fotografia.c256.jpg`, `docs/specs/api/arquivos.md`,
API-ARQ-016). A capa da E2 mostra 10 fotografias. A API responde `image/jpg` qualquer que seja a
extensão pedida.

## Escopo

- Código: `cmj/v8` (tag de template, parcial, serviço das fontes), `_frontend/v8` (componente e
  CSS) e os pontos que mostram avatar hoje: o topo do v8 e as telas do `cms` (notícia, listagem,
  capa e página do parlamentar).
- A API não muda: o v8 só passa a pedir a variação recortada que ela já tem.
- Fica de fora: a imagem de capa da faixa do parlamentar, que não é avatar; o avatar nas telas
  do v6 e do v2018.

## Regras

### Um avatar só

- V8-AVT-001 [implementado] Todo avatar do v8 sai da mesma peça: a tag de template `v8_avatar`, nas
  páginas do Django, ou o componente `Avatar`, nas ilhas e zonas do Vue. As duas produzem a mesma
  marcação, com as classes `.v8-avatar-base`, `.v8-avatar-base-imagem` e
  `.v8-avatar-base-iniciais`, e o CSS do avatar fica só nessas classes. Nenhuma tela desenha
  avatar com `<img>` solto. Evidência: `cmj/v8/templatetags/v8_tags.py::v8_avatar`, `_templates/v8/v8/partials/avatar.html:1`, `_frontend/v8/src/componentes/Avatar.vue:2`.
- V8-AVT-002 [implementado] O tamanho é de uma lista fechada: `sm`, `md`, `lg` e `xl`. Valor fora da
  lista vale `md`. O lugar de uso escolhe o tamanho: `sm` no menu do topo, `md` nos parlamentares
  da notícia e dos cartões, inclusive na capa, e `xl` na faixa da página do parlamentar.
  Evidência: `cmj/v8/services/s_avatar.py::AvatarNaTela`, `_frontend/v8/src/css/temas/oficial/estrutura.css:429`, `_templates/v8/v8/layouts/_shell.html:22`, `_templates/v8/v8/partials/cms/parlamentares.html:8`, `_templates/v8/v8/cms/parlamentar.html:12`.
- V8-AVT-003 [implementado] O lugar de uso pode pedir o contorno, uma borda na cor da superfície para
  o avatar sobre fundo colorido, como na faixa do parlamentar. Forma, recorte e falta de imagem
  são sempre os mesmos. Evidência: `_frontend/v8/src/css/temas/oficial/estrutura.css:436`, `_templates/v8/v8/partials/avatar.html:1`.
- V8-AVT-004 [implementado] Sem imagem, o avatar mostra as iniciais do nome: a primeira letra do
  primeiro e do último nome, em maiúscula, ou `?` sem nome (D1). Evidência: `cmj/v8/services/s_avatar.py::AvatarPronto.iniciais`, `_templates/v8/v8/partials/avatar.html:1`.
- V8-AVT-005 [implementado] Quando o nome aparece ao lado, o avatar é decorativo: a imagem tem texto
  alternativo vazio e as iniciais ficam ocultas ao leitor de tela. Sozinho, o avatar leva o nome
  no texto alternativo ou no rótulo das iniciais. Evidência: `_templates/v8/v8/partials/avatar.html:1`, `_frontend/v8/src/componentes/Avatar.vue:11`, `_frontend/v8/src/css/temas/oficial/shell.css:892`.
- V8-AVT-006 [implementado] A imagem declara largura e altura, para não deslocar a página ao
  carregar, e só carrega sob demanda fora do alto da página: o topo e a faixa carregam logo.
  Evidência: `_templates/v8/v8/partials/avatar.html:1`.

### Fonte da imagem

- V8-AVT-010 [implementado] O endereço da imagem vem de uma fonte por tipo de pessoa, num registro do
  v8. Nenhum template monta o endereço nem usa o arquivo original. Um tipo novo de pessoa
  registra a sua fonte. Evidência: `cmj/v8/services/s_avatar.py::FontesDeAvatar`.
- V8-AVT-011 [implementado] A fonte do parlamentar é a variação recortada da fotografia na API, com o
  recorte configurado no cadastro, em 256 px e extensão `.jpg`. O parlamentar sem fotografia não
  tem imagem. Evidência: `cmj/v8/services/s_avatar.py::FonteDoParlamentar`,
  `cmj/cms/services/s_noticia.py::LigacoesDaPagina.parlamentares_de`,
  `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar.ficha`.
- V8-AVT-012 [implementado] A fonte do usuário é a miniatura recortada do avatar dele, com o recorte
  do cadastro, em 256 px (D3). O usuário sem avatar, ou cuja miniatura falha, não tem imagem.
  Evidência: `cmj/v8/services/s_avatar.py::FonteDoUsuario`, `cmj/v8/services/s_global.py::_avatar`.
- V8-AVT-013 [implementado] Toda fonte pede um tamanho só de arquivo, 256 px, o mesmo para todos os
  tamanhos de exibição (D2). Evidência: `cmj/v8/services/s_avatar.py::LADO`.

## Requisitos de segurança

Modelagem feita em 2026-12-05, pelos sete itens da varredura de `docs/specs/README.md`.

- V8-AVT-040 [implementado] O endereço da imagem é montado pelo nome da rota, com o identificador do
  registro e o tamanho fixo; nada vem da requisição. Itens da varredura: 3 e 6.
  Evidência: `cmj/v8/services/s_avatar.py::FonteDoParlamentar.imagem`.
- V8-AVT-041 [implementado] Do cadastro a fonte lê só o nome de exibição e se há fotografia ou
  avatar, com o recorte; nenhum outro campo chega ao template. Item da varredura: 2.
  Evidência: `cmj/v8/services/s_avatar.py::AvatarPronto`,
  `cmj/v8/services/s_avatar.py::FonteDoParlamentar.imagem`,
  `cmj/v8/services/s_avatar.py::FonteDoUsuario.imagem`.
- V8-AVT-042 [implementado] O nome e as iniciais saem com escape. Item da varredura: 4.
  Evidência: `_templates/v8/v8/partials/avatar.html:1`.
- V8-AVT-043 [implementado] A miniatura de 256 px é gerada uma vez por pessoa, na primeira vez que é
  pedida, e fica guardada, como as demais miniaturas (`docs/specs/api/arquivos.md`, API-ARQ-028).
  O v8 nunca pede outro tamanho, então não multiplica arquivos no volume de mídia.
  Item da varredura: 7. Evidência: `cmj/v8/services/s_avatar.py::FonteDoUsuario.imagem`,
  `cmj/v8/services/s_avatar.py::LADO`.
- V8-AVT-044 [implementado] O avatar do usuário só aparece para ele mesmo, no menu do topo, fora do
  trecho em cache (`shell.md`, V8-SHELL-012). Item da varredura: 5. Evidência: `_templates/v8/v8/layouts/_shell.html:22`, `cmj/v8/services/s_global.py::_avatar`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `AvatarPronto` | `cmj/v8/services/s_avatar.py` | Value Object | Nome, endereço da imagem e iniciais |
| `FonteDoAvatar` | idem | Strategy | O contrato: nome e endereço da imagem de uma pessoa |
| `FonteDoParlamentar` | idem | Strategy | A variação recortada da API, pelo nome da rota |
| `FonteDoUsuario` | idem | Strategy | A miniatura recortada do avatar, pela biblioteca de recorte |
| `FontesDeAvatar` | idem | Registry | A fonte de cada tipo de pessoa, pelo model; `padrao()` registra parlamentar e usuário |
| `v8_avatar` | `cmj/v8/templatetags/v8_tags.py` | | Tag de inclusão, com o parcial `v8/partials/avatar.html` |
| `Avatar.vue` | `_frontend/v8/src/componentes/` | | Ganha o tamanho `xl` e o contorno |
| CSS | `_frontend/v8/src/css/temas/oficial/estrutura.css` | | `xl` e contorno; saem as regras soltas de `shell.css` e `elementos.css` |

O `ParlamentarLigado` do `cms` e a ficha do parlamentar continuam entregando o endereço da imagem
como texto, agora pela fonte do parlamentar, e os parciais do `cms` passam a desenhar o avatar
pela tag. O topo do v8 recebe o endereço pela fonte do usuário.

Decisões tomadas na implementação, em 2026-12-05, pela opção que seria a recomendada:

- O `xl` tem 6rem, o tamanho que a fotografia da faixa já tinha no CSS, para a faixa não mudar.
- O padrão das duas faces é o avatar com o nome no texto alternativo; quem tem o nome ao lado
  pede o modo decorativo, que é o caso de todos os usos de hoje.
- No menu do topo em tela estreita, o primeiro nome deixou de sumir e passou a ficar só para o
  leitor de tela: sem isso, o gatilho do menu ficaria sem nome com o avatar decorativo.
- O cartão da listagem tinha uma cópia da lista de parlamentares; passou a incluir o parcial
  dela, o mesmo da notícia.
- O carregamento sob demanda (V8-AVT-006) é da tag do Django; nas ilhas e zonas o Vue monta a
  imagem quando o componente aparece.

## Dúvidas

- D1. Avatar sem imagem (V8-AVT-004). Opções: (a) iniciais do nome, como o componente do design
  system; (b) ícone de pessoa, como a faixa do parlamentar hoje. Recomendação: (a).
  Decisão (2026-12-05): (a).
- D2. Tamanho do arquivo pedido (V8-AVT-013). Opções: (a) um só, 256 px, nítido até 128 px em
  tela de alta densidade, com uma miniatura por pessoa; (b) um por tamanho de exibição. A API
  aceita qualquer tamanho e grava um arquivo para cada um (API-ARQ-016, D4 de `arquivos.md`).
  Recomendação: (a). Decisão (2026-12-05): (a).
- D3. Avatar do usuário no topo (V8-AVT-012). Opções: (a) passa a 256 px, como os outros; (b)
  fica em 128 px. Recomendação: (a). Decisão (2026-12-05): (a).
- D4. Onde fazer. Opções: (a) branch próprio, `v8-avatar`, a partir da E2 aprovada, que entra no
  master junto com a Fase E do `cms`; (b) dentro do branch da Fase E. Recomendação: (a).
  Decisão (2026-12-05): (a).

## Fora do escopo

- A imagem de capa da faixa do parlamentar.
- Avatar nas telas do v6 e do v2018.
- Lista fechada de tamanhos na própria API (D4 de `docs/specs/api/arquivos.md`).
