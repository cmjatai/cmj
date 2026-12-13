// A revisão de um arquivo do zoneamento (docs/specs/zoneamento/atualizacao.md). O motor do mapa é
// trocado por um dublê: aqui se confere a espera, as escolhas, as decisões e a publicação.
import fs from 'fs'
import path from 'path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import Mapa from '~@/componentes/Mapa.vue'
import * as motor from '~@/componentes/mapas/motor'
import { ilhas } from '~@/core/ilhas'
import { ir } from '~@/core/navegacao'
import RevisaoDoArquivo from '~@/modules/zoneamento/ilhas/RevisaoDoArquivo.vue'
import { agrupar, areasDaRevisao, destinosPossiveis, frasesDoBalanco, proximaPendente, tituloDaMudanca } from '~@/modules/zoneamento/revisao'

vi.mock('~@/componentes/mapas/motor', () => ({
  abrirFundo: vi.fn(),
  camadasDoFundo: vi.fn(() => []),
  iniciar: vi.fn(),
  rotuloFlutuante: vi.fn(() => ({ remove: vi.fn() }))
}))
vi.mock('~@/core/navegacao', () => ({ ir: vi.fn(), recarregar: vi.fn() }))
const confirmar = vi.fn()
vi.mock('~@/overlays/useModal', () => ({ useModal: () => ({ confirm: confirmar }) }))

const PASTA = path.resolve(__dirname, '../../src/modules/zoneamento')
const PERIGOSO = '<img src=x onerror=alert(1)>'
const ENDERECOS = Object.fromEntries(
  ['pagina', 'revisao', 'mapa', 'situacao', 'escolhas', 'decisao', 'grupo', 'zona', 'publicar'].map(nome => [nome, `/${nome}/`])
)
const quadrado = { type: 'MultiPolygon', coordinates: [[[[0, 0], [1, 0], [1, 1], [0, 0]]]] }

const mudanca = (chave, de, para, hectares, extra = {}) => ({
  chave, ordem: chave, de, para, hectares, diverge: false, geometria: quadrado, atingidas: [{ zona: 1, hectares }], sobrepostas: [], indicada: null, sugestoes: [], ...extra
})
const decisao = (valor = 'pendente', extra = {}) => ({ decisao: valor, destino: null, lei: '', publicada: false, ...extra })

const TIPOS = [
  { sigla: 'ZR-01', nome: 'Residencial I', cor: '--cor-zoneamento-zr-01' },
  { sigla: 'ZE', nome: 'Estrutural', cor: '--cor-zoneamento-ze' }
]
const ZONAS = [
  { chave: 1, slug: 'zr1', nome: 'ZR I', tipo: 'ZR-01', hectares: 100 },
  { chave: 2, slug: 'ze', nome: 'ZE, Parte I', tipo: 'ZE', hectares: 900 },
  { chave: 3, slug: 'ze-b', nome: 'ZE, Rua B', tipo: 'ZE', hectares: 4 },
  { chave: 4, slug: 'ze-c', nome: 'ZE, por cima', tipo: 'ZE', hectares: 2, por_cima: true }
]
const BALANCO = { aceitas: 0, sem_decisao: 4, sem_lei: 0, saem_do_mapa: 0, mudam: [], saem: [] }

function revisao(extra = {}) {
  return {
    situacao: 'em_revisao',
    mensagem: '',
    edita: true,
    camadas: [{ nome: 'zoneamentos', areas: 64, usada: true }],
    combinacoes: [],
    tipos: TIPOS,
    mudancas: [
      mudanca(1, 'ZR-01', 'ZE', 9, { sugestoes: [2] }),
      mudanca(2, 'ZR-01', 'ZE', 3),
      mudanca(3, 'ZR-01', 'ZE', 2, { diverge: true }),
      mudanca(4, 'ZR-01', '', 1)
    ],
    textos: { 1: [PERIGOSO], 2: ['Memorial da ZE.'] },
    dispositivos: [{ chave: 7, rotulo: 'Lei 3068/2010, § 1º' }],
    decisoes: { 1: decisao(), 2: decisao(), 3: decisao(), 4: decisao() },
    zonas: ZONAS,
    balanco: BALANCO,
    retrato: 'r1',
    ...extra
  }
}

