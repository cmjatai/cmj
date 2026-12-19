---
paths:
  - "_frontend/**"
  - "_templates/**"
  - "cmj/v8/**"
---

# Convenções do frontend

O **v8** recebe o código novo: é a arquitetura híbrida que vai substituir o v6 e o v2018. Leia
`docs/frontend/v8.md` antes de mexer nele. O v6 e o v2018 ficam em manutenção até serem extintos:
não ganham módulo nem entrada novos, e o v2018 não migra para Vue 3 nem Pinia. Funcionalidade nova
que complementa uma tela do v6 ou do v2018 pode ser feita nela quando for urgente e a migração não
couber no prazo.

| | v6 | v2018 |
| --- | --- | --- |
| Rota Django | `/v6/<slug>` → `base_v6.html` | `/app/<slug>` → `app_vue_v2018.html` |
| Integração | `django_vite` | `webpack_loader` |
| Alias | `~@/` | `@/` |
| Componente | `<script setup>` | Options API |
| Estado | `useSyncStore`, `useAuthStore`, `useMessageStore` | Vuex |
| EventBus | `inject('EventBus')` | `import { EventBus } from '@/event-bus'` |
| HTTP | `Resources.Utils.fetch({ app, model, id })` | `Resources.Utils.getModel(app, model, id)` |

- **v8**: o Django renderiza a página e o Vue entra em ilhas (`{% v8_island %}`) e zonas SPA, com
  um único app montado em `#cmj-v8-app`. O HTML do Django não é compilado como template Vue. Usa o
  alias `~@/` e `<script setup>`. Drawers, modals e toasts vêm de `~@/overlays/`, e toda
  requisição passa por `~@/http/client`. Não tem Bootstrap, jQuery nem axios. As rotas ficam em
  `cmj/v8/urls.py`, sob `^v8/`, e tudo o que o v8 cria responde em `/v8/...`. A exceção são as
  páginas migradas: com a troca de portal (cookie `v8_portal`, que só o superusuário e os
  grupos "Testadores do V8" e "Zoneamento - Gestão" emitem), elas respondem nos caminhos do portal,
  por `cmj/v8/urls_raiz.py` (`docs/specs/v8/portal.md`). Assim já respondem as telas do cms, do transferegov, do zoneamento e do
  CRUD gerado, além da demonstração e do design system (`/v8/ds/`, com temas nomeados e componentes base
  sobre o Reka UI).
- Componente **novo** no v6 e no v8 segue a ordem de seções em `<script setup>`: `// 1. Imports`,
  `// 2. Composables`, `// 3. Props & Emits`, `// 4. State & Refs`, `// 5. Computed Properties`,
  `// 6. Watchers`, `// 7. Events & Lifecycle Hooks`, `// 8. Functions`. Não reordene os existentes.
- No v6 e no v2018, `_` (lodash) e `$` são globais injetados. No v8 só `_`: não há jQuery nem
  Bootstrap. No v6 a injeção não cobre `src/routers/`.
- Cache sincronizado: `data_cache?.<app>_<model>?.[id]`, preenchido por `fetchSync`.
- No v2018 só `store__sync` tem namespace. `store__auth`, `store__message` e `store__online` são
  globais: use `mapGetters` e `mapActions(['sendMessage'])`.
- Remova listeners do EventBus ao desmontar o componente.

## Armadilhas do legado

- **`_templates/v8` é consultado antes de `_templates/v2018`**: um arquivo como `base.html` ou
  `404.html` na raiz dele encobre o do portal. Template do v8 vai em `_templates/v8/v8/` (só o
  `base_v8.html` fica na raiz); os layouts do CRUD gerado, em `_templates/v8/yamls/`, que nenhuma
  outra pasta tem.
- **`dev-webpack-stats.json` velho** faz o Django apontar para o Webpack em :8080 mesmo com ele
  desligado. Com o dev server parado, remova esse arquivo.
- **`DJANGO_VITE_DEV_MODE` vale para v6 e v8 juntos, e só com `DEBUG`**: ligada, o Django aponta
  para os dev servers em 5173 e 5174; desligada, lê os `dist/`, e mudança em `src/` só aparece após
  build.
- **`package-lock.json` é versionado** nos três frontends, e o CI instala o v8 e o v2018 com
  `npm ci` (o v6 não passa pelo CI). O rebuild regenera o lock. Commit que muda um `package.json`
  leva o lock junto.
- **`.npmrc` com `min-release-age=7`** nos três frontends: o npm recusa versão publicada há menos
  de 7 dias. `rm package-lock.json && npm install` não atualiza o que já está em `node_modules`;
  para renovar versões use `npm update`.
