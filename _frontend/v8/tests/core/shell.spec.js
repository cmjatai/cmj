import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  ESTADOS_SIDEBAR,
  MODOS,
  aplicarSidebar,
  aplicarModo,
  iniciarShell,
  modoEmVigor,
  observarFaixa
} from '~@/core/shell'

const html = document.documentElement
const SUFIXO_COOKIE = '; Path=/; Max-Age=31536000; SameSite=Lax'

let parar = null
let gravacao = null

// Substitui o matchMedia do teste: largura da tela e modo do sistema.
function ambiente({ telaLarga = true, sistemaEscuro = false } = {}) {
  const respostas = {
    '(min-width: 64rem)': telaLarga,
    '(prefers-color-scheme: dark)': sistemaEscuro
  }
  vi.spyOn(window, 'matchMedia').mockImplementation(consulta => ({
    matches: respostas[consulta] ?? false,
    media: consulta,
    addEventListener: () => {},
    removeEventListener: () => {}
  }))
}

// O shell como o Django o renderiza: dois botões de cada ação, um deles com conteúdo interno.
function montarShell({ modo = null, sidebar = null, ariaModo = 'false', ariaSidebar = 'true' } = {}) {
  if (modo !== null) html.setAttribute('data-modo', modo)
  if (sidebar !== null) html.setAttribute('data-sidebar', sidebar)
  document.body.innerHTML = `
    <header>
      <button id="sidebar-1" type="button" data-v8-acao="sidebar" aria-expanded="${ariaSidebar}">
        <span id="sidebar-icone">menu</span>
      </button>
      <button id="modo-1" type="button" data-v8-acao="modo" aria-pressed="${ariaModo}">
        <span id="modo-icone">modo</span>
      </button>
    </header>
    <footer>
      <button id="sidebar-2" type="button" data-v8-acao="sidebar" aria-expanded="${ariaSidebar}">menu</button>
      <button id="modo-2" type="button" data-v8-acao="modo" aria-pressed="${ariaModo}">modo</button>
      <button id="outra" type="button" data-v8-acao="outra">outra</button>
      <button id="comum" type="button">comum</button>
    </footer>`
}

// O cabeçalho dos layouts com menu horizontal, como o Django o renderiza: botão do menu, dois
// grupos em <details> e, fora dele, uma sidebar com um grupo aberto. O tabindex existe só porque o
// DOM simulado não trata <summary> como focável.
function montarCabecalho({ aberto = true } = {}) {
  html.removeAttribute('data-modo')
  html.removeAttribute('data-sidebar')
  document.body.innerHTML = `
    <header class="v8-topbar">
      <button id="botao-menu" type="button" data-v8-acao="menu">
        <span id="botao-menu-icone">menu</span>
      </button>
      <nav id="v8-menu-principal" class="v8-menu">
        <ul>
          <li>
            <details id="grupo-1" class="v8-menu-grupo"${aberto ? ' open' : ''}>
              <summary id="rotulo-1" tabindex="0">Grupo 1</summary>
              <ul><li><button id="dentro-1" type="button">Filho 1</button></li></ul>
            </details>
          </li>
          <li>
            <details id="grupo-2" class="v8-menu-grupo">
              <summary id="rotulo-2" tabindex="0">Grupo 2</summary>
              <ul><li><button id="dentro-2" type="button">Filho 2</button></li></ul>
            </details>
          </li>
        </ul>
      </nav>
    </header>
    <aside class="v8-sidebar">
      <nav class="v8-menu"><details id="grupo-lateral" open><summary>Lateral</summary></details></nav>
    </aside>
    <main><p id="fora">fora</p></main>`
}

// A barra de serviço com o painel dos atalhos e o menu do usuário, como o Django a renderiza, acima de um
// grupo do menu.
function montarMenuDoUsuario() {
  html.removeAttribute('data-modo')
  html.removeAttribute('data-sidebar')
  document.body.innerHTML = `
    <div class="v8-servico">
      <nav class="v8-acess">
        <details id="atalhos" class="v8-acess-grupo">
          <summary id="gatilho-atalhos" tabindex="0">Acessibilidade</summary>
          <a id="atalho" href="#mapa">Mapa do site</a>
        </details>
      </nav>
      <div class="v8-usuario">
        <details id="usuario" class="v8-usuario-menu">
          <summary id="gatilho-usuario" tabindex="0">Sofia</summary>
          <div class="v8-usuario-painel">
            <p id="nome-completo">Sofia Super</p>
            <ul class="v8-usuario-opcoes">
              <li>
                <details id="submenu" class="v8-usuario-grupo">
                  <summary id="rotulo-submenu" class="v8-usuario-opcao" tabindex="0">Design system</summary>
                  <ul class="v8-usuario-subopcoes"><li><button id="dentro-submenu" type="button">Vitrine</button></li></ul>
                </details>
              </li>
              <li><button id="sair" type="button">Sair</button></li>
            </ul>
          </div>
        </details>
      </div>
    </div>
    <header class="v8-topbar">
      <nav class="v8-menu">
        <ul><li>
          <details id="grupo-1" class="v8-menu-grupo">
            <summary id="rotulo-1" tabindex="0">Grupo 1</summary>
            <ul><li><button id="dentro-1" type="button">Filho 1</button></li></ul>
          </details>
        </li></ul>
      </nav>
    </header>
    <main><p id="fora">fora</p></main>`
}