describe('funções da revisão', () => {
  it('ZON-ATU-030, ZON-ATU-026: agrupa por tipo de antes e de agora, com a lei posterior à parte', () => {
    const { mudancas, decisoes } = revisao()
    const grupos = agrupar(mudancas, { ...decisoes, 2: decisao('aceita') })
    expect(grupos.map(grupo => [grupo.titulo, grupo.diverge, grupo.mudancas.length, grupo.semDecisao])).toEqual([
      ['ZR-01 → ZE', false, 2, 1],
      ['ZR-01 → ZE', true, 1, 1],
      ['ZR-01 → sem zona', false, 1, 1]
    ])
    expect(agrupar(mudancas, { ...decisoes, 2: decisao('aceita') }, 'aceita').map(grupo => grupo.mudancas[0].chave)).toEqual([2])
    expect(tituloDaMudanca(mudanca(9, 'ZE', 'ZE', 1))).toBe('ZE, de uma zona para outra')
  })

  it('ZON-ATU-025: as zonas do tipo novo que encostam na área vêm à frente', () => {
    const { encostam, outras } = destinosPossiveis(ZONAS, 'ZE', [3, 99])
    expect(encostam.map(zona => zona.chave)).toEqual([3])
    expect(outras.map(zona => zona.chave)).toEqual([2, 4])
  })

  it('ZON-ATU-035: a prévia só tem as aceitas, na cor do tipo novo', () => {
    const { mudancas, decisoes } = revisao()
    expect(areasDaRevisao(mudancas, decisoes, TIPOS)).toHaveLength(4)
    const previa = areasDaRevisao(mudancas, { ...decisoes, 1: decisao('aceita') }, TIPOS, { previa: true })
    expect(previa.map(area => [area.id, area.cor])).toEqual([['1', '--cor-zoneamento-ze']])
  })

  it('ZON-ATU-043: o balanço diz o que muda, o que sai e o que fica para depois', () => {
    const frases = frasesDoBalanco({ aceitas: 3, sem_decisao: 2, sem_lei: 1, saem_do_mapa: 1.5, mudam: ['A', 'B'], saem: ['C'] })
    expect(frases).toEqual([
      '2 zonas mudam de desenho: A, B.',
      '1 zona fica sem desenho e sai do mapa: C.',
      '1,5 ha saem da zona em que estão, sem ir para outra.',
      '1 mudança aceita não indica a lei: a zona que recebe a área vai aparecer como divergente.',
      '2 mudanças ficam sem decisão: o mapa não muda ali, e você pode publicar de novo depois.'
    ])
  })

  it('ZON-ATU-030: depois de decidir, segue para a próxima sem decisão, dando a volta', () => {
    const { mudancas, decisoes } = revisao()
    expect(proximaPendente(mudancas, { ...decisoes, 2: decisao('recusada') }, 1)).toBe(3)
    expect(proximaPendente(mudancas, { 1: decisao(), 2: decisao('aceita'), 3: decisao('aceita'), 4: decisao('aceita') }, 4)).toBe(1)
    expect(proximaPendente(mudancas, { 1: decisao('aceita'), 2: decisao('aceita'), 3: decisao('aceita'), 4: decisao('aceita') }, 4)).toBeNull()
  })
})

