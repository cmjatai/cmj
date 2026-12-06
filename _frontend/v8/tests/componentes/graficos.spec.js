// Componente de gráficos (docs/specs/v8/componentes.md, grupo "Gráficos", V8-CMP-060 a 068, e
// docs/specs/v8/ds.md, V8-DS-020). O ECharts é trocado por um dublê: o que se confere aqui é o
// `option` montado, o tema lido dos tokens e o ciclo de vida.
import fs from 'fs'
import path from 'path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import Grafico from '~@/componentes/Grafico.vue'
import { iniciar } from '~@/componentes/graficos/motor'
import { formatarValor, montarOpcao, temaDosTokens, TOKENS_DA_PALETA } from '~@/componentes/graficos/opcao'
import { ilhas } from '~@/core/ilhas'
import DsGraficos from '~@/modules/ds/ilhas/DsGraficos.vue'
import { RAIZ } from './apoio'

vi.mock('~@/componentes/graficos/motor', () => ({ iniciar: vi.fn() }))

const ler = relativo => fs.readFileSync(path.join(RAIZ, relativo), 'utf8')
const TOKENS = {
  '--cor-texto': '#111111',
  '--cor-texto-suave': '#555555',
  '--cor-borda': '#dddddd',
  '--cor-superficie': '#ffffff',
  '--cor-primaria': '#114d81',
  '--cor-info': '#0a6ebd',
  '--cor-sucesso': '#1e7b34',
  '--cor-aviso': '#a15c00',
  '--cor-perigo': '#b3261e',
  '--cor-realce': '#7a3fb0',
  '--cor-primaria-forte': '#0b3459'
}
const estiloFalso = tokens => ({ getPropertyValue: nome => tokens[nome] || '' })
const TEMA = temaDosTokens(estiloFalso(TOKENS))

function graficoFalso() {
  return { setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() }
}

