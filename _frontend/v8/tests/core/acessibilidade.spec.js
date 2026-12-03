import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  FONTES,
  VLIBRAS_SCRIPT,
  alternarVLibras,
  aplicarContraste,
  aplicarFonte,
  carregarVLibras,
  executarAcao,
  fonteEmVigor,
  iniciarAcessibilidade,
  moverFonte,
  teclaDeAtalho
} from '~@/core/acessibilidade'

// Barra de acessibilidade (docs/specs/v8/barra-acessibilidade.md).

const html = document.documentElement
let parar = null
let gravacao = null

// Substitui o matchMedia do teste e devolve como mudar a largura depois, como num
// redimensionamento.
function ambiente({ telaEstreita = false } = {}) {
  const ouvintes = new Set()
  const consultaEstreita = {
    matches: telaEstreita,
    media: '(max-width: 63.999rem)',
    addEventListener: (_evento, ouvinte) => ouvintes.add(ouvinte),
    removeEventListener: (_evento, ouvinte) => ouvintes.delete(ouvinte)
  }
  vi.spyOn(window, 'matchMedia').mockImplementation(consulta =>
    consulta === consultaEstreita.media
      ? consultaEstreita
      : { matches: false, media: consulta, addEventListener: () => {}, removeEventListener: () => {} }
  )
  return {
    redimensionar(estreita) {
      consultaEstreita.matches = estreita
      ouvintes.forEach(ouvinte => ouvinte({ matches: estreita }))
    },
    ouvintes
  }
}

// A barra como o Django a renderiza, mais um campo de texto na página.
function montarBarra(temaBase = 'oficial') {
  document.body.innerHTML = `
    <nav data-v8-acessibilidade>
      <details class="v8-acess-grupo" open>
        <summary>Acessibilidade</summary>
        <a id="conteudo-link" href="#conteudo" data-v8-tecla="1">Ir para o conteúdo</a>
        <a id="mapa" href="#mapa" data-v8-tecla="4">Mapa do site</a>
        <button id="vlibras" type="button" data-v8-acao="vlibras" data-v8-tecla="7" aria-pressed="false">VLibras</button>
        <button id="contraste" type="button" data-v8-acao="contraste" data-v8-tecla="8" data-v8-tema-base="${temaBase}" aria-pressed="false">Alto contraste</button>
        <button id="maior" type="button" data-v8-acao="fonte-maior" data-v8-tecla="6">A+</button>
        <button id="padrao" type="button" data-v8-acao="fonte-padrao">A</button>
        <button id="menor" type="button" data-v8-acao="fonte-menor" data-v8-tecla="5">A-</button>
      </details>
    </nav>
    <main id="conteudo"><input id="campo" type="text"><textarea id="area"></textarea></main>
  `
}

function teclar(code, opcoes = {}, alvo = document.body) {
  const evento = new KeyboardEvent('keydown', { code, bubbles: true, cancelable: true, ...opcoes })
  alvo.dispatchEvent(evento)
  return evento
}

function cookies() {
  return gravacao.mock.calls.map(([valor]) => valor.split(';')[0])
}

beforeEach(() => {
  ambiente()
  html.setAttribute('data-tema', 'oficial')
  gravacao = vi.spyOn(document, 'cookie', 'set')
  montarBarra()
})

afterEach(() => {
  parar?.()
  parar = null
  vi.restoreAllMocks()
  ;['data-tema', 'data-fonte', 'data-vlibras'].forEach(a => html.removeAttribute(a))
  document.body.innerHTML = ''
  delete window.VLibras
})

describe('alto contraste', () => {
  it('V8-ACE-010 e 011: liga o tema de contraste e volta ao tema de antes, sem recarregar', () => {
    html.setAttribute('data-tema', 'verde')
    montarBarra('verde')
    html.setAttribute('data-modo', 'escuro')
    parar = iniciarAcessibilidade()
    const botao = document.getElementById('contraste')

    botao.click()
    expect(html.getAttribute('data-tema')).toBe('contraste')
    expect(botao.getAttribute('aria-pressed')).toBe('true')
    expect(cookies()).toContain('v8_contraste=ligado')
    // V8-ACE-012: o modo não muda
    expect(html.getAttribute('data-modo')).toBe('escuro')

    botao.click()
    expect(html.getAttribute('data-tema')).toBe('verde')
    expect(botao.getAttribute('aria-pressed')).toBe('false')
    expect(cookies()).toContain('v8_contraste=desligado')
    html.removeAttribute('data-modo')
  })

  it('V8-ACE-010: a página que chega em contraste mostra o botão ligado', () => {
    html.setAttribute('data-tema', 'contraste')
    parar = iniciarAcessibilidade()
    expect(document.getElementById('contraste').getAttribute('aria-pressed')).toBe('true')
    expect(aplicarContraste(false)).toBe(false)
    expect(html.getAttribute('data-tema')).toBe('oficial')
  })
})