// A faixa da marca com o painel de Acesso à Informação, acima da topbar com um grupo do menu e o
// menu do usuário (docs/specs/cms/acesso-informacao.md, CMS-AIN-041).
function montarPainelDeAcesso() {
  montarMenuDoUsuario()
  document.body.insertAdjacentHTML('afterbegin', `
    <div class="v8-faixa">
      <a href="/">Câmara</a>
      <div class="v8-acesso">
        <details id="acesso" class="v8-acesso-painel">
          <summary id="gatilho-acesso" tabindex="0">Acesso à Informação</summary>
          <nav class="v8-acesso-conteudo" aria-label="Acesso à Informação">
            <p id="categoria-acesso">Despesas</p>
            <ul><li><a id="item-acesso" href="#diarias">Diárias</a></li></ul>
          </nav>
        </details>
      </div>
    </div>`)
}

// A sidebar do app_sidebar como o Django a renderiza: a primeira linha e um grupo com ícone, cujo
// filho não tem ícone, mais um link com ícone.
function montarSidebar({ sidebar = 'recolhida' } = {}) {
  html.removeAttribute('data-modo')
  html.setAttribute('data-sidebar', sidebar)
  document.body.innerHTML = `
    <aside id="v8-sidebar" class="v8-sidebar">
      <button id="titulo" type="button" class="v8-sidebar-titulo" data-v8-acao="sidebar"
        aria-expanded="${sidebar === 'expandida'}"><span class="v8-menu-rotulo">Administração</span></button>
      <nav id="v8-menu-lateral" class="v8-menu">
        <ul>
          <li><a id="link" class="v8-menu-link" href="/x"><svg></svg><span class="v8-menu-rotulo">Início</span></a></li>
          <li>
            <details id="grupo-sidebar" class="v8-menu-grupo">
              <summary id="rotulo-sidebar" class="v8-menu-link"><svg id="icone-grupo"></svg><span class="v8-menu-rotulo">Endereços</span></summary>
              <ul><li><a class="v8-menu-link" href="/y"><span class="v8-menu-rotulo">CEP's</span></a></li></ul>
            </details>
          </li>
        </ul>
      </nav>
    </aside>
    <main><p id="fora">fora</p></main>`
}

function grupo(id) {
  return document.getElementById(id)
}

function teclar(tecla) {
  document.dispatchEvent(new KeyboardEvent('keydown', { key: tecla, bubbles: true }))
}

function iniciar(opcoes) {
  parar = iniciarShell(opcoes)
  return parar
}

function clicar(id) {
  document.getElementById(id).click()
}

function atributos(seletor, atributo) {
  return [...document.querySelectorAll(seletor)].map(el => el.getAttribute(atributo))
}

// As preferências gravadas, sem a escrita que apaga a versão antiga, de Path=/v8/ (V8-ARQ-004).
function cookiesGravados() {
  return gravacao.mock.calls
    .map(chamada => chamada[0])
    .filter(cookie => !cookie.includes('Max-Age=0'))
}

function limparCookiesV8() {
  window.history.replaceState({}, '', '/v8/')
  document.cookie.split(';').forEach(c => {
    const nome = c.split('=')[0].trim()
    if (nome) {
      document.cookie = `${nome}=; Max-Age=0; Path=/v8/`
      document.cookie = `${nome}=; Max-Age=0; Path=/`
    }
  })
  window.history.replaceState({}, '', '/')
}

