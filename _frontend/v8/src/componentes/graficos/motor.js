// Motor dos gráficos do v8 (docs/specs/v8/componentes.md, V8-CMP-060): o ECharts por partes, com o
// renderizador SVG. É a única peça que importa o ECharts; os testes a trocam por um dublê.
import * as echarts from 'echarts/core'
import { BarChart, FunnelChart, LineChart, PieChart, RadarChart } from 'echarts/charts'
import { AriaComponent, GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'

echarts.use([BarChart, FunnelChart, LineChart, PieChart, RadarChart, AriaComponent, GridComponent, LegendComponent, TooltipComponent, SVGRenderer])

// Inicia um gráfico no elemento e devolve a instância do ECharts.
export function iniciar(elemento) {
  return echarts.init(elemento, null, { renderer: 'svg' })
}
