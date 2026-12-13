// Componente de mapa (docs/specs/v8/componentes.md, grupo "Mapas", V8-CMP-070 a 078, e
// docs/specs/v8/ds.md, V8-DS-026). A peça que fala com a MapLibre é trocada por um dublê: o que se
// confere aqui é o estilo montado, as cores lidas dos tokens e o ciclo de vida.
import fs from 'fs'
import path from 'path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import Mapa from '~@/componentes/Mapa.vue'
import { colecoesDasAreas, colecoesDaEscolhida, coresDosNomes, montarEstilo, opacidades, opacidadesDeBaixo } from '~@/componentes/mapas/estilo'
import { creditoDoFundo, enderecoDoArquivo, FUNDO } from '~@/componentes/mapas/fundo'
import { areasNoPonto, contem, foraDe, limitesDe, prender } from '~@/componentes/mapas/geometria'
import * as motor from '~@/componentes/mapas/motor'
import { ilhas } from '~@/core/ilhas'
import DsMapas from '~@/modules/ds/ilhas/DsMapas.vue'
import { RAIZ } from './apoio'

vi.mock('~@/componentes/mapas/motor', () => ({
  abrirFundo: vi.fn(),
  camadasDoFundo: vi.fn(),
  iniciar: vi.fn(),
  rotuloFlutuante: vi.fn()
}))

const ler = relativo => fs.readFileSync(path.join(RAIZ, relativo), 'utf8')
const PECAS = ['Mapa.vue', 'mapas/estilo.js', 'mapas/fundo.js', 'mapas/geometria.js', 'mapas/motor.js'].map(
  nome => `src/componentes/${nome}`
)
const TOKENS = {
  '--cor-texto': '#111111',
  '--cor-texto-suave': '#555555',
  '--cor-superficie': '#ffffff',
  '--cor-scrim': 'rgb(0 0 0 / 0.5)',
  '--cor-a': '#7c5cd6',
  '--cor-b': '#f08a00'
}
const ESTILO = { getPropertyValue: nome => TOKENS[nome] || '' }
const LIMITES = [-52, -18, -51, -17]

const anel = (oeste, sul, leste, norte) => [[oeste, sul], [leste, sul], [leste, norte], [oeste, norte], [oeste, sul]]
const quadrado = (...lados) => ({ type: 'MultiPolygon', coordinates: [[anel(...lados)]] })

// A "B" fica por cima da "A" e vem primeiro; a "A" pinta o resto, com um furo no lugar da "B".
const A = {
  id: 'a',
  nome: 'Área A',
  cor: '--cor-a',
  geometria: quadrado(0, 0, 10, 10),
  pintura: { type: 'MultiPolygon', coordinates: [[anel(0, 0, 10, 10), anel(4, 4, 6, 6)]] }
}
const B = { id: 'b', nome: 'Área B', cor: '--cor-b', geometria: quadrado(4, 4, 6, 6) }

class MapaFalso {
  constructor() {
    this.ouvintes = {}
    this.fontes = {}
    this.pinturas = {}
    this.tela = { style: {} }
    this.fitBounds = vi.fn()
    this.setStyle = vi.fn()
    this.remove = vi.fn()
  }

  on(evento, camada, funcao) {
    this.ouvintes[funcao ? `${evento}:${camada}` : evento] = funcao || camada
  }

  once(evento, funcao) {
    this.ouvintes[evento] = funcao
  }

  getSource(nome) {
    if (this.semEstilo) {
      return undefined
    }
    return { setData: dados => { this.fontes[nome] = dados } }
  }

  getLayer(nome) {
    return { id: nome }
  }

  setPaintProperty(camada, propriedade, valor) {
    this.pinturas[`${camada}:${propriedade}`] = valor
  }

  getCanvas() {
    return this.tela
  }
}