describe('shell', () => {
  beforeEach(() => {
    gravacao = vi.spyOn(document, 'cookie', 'set')
  })

  afterEach(() => {
    parar?.()
    parar = null
    document.head.querySelectorAll('meta[name="theme-color"], style').forEach(el => el.remove())
    limparCookiesV8()
  })

  describe('sidebar', () => {
    it('V8-SHELL-031: em tela larga o botão alterna o atributo, o cookie e o aria-expanded', () => {
      ambiente({ telaLarga: true })
      montarShell({ sidebar: 'expandida' })
      const abrirMenuEstreito = vi.fn()
      iniciar({ abrirMenuEstreito })

      clicar('sidebar-1')

      expect(html.getAttribute('data-sidebar')).toBe('recolhida')
      expect(cookiesGravados()).toEqual([`v8_sidebar=recolhida${SUFIXO_COOKIE}`])
      expect(atributos('[data-v8-acao="sidebar"]', 'aria-expanded')).toEqual(['false', 'false'])

      clicar('sidebar-2')

      expect(html.getAttribute('data-sidebar')).toBe('expandida')
      expect(cookiesGravados()).toEqual([
        `v8_sidebar=recolhida${SUFIXO_COOKIE}`,
        `v8_sidebar=expandida${SUFIXO_COOKIE}`
      ])
      expect(atributos('[data-v8-acao="sidebar"]', 'aria-expanded')).toEqual(['true', 'true'])
      expect(abrirMenuEstreito).not.toHaveBeenCalled()
    })

    it('V8-SHELL-031: sem data-sidebar vale expandida, e o clique recolhe', () => {
      ambiente({ telaLarga: true })
      montarShell()
      iniciar()

      clicar('sidebar-1')

      expect(html.getAttribute('data-sidebar')).toBe('recolhida')
      expect(cookiesGravados()).toEqual([`v8_sidebar=recolhida${SUFIXO_COOKIE}`])
    })

    it('V8-SHELL-031: o clique no conteúdo do botão vale como clique no botão', () => {
      ambiente({ telaLarga: true })
      montarShell({ sidebar: 'recolhida', ariaSidebar: 'false' })
      iniciar()

      clicar('sidebar-icone')

      expect(html.getAttribute('data-sidebar')).toBe('expandida')
      expect(atributos('[data-v8-acao="sidebar"]', 'aria-expanded')).toEqual(['true', 'true'])
    })

    it('V8-SHELL-031: o cookie gravado é lido de volta sob /v8/', async () => {
      const { lerCookie } = await import('~@/core/cookies')
      ambiente({ telaLarga: true })
      montarShell({ sidebar: 'expandida' })
      window.history.replaceState({}, '', '/v8/')
      iniciar()

      clicar('sidebar-1')

      expect(lerCookie('v8_sidebar')).toBe('recolhida')
    })

    it('V8-SHELL-032: em tela estreita o botão abre o menu e não altera cookie nem atributo', () => {
      ambiente({ telaLarga: false })
      montarShell({ sidebar: 'expandida' })
      const abrirMenuEstreito = vi.fn()
      iniciar({ abrirMenuEstreito })

      clicar('sidebar-icone')

      expect(abrirMenuEstreito).toHaveBeenCalledTimes(1)
      expect(abrirMenuEstreito).toHaveBeenCalledWith(document.getElementById('sidebar-1'))
      expect(cookiesGravados()).toEqual([])
      expect(html.getAttribute('data-sidebar')).toBe('expandida')
      expect(atributos('[data-v8-acao="sidebar"]', 'aria-expanded')).toEqual(['true', 'true'])
    })

    it('V8-SHELL-032: em tela estreita, sem abrirMenuEstreito, o clique não faz nada', () => {
      ambiente({ telaLarga: false })
      montarShell({ sidebar: 'recolhida', ariaSidebar: 'false' })
      iniciar()

      expect(() => clicar('sidebar-1')).not.toThrow()

      expect(cookiesGravados()).toEqual([])
      expect(html.getAttribute('data-sidebar')).toBe('recolhida')
    })
  })

  describe('menu do cabeçalho', () => {
    it('V8-SHELL-034: o botão do menu abre o menu como drawer e não grava cookie nem atributo', () => {
      ambiente({ telaLarga: false })
      montarCabecalho()
      const abrirMenuEstreito = vi.fn()
      iniciar({ abrirMenuEstreito })

      clicar('botao-menu-icone')

      expect(abrirMenuEstreito).toHaveBeenCalledTimes(1)
      expect(abrirMenuEstreito).toHaveBeenCalledWith(document.getElementById('botao-menu'))
      expect(cookiesGravados()).toEqual([])
      expect(html.hasAttribute('data-sidebar')).toBe(false)
    })

    it('V8-SHELL-034: sem abrirMenuEstreito o clique no botão do menu não faz nada', () => {
      ambiente({ telaLarga: false })
      montarCabecalho()
      iniciar()

      expect(() => clicar('botao-menu')).not.toThrow()

      expect(cookiesGravados()).toEqual([])
      expect(html.hasAttribute('data-sidebar')).toBe(false)
    })

    it('V8-SHELL-035: em tela larga o grupo que o servidor abriu começa fechado, só no cabeçalho', () => {
      ambiente({ telaLarga: true })
      montarCabecalho({ aberto: true })

      iniciar()

      expect(grupo('grupo-1').open).toBe(false)
      expect(grupo('grupo-lateral').open).toBe(true)
      expect(document.getElementById('v8-menu-principal').hasAttribute('data-v8-pronto')).toBe(true)
      expect(document.querySelector('.v8-sidebar .v8-menu').hasAttribute('data-v8-pronto')).toBe(false)
    })

    it('V8-SHELL-035: em tela estreita o grupo continua aberto, para o menu no drawer', () => {
      ambiente({ telaLarga: false })
      montarCabecalho({ aberto: true })

      iniciar()

      expect(grupo('grupo-1').open).toBe(true)
      expect(document.getElementById('v8-menu-principal').hasAttribute('data-v8-pronto')).toBe(true)
    })

    it('V8-SHELL-035: clique dentro do grupo o mantém aberto, e clique fora o fecha', () => {
      ambiente({ telaLarga: true })
      montarCabecalho()
      iniciar()
      grupo('grupo-1').open = true

      clicar('dentro-1')
      expect(grupo('grupo-1').open).toBe(true)

      clicar('fora')
      expect(grupo('grupo-1').open).toBe(false)
      // A sidebar não é do cabeçalho: os grupos dela não fecham.
      expect(grupo('grupo-lateral').open).toBe(true)
    })

    it('V8-SHELL-035: clicar em outro grupo fecha o que estava aberto', () => {
      ambiente({ telaLarga: true })
      montarCabecalho()
      iniciar()
      grupo('grupo-1').open = true

      clicar('dentro-2')

      expect(grupo('grupo-1').open).toBe(false)
    })

    it('V8-SHELL-035: ESC fecha o grupo aberto e devolve o foco ao rótulo dele', () => {
      ambiente({ telaLarga: true })
      montarCabecalho()
      iniciar()
      grupo('grupo-1').open = true
      document.getElementById('dentro-1').focus()

      teclar('Enter')
      expect(grupo('grupo-1').open).toBe(true)

      teclar('Escape')
      expect(grupo('grupo-1').open).toBe(false)
      expect(document.activeElement).toBe(document.getElementById('rotulo-1'))
      expect(grupo('grupo-lateral').open).toBe(true)
    })

    it('V8-SHELL-035: ESC sem grupo aberto não mexe no foco', () => {
      ambiente({ telaLarga: true })
      montarCabecalho({ aberto: false })
      iniciar()
      document.getElementById('botao-menu').focus()

      teclar('Escape')

      expect(document.activeElement).toBe(document.getElementById('botao-menu'))
      expect(grupo('grupo-lateral').open).toBe(true)
    })
  })

  describe('sidebar recolhida', () => {
    it('V8-SHELL-036: em tela larga, clicar num grupo expande a sidebar e abre o grupo', () => {
      ambiente({ telaLarga: true })
      montarSidebar()
      iniciar()

      // O clique no ícone do grupo vale como clique no rótulo.
      document
        .getElementById('icone-grupo')
        .dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))

      expect(html.getAttribute('data-sidebar')).toBe('expandida')
      expect(cookiesGravados()).toEqual([`v8_sidebar=expandida${SUFIXO_COOKIE}`])
      expect(grupo('grupo-sidebar').open).toBe(true)
      expect(document.getElementById('titulo').getAttribute('aria-expanded')).toBe('true')
    })

    it('V8-SHELL-036: com a sidebar expandida ou em tela estreita, o grupo não mexe na sidebar', () => {
      ambiente({ telaLarga: true })
      montarSidebar({ sidebar: 'expandida' })
      iniciar()
      clicar('rotulo-sidebar')
      expect(html.getAttribute('data-sidebar')).toBe('expandida')
      expect(cookiesGravados()).toEqual([])
      parar()

      ambiente({ telaLarga: false })
      montarSidebar()
      parar = iniciar()
      clicar('rotulo-sidebar')
      expect(html.getAttribute('data-sidebar')).toBe('recolhida')
      expect(cookiesGravados()).toEqual([])
    })

    it('V8-SHELL-036: recolher a sidebar fecha o grupo que estiver aberto nela', () => {
      ambiente({ telaLarga: true })
      montarSidebar({ sidebar: 'expandida' })
      iniciar()
      grupo('grupo-sidebar').open = true

      clicar('titulo')

      expect(html.getAttribute('data-sidebar')).toBe('recolhida')
      expect(grupo('grupo-sidebar').open).toBe(false)

      // Expandir de novo não reabre nada.
      clicar('titulo')
      expect(html.getAttribute('data-sidebar')).toBe('expandida')
      expect(grupo('grupo-sidebar').open).toBe(false)
    })

    it('V8-SHELL-036: a página que chega recolhida em tela larga começa com os grupos fechados', () => {
      ambiente({ telaLarga: true })
      montarSidebar()
      grupo('grupo-sidebar').open = true
      iniciar()
      expect(grupo('grupo-sidebar').open).toBe(false)
      parar()

      // Em tela estreita o menu da seção abre no drawer: o grupo do item ativo fica aberto.
      ambiente({ telaLarga: false })
      montarSidebar()
      grupo('grupo-sidebar').open = true
      parar = iniciar()
      expect(grupo('grupo-sidebar').open).toBe(true)
    })

    it('V8-SHELL-036: recolhida, cada item da sidebar tem o nome como dica; expandida, não', () => {
      ambiente({ telaLarga: true })
      montarSidebar()
      iniciar()
      expect(document.getElementById('link').getAttribute('title')).toBe('Início')
      expect(document.getElementById('rotulo-sidebar').getAttribute('title')).toBe('Endereços')
      expect(document.getElementById('titulo').getAttribute('title')).toBe('Administração')

      aplicarSidebar('expandida')
      expect(document.getElementById('link').hasAttribute('title')).toBe(false)
      expect(document.getElementById('titulo').hasAttribute('title')).toBe(false)

      aplicarSidebar('recolhida')
      expect(document.getElementById('link').getAttribute('title')).toBe('Início')
    })
  })

  describe('menu do usuário', () => {
    it('V8-SHELL-025: clique dentro do menu o mantém aberto, e clique fora o fecha', () => {
      ambiente({ telaLarga: true })
      montarMenuDoUsuario()
      iniciar()
      grupo('usuario').open = true

      clicar('nome-completo')
      expect(grupo('usuario').open).toBe(true)

      clicar('fora')
      expect(grupo('usuario').open).toBe(false)
    })

    it('V8-SHELL-025: abrir um grupo do menu do cabeçalho fecha o menu do usuário, e vice-versa', () => {
      ambiente({ telaLarga: true })
      montarMenuDoUsuario()
      iniciar()
      grupo('usuario').open = true

      clicar('dentro-1')
      expect(grupo('usuario').open).toBe(false)

      grupo('grupo-1').open = true
      clicar('sair')
      expect(grupo('grupo-1').open).toBe(false)
    })

    it('V8-SHELL-025: ESC fecha o menu do usuário e devolve o foco ao gatilho', () => {
      ambiente({ telaLarga: true })
      montarMenuDoUsuario()
      iniciar()
      grupo('usuario').open = true
      document.getElementById('sair').focus()

      teclar('Escape')

      expect(grupo('usuario').open).toBe(false)
      expect(document.activeElement).toBe(document.getElementById('gatilho-usuario'))
    })

    it('V8-ACE-009: o painel dos atalhos fecha como o menu do usuário, e um fecha o outro', () => {
      ambiente({ telaLarga: true })
      montarMenuDoUsuario()
      iniciar()
      grupo('atalhos').open = true
      grupo('usuario').open = true
      clicar('gatilho-usuario')
      expect(grupo('atalhos').open).toBe(false)

      grupo('atalhos').open = true
      clicar('fora')
      expect(grupo('atalhos').open).toBe(false)

      grupo('atalhos').open = true
      document.getElementById('gatilho-atalhos').focus()
      teclar('Escape')
      expect(grupo('atalhos').open).toBe(false)
      expect(document.activeElement).toBe(document.getElementById('gatilho-atalhos'))
    })

    it('V8-SHELL-025: o submenu abre dentro do menu do usuário, sem fechá-lo', () => {
      ambiente({ telaLarga: true })
      montarMenuDoUsuario()
      iniciar()
      grupo('usuario').open = true

      // O clique no rótulo abre o submenu, como todo <details>, e o menu continua aberto.
      clicar('rotulo-submenu')
      expect(grupo('submenu').open).toBe(true)
      clicar('dentro-submenu')
      expect(grupo('usuario').open).toBe(true)
      expect(grupo('submenu').open).toBe(true)

      // ESC dentro do submenu fecha o menu do usuário e devolve o foco ao gatilho dele.
      document.getElementById('dentro-submenu').focus()
      teclar('Escape')
      expect(grupo('usuario').open).toBe(false)
      expect(document.activeElement).toBe(document.getElementById('gatilho-usuario'))
    })

    it('V8-SHELL-025: em tela estreita o menu do usuário fecha do mesmo jeito', () => {
      ambiente({ telaLarga: false })
      montarMenuDoUsuario()
      iniciar()
      grupo('usuario').open = true

      clicar('fora')

      expect(grupo('usuario').open).toBe(false)
    })
  })

  describe('painel de Acesso à Informação', () => {
    it('CMS-AIN-041: clique dentro do painel o mantém aberto, e clique fora o fecha', () => {
      ambiente({ telaLarga: true })
      montarPainelDeAcesso()
      iniciar()
      grupo('acesso').open = true

      clicar('categoria-acesso')
      expect(grupo('acesso').open).toBe(true)

      clicar('fora')
      expect(grupo('acesso').open).toBe(false)
    })

    it('CMS-AIN-041: abrir um grupo do menu ou o menu do usuário fecha o painel, e abrir o painel fecha os grupos', () => {
      ambiente({ telaLarga: true })
      montarPainelDeAcesso()
      iniciar()
      grupo('acesso').open = true
      clicar('dentro-1')
      expect(grupo('acesso').open).toBe(false)

      grupo('acesso').open = true
      clicar('nome-completo')
      expect(grupo('acesso').open).toBe(false)

      grupo('grupo-1').open = true
      grupo('usuario').open = true
      clicar('gatilho-acesso')
      expect([grupo('grupo-1').open, grupo('usuario').open]).toEqual([false, false])
    })

    it('CMS-AIN-041: ESC fecha o painel e devolve o foco ao botão, em tela larga e estreita', () => {
      for (const telaLarga of [true, false]) {
        ambiente({ telaLarga })
        montarPainelDeAcesso()
        iniciar()
        grupo('acesso').open = true
        document.getElementById('item-acesso').focus()

        teclar('Escape')

        expect(grupo('acesso').open).toBe(false)
        expect(document.activeElement).toBe(document.getElementById('gatilho-acesso'))
        parar()
        parar = null
      }
    })
  })

  describe('modo', () => {
    it('V8-SHELL-041: o botão alterna o modo, grava o cookie e informa o estado por aria-pressed', () => {
      ambiente()
      montarShell({ modo: 'claro' })
      iniciar()

      clicar('modo-1')

      expect(html.getAttribute('data-modo')).toBe('escuro')
      expect(cookiesGravados()).toEqual([`v8_modo=escuro${SUFIXO_COOKIE}`])
      expect(atributos('[data-v8-acao="modo"]', 'aria-pressed')).toEqual(['true', 'true'])
      expect(modoEmVigor()).toBe('escuro')

      clicar('modo-icone')

      expect(html.getAttribute('data-modo')).toBe('claro')
      expect(cookiesGravados()).toEqual([
        `v8_modo=escuro${SUFIXO_COOKIE}`,
        `v8_modo=claro${SUFIXO_COOKIE}`
      ])
      expect(atributos('[data-v8-acao="modo"]', 'aria-pressed')).toEqual(['false', 'false'])
    })

    it('V8-SHELL-041: sem data-modo o modo em vigor é o do sistema, e o clique parte dele', () => {
      ambiente({ sistemaEscuro: true })
      montarShell({ ariaModo: 'false' })

      expect(modoEmVigor()).toBe('escuro')

      iniciar()

      // O servidor não sabia do modo do sistema: o boot corrige o aria-pressed sem gravar nada.
      expect(atributos('[data-v8-acao="modo"]', 'aria-pressed')).toEqual(['true', 'true'])
      expect(html.hasAttribute('data-modo')).toBe(false)
      expect(cookiesGravados()).toEqual([])

      clicar('modo-2')

      expect(html.getAttribute('data-modo')).toBe('claro')
      expect(cookiesGravados()).toEqual([`v8_modo=claro${SUFIXO_COOKIE}`])
      expect(atributos('[data-v8-acao="modo"]', 'aria-pressed')).toEqual(['false', 'false'])
    })

    it('V8-SHELL-041: sem data-modo e com o sistema claro, o clique leva ao escuro', () => {
      ambiente({ sistemaEscuro: false })
      montarShell({ ariaModo: 'true' })
      iniciar()

      expect(atributos('[data-v8-acao="modo"]', 'aria-pressed')).toEqual(['false', 'false'])

      clicar('modo-1')

      expect(html.getAttribute('data-modo')).toBe('escuro')
    })

    it('V8-SHELL-041: o meta theme-color recebe o valor de --cor-barra-navegador do modo', () => {
      ambiente()
      const estilo = document.createElement('style')
      estilo.textContent = `
        :root { --cor-barra-navegador: #fafafa; }
        [data-modo="escuro"] { --cor-barra-navegador: #101418; }`
      document.head.appendChild(estilo)
      const meta = document.createElement('meta')
      meta.name = 'theme-color'
      meta.content = '#fafafa'
      document.head.appendChild(meta)
      montarShell({ modo: 'claro' })
      iniciar()

      clicar('modo-1')
      expect(meta.getAttribute('content')).toBe('#101418')

      clicar('modo-1')
      expect(meta.getAttribute('content')).toBe('#fafafa')
    })

    it('V8-TEMA-025: ao iniciar, o meta theme-color recebe a cor da barra do tema em vigor', () => {
      ambiente()
      const estilo = document.createElement('style')
      estilo.textContent = `
        :root { --cor-barra-navegador: #114d81; }
        :root[data-tema="verde"] { --cor-barra-navegador: #0f6b4f; }
        :root[data-tema="verde"][data-modo="escuro"] { --cor-barra-navegador: #13211b; }`
      document.head.appendChild(estilo)
      const meta = document.createElement('meta')
      meta.name = 'theme-color'
      meta.content = '#114d81'
      document.head.appendChild(meta)
      montarShell({ modo: 'claro' })
      html.setAttribute('data-tema', 'verde')

      iniciar()
      expect(meta.getAttribute('content')).toBe('#0f6b4f')

      // Trocar o modo não muda o tema (V8-TEMA-001), e a cor segue os dois.
      clicar('modo-1')
      expect(html.getAttribute('data-tema')).toBe('verde')
      expect(meta.getAttribute('content')).toBe('#13211b')
      html.removeAttribute('data-tema')
      estilo.remove()
      meta.remove()
    })

    it('V8-SHELL-041: sem o token --cor-barra-navegador o meta theme-color não muda', () => {
      ambiente()
      const meta = document.createElement('meta')
      meta.name = 'theme-color'
      meta.content = '#abcdef'
      document.head.appendChild(meta)
      montarShell({ modo: 'claro' })
      iniciar()

      clicar('modo-1')

      expect(html.getAttribute('data-modo')).toBe('escuro')
      expect(meta.getAttribute('content')).toBe('#abcdef')
    })
  })

  describe('ouvinte', () => {
    it('V8-SHELL-031: há um ouvinte de clique e um de teclado, e a função devolvida os remove', () => {
      ambiente({ telaLarga: true })
      montarShell({ modo: 'claro', sidebar: 'expandida' })
      const instalar = vi.spyOn(document, 'addEventListener')
      const retirar = vi.spyOn(document, 'removeEventListener')

      const remover = iniciar()

      expect(instalar.mock.calls.map(chamada => chamada[0])).toEqual(['click', 'keydown'])

      remover()
      expect(retirar.mock.calls.map(chamada => chamada[0])).toEqual(['click', 'keydown'])
      clicar('sidebar-1')
      clicar('modo-1')

      expect(html.getAttribute('data-sidebar')).toBe('expandida')
      expect(html.getAttribute('data-modo')).toBe('claro')
      expect(cookiesGravados()).toEqual([])
    })

    it('V8-SHELL-041: clique fora dos botões ou em ação desconhecida não altera nada', () => {
      ambiente({ telaLarga: true })
      montarShell({ modo: 'claro', sidebar: 'expandida' })
      const abrirMenuEstreito = vi.fn()
      iniciar({ abrirMenuEstreito })

      clicar('outra')
      clicar('comum')
      document.body.click()

      expect(html.getAttribute('data-modo')).toBe('claro')
      expect(html.getAttribute('data-sidebar')).toBe('expandida')
      expect(cookiesGravados()).toEqual([])
      expect(abrirMenuEstreito).not.toHaveBeenCalled()
    })
  })

  describe('valores válidos', () => {
    it.each(['roxo', '', 'ESCURO', 'escuro; Path=/', '<script>', null, undefined, 1])(
      'V8-SHELL-052: aplicarModo recusa valor fora da lista (%s)',
      valor => {
        montarShell({ modo: 'claro' })

        expect(aplicarModo(valor)).toBe(false)

        expect(html.getAttribute('data-modo')).toBe('claro')
        expect(cookiesGravados()).toEqual([])
      }
    )

    it.each(['aberta', '', 'RECOLHIDA', 'recolhida; Path=/', '<script>', null, undefined, 0])(
      'V8-SHELL-052: aplicarSidebar recusa valor fora da lista (%s)',
      valor => {
        montarShell({ sidebar: 'expandida' })

        expect(aplicarSidebar(valor)).toBe(false)

        expect(html.getAttribute('data-sidebar')).toBe('expandida')
        expect(cookiesGravados()).toEqual([])
      }
    )

    it('V8-SHELL-052: atributo inválido no HTML é ignorado e nunca vai para o cookie', () => {
      ambiente({ telaLarga: true, sistemaEscuro: true })
      montarShell({ modo: 'roxo"><script>', sidebar: 'aberta' })
      iniciar()

      // Atributo fora da lista vale como ausente: segue o sistema e o padrão.
      expect(modoEmVigor()).toBe('escuro')
      expect(atributos('[data-v8-acao="modo"]', 'aria-pressed')).toEqual(['true', 'true'])

      clicar('modo-1')
      clicar('sidebar-1')

      expect(html.getAttribute('data-modo')).toBe('claro')
      expect(html.getAttribute('data-sidebar')).toBe('recolhida')
      expect(cookiesGravados()).toEqual([
        `v8_modo=claro${SUFIXO_COOKIE}`,
        `v8_sidebar=recolhida${SUFIXO_COOKIE}`
      ])
    })

    it('V8-SHELL-052: qualquer sequência de cliques só grava valores da lista', () => {
      ambiente({ telaLarga: true })
      montarShell()
      iniciar()

      for (let i = 0; i < 5; i += 1) {
        clicar('modo-1')
        clicar('sidebar-2')
      }

      const gravados = cookiesGravados().map(cookie => cookie.split(';')[0].split('='))
      expect(gravados).toHaveLength(10)
      gravados.forEach(([nome, valor]) => {
        expect(['v8_modo', 'v8_sidebar']).toContain(nome)
        expect(nome === 'v8_modo' ? MODOS : ESTADOS_SIDEBAR).toContain(valor)
      })
      expect(MODOS).toEqual(['claro', 'escuro'])
      expect(ESTADOS_SIDEBAR).toEqual(['expandida', 'recolhida'])
    })
  })

  describe('faixa da marca', () => {
    let observadores = []

    // O IntersectionObserver do teste: guarda o alvo e deixa o teste avisar se a faixa está à vista.
    class ObservadorFalso {
      constructor(aviso) {
        this.aviso = aviso
        this.alvos = []
        this.desligado = false
        observadores.push(this)
      }

      observe(alvo) {
        this.alvos.push(alvo)
      }

      disconnect() {
        this.desligado = true
      }

      avisar(aVista) {
        this.aviso([{ isIntersecting: aVista, target: this.alvos[0] }])
      }
    }

    function montarFaixa() {
      html.removeAttribute('data-v8-topo')
      document.body.innerHTML = `
        <div class="v8-faixa" data-v8-faixa><a class="v8-faixa-marca" href="/v8/">Câmara Municipal de Jataí</a></div>
        <header class="v8-topbar"><a class="v8-topbar-marca" href="/v8/">Câmara de Jataí</a></header>`
    }

    beforeEach(() => {
      observadores = []
      vi.stubGlobal('IntersectionObserver', ObservadorFalso)
    })

    afterEach(() => {
      vi.unstubAllGlobals()
      html.removeAttribute('data-v8-topo')
    })

    it('V8-SHELL-061: com a faixa à vista o topo é a faixa; fora da tela, a marca compacta abre', () => {
      montarFaixa()
      const pararFaixa = observarFaixa()

      expect(observadores).toHaveLength(1)
      expect(observadores[0].alvos).toEqual([document.querySelector('[data-v8-faixa]')])
      observadores[0].avisar(true)
      expect(html.getAttribute('data-v8-topo')).toBe('faixa')
      observadores[0].avisar(false)
      expect(html.getAttribute('data-v8-topo')).toBe('compacto')
      observadores[0].avisar(true)
      expect(html.getAttribute('data-v8-topo')).toBe('faixa')

      pararFaixa()
      expect(observadores[0].desligado).toBe(true)
    })

    it('V8-SHELL-061: sem faixa, ou sem o observador, a marca compacta fica à vista desde o início', () => {
      html.removeAttribute('data-v8-topo')
      document.body.innerHTML = '<header class="v8-topbar"><a class="v8-topbar-marca" href="/v8/">Câmara de Jataí</a></header>'
      observarFaixa()()
      expect(html.getAttribute('data-v8-topo')).toBe('compacto')
      expect(observadores).toHaveLength(0)

      montarFaixa()
      vi.stubGlobal('IntersectionObserver', undefined)
      observarFaixa()()
      expect(html.getAttribute('data-v8-topo')).toBe('compacto')
    })

    it('V8-SHELL-061: o shell observa a faixa e para junto com os ouvintes', () => {
      ambiente({ telaLarga: true })
      montarFaixa()
      iniciar()
      expect(observadores).toHaveLength(1)

      parar()
      parar = null
      expect(observadores[0].desligado).toBe(true)
    })
  })
})