describe('tamanho da letra', () => {
  it('V8-ACE-020: anda pelos passos da lista, grava o cookie e para nos limites (V8-ACE-021)', () => {
    parar = iniciarAcessibilidade()
    const [maior, menor, padrao] = ['maior', 'menor', 'padrao'].map(id => document.getElementById(id))
    expect(fonteEmVigor()).toBe('100')

    maior.click()
    expect(html.getAttribute('data-fonte')).toBe('112')
    maior.click()
    maior.click()
    expect(html.getAttribute('data-fonte')).toBe('150')
    expect(maior.disabled).toBe(true)
    maior.click()
    expect(moverFonte(1)).toBe(false)
    expect(html.getAttribute('data-fonte')).toBe('150')
    // a gravação apaga antes a versão antiga do cookie, com valor vazio
    expect(cookies().filter(c => c.startsWith('v8_fonte=') && c !== 'v8_fonte=')).toEqual([
      'v8_fonte=112',
      'v8_fonte=125',
      'v8_fonte=150'
    ])

    padrao.click()
    expect(html.hasAttribute('data-fonte')).toBe(false)
    expect(maior.disabled).toBe(false)
    menor.click()
    expect(html.getAttribute('data-fonte')).toBe('87')
    expect(menor.disabled).toBe(true)
  })

  it('V8-ACE-050: valor fora da lista não chega ao atributo nem ao cookie', () => {
    expect(FONTES).toEqual(['87', '100', '112', '125', '150'])
    for (const invalido of ['200', '', 'grande', '100%', null]) {
      expect(aplicarFonte(invalido)).toBe(false)
    }
    expect(html.hasAttribute('data-fonte')).toBe(false)
    expect(gravacao).not.toHaveBeenCalled()
    html.setAttribute('data-fonte', '999')
    expect(fonteEmVigor()).toBe('100')
    expect(executarAcao('outra')).toBe(false)
  })
})

describe('VLibras', () => {
  it('V8-ACE-030: desligado, a página não pede nada ao endereço do tradutor', () => {
    parar = iniciarAcessibilidade()
    expect(document.querySelector('script[src]')).toBeNull()
    expect(document.querySelector('[data-v8-vlibras]')).toBeNull()
  })

  it('V8-ACE-031 e 051: ligar carrega o script do endereço fixo, sem recarregar', () => {
    parar = iniciarAcessibilidade()
    const botao = document.getElementById('vlibras')
    botao.click()

    const scripts = [...document.querySelectorAll('script[src]')]
    expect(scripts.map(s => s.src)).toEqual([VLIBRAS_SCRIPT])
    expect(VLIBRAS_SCRIPT.startsWith('https://vlibras.gov.br/')).toBe(true)
    expect(document.querySelector('[data-v8-vlibras][vw]')).not.toBeNull()
    expect(html.getAttribute('data-vlibras')).toBe('ligado')
    expect(botao.getAttribute('aria-pressed')).toBe('true')
    expect(cookies()).toContain('v8_vlibras=ligado')
    // carregar de novo não duplica
    expect(carregarVLibras()).toBe(false)
    expect(document.querySelectorAll('script[src]')).toHaveLength(1)

    const criado = vi.fn()
    window.VLibras = { Widget: criado }
    scripts[0].dispatchEvent(new Event('load'))
    expect(criado).toHaveBeenCalledWith('https://vlibras.gov.br/app')
  })

  it('V8-ACE-031: com o cookie ligado, a página seguinte já carrega; desligar recarrega', () => {
    html.setAttribute('data-vlibras', 'ligado')
    parar = iniciarAcessibilidade()
    expect(document.querySelectorAll('script[src]')).toHaveLength(1)
    expect(document.getElementById('vlibras').getAttribute('aria-pressed')).toBe('true')

    const recarregar = vi.fn()
    expect(alternarVLibras(recarregar)).toBe(false)
    expect(recarregar).toHaveBeenCalledOnce()
    expect(cookies()).toContain('v8_vlibras=desligado')
    expect(html.hasAttribute('data-vlibras')).toBe(false)
  })

  it('V8-ACE-031: layout sem barra ainda carrega o VLibras ligado', () => {
    document.body.innerHTML = '<main id="conteudo"></main>'
    html.setAttribute('data-vlibras', 'ligado')
    parar = iniciarAcessibilidade()
    expect(document.querySelectorAll('script[src]')).toHaveLength(1)
  })
})

