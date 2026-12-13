// A tela do mapa do zoneamento (docs/specs/zoneamento/tela.md). O motor do mapa é trocado por um
// dublê: aqui se confere o menu, a ficha, a busca, o endereço e o que o mapa recebe.
import fs from 'fs'
import path from 'path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import Mapa from '~@/componentes/Mapa.vue'
import * as motor from '~@/componentes/mapas/motor'
import { ilhas } from '~@/core/ilhas'
import MapaDoZoneamento from '~@/modules/zoneamento/ilhas/MapaDoZoneamento.vue'
import { areasDoMapa, chave, dataEmPortugues, enderecoDaZona, filtrarTipos, listarZonas, partirTexto } from '~@/modules/zoneamento/zonas'

vi.mock('~@/componentes/mapas/motor', () => ({
  abrirFundo: vi.fn(),
  camadasDoFundo: vi.fn(() => []),
  iniciar: vi.fn(),
  rotuloFlutuante: vi.fn(() => ({ remove: vi.fn() }))
}))

const RAIZ = path.resolve(__dirname, '../..')
const ler = relativo => fs.readFileSync(path.join(RAIZ, relativo), 'utf8')
const PERIGOSO = '<img src=x onerror=alert(1)>'

const item = (papel, texto, extra = {}) => ({ papel, rotulo: '2', texto, redacao: '', desde: '2010-06-28', endereco: `/ta/1/text#${papel}`, ...extra })
const zona = (slug, nome, precedencia, extra = {}) => ({
  slug,
  nome,
  precedencia,
  faixa: false,
  hectares: 327.4,
  conferencia: { valor: 'em_conferencia', rotulo: 'Em conferência' },
  desatualizada: false,
  avisos: [],
  observacao: '',
  trechos: [],
  itens: [item('memorial', 'Memorial descritivo - começa na Rua Goiás.')],
  desde: '2010-06-28',
  fonte: 'Desenho em CAD da Prefeitura',
  leis: [],
  ...extra
})

function dados(extra = {}) {
  return {
    tipos: [
      { sigla: 'ZR-01', nome: 'Zona Residencial I', cor: '--cor-zoneamento-zr-01', outra_lei: false, zonas: [zona('zr1', 'ZR I (§ 1º)', 2)] },
      {
        sigla: 'ZE',
        nome: 'Zona Estrutural',
        cor: '--cor-zoneamento-ze',
        outra_lei: false,
        zonas: [
          zona('ze', 'ZE (§ 2º)', 0, {
            conferencia: { valor: 'divergente', rotulo: 'Divergente' },
            desatualizada: true,
            avisos: ['Sem memorial vigente.'],
            observacao: 'Conferir na Prefeitura.',
            leis: ['Lei nº 1/2018', 'Lei nº 2/2023'],
            itens: [item('conceituacao', PERIGOSO, { redacao: 'Lei nº 3996/2018' })]
          }),
          zona('faixa', 'Lotes da Alameda Azul (§ 1º)', 1, {
            faixa: true,
            trechos: ['Os lotes da Alameda Azul pertencem à Zona Estrutural.'],
            itens: [item('memorial', 'Texto inteiro. Os lotes da Alameda Azul pertencem à Zona Estrutural.')]
          })
        ]
      }
    ],
    escolhida: '',
    enderecos: { pagina: '/zoneamento', desenhos: '/v8/zoneamento/desenhos/', portal: '/' },
    ...extra
  }
}

const quadrado = (a, b) => ({ type: 'MultiPolygon', coordinates: [[[[a, a], [b, a], [b, b], [a, b], [a, a]]]] })
const DESENHOS = {
  zr1: { geometria: quadrado(0, 10), pintura: { type: 'MultiPolygon', coordinates: [] } },
  ze: { geometria: quadrado(4, 6) },
  faixa: { geometria: quadrado(5, 9) }
}

class MapaFalso {
  constructor() {
    this.ouvintes = {}
    this.remove = vi.fn()
    this.fitBounds = vi.fn()
  }

  on(evento, camada, funcao) {
    this.ouvintes[evento] = funcao || camada
  }

  once() {}

  getSource() {
    return { setData: vi.fn() }
  }

  getLayer() {
    return null
  }

  getCanvas() {
    return { style: {} }
  }
}

