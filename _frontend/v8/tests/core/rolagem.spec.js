import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  ATRIBUTO_ARRASTANDO,
  ATRIBUTO_FINA,
  ATRIBUTO_VISIVEL,
  TAMANHO_MINIMO_PINO,
  TEMPO_VISIVEL,
  iniciarRolagemFina
} from '~@/core/rolagem'

let parar = null
let quadros = []

// Um quadro de animação por vez, quando o teste pede.
const janela = {
  requestAnimationFrame: fazer => quadros.push(fazer),
  cancelAnimationFrame: () => {
    quadros = []
  }
}
const passarQuadro = () => quadros.splice(0).forEach(fazer => fazer())

const ligar = () => {
  parar = iniciarRolagemFina({ janela })
}

// O DOM simulado não tem layout: as medidas e o lugar da área são fixados no elemento, e a posição
// rola de verdade. A janela do navegador simulado tem 1024 por 768.
function medidas(elemento, { altura = 200, largura = 300, conteudo = 800, longo = largura, topo = 0, esquerda = 0 } = {}) {
  const posicao = { scrollTop: 0, scrollLeft: 0 }
  const limite = { scrollTop: conteudo - altura, scrollLeft: longo - largura }
  const rolagem = nome => ({
    configurable: true,
    get: () => posicao[nome],
    set: valor => {
      posicao[nome] = Math.min(Math.max(valor, 0), Math.max(limite[nome], 0))
    }
  })
  Object.defineProperties(elemento, {
    clientHeight: { configurable: true, get: () => altura },
    scrollHeight: { configurable: true, get: () => conteudo },
    clientWidth: { configurable: true, get: () => largura },
    scrollWidth: { configurable: true, get: () => longo },
    scrollTop: rolagem('scrollTop'),
    scrollLeft: rolagem('scrollLeft')
  })
  elemento.getBoundingClientRect = () => ({
    top: topo,
    left: esquerda,
    bottom: topo + altura,
    right: esquerda + largura
  })
  return elemento
}

// Uma área qualquer, sem marca nenhuma: só o `overflow`.
function montarArea(opcoes = {}, estilo = 'overflow-y: auto') {
  document.body.innerHTML = `<aside id="area" style="${estilo}"><a href="/v8/">Início</a></aside>`
  return medidas(document.getElementById('area'), opcoes)
}

const linha = sentido => document.querySelector(`.v8-rolagem-pino[data-v8-sentido="${sentido}"]`)
const visivel = (sentido = 'vertical') => linha(sentido).hasAttribute(ATRIBUTO_VISIVEL) && !linha(sentido).hidden

// Onde a linha foi posta, em pixels: a borda da área no sentido dela e o andado no outro.
const lugar = sentido => [...linha(sentido).style.transform.matchAll(/([\d.]+)px/g)].map(m => Number(m[1]))

function ponteiro(alvo, tipo, opcoes = {}) {
  const evento = new MouseEvent(tipo, { bubbles: true, cancelable: true, ...opcoes })
  alvo.dispatchEvent(evento)
  return evento
}

function rolar(area, topo) {
  area.scrollTop = topo
  // O evento de rolagem de um elemento não sobe até o documento.
  area.dispatchEvent(new Event('scroll'))
}

beforeEach(() => {
  vi.useFakeTimers()
  quadros = []
})

afterEach(() => {
  parar?.()
  parar = null
  vi.useRealTimers()
  document.body.innerHTML = ''
})