describe('componente Grafico', () => {
  let falso
  const montados = []

  beforeEach(() => {
    falso = graficoFalso()
    iniciar.mockReset()
    iniciar.mockReturnValue(falso)
  })

  afterEach(() => {
    montados.splice(0).forEach(wrapper => wrapper.unmount())
    document.documentElement.removeAttribute('data-tema')
  })

  function montar(props) {
    const wrapper = mount(Grafico, { props, attachTo: document.body })
    montados.push(wrapper)
    return wrapper
  }

  it('V8-CMP-060: o ECharts entra por partes, com o renderizador SVG, numa peça própria', () => {
    const motor = ler('src/componentes/graficos/motor.js')
    expect([...motor.matchAll(/from '([^']+)'/g)].map(m => m[1])).toEqual([
      'echarts/core',
      'echarts/charts',
      'echarts/components',
      'echarts/renderers'
    ])
    expect(motor).toMatch(/SVGRenderer/)
    expect(motor).toMatch(/FunnelChart/)
    expect(motor).toMatch(/RadarChart/)
    expect(motor).toMatch(/renderer: 'svg'/)
    expect(motor).not.toMatch(/from 'echarts'/)
    const componente = ler('src/componentes/Grafico.vue')
    expect(componente).not.toMatch(/from 'echarts/)
    expect(componente).toMatch(/from '~@\/componentes\/graficos\/motor'/)
    const pacote = JSON.parse(ler('package.json'))
    expect(pacote.dependencies.echarts).toBeTruthy()
    expect(pacote.dependencies['vue-echarts']).toBeUndefined()
  })

  it('V8-CMP-061: os atalhos montam barras empilhadas com linha no segundo eixo, horizontal e rosca', () => {
    const opcao = montarOpcao(
      {
        tipo: 'barras',
        empilhado: true,
        categorias: [2024, 2025],
        series: [
          { nome: 'Aprovadas', valores: [3, 4] },
          { nome: 'Rejeitadas', valores: [1, 0] },
          { nome: 'Repasse', valores: [1000, 2500], tipo: 'linha', eixo: 1 }
        ],
        formato: 'quantidade',
        formatoSecundario: 'moeda'
      },
      TEMA
    )
    expect(opcao.xAxis).toMatchObject({ type: 'category', data: ['2024', '2025'] })
    expect(opcao.yAxis).toHaveLength(2)
    expect(opcao.series.map(s => [s.name, s.type, s.stack, s.yAxisIndex])).toEqual([
      ['Aprovadas', 'bar', 'total', 0],
      ['Rejeitadas', 'bar', 'total', 0],
      ['Repasse', 'line', undefined, 1]
    ])
    expect(opcao.legend.show).toBe(true)
    expect(opcao.yAxis[1].axisLabel.formatter(2500000)).toMatch(/R\$/)

    const deitado = montarOpcao({ horizontal: true, categorias: ['A'], series: [{ nome: 'V', valores: [1] }] }, TEMA)
    expect(deitado.xAxis.type).toBe('value')
    expect(deitado.yAxis.type).toBe('category')
    expect(deitado.legend.show).toBe(false)

    const rosca = montarOpcao({ tipo: 'rosca', categorias: ['A', 'B'], series: [{ nome: 'Valor', valores: [7, 3] }] }, TEMA)
    expect(rosca.series[0].type).toBe('pie')
    expect(rosca.series[0].data.map(d => [d.name, d.value])).toEqual([['A', 7], ['B', 3]])

    // o option recebido é mesclado por cima
    const rico = montarOpcao({ categorias: ['A'], series: [{ nome: 'V', valores: [1] }], opcao: { grid: { top: 99 } } }, TEMA)
    expect(rico.grid.top).toBe(99)
    expect(rico.grid.left).toBe(8)

    expect(formatarValor('1234.5', 'moeda')).toMatch(/R\$\s1\.234,50/)
    expect(formatarValor(45.25, 'percentual')).toBe('45,3%')
    expect(formatarValor(null, 'moeda')).toBe('')
  })

  it('V8-CMP-062: as cores saem dos tokens do tema, e o gráfico é refeito quando o tema muda', async () => {
    expect(TEMA.paleta).toEqual(TOKENS_DA_PALETA.map(token => TOKENS[token]).filter(Boolean))
    // primeiro as cores de matiz distinto, com um só azul (D13)
    expect(TOKENS_DA_PALETA.slice(0, 5)).toEqual(['--cor-primaria', '--cor-sucesso', '--cor-aviso', '--cor-perigo', '--cor-texto-suave'])
    expect(TEMA.texto).toBe('#111111')
    const opcao = montarOpcao(
      { categorias: ['A'], series: [{ nome: 'Ok', valores: [1], cor: '--cor-sucesso' }, { nome: 'Outra', valores: [2] }] },
      TEMA
    )
    expect(opcao.series[0].itemStyle.color).toBe('#1e7b34')
    expect(opcao.series[1].itemStyle.color).toBe(TEMA.paleta[1])
    expect(opcao.textStyle.color).toBe('#111111')
    // nenhuma cor literal no componente nem na montagem
    ;['src/componentes/Grafico.vue', 'src/componentes/graficos/opcao.js'].forEach(arquivo => {
      expect(ler(arquivo), arquivo).not.toMatch(/#[0-9a-fA-F]{3,8}\b|\brgba?\(/)
    })

    const wrapper = montar({ rotulo: 'Teste', categorias: ['A'], series: [{ nome: 'V', valores: [1] }] })
    await nextTick()
    expect(falso.setOption).toHaveBeenCalledTimes(1)
    document.documentElement.setAttribute('data-tema', 'terracota')
    await new Promise(resolve => setTimeout(resolve, 0))
    expect(falso.setOption).toHaveBeenCalledTimes(2)
    // e quando os dados mudam
    await wrapper.setProps({ series: [{ nome: 'V', valores: [2] }] })
    expect(falso.setOption).toHaveBeenCalledTimes(3)
    expect(falso.setOption.mock.calls[2][0].series[0].data).toEqual([2])
  })

  it('V8-CMP-063: acompanha o tamanho, tem rótulo e aria, e é descartado ao desmontar', async () => {
    const observados = []
    class ObservadorFalso {
      constructor(callback) {
        this.callback = callback
        observados.push(this)
      }

      observe() {}

      disconnect() {
        this.desligado = true
      }
    }
    vi.stubGlobal('ResizeObserver', ObservadorFalso)
    const wrapper = montar({ rotulo: 'Repasse por ano', categorias: ['A'], series: [{ nome: 'V', valores: [1] }] })
    await nextTick()
    expect(wrapper.find('figure').attributes('aria-label')).toBe('Repasse por ano')
    expect(falso.setOption.mock.calls[0][0].aria).toEqual({ enabled: true })
    observados[0].callback()
    expect(falso.resize).toHaveBeenCalled()
    wrapper.unmount()
    montados.pop()
    expect(falso.dispose).toHaveBeenCalled()
    expect(observados[0].desligado).toBe(true)
    vi.unstubAllGlobals()
  })

  it('V8-CMP-063: rótulos e legenda cabem na área, medidos na fonte em vigor', () => {
    const tema = temaDosTokens(estiloFalso({ ...TOKENS, 'font-family': 'Rawline, sans-serif' }))
    expect(tema.fonte).toBe('Rawline, sans-serif')
    expect(TEMA.fonte).toBe('sans-serif')
    const serie = [{ nome: 'V', valores: [1, 2] }]
    const longos = montarOpcao({ categorias: ['MINISTÉRIO DA INTEGRAÇÃO', 'B'], series: serie }, tema)
    expect(longos.textStyle.fontFamily).toBe('Rawline, sans-serif')
    expect(longos.grid).toMatchObject({ outerBoundsMode: 'same', outerBoundsContain: 'axisLabel' })
    expect(longos.grid.containLabel).toBeUndefined()
    expect(longos.xAxis.axisLabel).toMatchObject({ interval: 0, overflow: 'truncate', rotate: 35 })
    const curtos = montarOpcao({ categorias: ['2024', '2025'], series: serie }, tema)
    expect(curtos.xAxis.axisLabel.rotate).toBeUndefined()
    expect(curtos.xAxis.axisLabel.overflow).toBeUndefined()

    // a grade desce quando a legenda ocupa mais linhas
    const muitas = { categorias: ['A'], series: Array.from({ length: 7 }, (_, i) => ({ nome: `Série de nome longo ${i}`, valores: [i] })) }
    const larga = montarOpcao({ ...muitas, largura: 2000 }, tema)
    const estreita = montarOpcao({ ...muitas, largura: 300 }, tema)
    expect(estreita.grid.top).toBeGreaterThan(larga.grid.top)
    // na rosca, a legenda fica em cima e a rosca abaixo dela
    const rosca = montarOpcao({ tipo: 'rosca', categorias: ['A', 'B'], series: serie }, tema)
    expect(rosca.legend.top).toBe(0)
    expect(rosca.series[0].top).toBeGreaterThan(0)
  })

  it('V8-CMP-064: sem requisição e sem HTML recebido; a dica formata valores como texto', () => {
    ;['src/componentes/Grafico.vue', 'src/componentes/graficos/opcao.js', 'src/componentes/graficos/motor.js'].forEach(arquivo => {
      const codigo = ler(arquivo)
      expect(codigo, arquivo).not.toMatch(/\bfetch\(|XMLHttpRequest|http\/client|v-html|innerHTML/)
    })
    const opcao = montarOpcao({ categorias: ['<b>A</b>'], series: [{ nome: '<i>V</i>', valores: [1] }], formato: 'moeda' }, TEMA)
    expect(opcao.tooltip.formatter).toBeUndefined()
    expect(opcao.tooltip.valueFormatter(10)).toMatch(/R\$/)
  })

  it('V8-CMP-066: o funil mantém a ordem das etapas, numa cor, com o valor e a parte da primeira', () => {
    const opcao = montarOpcao(
      { tipo: 'funil', categorias: ['Recebidos', 'Aprovados', 'Entregues'], series: [{ nome: 'Pedidos', valores: [200, 50, 20] }] },
      TEMA
    )
    const [serie] = opcao.series
    expect(serie).toMatchObject({ type: 'funnel', sort: 'none', min: 0, max: 200 })
    expect(serie.data.map(d => [d.name, d.value])).toEqual([['Recebidos', 200], ['Aprovados', 50], ['Entregues', 20]])
    expect(serie.itemStyle.color).toBe(TEMA.paleta[0])
    expect(serie.label.formatter({ name: 'Aprovados', value: 50 })).toBe('Aprovados: 50 (25,0%)')
    expect(opcao.legend.show).toBe(false)
    expect(opcao.tooltip.trigger).toBe('item')
  })

  it('V8-CMP-067: o radar tem um eixo por categoria, uma área por série e cabe abaixo da legenda', () => {
    const series = [
      { nome: 'A', valores: [10, 40] },
      { nome: 'B', valores: [30, 20] }
    ]
    const proprio = montarOpcao({ tipo: 'radar', categorias: ['Volume', 'Valor'], series }, TEMA)
    // sem máximo, cada eixo vai ao maior valor dele
    expect(proprio.radar.indicator).toEqual([
      { name: 'Volume', min: 0, max: 30 },
      { name: 'Valor', min: 0, max: 40 }
    ])
    expect(proprio.series[0].type).toBe('radar')
    expect(proprio.series[0].data.map(d => [d.name, d.itemStyle.color])).toEqual([
      ['A', TEMA.paleta[0]],
      ['B', TEMA.paleta[1]]
    ])
    expect(proprio.legend.show).toBe(true)
    const fixo = montarOpcao({ tipo: 'radar', categorias: ['Volume', 'Valor'], series, maximo: 100, largura: 600, alturaEmPx: 400 }, TEMA)
    expect(fixo.radar.indicator.map(eixo => eixo.max)).toEqual([100, 100])
    // o centro desce abaixo da legenda, e o raio deixa espaço para os nomes dos eixos
    expect(fixo.radar.center[0]).toBe(300)
    expect(fixo.radar.center[1]).toBeGreaterThan(200)
    expect(fixo.radar.radius).toBeLessThan(200)
  })

  it('V8-CMP-068: faixas atrás das séries, fora da dica, com pontos em destaque, linha tracejada e limites do eixo', () => {
    const opcao = montarOpcao(
      {
        tipo: 'linhas',
        categorias: ['2023', '2024'],
        series: [
          { nome: 'Taxa', valores: [40, 90], destaques: [{ indice: 1, cor: '--cor-sucesso' }, 0] },
          { nome: 'Média', valores: [50, 50], tracejado: true }
        ],
        faixas: [{ nome: 'Limites de 3σ', inferior: [10, 20], superior: [90, null], cor: '--cor-aviso', degraus: true }],
        formato: 'percentual',
        minimo: 0,
        maximo: 100
      },
      TEMA
    )
    const [base, faixa, taxa, media] = opcao.series
    expect([base.stack, faixa.stack]).toEqual(['faixa-0', 'faixa-0'])
    expect(base.data).toEqual([10, 20])
    expect(faixa.data).toEqual([80, null])
    expect(faixa.areaStyle.color).toBe(TOKENS['--cor-aviso'])
    expect([base.tooltip.show, faixa.tooltip.show, base.step, faixa.step]).toEqual([false, false, 'middle', 'middle'])
    expect(faixa.z).toBeLessThan(taxa.z)
    // a legenda traz as séries e a faixa, sem a base
    expect(opcao.legend.data).toEqual(['Taxa', 'Média', 'Limites de 3σ'])
    expect(taxa.data[0]).toMatchObject({ value: 40, symbolSize: 11, itemStyle: { color: TOKENS['--cor-perigo'] } })
    expect(taxa.data[1]).toMatchObject({ value: 90, itemStyle: { color: TOKENS['--cor-sucesso'] } })
    expect(media.lineStyle).toEqual({ type: 'dashed' })
    expect(media.showSymbol).toBe(false)
    expect(Object.hasOwn(taxa, 'showSymbol')).toBe(false)
    expect(media.data).toEqual([50, 50])
    expect([opcao.yAxis[0].min, opcao.yAxis[0].max]).toEqual([0, 100])
  })

  it('V8-CMP-065: a ilha ds-graficos mostra barras, linha, rosca, Pareto, funil, radar e carta de controle, sem requisição', async () => {
    expect(Object.hasOwn(ilhas, 'ds-graficos')).toBe(true)
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    const ilha = mount(DsGraficos, { attachTo: document.body })
    montados.push(ilha)
    await nextTick()
    const graficos = ilha.findAllComponents(Grafico)
    expect(graficos.map(g => g.props('tipo'))).toEqual(['barras', 'linhas', 'rosca', 'barras', 'funil', 'radar', 'linhas'])
    expect(graficos[3].props('formatoSecundario')).toBe('percentual')
    expect(graficos[6].props('faixas')).toHaveLength(2)
    expect(fetch).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })

  it('V8-DS-020: a ilha ds-graficos fica na seção "Gráficos", com o aviso sem JavaScript', () => {
    const parcial = fs.readFileSync(path.resolve(RAIZ, '../../_templates/v8/v8/partials/ds/graficos.html'), 'utf8')
    expect(parcial).toMatch(/{% v8_island "ds-graficos" %}\s*<p class="v8-alerta v8-alerta-aviso">/)
  })
})