describe('ilha da revisão', () => {
  let respostas
  let pedidos
  let montada

  beforeEach(() => {
    const mapa = { on: vi.fn(), once: vi.fn(), remove: vi.fn(), fitBounds: vi.fn(), getSource: () => ({ setData: vi.fn() }), getLayer: () => null }
    motor.abrirFundo.mockReset().mockResolvedValue([-52, -18, -51, -17])
    motor.iniciar.mockReset().mockReturnValue(mapa)
    ir.mockReset()
    confirmar.mockReset().mockResolvedValue(true)
    respostas = { '/revisao/': revisao(), '/mapa/': { zonas: { zr1: { geometria: quadrado } } } }
    pedidos = []
    vi.stubGlobal('fetch', vi.fn(async (url, opcoes = {}) => {
      const endereco = new URL(url, 'http://x').pathname
      pedidos.push([opcoes.method || 'GET', endereco, opcoes.body ? JSON.parse(opcoes.body) : null])
      const resposta = typeof respostas[endereco] === 'function' ? respostas[endereco]() : respostas[endereco]
      const [status, corpo] = Array.isArray(resposta) ? resposta : [200, resposta || {}]
      return new Response(JSON.stringify(corpo), { status, headers: { 'Content-Type': 'application/json' } })
    }))
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })

  afterEach(() => {
    montada?.unmount()
    montada = null
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  async function montar(situacao = 'em_revisao', dados = {}) {
    montada = mount(RevisaoDoArquivo, { props: { dados: { situacao, enderecos: ENDERECOS, ...dados } }, attachTo: document.body })
    await flushPromises()
    return montada
  }

  const postados = () => pedidos.filter(([metodo]) => metodo === 'POST').map(([, endereco, corpo]) => [endereco, corpo])

  it('ZON-ATU-010: confere a situação e recarrega quando a tarefa termina', async () => {
    vi.useFakeTimers()
    respostas['/situacao/'] = { situacao: 'lendo', parado: false }
    const tela = await montar('lendo')
    expect(tela.find('[data-zon-espera]').attributes('role')).toBe('status')
    await vi.advanceTimersByTimeAsync(4000)
    expect(ir).not.toHaveBeenCalled()
    respostas['/situacao/'] = { situacao: 'em_revisao', parado: false }
    await vi.advanceTimersByTimeAsync(4000)
    expect(ir).toHaveBeenCalledWith('/pagina/')
    expect(pedidos.every(([, endereco]) => endereco === '/situacao/')).toBe(true)
  })

  it('ZON-ATU-010: para na primeira recusa de acesso e no limite de conferências', async () => {
    vi.useFakeTimers()
    respostas['/situacao/'] = [404, { detail: 'x' }]
    const tela = await montar('publicando')
    await vi.advanceTimersByTimeAsync(60000)
    expect(pedidos).toHaveLength(1)
    expect(tela.text()).toContain('Recarregue para continuar')
    tela.unmount()
    pedidos = []
    respostas['/situacao/'] = { situacao: 'lendo', parado: false }
    const outra = await montar('lendo')
    await vi.advanceTimersByTimeAsync(4000 * 200)
    expect(pedidos).toHaveLength(90)
    expect(outra.text()).toContain('demorando')
  })

  it('ZON-ATU-006, ZON-ATU-010: a tarefa parada aponta o botão da página, e a conferência acaba', async () => {
    vi.useFakeTimers()
    respostas['/situacao/'] = { situacao: 'publicando', parado: true }
    const tela = await montar('publicando')
    await vi.advanceTimersByTimeAsync(60000)
    expect(pedidos).toHaveLength(1)
    expect(tela.find('[data-zon-espera]').text()).toContain('Outras ações')
  })

  it('ZON-ATU-010: sem revisão a mostrar, a ilha fica vazia e não pede nada', async () => {
    for (const situacao of ['falhou', 'referencia', 'sem_mudancas']) {
      const tela = await montar(situacao)
      expect(tela.text(), situacao).toBe('')
      tela.unmount()
    }
    expect(pedidos).toEqual([])
    // o descartado ainda mostra o que tinha, só para leitura
    respostas['/revisao/'] = revisao({ situacao: 'descartado', edita: false })
    expect((await montar('descartado')).findAll('[data-zon-mudanca]')).toHaveLength(4)
  })

  it('ZON-ATU-006: a camada ou o tipo escolhido errado pode ser trocado', async () => {
    const combinacoes = [
      { combinacao: 'A|1', areas: 1, hectares: 8, tipo: null, origem: 'pessoa', sugestao: '' },
      { combinacao: 'B|2', areas: 3, hectares: 9, tipo: 'ZR-01', origem: 'legenda', sugestao: '' }
    ]
    const camadas = [{ nome: 'zoneamentos', areas: 4, usada: true }, { nome: 'outra', areas: 9, usada: false }]
    respostas['/revisao/'] = revisao({ situacao: 'sem_mudancas', mudancas: [], combinacoes, camadas })
    expect((await montar('sem_mudancas')).find('[data-zon-trocar]').exists()).toBe(false)
    montada.unmount()
    const tela = await montar('sem_mudancas', { refaz: true })
    const troca = tela.find('[data-zon-trocar]')
    expect(pedidos).toEqual([])
    expect(troca.text()).toContain('as decisões já tomadas nele são apagadas')
    troca.element.open = true
    await troca.trigger('toggle')
    await flushPromises()
    const form = troca.find('form')
    const enviar = form.find('button[type=submit]')
    // o que vale hoje já vem escolhido, inclusive o "ignorar"; sem troca, não há o que enviar
    expect(form.findAll('select').map(campo => campo.element.value)).toEqual(['-', 'ZR-01'])
    expect(enviar.element.disabled).toBe(true)
    await form.findAll('select')[1].setValue('ZE')
    await form.trigger('submit')
    await flushPromises()
    expect(postados()).toEqual([['/escolhas/', { camadas: [], tipos: { 'B|2': 'ZE' }, confirma: true }]])
    expect(ir).toHaveBeenCalledWith('/pagina/')
    tela.unmount()
    const outra = await montar('sem_mudancas', { refaz: true })
    outra.find('[data-zon-trocar]').element.open = true
    await outra.find('[data-zon-trocar]').trigger('toggle')
    await flushPromises()
    const caixas = outra.findAll('[role=checkbox]')
    await caixas[0].trigger('click')
    await caixas[1].trigger('click')
    // os tipos de uma camada não valem para outra
    expect(outra.find('select').exists()).toBe(false)
    await outra.find('form').trigger('submit')
    await flushPromises()
    expect(postados().at(-1)).toEqual(['/escolhas/', { camadas: ['outra'], tipos: {}, confirma: false }])
  })

  it('ZON-ATU-030, ZON-ATU-062: a lista abre a mudança, com o texto de quem perde e o foco no título', async () => {
    const tela = await montar()
    expect(Object.hasOwn(ilhas, 'zoneamento-revisao')).toBe(true)
    expect(tela.findComponent(Mapa).props()).toMatchObject({ embutido: true, previa: false })
    expect(tela.findComponent(Mapa).props('abaixo').map(area => area.id)).toEqual(['zr1'])
    const botao = tela.find('[data-zon-mudanca="1"]')
    expect(botao.element.tagName).toBe('BUTTON')
    await botao.trigger('click')
    await flushPromises()
    const ficha = tela.find('[data-zon-mudanca-aberta]')
    expect(document.activeElement).toBe(ficha.find('h2').element)
    expect(ficha.text()).toContain(PERIGOSO)
    expect(ficha.find('img').exists()).toBe(false)
    expect(tela.findComponent(Mapa).props('escolhida')).toBe('1')
  })

  it('ZON-ATU-025, ZON-ATU-031, ZON-ATU-034: nenhum destino vem escolhido, e cada decisão vai na hora', async () => {
    const tela = await montar()
    await tela.find('[data-zon-mudanca="1"]').trigger('click')
    expect(tela.find('[data-zon-destino]').element.selectedOptions[0].textContent.trim()).toBe('Escolha a zona')
    respostas['/decisao/'] = [400, { detail: 'x', errors: { destino: ['Escolha a zona que recebe a área.'] }, non_field_errors: [] }]
    await tela.find('[data-zon-aceitar]').trigger('click')
    await flushPromises()
    expect(tela.find('[data-zon-erro]').text()).toBe('Escolha a zona que recebe a área.')
    respostas['/decisao/'] = { situacao: 'em_revisao', decisoes: { ...revisao().decisoes, 1: decisao('aceita', { destino: 2 }) }, zonas: ZONAS, balanco: { ...BALANCO, aceitas: 1 }, retrato: 'r2' }
    await tela.find('[data-zon-destino]').setValue(2)
    await tela.find('[data-zon-decisao] input').setValue('Lei 5')
    await tela.find('[data-zon-aceitar]').trigger('click')
    await flushPromises()
    expect(postados().at(-1)).toEqual(['/decisao/', { mudanca: 1, decisao: 'aceita', destino: 2, lei: 'Lei 5' }])
    // seguiu para a próxima sem decisão
    expect(tela.find('[data-zon-mudanca-aberta] h2').text()).toContain('2.')
  })

  it('ZON-ATU-030, ZON-ATU-035: com a prévia ligada, a mudança aberta continua no mapa', async () => {
    const aceitas = { ...revisao().decisoes, 1: decisao('aceita', { destino: 2 }) }
    respostas['/revisao/'] = revisao({ balanco: { ...BALANCO, aceitas: 1 }, decisoes: aceitas })
    const tela = await montar()
    const mapa = tela.findComponent(Mapa)
    await tela.find('[role=switch]').trigger('click')
    expect(mapa.props('previa')).toBe(true)
    expect(mapa.props('areas')).toHaveLength(1)
    await tela.find('[data-zon-mudanca="2"]').trigger('click')
    expect(mapa.props('previa')).toBe(false)
    expect(mapa.props('areas').map(area => area.id)).toContain('2')
    await tela.find('[data-zon-voltar]').trigger('click')
    expect(mapa.props('previa')).toBe(true)
    // sem nenhuma aceita não há prévia: o mapa não pode ficar vazio
    respostas['/decisao/'] = { situacao: 'em_revisao', decisoes: revisao().decisoes, zonas: ZONAS, balanco: BALANCO, retrato: 'r2' }
    await tela.find('[data-zon-mudanca="1"]').trigger('click')
    await tela.find('[data-zon-pendente]').trigger('click')
    await flushPromises()
    expect(document.activeElement).toBe(tela.find('[data-zon-mudanca-aberta] h2').element)
    await tela.find('[data-zon-voltar]').trigger('click')
    expect(mapa.props('areas')).toHaveLength(4)
  })

  it('ZON-ATU-062: ao voltar, a lista fica onde estava, com o foco no item', async () => {
    const tela = await montar()
    const painel = tela.find('.zon-revisao-painel').element
    painel.scrollTop = 420
    await tela.find('[data-zon-mudanca="3"]').trigger('click')
    await flushPromises()
    expect(painel.scrollTop).toBe(0)
    await tela.find('[data-zon-voltar]').trigger('click')
    await flushPromises()
    expect(painel.scrollTop).toBe(420)
    expect(document.activeElement).toBe(tela.find('[data-zon-mudanca="3"]').element)
    // decidida a última, o foco também não se perde, mesmo fora da lista filtrada
    await tela.find('[data-zon-filtro]').setValue('pendente')
    await tela.find('[data-zon-mudanca="3"]').trigger('click')
    const todas = Object.fromEntries([1, 2, 3, 4].map(chave => [chave, decisao('recusada')]))
    respostas['/decisao/'] = { situacao: 'em_revisao', decisoes: todas, zonas: ZONAS, balanco: { ...BALANCO, sem_decisao: 0 }, retrato: 'r2' }
    await tela.find('[data-zon-recusar]').trigger('click')
    await flushPromises()
    expect(tela.find('[data-zon-mudanca-aberta]').exists()).toBe(false)
    expect(document.activeElement).toBe(tela.find('[data-zon-filtro]').element)
  })

  it('ZON-ATU-025, ZON-ATU-040: na zona desenhada por cima, a ficha diz que ninguém perde a área', async () => {
    const tela = await montar()
    await tela.find('[data-zon-mudanca="1"]').trigger('click')
    expect(tela.text()).toContain('Quem perde a área')
    await tela.find('[data-zon-destino]').setValue(4)
    expect(tela.text()).not.toContain('Quem perde a área')
    expect(tela.text()).toContain('Nenhuma zona perde a área')
    expect(tela.find('[data-zon-por-cima]').text()).toContain('continuam como estão')
  })

  it('ZON-ATU-025, ZON-ATU-039: a ficha diz que outras zonas há ali e o que se vê delas depois', async () => {
    const sobrepostas = [{ zona: 2, aparece: true }, { zona: 3, aparece: false }]
    respostas['/revisao/'] = revisao({ mudancas: [
      mudanca(1, '', 'ZE', 9, { atingidas: [], sobrepostas }),
      mudanca(2, 'ZR-01', '', 9, { sobrepostas: [{ zona: 3, aparece: false }] })
    ] })
    const tela = await montar()
    await tela.find('[data-zon-mudanca="1"]').trigger('click')
    // nenhuma perde, mas isso não é dizer que não há zona ali
    expect(tela.text()).toContain('Nenhuma zona perde a área')
    const textos = () => tela.findAll('[data-zon-sobreposta]').map(linha => linha.text())
    expect(textos()).toEqual([
      'ZE, Parte I: é desenhada por cima das outras e continua aparecendo.',
      'ZE, Rua B: continua só com o contorno.'
    ])
    await tela.find('[data-zon-destino]').setValue(2)
    expect(textos()).toHaveLength(1)
    await tela.find('[data-zon-voltar]').trigger('click')
    await tela.find('[data-zon-mudanca="2"]').trigger('click')
    expect(textos()).toEqual(['ZE, Rua B: é de outro parágrafo da lei e passa a aparecer.'])
  })

  it('ZON-ATU-022, ZON-ATU-031: a zona que o arquivo indica já vem escolhida, e o grupo a respeita', async () => {
    const mudancas = [mudanca(1, 'ZR-01', 'ZE', 9, { indicada: 2 }), mudanca(2, 'ZR-01', 'ZE', 3, { indicada: 3 }), mudanca(3, 'ZR-01', 'ZE', 1)]
    respostas['/revisao/'] = revisao({ mudancas, decisoes: { 1: decisao('pendente', { destino: 2 }), 2: decisao('recusada'), 3: decisao() } })
    const tela = await montar()
    const grupo = () => tela.find('[data-zon-decidir-grupo]')
    expect(grupo().find('[data-zon-indicadas]').text()).toContain('já diz a zona de 1')
    expect(grupo().find('select').exists()).toBe(true)
    // a recusada perdeu o destino, e a indicação do arquivo continua à mão
    await tela.find('[data-zon-mudanca="2"]').trigger('click')
    expect(tela.find('[data-zon-indicada]').text()).toContain('ZE, Rua B')
    expect(tela.find('[data-zon-destino]').element.selectedOptions[0].textContent.trim()).toBe('ZE, Rua B')
    tela.unmount()
    respostas['/revisao/'] = revisao({ mudancas: mudancas.slice(0, 2), decisoes: { 1: decisao('pendente', { destino: 2 }), 2: decisao('pendente', { destino: 3 }) } })
    const todas = await montar()
    // todas têm a sua: não há destino a escolher
    expect(todas.find('[data-zon-decidir-grupo] select').exists()).toBe(false)
    expect(todas.find('[data-zon-indicadas]').text()).toContain('de cada uma')
  })

  it('ZON-ATU-032: a área que ficou sem zona é aceita sem destino, com o aviso', async () => {
    const tela = await montar()
    await tela.find('[data-zon-mudanca="4"]').trigger('click')
    expect(tela.find('[data-zon-destino]').exists()).toBe(false)
    expect(tela.text()).toContain('Aceitar tira a área de quem a tem hoje')
  })

  it('ZON-ATU-031, ZON-ATU-026: o grupo é decidido de uma vez, com o destino na própria ação', async () => {
    const tela = await montar()
    // só o grupo com mais de uma sem decisão, e nunca o de lei posterior
    expect(tela.findAll('[data-zon-decidir-grupo]')).toHaveLength(1)
    expect(tela.text()).toContain('decida uma por uma')
    respostas['/grupo/'] = { situacao: 'em_revisao', decisoes: revisao().decisoes, zonas: ZONAS, balanco: BALANCO, retrato: 'r2', quantas: 2 }
    const grupo = tela.find('[data-zon-decidir-grupo]')
    await grupo.find('select').setValue(3)
    await grupo.find('input').setValue('Lei 8')
    await grupo.find('[data-zon-aceitar-grupo]').trigger('click')
    await flushPromises()
    expect(postados()).toEqual([['/grupo/', { de: 'ZR-01', para: 'ZE', decisao: 'aceita', destino: 3, lei: 'Lei 8' }]])
  })

  it('ZON-ATU-033: a zona criada vira o destino', async () => {
    const tela = await montar()
    await tela.find('[data-zon-mudanca="1"]').trigger('click')
    await tela.find('[data-zon-criar]').trigger('click')
    expect(document.activeElement).toBe(tela.find('[data-zon-nova-zona] input').element)
    await tela.find('[data-zon-nova-zona] button[type=button]').trigger('click')
    await flushPromises()
    expect(document.activeElement).toBe(tela.find('[data-zon-criar]').element)
    await tela.find('[data-zon-criar]').trigger('click')
    const form = tela.find('[data-zon-nova-zona]')
    respostas['/zona/'] = [400, { detail: 'x', errors: { nome: ['Já existe uma zona com este nome.'] }, non_field_errors: [] }]
    await form.find('input').setValue('ZE, Parte I')
    await form.find('select').setValue(7)
    await form.trigger('submit')
    await flushPromises()
    expect(form.text()).toContain('Já existe uma zona')
    respostas['/zona/'] = { situacao: 'em_revisao', decisoes: revisao().decisoes, zonas: [...ZONAS, { chave: 9, slug: 'n', nome: 'Nova', tipo: 'ZE', hectares: null }], balanco: BALANCO, retrato: 'r1', criada: 9 }
    await form.trigger('submit')
    await flushPromises()
    expect(postados().at(-1)).toEqual(['/zona/', { tipo: 'ZE', nome: 'ZE, Parte I', dispositivo: 7, citacao: '' }])
    expect(tela.find('[data-zon-destino]').element.selectedOptions[0].textContent.trim()).toBe('Nova')
    expect(document.activeElement).toBe(tela.find('[data-zon-destino]').element)
  })

  it('ZON-ATU-043: publica com as decisões que a página mostrou, depois de confirmar', async () => {
    respostas['/revisao/'] = revisao({ balanco: { ...BALANCO, aceitas: 1, sem_decisao: 3, mudam: ['ZR I'] }, decisoes: { ...revisao().decisoes, 1: decisao('aceita', { destino: 2 }) } })
    const tela = await montar()
    const botao = tela.find('[data-zon-publicar-botao]')
    expect(botao.text()).toBe('Publicar 1 mudança no mapa')
    confirmar.mockResolvedValueOnce(false)
    await botao.trigger('click')
    await flushPromises()
    expect(postados()).toEqual([])
    respostas['/publicar/'] = [400, { detail: 'x', errors: {}, non_field_errors: ['As decisões mudaram.'] }]
    await botao.trigger('click')
    await flushPromises()
    expect(tela.find('[data-zon-erro-publicar]').text()).toContain('As decisões mudaram.')
    expect(confirmar.mock.calls[0][0].mensagem).toContain('1 zona muda de desenho: ZR I.')
    respostas['/publicar/'] = { situacao: 'publicando' }
    await botao.trigger('click')
    await flushPromises()
    expect(postados().at(-1)).toEqual(['/publicar/', { retrato: 'r1' }])
    expect(tela.find('[data-zon-espera]').text()).toContain('mapa está sendo atualizado')
  })

  it('ZON-ATU-043, ZON-ATU-044: recusada a publicação, a página passa a mostrar as decisões de agora', async () => {
    respostas['/revisao/'] = revisao({ balanco: { ...BALANCO, aceitas: 1 }, decisoes: { ...revisao().decisoes, 1: decisao('aceita', { destino: 2 }) } })
    const tela = await montar()
    respostas['/publicar/'] = [400, { detail: 'x', errors: {}, non_field_errors: ['As decisões mudaram.'] }]
    respostas['/revisao/'] = revisao({ retrato: 'r9' })
    await tela.find('[data-zon-publicar-botao]').trigger('click')
    await flushPromises()
    // a outra pessoa desfez a única aceita: some o botão, e o motivo fica
    expect(tela.find('[data-zon-publicar-botao]').exists()).toBe(false)
    expect(tela.find('[data-zon-erro-publicar]').text()).toBe('As decisões mudaram.')
    expect(tela.find('[data-zon-publicar]').text()).toContain('Nada aceito')
    tela.unmount()
    // o arquivo saiu da revisão: a seção some, e o motivo continua na tela
    respostas['/revisao/'] = revisao({ balanco: { ...BALANCO, aceitas: 1 } })
    const outra = await montar()
    respostas['/revisao/'] = revisao({ edita: false })
    await outra.find('[data-zon-publicar-botao]').trigger('click')
    await flushPromises()
    expect(outra.find('[data-zon-publicar]').exists()).toBe(false)
    expect(outra.find('[data-zon-erro-publicar]').attributes('role')).toBe('alert')
  })

  it('ZON-ATU-027: o arquivo superado só mostra, sem decidir nem publicar', async () => {
    respostas['/revisao/'] = revisao({ edita: false })
    const tela = await montar()
    expect(tela.find('[data-zon-publicar]').exists()).toBe(false)
    expect(tela.find('[data-zon-decidir-grupo]').exists()).toBe(false)
    await tela.find('[data-zon-mudanca="1"]').trigger('click')
    expect(tela.find('[data-zon-aceitar]').exists()).toBe(false)
  })

  it('ZON-ATU-011, ZON-ATU-013: a leitura que parou pede a camada ou o tipo, e continua', async () => {
    const combinacoes = [
      { combinacao: 'A|1', areas: 1, hectares: 8, tipo: null, sugestao: 'ZE', geometria: quadrado },
      { combinacao: 'B|2', areas: 3, hectares: 9, tipo: 'ZR-01', sugestao: '' }
    ]
    respostas['/revisao/'] = revisao({ situacao: 'a_completar', mudancas: [], combinacoes })
    const tela = await montar('a_completar', { refaz: true })
    const form = tela.find('[data-zon-escolhas]')
    expect(form.text()).toContain('hoje, no mapa: ZE')
    expect(tela.findComponent(Mapa).props('areas').map(area => area.id)).toEqual(['A|1'])
    // a sugestão não vem escolhida: só a pessoa decide
    expect(form.find('button[type=submit]').element.disabled).toBe(true)
    await form.find('select').setValue('-')
    await form.trigger('submit')
    await flushPromises()
    expect(postados()).toEqual([['/escolhas/', { camadas: [], tipos: { 'A|1': null }, confirma: true }]])
    expect(ir).toHaveBeenCalledWith('/pagina/')
    tela.unmount()
    respostas['/revisao/'] = revisao({ situacao: 'a_completar', mudancas: [], camadas: [{ nome: 'ZONAS 2026', areas: 70, usada: false }] })
    const outra = await montar('a_completar', { refaz: true })
    // sem camada escolhida, a pergunta é uma só
    expect(outra.find('[data-zon-trocar]').exists()).toBe(false)
    await outra.find('[role=checkbox]').trigger('click')
    await outra.find('[data-zon-escolhas]').trigger('submit')
    await flushPromises()
    expect(postados().at(-1)).toEqual(['/escolhas/', { camadas: ['ZONAS 2026'], tipos: {}, confirma: false }])
    outra.unmount()
    // superado por um mais novo, não pergunta o que o servidor vai recusar
    const superado = await montar('a_completar', { refaz: false })
    expect(superado.find('[data-zon-escolhas]').exists()).toBe(false)
    expect(superado.text()).toContain('só para leitura')
  })

  it('ZON-ATU-062: sem o mapa, a revisão continua pela lista', async () => {
    motor.iniciar.mockImplementation(() => {
      throw new Error('sem WebGL')
    })
    const tela = await montar()
    expect(tela.text()).toContain('O mapa não abriu')
    expect(tela.findAll('[data-zon-mudanca]')).toHaveLength(4)
  })

  it('ZON-ATU-087: nada do desenho entra como HTML', () => {
    const arquivos = ['componentes', 'ilhas'].flatMap(pasta => fs.readdirSync(path.join(PASTA, pasta)).map(nome => path.join(PASTA, pasta, nome)))
    arquivos.forEach(arquivo => expect(fs.readFileSync(arquivo, 'utf8'), arquivo).not.toMatch(/v-html|innerHTML/))
  })
})
