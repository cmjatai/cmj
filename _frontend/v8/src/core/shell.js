import { gravarCookieV8 } from '~@/core/cookies'

// Comportamentos do shell que o Django renderiza (docs/specs/v8/shell.md).
//
// O HTML já chega pronto: `<html data-tema>`, `data-modo` e `data-sidebar` vêm dos cookies, e os botões
// trazem `data-v8-acao`. Aqui há um ouvinte de clique e um de teclado no documento: eles trocam os
// atributos, gravam os cookies e fecham os grupos do menu do cabeçalho e o menu do usuário, sem
// recarregar a página. Um observador acompanha a faixa da marca e troca `data-v8-topo`.

export const MODOS = ['claro', 'escuro']
export const ESTADOS_SIDEBAR = ['expandida', 'recolhida']

const COOKIE_MODO = 'v8_modo'
const COOKIE_SIDEBAR = 'v8_sidebar'
const SELETOR_ACAO = '[data-v8-acao]'
const SELETOR_MODO = '[data-v8-acao="modo"]'
const SELETOR_SIDEBAR = '[data-v8-acao="sidebar"]'
const SELETOR_MENU_DO_CABECALHO = '.v8-topbar .v8-menu'
// Os grupos do menu do cabeçalho, o menu do usuário, o painel da barra de acessibilidade e o de Acesso
// à Informação da faixa fecham do mesmo jeito (V8-SHELL-035 e 025; docs/specs/cms/acesso-informacao.md,
// CMS-AIN-041; docs/specs/v8/barra-acessibilidade.md, V8-ACE-009).
const SELETOR_GRUPO_ABERTO = [
  '.v8-topbar .v8-menu details[open]',
  '.v8-servico .v8-usuario-menu[open]',
  '.v8-servico .v8-acess-grupo[open]',
  '.v8-faixa .v8-acesso-painel[open]'
].join(', ')
const SELETOR_GRUPO_DA_SIDEBAR = '.v8-sidebar .v8-menu summary'
const SELETOR_GRUPO_ABERTO_DA_SIDEBAR = '.v8-sidebar .v8-menu details[open]'
const SELETOR_COM_DICA = '.v8-sidebar .v8-menu-link, .v8-sidebar .v8-sidebar-titulo'
const CONSULTA_ESCURO = '(prefers-color-scheme: dark)'
const CONSULTA_TELA_LARGA = '(min-width: 64rem)'
const TOKEN_BARRA_NAVEGADOR = '--cor-barra-navegador'
const SELETOR_FAIXA = '[data-v8-faixa]'
const ATRIBUTO_TOPO = 'data-v8-topo'

function marcar(seletor, atributo, valor) {
  document.querySelectorAll(seletor).forEach(botao => {
    botao.setAttribute(atributo, valor ? 'true' : 'false')
  })
}

// Modo em vigor: o do atributo ou, sem atributo válido, o do sistema (V8-SHELL-040).
export function modoEmVigor() {
  const atributo = document.documentElement.getAttribute('data-modo')
  if (MODOS.includes(atributo)) {
    return atributo
  }
  return window.matchMedia(CONSULTA_ESCURO).matches ? 'escuro' : 'claro'
}

function atualizarCorDaBarra() {
  const cor = window
    .getComputedStyle(document.documentElement)
    .getPropertyValue(TOKEN_BARRA_NAVEGADOR)
    .trim()
  if (!cor) {
    return
  }
  document.querySelectorAll('meta[name="theme-color"]').forEach(meta => {
    meta.setAttribute('content', cor)
  })
}

// Só `claro` e `escuro` chegam ao atributo e ao cookie (V8-SHELL-052).
export function aplicarModo(modo) {
  if (!MODOS.includes(modo)) {
    return false
  }
  document.documentElement.setAttribute('data-modo', modo)
  gravarCookieV8(COOKIE_MODO, modo)
  marcar(SELETOR_MODO, 'aria-pressed', modo === 'escuro')
  atualizarCorDaBarra()
  return true
}

export function sidebarEmVigor() {
  const atributo = document.documentElement.getAttribute('data-sidebar')
  return ESTADOS_SIDEBAR.includes(atributo) ? atributo : 'expandida'
}

// Só `expandida` e `recolhida` chegam ao atributo e ao cookie (V8-SHELL-052).
export function aplicarSidebar(estado) {
  if (!ESTADOS_SIDEBAR.includes(estado)) {
    return false
  }
  document.documentElement.setAttribute('data-sidebar', estado)
  gravarCookieV8(COOKIE_SIDEBAR, estado)
  marcar(SELETOR_SIDEBAR, 'aria-expanded', estado === 'expandida')
  marcarDicas(estado)
  if (estado === 'recolhida') {
    fecharGruposDaSidebar()
  }
  return true
}

// Recolhida, a sidebar só mostra ícones: os grupos dela ficam fechados, porque os filhos, sem
// ícone, não apareceriam (V8-SHELL-036).
function fecharGruposDaSidebar() {
  document.querySelectorAll(SELETOR_GRUPO_ABERTO_DA_SIDEBAR).forEach(grupo => {
    grupo.removeAttribute('open')
  })
}

// Recolhida, a sidebar mostra só os ícones: o nome de cada item vira a dica ao passar o mouse.
// Expandida, o nome está à vista e a dica sai (V8-SHELL-036).
function marcarDicas(estado) {
  document.querySelectorAll(SELETOR_COM_DICA).forEach(elemento => {
    const rotulo = elemento.querySelector('.v8-menu-rotulo')?.textContent.trim()
    if (estado === 'recolhida' && rotulo) {
      elemento.setAttribute('title', rotulo)
    } else {
      elemento.removeAttribute('title')
    }
  })
}