describe('geometria das áreas', () => {
  it('V8-CMP-073: acha as áreas do ponto na ordem de precedência, com os furos de fora', () => {
    expect(areasNoPonto([B, A], [5, 5]).map(area => area.id)).toEqual(['b', 'a'])
    expect(areasNoPonto([B, A], [1, 1]).map(area => area.id)).toEqual(['a'])
    expect(areasNoPonto([B, A], [20, 1])).toEqual([])
    // a que aparece pintada vem primeiro, mesmo que outra tenha mais precedência
    const porBaixo = { ...B, pintura: { type: 'MultiPolygon', coordinates: [] } }
    expect(areasNoPonto([porBaixo, { ...A, pintura: undefined }], [5, 5]).map(area => area.id)).toEqual(['a', 'b'])
    // nenhuma pinta ali: fica a ordem em que vieram
    expect(areasNoPonto([porBaixo, A], [5, 5]).map(area => area.id)).toEqual(['b', 'a'])
    expect(contem(A.pintura, [5, 5])).toBe(false)
    expect(contem(A.pintura, [1, 5])).toBe(true)
  })

  it('V8-CMP-072: limites da área e o resto do mundo em volta dela', () => {
    expect(limitesDe(A.geometria)).toEqual([0, 0, 10, 10])
    const fora = foraDe(B.geometria)
    expect(contem(fora, [5, 5])).toBe(false)
    expect(contem(fora, [50, 5])).toBe(true)
  })

  it('V8-CMP-071: o centro não sai do recorte', () => {
    expect(prender([-60, -17.5], LIMITES)).toEqual([-52, -17.5])
    expect(prender([-51.5, -10], LIMITES)).toEqual([-51.5, -17])
  })
})

describe('estilo do mapa', () => {
  const montar = opcoes =>
    montarEstilo({
      camadasDoFundo: [{ id: 'ruas', type: 'line' }, { id: 'nomes', type: 'symbol' }],
      endereco: 'http://x/f.pmtiles',
      simbolos: 'http://x/light',
      areas: [B, A],
      escolhida: null,
      pintar: true,
      estilo: ESTILO,
      ...opcoes
    })

  it('V8-CMP-072: a de maior precedência por cima, a parcial tracejada e os nomes por cima de tudo', () => {
    const { contornos, pinturas } = colecoesDasAreas([B, A], ESTILO)
    expect(contornos.features.map(f => [f.properties.id, f.properties.parcial])).toEqual([['a', true], ['b', false]])
    expect(pinturas.features[0].geometry).toEqual(A.pintura)
    // sem nada a pintar, só o contorno
    const vazia = { ...A, pintura: { type: 'MultiPolygon', coordinates: [] } }
    expect(colecoesDasAreas([B, vazia], ESTILO).pinturas.features.map(f => f.properties.id)).toEqual(['b'])
    const camadas = montar({}).layers.map(camada => camada.id)
    expect(camadas[0]).toBe('ruas')
    expect(camadas.at(-1)).toBe('nomes')
    expect(camadas.indexOf('sombra')).toBeGreaterThan(camadas.indexOf('areas-tracejado'))
    expect(camadas.indexOf('escolhida-contorno')).toBeGreaterThan(camadas.indexOf('escolhida-halo'))
  })

  it('V8-CMP-072: a escolhida tem contorno, o resto escurece e as cores das outras recuam', () => {
    const sem = montar({})
    const com = montar({ escolhida: B })
    expect(sem.sources.escolhida.data.features).toEqual([])
    expect(com.sources.escolhida.data.features[0].properties.cor).toBe('#f08a00')
    expect(contem(com.sources.sombra.data.features[0].geometry, [5, 5])).toBe(false)
    expect(opacidades(true, true).pintura).toBeLessThan(opacidades(true).pintura)
    expect(opacidades(false, true)).toEqual({ pintura: 0, contorno: 0 })
    expect(colecoesDaEscolhida(null, ESTILO).sombra.features).toEqual([])
  })

  it('V8-CMP-078: as áreas de baixo ficam de leve, e com a cor normal na prévia', () => {
    const pintura = (camadas, id) => camadas.find(camada => camada.id === id).paint['fill-opacity']
    const leve = montar({ areas: [B], abaixo: [A] }).layers
    const previa = montar({ areas: [B], abaixo: [A], previa: true }).layers
    const ids = leve.map(camada => camada.id)
    expect(ids.indexOf('abaixo-pintura')).toBeLessThan(ids.indexOf('areas-pintura'))
    expect(pintura(leve, 'abaixo-pintura')).toBeLessThan(pintura(previa, 'abaixo-pintura'))
    // por cima de outras, a cor da área não pode se misturar com a de baixo
    expect(pintura(leve, 'areas-pintura')).toBeGreaterThan(opacidades(true).pintura)
    expect(opacidadesDeBaixo(true)).toEqual(opacidades(true))
  })

  it('V8-CMP-074, ZON-TEL-032: as cores vêm dos tokens, inclusive as dos nomes', () => {
    const camada = id => montar({}).layers.find(item => item.id === id)
    expect(camada('escolhida-contorno').paint['line-color']).toBe('#111111')
    expect(camada('escolhida-halo').paint['line-color']).toBe('#ffffff')
    expect(camada('sombra').paint['fill-color']).toBe('rgb(0 0 0 / 0.5)')
    expect(coresDosNomes(ESTILO)).toEqual({ forte: '#111111', suave: '#555555', halo: '#ffffff' })
    PECAS.forEach(peca => expect(ler(peca), peca).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(/i))
  })
})

