# V8: frontend híbrido

Specs do frontend v8, uma por capacidade. O objetivo de longo prazo do v8 é substituir o v6 e o
v2018. Marcadores, IDs, ligação com testes e varredura de segurança seguem
[`docs/specs/README.md`](../README.md).

| Spec | Prefixo | Assunto |
| --- | --- | --- |
| [arquitetura.md](./arquitetura.md) | `V8-ARQ` | App `cmj/v8`, rotas, templates base e layouts, dados globais, app Vue único, ilhas e zonas SPA |
| [templates.md](./templates.md) | `V8-TPL` | Herança em três níveis: base, layouts (`landing`, `app_topbar`, `app_sidebar`, `minimal`) e páginas; blocks de cada nível |
| [shell.md](./shell.md) | `V8-SHELL` | Barra de serviço, faixa da marca, linha do brise, topbar, sidebar, breadcrumbs, menu por permissão, cache, modo claro e escuro |
| [overlays.md](./overlays.md) | `V8-OVL` | Camadas, pilha, drawers, modals, toasts, gatilhos em HTML, fragmentos do servidor |
| [http.md](./http.md) | `V8-HTTP` | Cliente HTTP, CSRF, sessão expirada, formato de erro |
| [demo.md](./demo.md) | `V8-DEMO` | Páginas de demonstração dos dois modos |
| [temas.md](./temas.md) | `V8-TEMA` | Temas nomeados (design) e modos claro e escuro, paleta da casa, fonte, registro, CSS de cada tema, escolha por cookie |
| [ds.md](./ds.md) | `V8-DS` | Design system: vitrine dos elementos, classes, overlays, ícones e tokens, e prévia de cada tema |
| [componentes.md](./componentes.md) | `V8-CMP` | Componentes base sobre o Reka UI: abas, sanfona, dica, popover, menu suspenso, seleção, caixa de marcação, opções e chave |
| [avatar.md](./avatar.md) | `V8-AVT` | Avatar de pessoa: uma peça só (tag do Django e componente do Vue), tamanhos por lugar de uso, iniciais na falta de imagem e fonte da imagem por tipo de pessoa (variação recortada de 256 px) |
| [fontawesome.md](./fontawesome.md) | `V8-FA` | Ícones do Font Awesome Free no v8, escritos como SVG no HTML a partir do pacote oficial, para os ícones que vêm do conteúdo (atalhos da Transparência, dos Serviços e do Acesso Rápido) |
| [portal.md](./portal.md) | `V8-PORTAL` | Troca de portal: o v8 nas mesmas rotas do portal, ligado por cookie assinado que só o superusuário e os grupos "Testadores do V8" e "Zoneamento - Gestão" emitem |
| [menu-paineis.md](./menu-paineis.md) | `V8-MNP` | Menu principal em painéis, no estilo do stripe.com/br, sobre a base de links do Django para busca; desejado, espera o menu do site |
| [barra-acessibilidade.md](./barra-acessibilidade.md) | `V8-ACE` | Barra de acessibilidade, na barra de serviço: painel dos atalhos com tecla de acesso e, sempre à vista, tamanho da letra, alto contraste pelo tema `contraste`, VLibras sob pedido e modo escuro |

## Os dois modos de tela

| Modo | Quem renderiza | Onde o Vue entra | Drawer na URL |
| --- | --- | --- | --- |
| Página Django com ilhas | Django, com template e contexto | Em cada `[data-vue-island]` | Query string `?painel=` |
| Zona SPA | Django entrega o shell; o Vue Router cuida do miolo | Em `[data-vue-zone]` | Rota aninhada |

Nos dois modos a página tem um único app Vue, um único Pinia e uma única pilha de overlays.

## Limites que valem para todas as specs

- Tudo o que o v8 cria responde em `/v8/...`. A exceção é a troca de portal (`portal.md`), que
  serve as páginas migradas nos caminhos do portal, só para quem tem o cookie `v8_portal`.
- Os únicos arquivos existentes alterados fora de `_frontend/v8` e `_templates/v8` estão listados no
  Escopo de `arquitetura.md`.
- `_frontend/v6`, `_frontend/v2018`, `_templates/v6`, `_templates/v2018` e os apps existentes não
  recebem migração nem funcionalidade nova.

## Testes

- Django: `python -m pytest cmj/v8`. Cada teste aponta a regra com `@pytest.mark.spec("<ID>")`.
- Frontend: `cd _frontend/v8 && npm run test`. O ID da regra abre o nome do teste, como em
  `it('V8-OVL-011: ESC fecha só o topo da pilha', ...)`. Usa Vitest, `@vue/test-utils` e jsdom.