describe('teclas de atalho', () => {
  it('V8-ACE-005: Alt Gr ou Ctrl e Alt, mais o número da fileira de cima', () => {
    const altGr = { getModifierState: nome => nome === 'AltGraph' }
    expect(teclaDeAtalho({ code: 'Digit4', ...altGr })).toBe('4')
    expect(teclaDeAtalho({ code: 'Digit0', ctrlKey: true, altKey: true })).toBe('0')
    expect(teclaDeAtalho({ code: 'Digit4' })).toBeNull()
    expect(teclaDeAtalho({ code: 'Digit4', altKey: true })).toBeNull()
    expect(teclaDeAtalho({ code: 'Digit4', ctrlKey: true })).toBeNull()
    // o teclado numérico e as letras não valem
    expect(teclaDeAtalho({ code: 'Numpad4', ctrlKey: true, altKey: true })).toBeNull()
    expect(teclaDeAtalho({ code: 'KeyA', ctrlKey: true, altKey: true })).toBeNull()
  })

  it('V8-ACE-005: a tecla aciona o item da barra com o número dela', () => {
    parar = iniciarAcessibilidade()
    const combinacao = { ctrlKey: true, altKey: true }
    const mapa = vi.fn(event => event.preventDefault())
    document.getElementById('mapa').addEventListener('click', mapa)

    expect(teclar('Digit4', combinacao).defaultPrevented).toBe(true)
    expect(mapa).toHaveBeenCalledOnce()
    teclar('Digit8', combinacao)
    expect(html.getAttribute('data-tema')).toBe('contraste')
    teclar('Digit6', combinacao)
    expect(html.getAttribute('data-fonte')).toBe('112')
    teclar('Digit5', combinacao)
    expect(html.hasAttribute('data-fonte')).toBe(false)
    // número sem item na barra, e número sem a combinação, não fazem nada
    expect(teclar('Digit2', combinacao).defaultPrevented).toBe(false)
    teclar('Digit8')
    expect(html.getAttribute('data-tema')).toBe('contraste')
  })

  it('V8-ACE-008: em campo de texto a combinação continua digitando', () => {
    parar = iniciarAcessibilidade()
    const combinacao = { ctrlKey: true, altKey: true }
    for (const id of ['campo', 'area']) {
      const evento = teclar('Digit8', combinacao, document.getElementById(id))
      expect(evento.defaultPrevented).toBe(false)
    }
    expect(html.getAttribute('data-tema')).toBe('oficial')
  })
})

describe('barra', () => {
  it('V8-ACE-006: em tela estreita começa recolhida; em tela larga, aberta', () => {
    parar = iniciarAcessibilidade()
    expect(document.querySelector('.v8-acess-grupo').open).toBe(true)
    parar()

    ambiente({ telaEstreita: true })
    montarBarra()
    parar = iniciarAcessibilidade()
    expect(document.querySelector('.v8-acess-grupo').open).toBe(false)
  })

  it('V8-ACE-006: acompanha o redimensionamento e nunca fica fechada em tela larga', () => {
    const tela = ambiente()
    montarBarra()
    parar = iniciarAcessibilidade()
    const grupo = document.querySelector('.v8-acess-grupo')

    // encolher recolhe a barra no botão
    tela.redimensionar(true)
    expect(grupo.open).toBe(false)
    // a pessoa abre e fecha pelo botão, e depois alarga a tela: a barra volta aberta
    grupo.open = true
    grupo.open = false
    tela.redimensionar(false)
    expect(grupo.open).toBe(true)
    // encolher de novo recolhe de novo
    tela.redimensionar(true)
    expect(grupo.open).toBe(false)

    parar()
    parar = null
    expect(tela.ouvintes.size).toBe(0)
  })

  it('depois de parar, os botões e as teclas não agem mais', () => {
    iniciarAcessibilidade()()
    document.getElementById('contraste').click()
    teclar('Digit8', { ctrlKey: true, altKey: true })
    expect(html.getAttribute('data-tema')).toBe('oficial')
  })
})
