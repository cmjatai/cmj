// Ícone do Font Awesome nas ilhas (docs/specs/v8/fontawesome.md, V8-FA-006): o mesmo <svg> da tag
// v8_fa, a partir do desenho recebido nos dados, sem HTML.
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import IconeFa from '~@/core/IconeFa.vue'

const DESENHO = { largura: 576, altura: 512, desenho: 'M5 5h10v10H5z' }

describe('IconeFa', () => {
  it('V8-FA-006: desenha o svg decorativo com a caixa e o traçado recebidos', () => {
    const svg = mount(IconeFa, { props: { icone: DESENHO } }).find('svg')
    expect(svg.classes()).toEqual(['v8-icone'])
    expect(svg.attributes('viewBox')).toBe('0 0 576 512')
    expect(svg.attributes('aria-hidden')).toBe('true')
    expect(svg.attributes('focusable')).toBe('false')
    expect(svg.find('path').attributes()).toMatchObject({ fill: 'currentColor', d: 'M5 5h10v10H5z' })
  })

  it('V8-FA-006: com rótulo é imagem com nome; sem ícone não desenha nada', () => {
    const rotulado = mount(IconeFa, { props: { icone: DESENHO, rotulo: 'Licitações' } }).find('svg')
    expect(rotulado.attributes('role')).toBe('img')
    expect(rotulado.attributes('aria-label')).toBe('Licitações')
    expect(rotulado.attributes('aria-hidden')).toBeUndefined()
    expect(mount(IconeFa, { props: { icone: null } }).find('svg').exists()).toBe(false)
  })
})