describe('funções da tela', () => {
  it('ZON-TEL-022: a busca não liga para acento nem caixa, e olha o nome e o texto', () => {
    const { tipos } = dados()
    const achadas = busca => filtrarTipos(tipos, busca).flatMap(tipo => tipo.zonas.map(z => z.slug))
    expect(chave('Goiás ÇÃ')).toBe('goias ca')
    expect(achadas('RUA goias')).toEqual(['zr1'])
    expect(achadas('estrutural')).toEqual(['ze', 'faixa'])
    expect(achadas('  ')).toEqual(['zr1', 'ze', 'faixa'])
    // a faixa responde pelo trecho que a criou, e não pelo texto inteiro da zona de onde saiu
    expect(achadas('inteiro')).toEqual([])
    expect(achadas('xyz')).toEqual([])
  })

  it('ZON-TEL-011: o mapa recebe as áreas na precedência do servidor, com a parte que cada uma pinta', () => {
    const areas = areasDoMapa(listarZonas(dados().tipos), { ...DESENHOS, sobra: { geometria: quadrado(0, 1) } })
    expect(areas.map(area => area.id)).toEqual(['ze', 'faixa', 'zr1'])
    expect(areas[2]).toMatchObject({ nome: 'ZR I (§ 1º)', cor: '--cor-zoneamento-zr-01', pintura: { coordinates: [] } })
    expect(Object.hasOwn(areas[0], 'pintura')).toBe(false)
  })

  it('ZON-TEL-023: o título que já está no texto da lei sai em destaque, sem mudar o texto', () => {
    expect(partirTexto('Memorial /Descritivo - 1 - Área')).toEqual({ inicio: 'Memorial /Descritivo', resto: ' - 1 - Área' })
    expect(partirTexto('1 - Conceituação: São áreas')).toEqual({ inicio: '1 - Conceituação', resto: ': São áreas' })
    expect(partirTexto('Exclui-se do item 2')).toEqual({ inicio: '', resto: 'Exclui-se do item 2' })
    expect(dataEmPortugues('2010-06-28')).toBe('28/06/2010')
    expect(dataEmPortugues('')).toBe('')
    expect(enderecoDaZona('/zoneamento', 'zr1')).toBe('/zoneamento?zona=zr1')
    expect(enderecoDaZona('/zoneamento', '')).toBe('/zoneamento')
  })
})

