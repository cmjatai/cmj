// O mapa da conferência de uma zona (docs/specs/zoneamento/atualizacao.md, ZON-ATU-051). O motor do
// mapa é trocado por um dublê.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import Mapa from '~@/componentes/Mapa.vue'
import * as motor from '~@/componentes/mapas/motor'
import { ilhas } from '~@/core/ilhas'
import MapaDaConferencia from '~@/modules/zoneamento/ilhas/MapaDaConferencia.vue'

vi.mock('~@/componentes/mapas/motor', () => ({
  abrirFundo: vi.fn(),
  camadasDoFundo: vi.fn(() => []),
  iniciar: vi.fn(),
  rotuloFlutuante: vi.fn(() => ({ remove: vi.fn() }))
}))

const quadrado = (x, y) => ({ type: 'MultiPolygon', coordinates: [[[[x, y], [x + 1, y], [x + 1, y + 1], [x, y + 1], [x, y]]]] })
const DADOS = {
  zonas: [
    { slug: 'a', nome: 'Zona A', cor: '--cor-zoneamento-ze', precedencia: 1 },
    { slug: 'b', nome: 'Zona B', cor: '--cor-zoneamento-zi', precedencia: 0 }
  ],
  zona: 'a',
  desenhos: '/desenhos/'
}

describe('mapa da conferência', () => {
  let cliques
  let montada

  beforeEach(() => {
    cliques = {}
    const mapa = {
      on: vi.fn((evento, funcao) => { cliques[evento] = funcao }),
      once: vi.fn(),
      remove: vi.fn(),
      fitBounds: vi.fn(),
      getSource: () => ({ setData: vi.fn() }),
      getLayer: () => null
    }
    motor.abrirFundo.mockReset().mockResolvedValue([-1, -1, 3, 3])
    motor.iniciar.mockReset().mockReturnValue(mapa)
    vi.stubGlobal('fetch', vi.fn(async () =>
      new Response(JSON.stringify({ zonas: { a: { geometria: quadrado(0, 0) }, b: { geometria: quadrado(1, 0) } } }), { headers: { 'Content-Type': 'application/json' } })
    ))
  })

  afterEach(() => {
    montada?.unmount()
    vi.unstubAllGlobals()
  })

  async function montar() {
    montada = mount(MapaDaConferencia, { props: { dados: DADOS }, attachTo: document.body })
    await flushPromises()
    return montada
  }

  it('ZON-ATU-051, V8-CMP-079: clicar em outra zona só diz o nome dela, e o destaque não muda', async () => {
    expect(Object.hasOwn(ilhas, 'zoneamento-conferencia')).toBe(true)
    const tela = await montar()
    const mapa = tela.findComponent(Mapa)
    expect(mapa.props()).toMatchObject({ embutido: true, fixa: true, escolhida: 'a' })
    expect(mapa.props('areas').map(area => area.id)).toEqual(['b', 'a'])
    expect(tela.find('[data-zon-ponto]').text()).toContain('Clique no mapa')
    cliques.click({ lngLat: { lng: 1.5, lat: 0.5 } })
    await flushPromises()
    expect(tela.find('[data-zon-ponto]').text()).toBe('Neste ponto: Zona B.')
    expect(mapa.emitted('update:escolhida')).toBeUndefined()
    // fora de todas, também não
    cliques.click({ lngLat: { lng: 9, lat: 9 } })
    await flushPromises()
    expect(mapa.emitted('update:escolhida')).toBeUndefined()
    expect(tela.find('[data-zon-ponto]').text()).toContain('Clique no mapa')
  })

  it('ZON-ATU-051: sem o desenho à vista, a página diz que não dá para conferir', async () => {
    motor.iniciar.mockImplementation(() => {
      throw new Error('sem WebGL')
    })
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const tela = await montar()
    expect(tela.find('[data-zon-falha]').attributes('role')).toBe('alert')
    expect(tela.find('[data-zon-falha]').text()).toContain('não dá para conferir')
    tela.unmount()
    motor.iniciar.mockReset()
    vi.stubGlobal('fetch', vi.fn(async () => new Response('', { status: 500 })))
    expect((await montar()).find('[data-zon-falha]').exists()).toBe(true)
  })
})
