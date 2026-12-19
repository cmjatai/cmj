# CMS: mapa do site

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `31fb1cbff`)
Código principal: `cmj/cms/services/s_mapa.py`, `cmj/cms/views/v_mapa.py`,
`_templates/v8/v8/cms/mapa.html`, `_templates/v8/v8/partials/cms/mapa_itens.html`
Testes: `cmj/cms/tests/test_mapa.py`
Quando ler: Antes de mexer no mapa do site do v8 ou nas navegações de que ele é derivado.

Esta é a mini-spec da parte D8 do `roteiro.md`. No portal atual, `/mapa-do-site` mostra a árvore
das classes marcadas para o mapa. No `cms` o mapa não tem marcação própria: é derivado das
navegações (`modelo.md`, CMS-MOD-067, decidida em 2026-11-29). Esta parte monta essa derivação
e mostra o mapa no v8, no mesmo endereço, que é também o destino do atalho 4 da barra de
acessibilidade.

As duas dúvidas foram decididas pelo responsável em 2026-11-29, na opção recomendada, e todas as
regras estão implementadas, com teste. As regras da navegação estão em `navegacao.md`; as do menu do site, em `menu-do-site.md`.

## O que os dados mostram

Medição de 2026-11-29 no banco de desenvolvimento, com a sessão em somente leitura, para o
anônimo.

O mapa de hoje tem 151 links, com 128 rótulos distintos, sob nove itens de primeiro nível:
Institucional, Vereadores, Notícias, Mídias, Atividade Legislativa, Atos Normativos, Fale
Conosco, Transparência (com 100 itens abaixo) e Acesso Rápido.

As navegações do `cms`:

| Navegação | Links | Raiz |
| --- | --- | --- |
| `menu` (menu geral) | 45 | não tem |
| `transparencia` | 98 | `/transparencia` |
| `acesso-rapido` | 46 | `/acesso-rapido` |
| `servicos` | 14 | `/servicos` |
| `institucional` | 8 | `/institucional` |

O menu geral tem um item que leva a `/transparencia` e outro que leva a `/servicos`: são as
raízes de outras duas navegações. Os 8 links da navegação `institucional` já estão todos no
menu geral, no grupo "Institucional". Dos 46 links do Acesso Rápido, 41 já estão no menu, na
Transparência ou nos Serviços.

Juntando menu geral, Transparência, Serviços e Acesso Rápido, o mapa derivado tem todos os
rótulos de hoje menos um, "Programa de Estágios", e ganha 20 que hoje não aparecem, quase todos
dos Serviços e do Acesso Rápido.

## Escopo

- App que recebe o código: `cmj.cms`. A derivação fica num serviço; a tela, em `views/`, com
  template em `_templates/v8/v8/cms/`.
- Pontos de entrada planejados: o endereço da seção de apresentação mapa, pelo despachante.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (colunas do mapa). O sigad
  é só lido.
- Fica para depois: as telas da Transparência, do Acesso Rápido e dos Serviços (D15 a D17);
  busca dentro do mapa; a edição das navegações (Fase F).

## Regras

### Derivação

- CMS-MAP-001 [implementado] O mapa é montado das navegações que o usuário lê, sem marcação própria:
  só os itens ativos cujo alvo ele lê, com a mesma poda do menu (`navegacao.md`).
  Evidência: `cmj/cms/services/s_mapa.py::MontadorDoMapa.montar`.
- CMS-MAP-002 [implementado] A base do mapa é o menu geral, na ordem dele: cada item de primeiro
  nível é um bloco do mapa, com os itens dele abaixo.
  Evidência: `cmj/cms/services/s_mapa.py::MontadorDoMapa.montar`.
- CMS-MAP-003 [implementado] O item que leva à raiz de outra navegação recebe, abaixo dele, os itens
  dessa navegação. É o caso de "Transparência" e de "Serviços".
  Evidência: `cmj/cms/services/s_mapa.py::MontadorDoMapa._abaixo`.