describe('rolagem fina', () => {
  it('V8-SHELL-037: são duas linhas na página, fora da leitura, e nada entra na área', () => {
    const area = montarArea()
    const antes = area.innerHTML
    ligar()

    expect(document.documentElement.hasAttribute(ATRIBUTO_FINA)).toBe(true)
    const linhas = [...document.querySelectorAll('.v8-rolagem-pino')]
    expect(linhas).toHaveLength(2)
    linhas.forEach(pino => {
      expect(pino.parentElement).toBe(document.body)
      expect(pino.getAttribute('aria-hidden')).toBe('true')
      expect(pino.hidden).toBe(true)
    })
    ponteiro(area, 'pointermove')
    expect(area.innerHTML).toBe(antes)
  })

  it('V8-SHELL-037: numa área sem marca, a linha aparece com o mouse e some depois de parada', () => {
    const area = montarArea({ topo: 100, esquerda: 50 })
    ligar()

    ponteiro(area.querySelector('a'), 'pointermove')
    expect(visivel()).toBe(true)
    // 200 de 800 à vista, num trilho de 196: a área menos 2 px de folga em cada ponta.
    expect(linha('vertical').style.height).toBe('49px')
    expect(lugar('vertical')).toEqual([348, 102])
    expect(visivel('horizontal')).toBe(false)

    // Cada movimento recomeça a contagem.
    vi.advanceTimersByTime(TEMPO_VISIVEL - 1)
    ponteiro(area, 'pointermove')
    vi.advanceTimersByTime(TEMPO_VISIVEL - 1)
    expect(visivel()).toBe(true)
    vi.advanceTimersByTime(1)
    expect(visivel()).toBe(false)
  })

  it('V8-SHELL-037: a rolagem mostra a linha na posição proporcional', () => {
    const area = montarArea()
    ligar()

    rolar(area, 300)
    expect(visivel()).toBe(true)
    // Metade da sobra (600) leva a linha à metade do curso dela (196 - 49), mais a folga.
    expect(lugar('vertical')).toEqual([298, 75.5])
    rolar(area, 600)
    expect(lugar('vertical')).toEqual([298, 149])
  })

  it('V8-SHELL-037: a tabela larga tem a linha deitada, no pé da parte que está na tela', () => {
    const area = montarArea({ altura: 2000, conteudo: 2000, largura: 300, longo: 900 }, 'overflow-x: auto')
    ligar()

    ponteiro(area, 'pointermove')
    expect(visivel('horizontal')).toBe(true)
    expect(visivel('vertical')).toBe(false)
    expect(linha('horizontal').style.width).toBe('99px')
    // A tabela tem 2000 px de altura, e a tela, 768.
    expect(lugar('horizontal')).toEqual([2, 766])
  })

  it('V8-SHELL-037: o elemento em volta que corta a área corta a linha também', () => {
    document.body.innerHTML = `
      <div id="corpo" style="overflow-y: auto; position: relative"><div id="tabela" style="overflow-x: auto"></div></div>`
    medidas(document.getElementById('corpo'), { altura: 400, conteudo: 400 })
    const tabela = medidas(document.getElementById('tabela'), { altura: 900, conteudo: 900, longo: 900 })
    ligar()
    ponteiro(tabela, 'pointermove')
    expect(lugar('horizontal')).toEqual([2, 398])
  })

  it('V8-SHELL-037: sem o que rolar não há linha, e com muito conteúdo ela tem tamanho mínimo', () => {
    let area = montarArea({ altura: 400, conteudo: 400 })
    ligar()
    ponteiro(area, 'pointermove')
    rolar(area, 10)
    expect(visivel()).toBe(false)
    parar()

    // O que só corta o conteúdo não rola.
    area = montarArea({}, 'overflow-y: hidden')
    ligar()
    ponteiro(area, 'pointermove')
    expect(visivel()).toBe(false)
    parar()

    area = montarArea({ conteudo: 20000 })
    ligar()
    ponteiro(area, 'pointermove')
    expect(linha('vertical').style.height).toBe(`${TAMANHO_MINIMO_PINO}px`)
  })

  it('V8-SHELL-037: a barra da página inteira e a da AreaRolagem não são trocadas', () => {
    const area = montarArea()
    ligar()
    document.dispatchEvent(new Event('scroll'))
    expect(visivel()).toBe(false)

    area.setAttribute('data-reka-scroll-area-viewport', '')
    ponteiro(area, 'pointermove')
    expect(visivel()).toBe(false)
  })

  it('V8-SHELL-037: no campo de texto, a linha não cobre o canto de redimensionar', () => {
    document.body.innerHTML = '<textarea style="overflow-y: auto; resize: vertical"></textarea>'
    const campo = medidas(document.querySelector('textarea'))
    ligar()
    rolar(campo, 600)
    expect(lugar('vertical')[1] + parseFloat(linha('vertical').style.height)).toBe(200 - 16)
  })

  it('V8-SHELL-037: sob o mouse a linha fica à vista, e sair dela retoma a contagem', () => {
    const area = montarArea()
    ligar()

    ponteiro(area, 'pointermove')
    linha('vertical').dispatchEvent(new MouseEvent('pointerenter'))
    vi.advanceTimersByTime(TEMPO_VISIVEL * 5)
    expect(visivel()).toBe(true)

    linha('vertical').dispatchEvent(new MouseEvent('pointerleave'))
    vi.advanceTimersByTime(TEMPO_VISIVEL)
    expect(visivel()).toBe(false)
  })

  it('V8-SHELL-037: arrastar a linha rola o conteúdo na proporção, e ela não some no arraste', () => {
    const area = montarArea()
    ligar()
    const pino = linha('vertical')

    ponteiro(area, 'pointermove')
    const pressao = ponteiro(pino, 'pointerdown', { clientY: 100 })
    // O arraste não seleciona o texto da página.
    expect(pressao.defaultPrevented).toBe(true)
    expect(pino.hasAttribute(ATRIBUTO_ARRASTANDO)).toBe(true)

    // Um quinto do curso da linha (147) vale um quinto da sobra (600).
    ponteiro(pino, 'pointermove', { clientY: 129.4 })
    expect(Math.round(area.scrollTop)).toBe(120)
    ponteiro(pino, 'pointermove', { clientY: 1000 })
    expect(area.scrollTop).toBe(600)
    vi.advanceTimersByTime(TEMPO_VISIVEL * 5)
    expect(visivel()).toBe(true)

    ponteiro(pino, 'pointerup', { clientY: 1000 })
    expect(pino.hasAttribute(ATRIBUTO_ARRASTANDO)).toBe(false)
    ponteiro(pino, 'pointermove', { clientY: 100 })
    expect(area.scrollTop).toBe(600)
    vi.advanceTimersByTime(TEMPO_VISIVEL)
    expect(visivel()).toBe(false)
  })

  it('V8-SHELL-037: mexer na linha não é clicar fora do painel em que ela está', () => {
    const area = montarArea()
    ligar()
    const fora = vi.fn()
    document.addEventListener('pointerdown', fora)
    document.addEventListener('click', fora)
    ponteiro(area, 'pointermove')
    ponteiro(linha('vertical'), 'pointerdown')
    ponteiro(linha('vertical'), 'pointerup')
    ponteiro(linha('vertical'), 'click')
    expect(fora).not.toHaveBeenCalled()
    document.removeEventListener('pointerdown', fora)
    document.removeEventListener('click', fora)
  })

  it('V8-SHELL-037: só o botão principal arrasta', () => {
    const area = montarArea()
    ligar()

    ponteiro(area, 'pointermove')
    const pressao = ponteiro(linha('vertical'), 'pointerdown', { clientY: 100, button: 2 })
    expect(pressao.defaultPrevented).toBe(false)
    ponteiro(linha('vertical'), 'pointermove', { clientY: 160 })
    expect(area.scrollTop).toBe(0)
    expect(linha('vertical').hasAttribute(ATRIBUTO_ARRASTANDO)).toBe(false)
  })

  it('V8-SHELL-037: a roda sobre a linha rola a área', () => {
    const area = montarArea()
    ligar()
    ponteiro(area, 'pointermove')

    const roda = new WheelEvent('wheel', { bubbles: true, cancelable: true, deltaY: 120 })
    linha('vertical').dispatchEvent(roda)
    expect(roda.defaultPrevented).toBe(true)
    expect(area.scrollTop).toBe(120)

    // Sem área nesse sentido, quem rola é a página.
    const deLado = new WheelEvent('wheel', { bubbles: true, cancelable: true, deltaX: 120 })
    linha('vertical').dispatchEvent(deLado)
    expect(deLado.defaultPrevented).toBe(false)
  })

  it('V8-SHELL-037: a linha segue a área que se move e some com a que se fecha', () => {
    const area = montarArea()
    ligar()
    ponteiro(area, 'pointermove')

    medidas(area, { topo: 40 })
    passarQuadro()
    expect(lugar('vertical')).toEqual([298, 42])

    // Um <details> fechado mantém as medidas do conteúdo: quem diz que ele sumiu é o navegador.
    area.checkVisibility = () => false
    passarQuadro()
    expect(linha('vertical').hidden).toBe(true)

    area.checkVisibility = () => true
    ponteiro(area, 'pointermove')
    expect(visivel()).toBe(true)
    area.remove()
    passarQuadro()
    expect(linha('vertical').hidden).toBe(true)
  })

  it('V8-SHELL-037: parar devolve as barras nativas e tira as linhas', () => {
    const area = montarArea()
    ligar()
    ponteiro(area, 'pointermove')

    parar()
    parar = null
    expect(document.documentElement.hasAttribute(ATRIBUTO_FINA)).toBe(false)
    expect(document.querySelector('.v8-rolagem-pino')).toBeNull()
    rolar(area, 300)
    expect(document.querySelector('.v8-rolagem-pino')).toBeNull()
  })
})
