import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h, withDirectives } from 'vue'

import {
  ALTURA_MINIMA_PINO,
  ATRIBUTO_ARRASTANDO,
  ATRIBUTO_PRONTA,
  ATRIBUTO_VISIVEL,
  TEMPO_VISIVEL,
  iniciarRolagens,
  vRolagemFina
} from '~@/core/rolagem'

let parar = null

// A sidebar como o Django a renderiza. O DOM simulado não tem layout: as medidas da rolagem são
// fixadas no elemento, e a posição rola de verdade.
function montarSidebar({ janela = 200, conteudo = 800 } = {}) {
  document.body.innerHTML = `
    <aside id="v8-sidebar" class="v8-sidebar" data-v8-rolagem>
      <button type="button" class="v8-sidebar-titulo" data-v8-acao="sidebar">Seção</button>
      <nav id="v8-menu-lateral" class="v8-menu"><ul><li><a class="v8-menu-link" href="/v8/">Início</a></li></ul></nav>
    </aside>`
  const sidebar = document.getElementById('v8-sidebar')
  let topo = 0
  Object.defineProperties(sidebar, {
    clientHeight: { configurable: true, get: () => janela },
    scrollHeight: { configurable: true, get: () => conteudo },
    scrollTop: {
      configurable: true,
      get: () => topo,
      set: valor => {
        topo = Math.min(Math.max(valor, 0), Math.max(conteudo - janela, 0))
      }
    }
  })
  return sidebar
}

const pinoDe = sidebar => sidebar.querySelector(':scope > .v8-rolagem-trilho > .v8-rolagem-pino')
const visivel = sidebar => sidebar.hasAttribute(ATRIBUTO_VISIVEL)

function ponteiro(alvo, tipo, { clientY = 0, button = 0 } = {}) {
  const evento = new MouseEvent(tipo, { bubbles: true, cancelable: true, clientY, button })
  alvo.dispatchEvent(evento)
  return evento
}

function rolar(sidebar, topo) {
  sidebar.scrollTop = topo
  sidebar.dispatchEvent(new Event('scroll'))
}

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  parar?.()
  parar = null
  vi.useRealTimers()
  document.body.innerHTML = ''
})