describe('mapa de fundo', () => {
  it('V8-CMP-071, ZON-TEL-030, ZON-TEL-031: o arquivo está no repositório, e a data do crédito sai do nome dele', () => {
    const arquivo = path.join(RAIZ, 'src/assets', FUNDO.arquivo)
    const cabecalho = fs.readFileSync(arquivo).subarray(0, 127)
    expect(cabecalho.subarray(0, 7).toString()).toBe('PMTiles')
    // a área coberta, no cabeçalho do formato, tem o município inteiro (malha do IBGE)
    const [oeste, sul, leste, norte] = [102, 106, 110, 114].map(posicao => cabecalho.readInt32LE(posicao) / 1e7)
    expect(oeste).toBeLessThan(-52.31)
    expect(sul).toBeLessThan(-18.54)
    expect(leste).toBeGreaterThan(-51.15)
    expect(norte).toBeGreaterThan(-17.26)
    expect(creditoDoFundo('mapas/jatai-20270131.pmtiles')).toMatch(/© OpenStreetMap<\/a>, dados de 31\/01\/2027$/)
    Object.values(FUNDO.simbolos).forEach(nome =>
      ['.json', '.png', '@2x.json', '@2x.png'].forEach(fim =>
        expect(fs.existsSync(path.join(RAIZ, 'src/assets', nome + fim)), nome + fim).toBe(true)
      )
    )
  })

  it('V8-CMP-071: o endereço parte do módulo, do portal ou do servidor de desenvolvimento', () => {
    const doPortal = enderecoDoArquivo('mapas/x.pmtiles', 'https://portal.exemplo/static/v8/Mapa-1.js', '/static/v8/')
    expect(doPortal).toBe('https://portal.exemplo/static/v8/mapas/x.pmtiles')
  })

  it('V8-CMP-075, ZON-ROT-002, ZON-ROT-003, ZON-TEL-030: nada é pedido a servidor de terceiros', () => {
    PECAS.forEach(peca => {
      const enderecos = [...ler(peca).matchAll(/https?:\/\/[^\s"'`)]+/g)].map(achado => achado[0])
      expect(enderecos, peca).toEqual(peca.endsWith('fundo.js') ? ['https://www.openstreetmap.org/copyright'] : [])
    })
    expect(Object.hasOwn(montarEstilo({ camadasDoFundo: [], areas: [], escolhida: null, pintar: true, estilo: ESTILO }), 'glyphs')).toBe(false)
  })
})

describe('componente Mapa', () => {
  let mapa
  let flutuante
  const montados = []

  beforeEach(() => {
    mapa = new MapaFalso()
    flutuante = { setLngLat: vi.fn(() => flutuante), setText: vi.fn(() => flutuante), addTo: vi.fn(() => flutuante), remove: vi.fn() }
    motor.abrirFundo.mockReset().mockResolvedValue(LIMITES)
    motor.camadasDoFundo.mockReset().mockReturnValue([])
    motor.iniciar.mockReset().mockReturnValue(mapa)
    motor.rotuloFlutuante.mockReset().mockReturnValue(flutuante)
  })

  afterEach(() => {
    montados.splice(0).forEach(wrapper => wrapper.unmount())
    document.documentElement.removeAttribute('data-modo')
    vi.unstubAllGlobals()
  })

  async function montar(props = {}) {
    const wrapper = mount(Mapa, { props: { rotulo: 'Áreas', areas: [B, A], ...props }, attachTo: document.body })
    montados.push(wrapper)
    await flushPromises()
    return wrapper
  }

  it('V8-CMP-070: as bibliotecas só entram pelo motor, importado quando o mapa é montado', async () => {
    const externas = codigo => [...codigo.matchAll(/(?:from|import) '((?!~@|\.|vue)[^']+)'/g)].map(m => m[1])
    PECAS.filter(peca => !peca.endsWith('motor.js')).forEach(peca => expect(externas(ler(peca)), peca).toEqual([]))
    expect(new Set(externas(ler('src/componentes/mapas/motor.js')))).toEqual(
      new Set(['@protomaps/basemaps', 'maplibre-gl', 'maplibre-gl/dist/maplibre-gl-worker.mjs?url', 'pmtiles'])
    )
    const componente = ler('src/componentes/Mapa.vue')
    expect(componente).toMatch(/await import\('~@\/componentes\/mapas\/motor'\)/)
    const wrapper = await montar()
    expect(wrapper.find('[data-v8-mapa]').attributes()).toMatchObject({ role: 'region', 'aria-label': 'Áreas' })
  })

  it('V8-CMP-071, ZON-TEL-031: abre na vista pedida, na escolhida ou no recorte inteiro, com a folga', async () => {
    const opcoes = () => motor.iniciar.mock.calls.at(-1)[1]
    await montar({ folga: { left: 400 } })
    expect(opcoes()).toMatchObject({ limites: LIMITES, vista: LIMITES, embutido: false })
    expect(opcoes().folga.left).toBeGreaterThan(400)
    const vista = [-51.8, -17.9, -51.6, -17.8]
    await montar({ vista })
    expect(opcoes().vista).toEqual(vista)
    await montar({ vista, escolhida: 'b', embutido: true })
    expect(opcoes()).toMatchObject({ vista: [4, 4, 6, 6], embutido: true })
  })

  it('V8-CMP-072, ZON-TEL-012: escolher desenha o destaque e enquadra, sem viagem para quem pede menos movimento', async () => {
    const wrapper = await montar({ folga: { bottom: 300 } })
    await wrapper.setProps({ escolhida: 'b' })
    expect(mapa.fontes.escolhida.features).toHaveLength(1)
    expect(mapa.fitBounds.mock.calls[0][0]).toEqual([4, 4, 6, 6])
    expect(mapa.fitBounds.mock.calls[0][1].padding.bottom).toBeGreaterThan(300)
    expect(mapa.fitBounds.mock.calls[0][1].duration).toBeGreaterThan(0)
    vi.stubGlobal('matchMedia', consulta => ({ matches: consulta.includes('reduced-motion') }))
    await wrapper.setProps({ escolhida: 'a' })
    expect(mapa.fitBounds.mock.calls[1][1].duration).toBe(0)
    await wrapper.setProps({ escolhida: '' })
    expect(mapa.fontes.escolhida.features).toEqual([])
    expect(mapa.fitBounds).toHaveBeenCalledTimes(2)
  })

  it('V8-CMP-072: esconder as cores deixa só a escolhida', async () => {
    const wrapper = await montar()
    await wrapper.setProps({ pintar: false })
    expect(mapa.pinturas).toMatchObject({ 'areas-pintura:fill-opacity': 0, 'areas-contorno:line-opacity': 0, 'areas-tracejado:line-opacity': 0 })
  })

  it('V8-CMP-073: o clique escolhe a de maior precedência e avisa todas as do ponto', async () => {
    const wrapper = await montar()
    mapa.ouvintes.click({ lngLat: { lng: 5, lat: 5 } })
    mapa.ouvintes.click({ lngLat: { lng: 50, lat: 5 } })
    expect(wrapper.emitted('update:escolhida')).toEqual([['b'], ['']])
    expect(wrapper.emitted('ponto')).toEqual([[['b', 'a']], [[]]])
  })

  it('V8-CMP-073, ZON-TEL-015, ZON-TEL-083: o nome da área segue o ponteiro, como texto', async () => {
    await montar()
    const evento = { lngLat: { lng: 1, lat: 1 }, features: [{ properties: { nome: '<b>Área</b>' } }] }
    mapa.ouvintes['mousemove:areas-pintura'](evento)
    expect(flutuante.setText).toHaveBeenCalledWith('<b>Área</b>')
    expect(mapa.tela.style.cursor).toBe('pointer')
    mapa.ouvintes['mouseleave:areas-pintura']()
    expect(flutuante.remove).toHaveBeenCalled()
    PECAS.forEach(peca => expect(ler(peca), peca).not.toMatch(/v-html|innerHTML|setHTML/))
  })

  it('V8-CMP-078: o que chega antes de o estilo carregar é aplicado quando ele carrega', async () => {
    // com a aba escondida, as fontes só existem quando a pessoa volta a ela
    mapa.semEstilo = true
    const wrapper = await montar({ areas: [], abaixo: [] })
    await wrapper.setProps({ areas: [B], abaixo: [A], escolhida: 'b' })
    expect(mapa.fontes).toEqual({})
    mapa.semEstilo = false
    mapa.fitBounds.mockClear()
    mapa.ouvintes['style.load']()
    const ids = fonte => mapa.fontes[fonte].features.map(f => f.properties.id)
    expect([ids('pinturas'), ids('abaixo-pinturas')]).toEqual([['b'], ['a']])
    expect(mapa.fontes.escolhida.features).toHaveLength(1)
    // a câmera já estava no lugar
    expect(mapa.fitBounds).not.toHaveBeenCalled()
    await wrapper.setProps({ previa: true })
    expect(mapa.pinturas['abaixo-pintura:fill-opacity']).toBe(opacidadesDeBaixo(true).pintura)
  })

  it('V8-CMP-074, ZON-TEL-032: o mapa é refeito quando o modo da página muda', async () => {
    await montar()
    expect(motor.camadasDoFundo).toHaveBeenCalledWith(false, expect.objectContaining({ halo: expect.any(String) }))
    // os nomes em português, sem arquivo de letras: saem na fonte da página
    const codigo = ler('src/componentes/mapas/motor.js')
    expect(codigo).toMatch(/\{ lang: 'pt' \}/)
    expect(codigo).toMatch(/regular: 'Archivo'/)
    document.documentElement.setAttribute('data-modo', 'escuro')
    await flushPromises()
    expect(mapa.setStyle).toHaveBeenCalledTimes(1)
  })

  it('V8-CMP-075: a falha é avisada, e o mapa é descartado ao desmontar', async () => {
    motor.iniciar.mockImplementation(() => {
      throw new Error('sem WebGL')
    })
    expect((await montar()).emitted('falha')).toHaveLength(1)
    motor.abrirFundo.mockRejectedValueOnce(new Error('sem arquivo'))
    expect((await montar()).emitted('falha')).toHaveLength(1)
    motor.iniciar.mockReturnValue(mapa)
    motor.iniciar.mockImplementation(() => mapa)
    const wrapper = await montar()
    wrapper.unmount()
    montados.pop()
    expect(mapa.remove).toHaveBeenCalled()
  })

  it('V8-CMP-076: a ilha ds-mapas mostra as áreas, o painel e o aviso, sem requisição', async () => {
    expect(Object.hasOwn(ilhas, 'ds-mapas')).toBe(true)
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    const ilha = mount(DsMapas, { attachTo: document.body })
    montados.push(ilha)
    await flushPromises()
    const componente = ilha.findComponent(Mapa)
    expect(componente.props()).toMatchObject({ embutido: true, escolhida: '' })
    await ilha.findAll('.v8-mapa-item')[1].trigger('click')
    expect(componente.props('escolhida')).toBe('b')
    const css = ler('src/css/temas/oficial/mapa.css')
    const classes = new Set([...css.matchAll(/\.(v8-mapa-[a-z]+)/g)].map(achado => achado[1]))
    // de fora, as da tela cheia e as que a biblioteca cria
    ;['v8-mapa-pagina', 'v8-mapa-texto', 'v8-mapa-tela', 'v8-mapa-seta', 'v8-mapa-rotulo'].forEach(nome => classes.delete(nome))
    classes.forEach(nome => expect(ilha.html(), nome).toContain(nome))
    expect(fetch).not.toHaveBeenCalled()
  })

  it('V8-DS-026: a ilha ds-mapas fica na seção "Mapas", com o aviso sem JavaScript', () => {
    const parcial = fs.readFileSync(path.resolve(RAIZ, '../../_templates/v8/v8/partials/ds/mapas.html'), 'utf8')
    expect(parcial).toMatch(/{% v8_island "ds-mapas" %}\s*<p class="v8-alerta v8-alerta-aviso">/)
  })
})