- CMS-MAP-004 [implementado] A navegação que não foi pendurada em nenhum item entra como um bloco a
  mais, no fim, com o título dela e o link da raiz, na ordem de cadastro. A navegação cujos
  links já estão todos no mapa não entra de novo, e a do painel de Acesso à Informação, que
  repete a Transparência, não entra (`acesso-informacao.md`, CMS-AIN-004).
  Evidência: `cmj/cms/services/s_mapa.py::MontadorDoMapa.montar`.
- CMS-MAP-005 [implementado] O atalho com itens abaixo aparece como link, com os itens dele abaixo.
  O grupo aparece como título sem link. O cabeçalho vira um subtítulo dentro do bloco, e o
  separador não aparece.
  Evidência: `cmj/cms/services/s_mapa.py::MontadorDoMapa._itens`,
  `_templates/v8/v8/partials/cms/mapa_itens.html:4`.

### Tela

- CMS-MAP-010 [implementado] O endereço da seção de apresentação mapa abre o mapa do site no v8: o
  título da seção e os blocos, cada um com o título e a lista aninhada dos itens. A tela é HTML
  do Django, sem Vue, e funciona sem JavaScript.
  Evidência: `cmj/cms/views/v_mapa.py::MapaDoSiteView`, `_templates/v8/v8/cms/mapa.html:5`,
  `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-MAP-011 [implementado] O link para fora do portal abre em outra aba, sem dar à página aberta
  acesso à do portal.
  Evidência: `_templates/v8/v8/partials/cms/mapa_itens.html:7`.
- CMS-MAP-012 [implementado] A trilha é Início e a seção do mapa, por último e sem link.
  Evidência: `cmj/cms/services/s_pagina_tela.py::TrilhaDasSecoes.niveis_da_secao`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre o endereço do mapa, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-MAP-020 [implementado] A seção é buscada pelo serviço dela, e os itens, pelo serviço de
  navegação, com o usuário da requisição: o item cujo alvo ele não lê não aparece nem com o
  rótulo. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_listagem.py::LocalizadorDeSecao.secao_de`,
  `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._do_atalho`.
- CMS-MAP-021 [implementado] O endereço de cada link vem do registro do atalho, conferido na cópia,
  e os rótulos saem com escape. Nenhum valor da requisição entra no mapa. Itens da varredura: 3
  e 4.
  Evidência: `_templates/v8/v8/partials/cms/mapa_itens.html:7`,
  `cmj/cms/views/v_mapa.py::MapaDoSiteView`.
- CMS-MAP-022 [implementado] A tela faz um número fixo de consultas, qualquer que seja o número de
  navegações e de itens. Item da varredura: 7.
  Evidência: `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._montar`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `BlocoDoMapa`, `ItemDoMapa` | serviços | Value Object | Os dados prontos para o template |
| `MontadorDoMapa` | serviços | Builder | Junta as navegações prontas: base, penduradas e blocos a mais |
| `MapaDoSiteView` | views | | Chama o montador e responde; herda das telas de seção |
| `ConferidorDeMapa` | conferência | | Camada `mapa` do `cms_conferir`: os rótulos do mapa de hoje têm de estar no do v8 |

## Diferenças esperadas na conferência

- "Programa de Estágios" está no mapa de hoje e em nenhuma navegação: sai do mapa.
- O mapa passa a ter os Serviços e os itens do Acesso Rápido que hoje não aparecem.

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Como juntar as navegações (CMS-MAP-002 a 004). Opções: (a) o menu geral como base, com a
  Transparência e os Serviços pendurados nos itens que levam a eles, e o Acesso Rápido como bloco
  a mais no fim; a navegação "Institucional" não entra de novo, porque repete o grupo do menu;
  (b) um bloco por navegação, as cinco, sem juntar, o que repete os links do Institucional e
  mostra a Transparência só como link dentro do menu geral. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D2. "Programa de Estágios". O item está no mapa de hoje e não está em nenhuma navegação.
  Opções: (a) sai do mapa, e volta quando for incluído numa navegação, pelo editor do portal
  atual; (b) o migrador copia a marcação de mapa para uma navegação própria, o que reabre a
  decisão de `modelo.md`, D8. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Busca e filtro no mapa.
- Mapa em formato para buscadores (`sitemap.xml`).
- As telas da Transparência, do Acesso Rápido e dos Serviços.
