// Espera do pacote de fotos (docs/specs/cms/pacote-galeria.md, CMS-PAC-044 e 045).
import fs from 'fs'
import path from 'path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { ilhas } from '~@/core/ilhas'
import { ir } from '~@/core/navegacao'
import { estadoDoPacote } from '~@/modules/cms/api'
import EsperaDoPacote from '~@/modules/cms/ilhas/EsperaDoPacote.vue'

vi.mock('~@/core/navegacao', () => ({
  ir: vi.fn(),
  recarregar: vi.fn(),
  abrirNovaAba: vi.fn(),
  caminhoAtual: vi.fn()
}))
vi.mock('~@/modules/cms/api', () => ({ estadoDoPacote: vi.fn() }))

const FONTE = path.resolve(__dirname, '../../src/modules/cms/ilhas/EsperaDoPacote.vue')
const SECOES = [
  '// 1. Imports',
  '// 2. Composables',
  '// 3. Props & Emits',
  '// 4. State & Refs',
  '// 5. Computed Properties',
  '// 6. Watchers',
  '// 7. Events & Lifecycle Hooks',
  '// 8. Functions'
]
const ENDERECO = '/noticias/sessao-solene.zip'
const INTERVALO = 10000

describe('ilha da espera do pacote de fotos', () => {
  let montado

  function montar(props = { endereco: ENDERECO, imagens: 55 }) {
    montado = mount(EsperaDoPacote, { props, attachTo: document.body })
    return montado
  }

  function situacao() {
    return montado.get('[data-cms="pacote-situacao"]')
  }

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    estadoDoPacote.mockReset()
    ir.mockReset()
  })

  afterEach(() => {
    montado?.unmount()
    montado = null
    vi.useRealTimers()
  })

  it('está no registro de ilhas e segue a ordem das seções do script setup', () => {
    expect(Object.keys(ilhas)).toContain('cms-pacote-espera')
    const fonte = fs.readFileSync(FONTE, 'utf8')
    const posicoes = SECOES.map(secao => fonte.indexOf(secao))
    expect(posicoes.every(posicao => posicao >= 0)).toBe(true)
    expect([...posicoes].sort((a, b) => a - b)).toEqual(posicoes)
    // só texto: nada de HTML montado a partir da resposta
    expect(fonte).not.toContain('v-html')
  })

  it('diz que o arquivo está sendo preparado, numa região de status, sem pedir para tentar de novo', () => {
    montar()
    expect(situacao().attributes('role')).toBe('status')
    expect(situacao().text()).toBe(
      'O arquivo com as 55 fotos está sendo preparado. O download começa sozinho assim que ele ficar pronto.'
    )
    expect(situacao().text()).not.toMatch(/tente de novo/i)
    expect(montado.find('a').exists()).toBe(false)
  })

  it('confere a cada 10 segundos, sem recarregar a página', async () => {
    estadoDoPacote.mockResolvedValue({ estado: 'espera', imagens: 55 })
    montar()
    await vi.advanceTimersByTimeAsync(INTERVALO - 1)
    expect(estadoDoPacote).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(estadoDoPacote).toHaveBeenCalledTimes(1)
    expect(estadoDoPacote).toHaveBeenCalledWith(ENDERECO)
    await vi.advanceTimersByTimeAsync(2 * INTERVALO)
    expect(estadoDoPacote).toHaveBeenCalledTimes(3)
    expect(ir).not.toHaveBeenCalled()
  })

  it('pronto, avisa, começa o download pela navegação comum e mostra o botão', async () => {
    estadoDoPacote.mockResolvedValueOnce({ estado: 'espera' }).mockResolvedValueOnce({ estado: 'pronto' })
    montar()
    await vi.advanceTimersByTimeAsync(2 * INTERVALO)
    expect(ir).toHaveBeenCalledWith(ENDERECO)
    expect(situacao().text()).toMatch(/^As fotos estão prontas/)
    const botao = montado.get('a')
    expect(botao.text()).toBe('Baixar as fotos')
    expect(botao.attributes('href')).toBe(ENDERECO)
    // e para de conferir
    await vi.advanceTimersByTimeAsync(5 * INTERVALO)
    expect(estadoDoPacote).toHaveBeenCalledTimes(2)
  })

  it('acima do limite, leva ao mesmo endereço, que mostra a página do limite', async () => {
    estadoDoPacote.mockResolvedValue({ estado: 'limite' })
    montar()
    await vi.advanceTimersByTimeAsync(INTERVALO)
    expect(ir).toHaveBeenCalledWith(ENDERECO)
    await vi.advanceTimersByTimeAsync(5 * INTERVALO)
    expect(estadoDoPacote).toHaveBeenCalledTimes(1)
  })

  it('depois de 60 conferências para e diz que está demorando; falha conta como conferência', async () => {
    estadoDoPacote.mockRejectedValueOnce(new Error('rede')).mockResolvedValue({ estado: 'espera' })
    montar()
    await vi.advanceTimersByTimeAsync(60 * INTERVALO)
    expect(estadoDoPacote).toHaveBeenCalledTimes(60)
    expect(situacao().text()).toMatch(/demorando mais que o esperado/)
    expect(montado.get('a').text()).toBe('Pedir as fotos de novo')
    await vi.advanceTimersByTimeAsync(10 * INTERVALO)
    expect(estadoDoPacote).toHaveBeenCalledTimes(60)
    expect(ir).not.toHaveBeenCalled()
  })

  it('desmontada, não confere mais', async () => {
    estadoDoPacote.mockResolvedValue({ estado: 'espera' })
    montar()
    montado.unmount()
    montado = null
    await vi.advanceTimersByTimeAsync(3 * INTERVALO)
    expect(estadoDoPacote).not.toHaveBeenCalled()
  })

  it('com uma foto, fala no singular', () => {
    montar({ endereco: ENDERECO, imagens: 1 })
    expect(situacao().text()).toMatch(/^O arquivo com 1 foto está sendo preparado/)
  })
})