describe('rolagem fina', () => {
  it('V8-SHELL-037: o JavaScript assume o elemento e põe a linha no topo dele, fora da leitura', () => {
    const sidebar = montarSidebar()
    parar = iniciarRolagens()

    expect(sidebar.hasAttribute(ATRIBUTO_PRONTA)).toBe(true)
    const trilho = sidebar.firstElementChild
    expect(trilho.className).toBe('v8-rolagem-trilho')
    expect(trilho.getAttribute('aria-hidden')).toBe('true')
    expect(pinoDe(sidebar)).not.toBeNull()
    // O menu continua filho direto da sidebar, como o CSS e o drawer da tela estreita esperam.
    expect(sidebar.querySelector(':scope > #v8-menu-lateral')).not.toBeNull()
    // A linha nasce escondida.
    expect(visivel(sidebar)).toBe(false)

    // Iniciar de novo não assume o mesmo elemento duas vezes.
    const outra = iniciarRolagens()
    expect(sidebar.querySelectorAll('.v8-rolagem-trilho')).toHaveLength(1)
    outra()
    expect(sidebar.hasAttribute(ATRIBUTO_PRONTA)).toBe(true)
  })

  it('V8-SHELL-037: a linha aparece com o movimento do mouse e some depois de parada', () => {
    const sidebar = montarSidebar()
    parar = iniciarRolagens()

    ponteiro(sidebar.querySelector('.v8-menu-link'), 'pointermove')
    expect(visivel(sidebar)).toBe(true)
    // Altura proporcional à parte visível: 200 de 800 numa janela de 200.
    expect(pinoDe(sidebar).style.height).toBe('50px')
    expect(pinoDe(sidebar).style.transform).toBe('translateY(0px)')

    // Cada movimento recomeça a contagem.
    vi.advanceTimersByTime(TEMPO_VISIVEL - 1)
    ponteiro(sidebar, 'pointermove')
    vi.advanceTimersByTime(TEMPO_VISIVEL - 1)
    expect(visivel(sidebar)).toBe(true)
    vi.advanceTimersByTime(1)
    expect(visivel(sidebar)).toBe(false)
  })

  it('V8-SHELL-037: a rolagem mostra a linha na posição proporcional', () => {
    const sidebar = montarSidebar()
    parar = iniciarRolagens()

    rolar(sidebar, 300)
    expect(visivel(sidebar)).toBe(true)
    // Metade da sobra (600) leva a linha à metade do curso dela (200 - 50).
    expect(pinoDe(sidebar).style.transform).toBe('translateY(75px)')
    rolar(sidebar, 600)
    expect(pinoDe(sidebar).style.transform).toBe('translateY(150px)')
    vi.advanceTimersByTime(TEMPO_VISIVEL)
    expect(visivel(sidebar)).toBe(false)
  })

  it('V8-SHELL-037: sem o que rolar não há linha, e com muito conteúdo ela tem altura mínima', () => {
    let sidebar = montarSidebar({ janela: 400, conteudo: 400 })
    parar = iniciarRolagens()
    ponteiro(sidebar, 'pointermove')
    rolar(sidebar, 10)
    expect(visivel(sidebar)).toBe(false)
    expect(pinoDe(sidebar).style.height).toBe('0px')
    parar()

    sidebar = montarSidebar({ janela: 200, conteudo: 20000 })
    parar = iniciarRolagens()
    ponteiro(sidebar, 'pointermove')
    expect(pinoDe(sidebar).style.height).toBe(`${ALTURA_MINIMA_PINO}px`)
  })

  it('V8-SHELL-037: sob o mouse a linha fica à vista, e sair dela retoma a contagem', () => {
    const sidebar = montarSidebar()
    parar = iniciarRolagens()
    const pino = pinoDe(sidebar)

    ponteiro(sidebar, 'pointermove')
    pino.dispatchEvent(new MouseEvent('pointerenter'))
    vi.advanceTimersByTime(TEMPO_VISIVEL * 5)
    expect(visivel(sidebar)).toBe(true)

    pino.dispatchEvent(new MouseEvent('pointerleave'))
    vi.advanceTimersByTime(TEMPO_VISIVEL)
    expect(visivel(sidebar)).toBe(false)
  })

  it('V8-SHELL-037: arrastar a linha rola o conteúdo na proporção, e ela não some no arraste', () => {
    const sidebar = montarSidebar()
    parar = iniciarRolagens()
    const pino = pinoDe(sidebar)

    ponteiro(sidebar, 'pointermove')
    const pressao = ponteiro(pino, 'pointerdown', { clientY: 100 })
    // O arraste não seleciona o texto do menu.
    expect(pressao.defaultPrevented).toBe(true)
    expect(sidebar.hasAttribute(ATRIBUTO_ARRASTANDO)).toBe(true)

    // 30 px de linha valem 30 * 600 / 150 = 120 px de conteúdo.
    ponteiro(pino, 'pointermove', { clientY: 130 })
    expect(sidebar.scrollTop).toBe(120)
    ponteiro(pino, 'pointermove', { clientY: 1000 })
    expect(sidebar.scrollTop).toBe(600)
    vi.advanceTimersByTime(TEMPO_VISIVEL * 5)
    expect(visivel(sidebar)).toBe(true)

    ponteiro(pino, 'pointerup', { clientY: 1000 })
    expect(sidebar.hasAttribute(ATRIBUTO_ARRASTANDO)).toBe(false)
    ponteiro(pino, 'pointermove', { clientY: 100 })
    expect(sidebar.scrollTop).toBe(600)
    vi.advanceTimersByTime(TEMPO_VISIVEL)
    expect(visivel(sidebar)).toBe(false)
  })

  it('V8-SHELL-037: só o botão principal arrasta', () => {
    const sidebar = montarSidebar()
    parar = iniciarRolagens()
    const pino = pinoDe(sidebar)

    ponteiro(sidebar, 'pointermove')
    const pressao = ponteiro(pino, 'pointerdown', { clientY: 100, button: 2 })
    expect(pressao.defaultPrevented).toBe(false)
    ponteiro(pino, 'pointermove', { clientY: 160 })
    expect(sidebar.scrollTop).toBe(0)
    expect(sidebar.hasAttribute(ATRIBUTO_ARRASTANDO)).toBe(false)
  })

  it('V8-SHELL-037: parar solta o elemento, que volta à barra nativa', () => {
    const sidebar = montarSidebar()
    parar = iniciarRolagens()
    ponteiro(sidebar, 'pointermove')

    parar()
    parar = null
    expect(sidebar.querySelector('.v8-rolagem-trilho')).toBeNull()
    expect(sidebar.hasAttribute(ATRIBUTO_PRONTA)).toBe(false)
    expect(visivel(sidebar)).toBe(false)
    rolar(sidebar, 300)
    expect(visivel(sidebar)).toBe(false)
  })

  it('V8-OVL-035: a diretiva assume o elemento que o Vue monta e o solta ao desmontar', () => {
    const Corpo = defineComponent({
      props: { fina: { type: Boolean, default: true } },
      render() {
        return withDirectives(h('div', { class: 'corpo' }, [h('p', 'conteúdo')]), [[vRolagemFina, this.fina]])
      }
    })
    const comLinha = mount(Corpo, { attachTo: document.body })
    const corpo = comLinha.element
    expect(corpo.hasAttribute(ATRIBUTO_PRONTA)).toBe(true)
    expect(corpo.firstElementChild.className).toBe('v8-rolagem-trilho')
    expect(corpo.querySelector(':scope > p').textContent).toBe('conteúdo')

    comLinha.unmount()
    expect(corpo.hasAttribute(ATRIBUTO_PRONTA)).toBe(false)
    expect(corpo.querySelector('.v8-rolagem-trilho')).toBeNull()

    // Com `false`, fica a barra nativa.
    const semLinha = mount(Corpo, { props: { fina: false }, attachTo: document.body })
    expect(semLinha.element.hasAttribute(ATRIBUTO_PRONTA)).toBe(false)
    expect(semLinha.element.querySelector('.v8-rolagem-trilho')).toBeNull()
    semLinha.unmount()
  })
})