// Com a sidebar recolhida, em tela larga, abrir um grupo dela expande a sidebar e abre o grupo, em
// vez de abrir filhos que, sem ícone, não apareceriam (V8-SHELL-036).
function expandirPeloGrupo(event) {
  const rotulo = event.target?.closest?.(SELETOR_GRUPO_DA_SIDEBAR)
  if (
    !rotulo ||
    sidebarEmVigor() !== 'recolhida' ||
    !window.matchMedia(CONSULTA_TELA_LARGA).matches
  ) {
    return false
  }
  event.preventDefault()
  aplicarSidebar('expandida')
  rotulo.parentElement.open = true
  return true
}

function alternarModo() {
  aplicarModo(modoEmVigor() === 'escuro' ? 'claro' : 'escuro')
}

function alternarSidebar(botao, abrirMenuEstreito) {
  if (window.matchMedia(CONSULTA_TELA_LARGA).matches) {
    aplicarSidebar(sidebarEmVigor() === 'expandida' ? 'recolhida' : 'expandida')
    return
  }
  // Em tela estreita o menu abre como drawer e o cookie não muda (V8-SHELL-032).
  if (typeof abrirMenuEstreito === 'function') {
    abrirMenuEstreito(botao)
  }
}

// Fecha os grupos abertos do menu do cabeçalho e o menu do usuário, menos o que contém `exceto`
// (V8-SHELL-035 e V8-SHELL-025).
function fecharGruposDoCabecalho(exceto = null) {
  document.querySelectorAll(SELETOR_GRUPO_ABERTO).forEach(grupo => {
    if (!exceto || !grupo.contains(exceto)) {
      grupo.removeAttribute('open')
    }
  })
}

// O servidor abre o grupo do item ativo, que é o certo para a sidebar. No cabeçalho, em tela
// larga, ele começa fechado. O atributo avisa o CSS de que o menu já foi assumido (V8-SHELL-035).
function prepararMenuDoCabecalho() {
  const telaLarga = window.matchMedia(CONSULTA_TELA_LARGA).matches
  document.querySelectorAll(SELETOR_MENU_DO_CABECALHO).forEach(menu => {
    if (telaLarga) {
      menu.querySelectorAll('details[open]').forEach(grupo => grupo.removeAttribute('open'))
    }
    menu.setAttribute('data-v8-pronto', '')
  })
}

// Enquanto a faixa da marca está à vista, o topo é a faixa; quando ela sai da tela, a topbar, que
// fica presa, ganha a marca compacta. Sem faixa, ou sem o observador, a marca compacta fica à vista
// desde o início (V8-SHELL-061). Devolve a função que para de observar.
export function observarFaixa() {
  const html = document.documentElement
  const faixa = document.querySelector(SELETOR_FAIXA)
  const Observador = window.IntersectionObserver
  if (!faixa || typeof Observador !== 'function') {
    html.setAttribute(ATRIBUTO_TOPO, 'compacto')
    return () => {}
  }
  const observador = new Observador(registros => {
    const registro = registros[registros.length - 1]
    html.setAttribute(ATRIBUTO_TOPO, registro.isIntersecting ? 'faixa' : 'compacto')
  })
  observador.observe(faixa)
  return () => observador.disconnect()
}

// Instala os ouvintes do shell, um de clique e um de teclado, e devolve a função que os remove.
export function iniciarShell({ abrirMenuEstreito } = {}) {
  function aoClicar(event) {
    if (expandirPeloGrupo(event)) {
      return
    }
    fecharGruposDoCabecalho(event.target)
    const botao = event.target?.closest?.(SELETOR_ACAO)
    if (!botao) {
      return
    }
    const acao = botao.getAttribute('data-v8-acao')
    if (acao === 'modo') {
      event.preventDefault()
      alternarModo()
    } else if (acao === 'sidebar') {
      event.preventDefault()
      alternarSidebar(botao, abrirMenuEstreito)
    } else if (acao === 'menu') {
      // Layouts com o menu no cabeçalho: o botão só existe em tela estreita (V8-SHELL-034).
      event.preventDefault()
      if (typeof abrirMenuEstreito === 'function') {
        abrirMenuEstreito(botao)
      }
    }
  }

  function aoTeclar(event) {
    if (event.key !== 'Escape') {
      return
    }
    const abertos = [...document.querySelectorAll(SELETOR_GRUPO_ABERTO)]
    if (!abertos.length) {
      return
    }
    const comFoco = abertos.find(grupo => grupo.contains(document.activeElement))
    fecharGruposDoCabecalho()
    comFoco?.querySelector('summary')?.focus()
  }

  document.addEventListener('click', aoClicar)
  document.addEventListener('keydown', aoTeclar)
  prepararMenuDoCabecalho()
  const pararFaixa = observarFaixa()

  // O servidor só conhece o cookie: sem ele, quem sabe o modo em vigor é o navegador.
  marcar(SELETOR_MODO, 'aria-pressed', modoEmVigor() === 'escuro')
  marcarDicas(sidebarEmVigor())
  // O servidor abre o grupo do item ativo; com a página recolhida em tela larga, ele começa fechado.
  if (sidebarEmVigor() === 'recolhida' && window.matchMedia(CONSULTA_TELA_LARGA).matches) {
    fecharGruposDaSidebar()
  }
  // O HTML traz a cor do oficial; o tema e o modo em vigor podem ter outra (V8-TEMA-025).
  atualizarCorDaBarra()

  return () => {
    document.removeEventListener('click', aoClicar)
    document.removeEventListener('keydown', aoTeclar)
    pararFaixa()
  }
}

export default { iniciarShell, observarFaixa, modoEmVigor, aplicarModo, sidebarEmVigor, aplicarSidebar }
