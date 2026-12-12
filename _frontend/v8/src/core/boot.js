import { createApp } from 'vue'
import App from '~@/App.vue'
import pinia from '~@/core/pinia'
import { iniciarRolagemFina } from '~@/core/rolagem'
import { criarRouter } from '~@/core/router'
import { iniciarAcessibilidade } from '~@/core/acessibilidade'
import { iniciarBotaoAoTopo } from '~@/core/ao_topo'
import { iniciarShell } from '~@/core/shell'
import { abrirElemento, iniciarGatilhos } from '~@/core/triggers'
import { toastsDasMensagens } from '~@/overlays/mensagens'
import { useAuthStore } from '~@/stores/AuthStore'
import { useGlobalStore } from '~@/stores/GlobalStore'
import EventBus from '~@/utils/EventBus'

// Boot do v8: um app Vue e um Pinia por página (V8-ARQ-030). Chamar de novo devolve o mesmo.

export const ID_DO_APP = 'cmj-v8-app'
const ID_DO_MENU = 'v8-menu-principal'
const ID_DO_MENU_LATERAL = 'v8-menu-lateral'

let inicio = null

// Em tela estreita o menu do servidor abre como drawer, pela mesma pilha: a barra da sidebar abre o
// menu da seção, com o título dela, e o botão do menu, o principal (V8-SHELL-032 e 034).
export function abrirMenuEstreito(botao) {
  const daSidebar = botao?.getAttribute?.('data-v8-acao') === 'sidebar'
  const titulo = daSidebar ? botao.textContent.trim() || 'Menu da seção' : 'Menu'
  abrirElemento(
    daSidebar ? ID_DO_MENU_LATERAL : ID_DO_MENU,
    { side: 'left', size: 'sm', title: titulo },
    botao
  )
}

async function montar() {
  const alvo = document.getElementById(ID_DO_APP)
  if (!alvo) {
    return null
  }
  const global = useGlobalStore(pinia)
  global.carregar()
  useAuthStore(pinia).hidratar()

  const router = await criarRouter(global)
  const app = createApp(App)
  // EventBus para comunicação entre componentes, como no v6.
  app.provide('EventBus', EventBus)
  app.config.globalProperties.$EventBus = EventBus
  app.use(pinia).use(router)
  app.mount(alvo)
  await router.isReady()

  iniciarShell({ abrirMenuEstreito })
  iniciarAcessibilidade()
  iniciarRolagemFina()
  iniciarBotaoAoTopo()
  iniciarGatilhos()
  toastsDasMensagens()
  return app
}

export function iniciar() {
  if (!inicio) {
    inicio = montar()
  }
  return inicio
}
