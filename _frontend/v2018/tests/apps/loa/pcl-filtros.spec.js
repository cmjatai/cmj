import { shallowMount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import PrestacaoContaLoaLayout from '@/modules/loa/pcl/PrestacaoContaLoaLayout.vue'
import PclFiltros from '@/modules/loa/pcl/PclFiltros.vue'

const montar = () => shallowMount(PclFiltros, {
  propsData: {
    value: {
      dash_activated: true,
      unidade: null,
      entidade: null,
      parlamentares: null,
      situacao: [],
      emendas_tipos: [],
      ajustes: 'False',
      search: ''
    },
    loasChoice: [{ value: 2026, text: 2026 }, { value: 2025, text: 2025 }],
    selectedLoaIds: [2026],
    lockedLoaId: 2026
  }
})

describe('filtros da prestação de contas', () => {
  // o componente avisa a página de que os filtros estão carregando
  beforeEach(() => {
    window.loadingCMJ = vi.fn()
    window.unloadingCMJ = vi.fn()
  })
  afterEach(() => {
    delete window.loadingCMJ
    delete window.unloadingCMJ
  })

  it('LOA-PCL-093: o ícone de cada exercício leva à prestação de contas dele', () => {
    const links = montar().findAll('a.btn-change-principal').wrappers

    expect(links.map(a => a.attributes('href'))).toEqual([
      '/loa/2026/prestacaoconta',
      '/loa/2025/prestacaoconta'
    ])
    expect(links[0].attributes('title')).toBe('Tornar este exercício o principal')
  })

  it('LOA-PCL-107: o botão Exportar leva à URL atual com exportar, sem print e com tipo__in', () => {
    const original = window.location.href
    window.history.replaceState({}, '', '/loa/2026/prestacaoconta?print=True&emendas_tipos=1&emendas_tipos=2&search=abc')
    try {
      const a = montar().find('a.pcl-export-btn')
      const url = new URL(a.attributes('href'))

      expect(a.text()).toContain('Exportar')
      expect(a.attributes('target')).toBe('_blank')
      expect(url.searchParams.has('exportar')).toBe(true)
      expect(url.searchParams.has('print')).toBe(false)
      expect(url.searchParams.has('emendas_tipos')).toBe(false)
      expect(url.searchParams.getAll('tipo__in')).toEqual(['1', '2'])
      expect(url.searchParams.get('search')).toBe('abc')
    } finally {
      window.history.replaceState({}, '', original)
    }
  })
})

describe('filtros restaurados da URL pelo painel', () => {
  const metodos = PrestacaoContaLoaLayout.methods
  const painel = (query) => ({
    $route: { query },
    filters: ['situacao', 'emendas_tipos', 'search'],
    filters_value: { situacao: [], emendas_tipos: [], search: '' }
  })

  it('LOA-PCL-108: o tipo volta do "Retornar" da exportação em tipo__in, repetido ou separado por vírgula', () => {
    const repetido = painel({ tipo__in: ['10', '99'], search: 'abc' })
    metodos.applyQueryFilters.call(repetido)
    expect(repetido.filters_value.emendas_tipos).toEqual(['10', '99'])
    expect(repetido.filters_value.search).toBe('abc')

    const virgula = painel({ tipo__in: '10,99' })
    metodos.applyQueryFilters.call(virgula)
    expect(virgula.filters_value.emendas_tipos).toEqual(['10', '99'])
  })

  it('LOA-PCL-108: emendas_tipos, quando presente, vale no lugar de tipo__in', () => {
    const p = painel({ emendas_tipos: '0', tipo__in: '10' })
    metodos.applyQueryFilters.call(p)
    expect(p.filters_value.emendas_tipos).toEqual(['0'])
  })
})
