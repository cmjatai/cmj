import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ATRIBUTO_VISIVEL, iniciarBotaoAoTopo } from '~@/core/ao_topo'

const html = document.documentElement
let parar = null
let janela = null
let quadros = []
let observados = []

// A janela do teste: rola quando o teste manda, e um quadro de animação só passa quando ele pede.
function novaJanela({ semMovimento = false } = {}) {
  const alvo = new EventTarget()
  quadros = []
  observados = []
  return Object.assign(alvo, {
    scrollY: 0,
    scrollTo: vi.fn(),
    matchMedia: consulta => ({ matches: semMovimento && consulta.includes('reduced-motion') }),
    requestAnimationFrame: fazer => quadros.push(fazer),
    cancelAnimationFrame: vi.fn(() => {
      quadros = []
    }),
    ResizeObserver: class {
      constructor(avisar) {
        this.avisar = avisar
      }
      observe() {
        observados.push(this)
      }
      disconnect() {
        observados = observados.filter(outro => outro !== this)
      }
    }
  })
}

const passarQuadro = () => quadros.splice(0).forEach(fazer => fazer())
const botao = () => document.querySelector('[data-v8-ao-topo]')
const visivel = () => botao().hasAttribute(ATRIBUTO_VISIVEL)

// A página tem 800 de altura à vista; o resto é o que dá para rolar.
function pagina(altura) {
  Object.defineProperty(html, 'scrollHeight', { configurable: true, get: () => altura })
  Object.defineProperty(html, 'clientHeight', { configurable: true, get: () => 800 })
}

function rolar(posicao) {
  janela.scrollY = posicao
  janela.dispatchEvent(new Event('scroll'))
  passarQuadro()
}

beforeEach(() => {
  document.body.innerHTML = `
    <a id="pular" href="#conteudo">Ir para o conteúdo</a>
    <main><button type="button" data-v8-ao-topo aria-label="Voltar ao topo"></button></main>`
  pagina(2800)
  janela = novaJanela()
  parar = iniciarBotaoAoTopo({ janela })
})

afterEach(() => {
  parar()
  delete html.scrollHeight
  delete html.clientHeight
  document.body.innerHTML = ''
  document.body.removeAttribute('tabindex')
})

describe('botão de voltar ao topo', () => {
  it('V8-SHELL-067: aparece a partir de 10% da rolagem da página e some antes disso', () => {
    expect(visivel()).toBe(false)
    // dá para rolar 2000: 10% são 200
    rolar(199)
    expect(visivel()).toBe(false)
    rolar(200)
    expect(visivel()).toBe(true)
    rolar(2000)
    expect(visivel()).toBe(true)
    rolar(50)
    expect(visivel()).toBe(false)
  })

  it('V8-SHELL-067: a página sem o que rolar não mostra o botão', () => {
    pagina(800)
    rolar(0)
    expect(visivel()).toBe(false)
  })

  it('V8-SHELL-067: a página que abre já rolada mostra o botão desde o início', () => {
    parar()
    janela = novaJanela()
    janela.scrollY = 900
    parar = iniciarBotaoAoTopo({ janela })
    expect(visivel()).toBe(true)
  })

  it('V8-SHELL-067: a conta é refeita quando a página cresce ou a tela muda, sem rolar', () => {
    rolar(300)
    expect(visivel()).toBe(true)
    // com 5000 para rolar, 300 são 6%
    pagina(5800)
    observados.forEach(observador => observador.avisar())
    passarQuadro()
    expect(visivel()).toBe(false)
    pagina(2800)
    janela.dispatchEvent(new Event('resize'))
    passarQuadro()
    expect(visivel()).toBe(true)
  })

  it('V8-SHELL-067: mede uma vez por quadro, por mais eventos que cheguem', () => {
    for (let n = 0; n < 20; n++) {
      janela.dispatchEvent(new Event('scroll'))
    }
    expect(quadros).toHaveLength(1)
  })

  it('V8-SHELL-067: o clique sobe a página devagar e devolve o foco ao começo dela', () => {
    rolar(1000)
    botao().focus()
    botao().click()
    expect(janela.scrollTo).toHaveBeenCalledWith({ top: 0, behavior: 'smooth' })
    expect(document.activeElement).toBe(document.body)
    expect(document.body.getAttribute('tabindex')).toBe('-1')
    // o foco segue adiante, e o body volta a não ser focável
    document.body.dispatchEvent(new FocusEvent('blur'))
    expect(document.body.hasAttribute('tabindex')).toBe(false)
  })

  it('V8-SHELL-067: para quem pediu menos movimento, a página sobe de uma vez', () => {
    parar()
    janela = novaJanela({ semMovimento: true })
    parar = iniciarBotaoAoTopo({ janela })
    botao().click()
    expect(janela.scrollTo).toHaveBeenCalledWith({ top: 0, behavior: 'instant' })
  })

  it('V8-SHELL-067: solto, não responde mais, e sem botão na página nada acontece', () => {
    parar()
    expect(observados).toHaveLength(0)
    rolar(1500)
    expect(visivel()).toBe(false)
    botao().click()
    expect(janela.scrollTo).not.toHaveBeenCalled()
    document.body.innerHTML = ''
    expect(() => iniciarBotaoAoTopo({ janela })()).not.toThrow()
  })
})
