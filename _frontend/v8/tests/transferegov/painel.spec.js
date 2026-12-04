// Visão de painéis do explorador (docs/specs/transferegov/paineis.md, TGV-PAI-001, 009, 010 e
// 012). O motor do ECharts é trocado por um dublê: o que se confere é o que o componente recebe.
import { afterEach, describe, expect, it, vi } from 'vitest'
import Abas from '~@/componentes/Abas.vue'
import Grafico from '~@/componentes/Grafico.vue'
import IntervaloDeAnos from '~@/componentes/IntervaloDeAnos.vue'
import { iniciar } from '~@/componentes/graficos/motor'
import PainelDeTransferencias from '~@/modules/transferegov/componentes/PainelDeTransferencias.vue'
import { assentar, limparStores } from '../demo/apoio'
import {
  PAGINA,
  PERIODO,
  URL_LISTA,
  URL_PAINEL,
  montarExplorador,
  pedidosA,
  respostaLista,
  respostaPainel,
  simularServidor,
  texto
} from './apoio'

vi.mock('~@/componentes/graficos/motor', () => ({ iniciar: vi.fn() }))

describe('visão de painéis do explorador', () => {
  let montado

  afterEach(() => {
    montado?.wrapper.unmount()
    montado = null
    limparStores()
    vi.unstubAllGlobals()
  })

  it('TGV-PAI-001: a aba Painéis pede o JSON do painel com os mesmos filtros', async () => {
    iniciar.mockReturnValue({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() })
    const simulado = simularServidor()
    montado = await montarExplorador({ caminho: `${PAGINA}?uf=GO` })
    await assentar()
    const abas = montado.wrapper.findComponent(Abas)
    expect(abas.props('itens').map(item => item.rotulo)).toEqual(['Lista', 'Linha do tempo', 'Painéis'])
    abas.vm.$emit('update:modelValue', 'painel')
    await assentar()
    expect(montado.router.currentRoute.value.query).toMatchObject({ visao: 'painel', uf: 'GO' })
    expect(pedidosA(simulado, URL_PAINEL)).toEqual([{ uf: 'GO' }])
    expect(montado.wrapper.findComponent(PainelDeTransferencias).exists()).toBe(true)
  })

  it('TGV-PAI-009: indicadores em texto, com o calculado marcado, e os gráficos pelo componente do design system', async () => {
    iniciar.mockReturnValue({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() })
    const { mount } = await import('@vue/test-utils')
    const painel = mount(PainelDeTransferencias, { props: { resposta: respostaPainel() }, attachTo: document.body })
    await assentar()
    const indicadores = painel.findAll('[data-tgv-indicador]').map(item => texto(item.text()))
    expect(indicadores).toEqual([
      'Taxa de aprovação calculado 66,7%',
      'Empenhado R$ 1.500,00',
      'Prestação de contas atrasada calculado 0'
    ])
    // numa linha a partir da largura média, com o cartão do tamanho do conteúdo e o valor inteiro
    expect(painel.find('[data-tgv-painel]').classes()).toContain('@container')
    expect(painel.find('[data-tgv-indicadores]').classes()).toEqual(
      expect.arrayContaining(['grid-cols-1', '@lg:grid-cols-2', '@4xl:grid-flow-col', '@4xl:grid-cols-none', '@4xl:auto-cols-auto'])
    )
    expect(painel.find('[data-tgv-indicador] dd').classes()).toContain('whitespace-nowrap')
    // o valor centralizado no cartão, como nos totais do explorador; o rótulo, à esquerda
    painel.findAll('[data-tgv-indicador]').forEach(cartao => {
      expect(cartao.find('dd').classes()).toContain('text-center')
      expect(cartao.classes()).not.toContain('text-center')
      expect(cartao.find('dt').classes()).toEqual(expect.arrayContaining(['-mt-2', '-ml-2', 'mb-2']))
    })
    // com dois gráficos, cada um na sua metade; o terceiro, sozinho na linha, ocupa a linha inteira
    expect(painel.findAll('[data-tgv-grafico]').map(item => item.classes('lg:col-span-2'))).toEqual([false, false])
    const resposta = respostaPainel()
    resposta.painel.graficos.push({ ...resposta.painel.graficos[1], chave: 'execucao_por_ano', titulo: 'Execução financeira por ano' })
    await painel.setProps({ resposta })
    expect(painel.findAll('[data-tgv-grafico]').map(item => item.classes('lg:col-span-2'))).toEqual([false, false, true])
    const graficos = painel.findAllComponents(Grafico)
    expect(graficos).toHaveLength(1)
    expect(graficos[0].props()).toMatchObject({
      rotulo: 'Evolução anual por situação e repasse',
      tipo: 'barras',
      empilhado: true,
      formatoSecundario: 'moeda'
    })
    // gráfico sem dados vira texto
    expect(texto(painel.find('[data-tgv-grafico="por_modulo"]').text())).toBe('Repasse por módulo Sem dados para estes filtros.')
    painel.unmount()
  })

  it('TGV-PAI-010: o período é filtro do explorador, vai ao endereço e às visões, com ficha removível', async () => {
    iniciar.mockReturnValue({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() })
    // o servidor devolve os filtros que aplicou, com o período
    const comPeriodo = (url, resposta) => {
      const de = url.searchParams.get('de')
      const ate = url.searchParams.get('ate')
      return de ? { ...resposta, filtros: { uf: 'GO', de, ate }, periodo: { ...PERIODO, de: Number(de), ate: Number(ate), rotulo: `${de} a ${ate}` } } : resposta
    }
    const simulado = simularServidor({
      painel: url => comPeriodo(url, respostaPainel()),
      lista: url => comPeriodo(url, respostaLista())
    })
    montado = await montarExplorador({ caminho: `${PAGINA}?visao=painel&uf=GO`, inicial: respostaPainel(), visao: 'painel' })
    await assentar()
    const intervalo = montado.wrapper.find('[data-tgv-filtro="periodo"]').findComponent(IntervaloDeAnos)
    expect(intervalo.props()).toMatchObject({ min: 2015, max: 2026, hoje: 2026, modelValue: null })

    intervalo.vm.$emit('confirmar', [2022, 2026])
    await assentar()
    expect(montado.router.currentRoute.value.query).toMatchObject({ visao: 'painel', uf: 'GO', de: '2022', ate: '2026' })
    expect(pedidosA(simulado, URL_PAINEL).at(-1)).toEqual({ uf: 'GO', de: '2022', ate: '2026' })
    const ficha = montado.wrapper.findAll('.v8-ficha').find(item => item.text().includes('Período'))
    expect(texto(ficha.text())).toBe('Período: 2022 a 2026')
    expect(montado.wrapper.findComponent(IntervaloDeAnos).props('modelValue')).toEqual([2022, 2026])

    // trocar de visão leva o período junto
    montado.wrapper.findComponent(Abas).vm.$emit('update:modelValue', 'lista')
    await assentar()
    expect(pedidosA(simulado, URL_LISTA).at(-1)).toEqual({ uf: 'GO', de: '2022', ate: '2026' })

    // a ficha tira o período
    montado.wrapper.findAll('.v8-ficha').find(item => item.text().includes('Período')).find('button').trigger('click')
    await assentar()
    expect(montado.router.currentRoute.value.query.de).toBeUndefined()
    expect(montado.router.currentRoute.value.query.ate).toBeUndefined()
  })

  it('TGV-PAI-012: o controle é o IntervaloDeAnos do design system; o endereço só muda ao confirmar', async () => {
    iniciar.mockReturnValue({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() })
    simularServidor()
    montado = await montarExplorador({ caminho: `${PAGINA}?visao=painel&uf=GO`, inicial: respostaPainel(), visao: 'painel' })
    await assentar()
    const intervalo = montado.wrapper.findComponent(IntervaloDeAnos)
    // arrastar só move o deslizante
    intervalo.vm.$emit('update:modelValue', [2019, 2026])
    await assentar()
    expect(montado.router.currentRoute.value.query.de).toBeUndefined()
    expect(montado.wrapper.findComponent(IntervaloDeAnos).props('modelValue')).toEqual([2019, 2026])
    // "Tudo" sem período no endereço não navega
    const antes = montado.router.currentRoute.value.fullPath
    intervalo.vm.$emit('confirmar', null)
    await assentar()
    expect(montado.router.currentRoute.value.fullPath).toBe(antes)
  })
})