describe('ilha do mapa do zoneamento', () => {
  let mapa
  let pedidos
  let montada

  beforeEach(() => {
    window.history.replaceState(null, '', '/zoneamento')
    mapa = new MapaFalso()
    motor.abrirFundo.mockReset().mockResolvedValue([-52, -18, -51, -17])
    motor.iniciar.mockReset().mockReturnValue(mapa)
    pedidos = vi.fn(async () => new Response(JSON.stringify({ zonas: DESENHOS }), { headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', pedidos)
    vi.stubGlobal('requestAnimationFrame', funcao => funcao())
  })

  afterEach(() => {
    montada?.unmount()
    montada = null
    vi.unstubAllGlobals()
  })

  async function montar(extra) {
    montada = mount(MapaDoZoneamento, { props: { dados: dados(extra) }, attachTo: document.body })
    await flushPromises()
    return montada
  }

  it('ZON-TEL-001: a ilha está registrada, e a tela ocupa a janela, sem rolagem da página', async () => {
    expect(Object.hasOwn(ilhas, 'zoneamento-mapa')).toBe(true)
    const css = ler('src/css/temas/oficial/mapa.css')
    expect(css).toMatch(/\.v8-mapa-tela \{\s*position: fixed;\s*inset: 0;/)
    expect(css).toMatch(/\.v8-nua:has\(> \.v8-mapa-pagina\) \{[^}]*padding: 0;/)
    const tela = await montar()
    expect(tela.find('[data-zon-tela].v8-mapa-tela').exists()).toBe(true)
  })

  it('ZON-TEL-002: com JavaScript, o texto do Django só aparece se a ilha demorar', () => {
    const css = ler('src/css/temas/oficial/mapa.css')
    expect(css).toMatch(/@media \(scripting: enabled\) \{\s*\.v8-mapa-texto \{\s*visibility: hidden;\s*animation-name: v8-mapa-mostra;\s*animation-delay: var\(--duracao-espera\);/)
  })

  it('ZON-TEL-003: pede as geometrias uma vez, ao JSON do v8', async () => {
    const tela = await montar()
    expect(pedidos).toHaveBeenCalledTimes(1)
    expect(new URL(pedidos.mock.calls[0][0], 'http://x').pathname).toBe('/v8/zoneamento/desenhos/')
    expect(tela.findComponent(Mapa).props('areas')).toHaveLength(3)
  })

  it('ZON-TEL-005: o aviso fica à vista, com o painel aberto ou recolhido', async () => {
    const tela = await montar()
    const aviso = () => tela.find('.v8-mapa-aviso')
    expect(aviso().text()).toBe('Mapa informativo: vale o texto da lei.')
    await tela.find('[data-zon-recolher]').trigger('click')
    expect(aviso().isVisible()).toBe(true)
  })

  it('ZON-TEL-006: volta ao portal', async () => {
    const volta = (await montar()).find('header a')
    expect([volta.text(), volta.attributes('href')]).toEqual(['Voltar ao portal', '/'])
  })

  it('ZON-TEL-010: abre na cidade, com as cores, e a chave as esconde', async () => {
    const tela = await montar()
    const componente = tela.findComponent(Mapa)
    expect(componente.props('pintar')).toBe(true)
    expect(componente.props('vista')).toHaveLength(4)
    await tela.find('[role="switch"]').trigger('click')
    expect(componente.props('pintar')).toBe(false)
  })

  it('ZON-TEL-013: o clique no mapa escolhe a zona e lista as outras do ponto', async () => {
    const tela = await montar()
    mapa.ouvintes.click({ lngLat: { lng: 5.5, lat: 5.5 } })
    await flushPromises()
    expect(tela.find('[data-zon-ficha] h2').text()).toBe('ZE (§ 2º)')
    const vizinhas = () => tela.findAll('[data-zon-vizinhas] button').map(b => b.text())
    expect(vizinhas()).toEqual(['Lotes da Alameda Azul (§ 1º)', 'ZR I (§ 1º)'])
    // ir para uma delas mantém a lista do ponto
    await tela.findAll('[data-zon-vizinhas] button')[1].trigger('click')
    expect(tela.find('[data-zon-ficha] h2').text()).toBe('ZR I (§ 1º)')
    expect(vizinhas()).toEqual(['ZE (§ 2º)', 'Lotes da Alameda Azul (§ 1º)'])
  })

  it('ZON-TEL-014: clicar fora das zonas ou fechar a ficha desfaz a escolha', async () => {
    const tela = await montar({ escolhida: 'ze' })
    expect(tela.find('[data-zon-ficha]').exists()).toBe(true)
    mapa.ouvintes.click({ lngLat: { lng: 50, lat: 50 } })
    await flushPromises()
    expect(tela.find('[data-zon-ficha]').exists()).toBe(false)
    await tela.find('[data-zon-item="ze"]').trigger('click')
    await tela.find('[data-zon-voltar]').trigger('click')
    expect(tela.find('[data-zon-ficha]').exists()).toBe(false)
  })

  it('ZON-TEL-016: pela lista, com botões, rótulos e o foco no lugar', async () => {
    const tela = await montar()
    const botoes = tela.findAll('[data-zon-item]')
    expect(botoes.every(botao => botao.element.tagName === 'BUTTON')).toBe(true)
    // a cor é decorativa: o tipo e a divergência estão escritos
    expect(tela.findAll('[data-zon-tipo]').map(tipo => tipo.attributes('aria-label'))).toEqual(['ZR-01, Zona Residencial I', 'ZE, Zona Estrutural'])
    expect(tela.find('[data-zon-item="ze"]').text()).toContain('Divergente')
    expect(tela.find('[data-v8-mapa]').attributes('aria-label')).toBe('Mapa das zonas urbanas de Jataí')
    await botoes[0].trigger('click')
    await flushPromises()
    expect(document.activeElement).toBe(tela.find('[data-zon-ficha] h2').element)
    await tela.find('[data-zon-voltar]').trigger('click')
    await flushPromises()
    expect(document.activeElement).toBe(tela.find('[data-zon-item="zr1"]').element)
  })

  it('ZON-TEL-017: sem o mapa, ficam a lista, as fichas e o aviso', async () => {
    motor.iniciar.mockImplementation(() => {
      throw new Error('sem WebGL')
    })
    const tela = await montar()
    expect(tela.find('[data-zon-falha]').attributes('role')).toBe('alert')
    expect(tela.findComponent(Mapa).exists()).toBe(false)
    expect(tela.find('[role="switch"]').exists()).toBe(false)
    await tela.find('[data-zon-item="ze"]').trigger('click')
    expect(tela.find('[data-zon-ficha]').exists()).toBe(true)
  })

  it('ZON-TEL-017: sem as geometrias, também', async () => {
    pedidos.mockImplementation(async () => new Response('{}', { status: 500 }))
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const tela = await montar()
    expect(tela.find('[data-zon-falha]').exists()).toBe(true)
    expect(tela.findAll('[data-zon-item]')).toHaveLength(3)
    vi.restoreAllMocks()
  })

  it('ZON-TEL-020: grupos por tipo com a cor do mapa, e o painel recolhe', async () => {
    const tela = await montar()
    expect(tela.findAll('[data-zon-tipo] h2').map(h2 => h2.text())).toEqual(['ZR-01 · Zona Residencial I', 'ZE · Zona Estrutural'])
    expect(ler('src/modules/zoneamento/componentes/MenuDasZonas.vue')).toMatch(/class="v8-mapa-cor"\s*:style="{ background: `var\(\$\{tipo\.cor\}\)` }"/)
    const botao = tela.find('[data-zon-recolher]')
    const corpo = tela.find('.v8-mapa-corpo')
    expect([botao.attributes('aria-expanded'), botao.attributes('aria-controls')]).toEqual(['true', corpo.attributes('id')])
    await botao.trigger('click')
    expect(corpo.isVisible()).toBe(false)
    expect(botao.attributes('aria-label')).toBe('Abrir o painel')
    // escolher uma zona no mapa abre de novo
    mapa.ouvintes.click({ lngLat: { lng: 5.5, lat: 5.5 } })
    await flushPromises()
    expect(corpo.isVisible()).toBe(true)
  })

  it('ZON-TEL-012, ZON-TEL-021: a folga do mapa é o que o painel cobre, à esquerda ou embaixo', async () => {
    const caixa = { width: 384, height: 800, right: 396 }
    const medida = vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(() => caixa)
    const tela = await montar()
    const folga = () => tela.findComponent(Mapa).props('folga')
    expect(folga()).toMatchObject({ left: 396, bottom: 0 })
    Object.assign(caixa, { width: window.innerWidth, height: 440, right: window.innerWidth })
    window.dispatchEvent(new Event('resize'))
    expect(folga()).toMatchObject({ left: 0, bottom: 440 })
    medida.mockRestore()
    const css = ler('src/css/temas/oficial/mapa.css')
    expect(css).toMatch(/\.v8-mapa-painel \{[^}]*inset: auto 0 0;[^}]*max-height: 55dvh;/)
    expect(css).toMatch(/@media \(width >= 48rem\) \{[\s\S]*\.v8-mapa-painel \{\s*inset: 0\.75rem auto auto 0\.75rem;/)
  })

  it('ZON-TEL-023, ZON-TEL-025: a ficha traz a situação, os avisos, o texto com a lei e a fonte', async () => {
    const ficha = (await montar({ escolhida: 'ze' })).find('[data-zon-ficha]')
    const texto = ficha.text().replace(/\s+/g, ' ')
    ;[
      'ZE (§ 2º)',
      'Divergente',
      'Zona Estrutural · 327,4 ha',
      'A lei mudou depois deste desenho.',
      'Sem memorial vigente.',
      'Conferir na Prefeitura.',
      'Redação dada pela Lei nº 3996/2018',
      'Desenho: Desenho em CAD da Prefeitura'
    ].forEach(parte => expect(texto).toContain(parte))
    expect(texto).toMatch(/com Lei nº 1\/2018 e Lei nº 2\/2023\s*\.$/)
    expect(ficha.find('[data-zon-texto] a').attributes('href')).toBe('/ta/1/text#conceituacao')
  })

  it('ZON-TEL-023: na faixa, só o trecho que a criou, com o link para ele', async () => {
    const ficha = (await montar({ escolhida: 'faixa' })).find('[data-zon-ficha]')
    expect(ficha.find('[data-zon-trechos] p').text()).toBe('Os lotes da Alameda Azul pertencem à Zona Estrutural.')
    expect(ficha.find('[data-zon-trechos] a').text()).toBe('Redação original, de 28/06/2010')
    expect(ficha.find('[data-zon-texto]').exists()).toBe(false)
  })

  it('ZON-TEL-024: a zona fica no endereço, e o voltar do navegador a desfaz', async () => {
    const tela = await montar()
    await tela.find('[data-zon-item="zr1"]').trigger('click')
    expect(window.location.search).toBe('?zona=zr1')
    window.history.replaceState(null, '', '/zoneamento')
    window.dispatchEvent(new PopStateEvent('popstate'))
    await flushPromises()
    expect(tela.find('[data-zon-ficha]').exists()).toBe(false)
    window.history.replaceState(null, '', '/zoneamento?zona=nao-existe')
    window.dispatchEvent(new PopStateEvent('popstate'))
    await flushPromises()
    expect(tela.find('[data-zon-ficha]').exists()).toBe(false)
  })

  it('ZON-TEL-083: o texto da lei entra como texto', async () => {
    const tela = await montar({ escolhida: 'ze' })
    expect(tela.find('[data-zon-texto]').text()).toContain(PERIGOSO)
    expect(tela.find('[data-zon-texto] img').exists()).toBe(false)
    ;['ilhas/MapaDoZoneamento', 'componentes/MenuDasZonas', 'componentes/FichaDaZona'].forEach(nome =>
      expect(ler(`src/modules/zoneamento/${nome}.vue`)).not.toMatch(/v-html|innerHTML/)
    )
  })
})
