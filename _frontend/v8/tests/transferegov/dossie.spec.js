// Dossiê da transferência: painel lateral, página própria, campos, eventos e histórico
// (docs/specs/transferegov/telas.md).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import LinhaDoTempo from '~@/componentes/LinhaDoTempo.vue'
import Sanfona from '~@/componentes/Sanfona.vue'
import Tabela from '~@/componentes/Tabela.vue'
import { ilhas } from '~@/core/ilhas'
import DossieDaTransferencia from '~@/modules/transferegov/componentes/DossieDaTransferencia.vue'
import PainelDoDossie from '~@/modules/transferegov/componentes/PainelDoDossie.vue'
import PaginaDoDossie from '~@/modules/transferegov/ilhas/PaginaDoDossie.vue'
import { respostaJson, simularFetch } from '../http/apoio'
import { assentar, comOverlay, overlayDeMentira } from '../demo/apoio'
import { respostaDossie, texto } from './apoio'

const URL_DOSSIE = '/v8/transferegov/transferencias/42/'

const montados = []
function montar(componente, opcoes = {}) {
  const wrapper = mount(componente, { attachTo: document.body, ...opcoes })
  montados.push(wrapper)
  return wrapper
}

// O texto de cada filho direto, na ordem.
function partes(wrapper) {
  return [...wrapper.element.children].map(filho => texto(filho.textContent))
}

function campo(wrapper, chave) {
  return wrapper.find(`[data-tgv-campo="${chave}"]`)
}

describe('dossiê da transferência', () => {
  afterEach(() => montados.splice(0).forEach(wrapper => wrapper.unmount()))

  it('TGV-TEL-017: o painel lateral pede o JSON do dossiê, mostra o dossiê e oferece a página própria', async () => {
    const fetch = simularFetch(() => respostaJson(respostaDossie()))
    const overlay = overlayDeMentira()
    const painel = montar(PainelDoDossie, { props: { endereco: URL_DOSSIE }, global: { provide: comOverlay(overlay) } })
    expect(painel.find('[role="status"]').text()).toBe('Carregando…')
    await assentar()
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe(URL_DOSSIE)
    expect(overlay.setTitle).toHaveBeenCalledWith('Convênio 942000/2024')
    expect(painel.findComponent(DossieDaTransferencia).props('dossie').id).toBe(42)
    expect(painel.find('[data-tgv-pagina-propria]').attributes('href')).toBe('/transferencias-federais/42')
  })

  it('TGV-TEL-017: falha ao pedir o dossiê mostra o erro e deixa tentar de novo', async () => {
    let falhar = true
    const fetch = simularFetch(() => (falhar ? respostaJson({ detail: 'Não encontrado.' }, 404) : respostaJson(respostaDossie())))
    const painel = montar(PainelDoDossie, { props: { endereco: URL_DOSSIE }, global: { provide: comOverlay(overlayDeMentira()) } })
    await assentar()
    expect(painel.find('[role="alert"]').exists()).toBe(true)
    expect(painel.findComponent(DossieDaTransferencia).exists()).toBe(false)
    falhar = false
    await painel.find('[role="alert"] button').trigger('click')
    await assentar()
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(painel.findComponent(DossieDaTransferencia).exists()).toBe(true)
  })

  it('TGV-TEL-040: campos com rótulo e valor formatado, situação ao lado do texto da fonte e ausência', () => {
    const dossie = montar(DossieDaTransferencia, { props: { dossie: respostaDossie({ ausente_desde: '2026-11-05' }) } })
    const rotulos = dossie.findAll('.v8-lista-dados dt').map(dt => dt.text())
    expect(rotulos).toEqual(['Número', 'Situação na fonte', 'Valor de repasse', 'Envio', 'Ano', 'Tipo de recebedor', 'Contrapartida'])
    expect(texto(campo(dossie, 'numero').text())).toBe('942000/2024')
    expect(texto(campo(dossie, 'situacao_fonte').text())).toBe('EM EXECUÇÃO')
    expect(texto(campo(dossie, 'repasse').text())).toBe('R$ 150.000,00')
    expect(texto(campo(dossie, 'envio').text())).toBe('10/03/2024')
    expect(texto(campo(dossie, 'ano').text())).toBe('2024')
    expect(texto(campo(dossie, 'contrapartida').text())).toBe('—')
    const situacao = dossie.find('[data-tgv-situacao]')
    expect(situacao.findComponent(Etiqueta).props('tom')).toBe('sucesso')
    expect(partes(situacao)).toEqual(['Situação (calculada):', 'Em execução'])
    expect(texto(dossie.find('[data-tgv-ausente]').text())).toBe('Ausente da fonte desde 05/11/2026.')
    expect(montar(DossieDaTransferencia, { props: { dossie: respostaDossie() } }).find('[data-tgv-ausente]').exists()).toBe(false)
  })

  it('TGV-TEL-071: o que o portal calcula aparece rotulado como calculado ou estimado', () => {
    const dossie = montar(DossieDaTransferencia, { props: { dossie: respostaDossie() } })
    expect(texto(campo(dossie, 'tipo_recebedor').text())).toBe('Município calculado')
    expect(campo(dossie, 'numero').text()).not.toContain('calculado')
    expect(partes(dossie.find('[data-tgv-prazo]'))).toEqual(['Prazo (calculado):', 'Em dia'])
    expect(dossie.find('.v8-linha-tempo-estimado-rotulo').text()).toBe('estimado')
  })

  it('TGV-TEL-041: a linha do tempo do registro e os eventos em ordem, com a origem e a vigência inconsistente', () => {
    const dossie = montar(DossieDaTransferencia, { props: { dossie: respostaDossie() } })
    expect(dossie.findComponent(LinhaDoTempo).props('linhas')).toHaveLength(1)
    const eventos = dossie.findAll('[data-tgv-eventos] li')
    expect(eventos.map(partes)).toEqual([
      ['Envio da proposta:', '10/03/2024', 'fonte'],
      ['Vigência:', '01/07/2024 a 30/06/2024', 'fonte', 'vigência inconsistente'],
      ['Fim projetado:', '30/06/2027', 'estimada']
    ])
    expect(eventos[1].find('[data-tgv-inconsistente]').classes()).toContain('v8-etiqueta-aviso')
    expect(eventos[2].findAllComponents(Etiqueta).map(e => e.props('tom'))).toEqual(['info'])
    expect(eventos[0].find('[data-tgv-inconsistente]').exists()).toBe(false)
  })

  it('TGV-TEL-042: o histórico lista as mudanças em ordem, com campo, antes, depois e data', () => {
    const dossie = montar(DossieDaTransferencia, { props: { dossie: respostaDossie() } })
    const historico = dossie.findAllComponents(Tabela).at(-1)
    expect(historico.findAll('th').map(th => th.text())).toEqual(['Campo', 'Antes', 'Depois', 'Em'])
    expect(historico.findAll('tbody tr').map(tr => tr.findAll('td').map(td => texto(td.text())))).toEqual([
      ['Situação', 'Em análise', 'Aprovada', '01/06/2024'],
      ['Valor de repasse', '—', '150000.00', '02/06/2024']
    ])
    // O histórico não é selecionável.
    expect(historico.find('tbody tr').attributes('tabindex')).toBeUndefined()

    const semMudancas = montar(DossieDaTransferencia, { props: { dossie: respostaDossie({ mudancas: [] }) } })
    expect(semMudancas.findAllComponents(Tabela).at(-1).find('tbody td').text()).toBe('Nenhuma mudança registrada.')
  })

  it('TGV-TEL-043: a página própria monta o mesmo dossiê com os dados da página, sem pedir ao servidor', async () => {
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    expect((await ilhas['transferegov-dossie']()).default).toBe(PaginaDoDossie)
    const pagina = montar(PaginaDoDossie, { props: { dossie: respostaDossie() } })
    await assentar()
    expect(pagina.findComponent(DossieDaTransferencia).props('dossie').titulo).toBe('Convênio 942000/2024')
    // Na página, os títulos das seções ficam abaixo do h1 do Django.
    expect(pagina.findAll('h2').map(h => h.text())).toEqual(['Dados da transferência', 'Linha do tempo', 'Histórico de mudanças'])
    expect(fetch).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })

  it('TGV-TEL-070: o dossiê mostra a fonte, a carga de cada módulo e a última execução', () => {
    const dossie = montar(DossieDaTransferencia, { props: { dossie: respostaDossie() } })
    expect(dossie.text()).toContain('Fonte: dados abertos do Transferegov.')
    expect(dossie.findAll('[data-tgv-fonte-modulo]')).toHaveLength(2)
    expect(dossie.find('[data-tgv-fonte-execucao]').exists()).toBe(true)
  })

  it('TGV-FIN-040: a execução financeira com os valores, o percentual calculado e os lançamentos', () => {
    const execucao = {
      valores: [
        { chave: 'valor_empenhado', rotulo: 'Empenhado', valor: '400.00' },
        { chave: 'valor_desembolsado', rotulo: 'Desembolsado', valor: '100.00' }
      ],
      percentual_desembolsado: '25.0',
      lancamentos: [
        { tipo: 'Desembolso', data: '2025-10-31', numero: '2025TF000123', situacao: 'Enviado', valor: '100.00' },
        { tipo: 'Empenho', data: null, numero: '', situacao: '', valor: null }
      ]
    }
    const dossie = montar(DossieDaTransferencia, { props: { dossie: respostaDossie({ execucao }) } })
    const secao = dossie.find('[data-tgv-execucao]')
    expect(secao.find('h2').text()).toBe('Execução financeira')
    expect(texto(secao.find('[data-tgv-execucao-valor="valor_empenhado"]').text())).toBe('R$ 400,00')
    const percentual = secao.find('[data-tgv-execucao-percentual]')
    expect(texto(percentual.text())).toBe('25,0% calculado')
    const linhas = secao.findAll('tbody tr').map(linha => linha.findAll('td').map(celula => texto(celula.text())))
    expect(linhas).toEqual([
      ['31/10/2025', 'Desembolso', '2025TF000123', 'Enviado', 'R$ 100,00'],
      ['—', 'Empenho', '—', '—', '—']
    ])

    const semExecucao = montar(DossieDaTransferencia, { props: { dossie: respostaDossie({ execucao: null }) } })
    expect(semExecucao.find('[data-tgv-execucao]').exists()).toBe(false)
  })

  it('TGV-JUS-040: a justificativa com as quebras de linha e as análises recolhidas, da mais recente', async () => {
    const textos = [
      { tipo: 'justificativa', rotulo: 'Justificativa', texto: 'Linha um.\nLinha dois.' },
      { tipo: 'publico_alvo', rotulo: 'Público-alvo', texto: 'Moradores.' }
    ]
    const analises = [
      { data: '2025-03-02', tipo: 'Proposta e Plano de Trabalho', resultado: 'Aprovada', parecer: 'Segundo parecer.' },
      { data: null, tipo: '', resultado: 'Rascunho', parecer: '' }
    ]
    const dossie = montar(DossieDaTransferencia, { props: { dossie: respostaDossie({ textos, analises }) } })
    const justificativa = dossie.find('[data-tgv-textos]')
    expect(justificativa.find('h2').text()).toBe('Justificativa')
    expect(justificativa.findAll('dt').map(dt => dt.text())).toEqual(['Justificativa', 'Público-alvo'])
    const primeiro = justificativa.find('[data-tgv-texto]')
    expect(primeiro.classes()).toContain('whitespace-pre-line')
    expect(primeiro.element.textContent.trim()).toBe('Linha um.\nLinha dois.')

    const secao = dossie.find('[data-tgv-analises]')
    expect(secao.find('h2').text()).toBe('Análises e pareceres')
    const sanfona = secao.findComponent(Sanfona)
    expect(sanfona.props('itens').map(item => item.titulo)).toEqual([
      '02/03/2025 — Proposta e Plano de Trabalho — Aprovada',
      'sem data — Rascunho'
    ])
    expect(sanfona.props('multipla')).toBe(true)
    expect(secao.text()).not.toContain('Segundo parecer.')
    await secao.findAll('.v8-sanfona-gatilho')[0].trigger('click')
    await assentar()
    expect(secao.text()).toContain('Segundo parecer.')

    const semNada = montar(DossieDaTransferencia, { props: { dossie: respostaDossie() } })
    expect(semNada.find('[data-tgv-textos]').exists()).toBe(false)
    expect(semNada.find('[data-tgv-analises]').exists()).toBe(false)
  })

  it('TGV-EME-041: a tabela de emendas, com tipo, impositiva, valor e apoiadores, só quando há emenda', () => {
    const emendas = [
      { numero: '2025.4399.0004', ano: 2025, parlamentar: 'JEFERSON RODRIGUES', tipo: 'Individual', impositiva: true, valor: '300000.00', apoiadores: 'JEFERSON RODRIGUES; Comissão de Saúde' },
      { numero: '31030013', ano: null, parlamentar: 'FABIO SOUSA', tipo: '', impositiva: null, valor: null, apoiadores: '' }
    ]
    const dossie = montar(DossieDaTransferencia, { props: { dossie: respostaDossie({ emendas }) } })
    const secao = dossie.find('[data-tgv-emendas]')
    expect(secao.find('h2').text()).toBe('Emendas')
    const linhas = secao.findAll('tbody tr').map(linha => linha.findAll('td').map(celula => texto(celula.text())))
    expect(linhas).toEqual([
      ['2025.4399.0004', '2025', 'JEFERSON RODRIGUES', 'Individual', 'sim', 'R$ 300.000,00', 'JEFERSON RODRIGUES; Comissão de Saúde'],
      ['31030013', '—', 'FABIO SOUSA', '—', '—', '—', '—']
    ])

    const semEmenda = montar(DossieDaTransferencia, { props: { dossie: respostaDossie() } })
    expect(semEmenda.find('[data-tgv-emendas]').exists()).toBe(false)
  })

  it('TGV-MET-040: a tabela de metas e etapas, com a etapa sob a meta, só quando há meta', () => {
    const metas = [
      {
        numero: '1',
        descricao: 'Construção da praça',
        inicio: '2024-01-01',
        fim: '2024-12-31',
        valor: '513157.89',
        etapas: [{ numero: '1', descricao: 'Terraplanagem', inicio: null, fim: null, valor: null }]
      },
      { numero: '2', descricao: 'Iluminação', inicio: null, fim: null, valor: null, etapas: [] }
    ]
    const dossie = montar(DossieDaTransferencia, { props: { dossie: respostaDossie({ metas }) } })
    const secao = dossie.find('[data-tgv-metas]')
    expect(secao.find('h2').text()).toBe('Metas e etapas')
    const linhas = secao.findAll('tbody tr').map(linha => linha.findAll('td').map(celula => texto(celula.text())))
    expect(linhas).toEqual([
      ['Meta 1', 'Construção da praça', '01/01/2024 a 31/12/2024', 'R$ 513.157,89'],
      ['Etapa 1', 'Terraplanagem', '—', '—'],
      ['Meta 2', 'Iluminação', '—', '—']
    ])

    const semMeta = montar(DossieDaTransferencia, { props: { dossie: respostaDossie() } })
    expect(semMeta.find('[data-tgv-metas]').exists()).toBe(false)
  })

  it('TGV-MET-041: o Gantt do dossiê traz a transferência e, abaixo, o cronograma recuado por nível', () => {
    const cronograma = [
      { id: 'meta-1', grupo: '', rotulo: 'Meta 1', subrotulo: 'Praça', inicio: '2024-01-01', fim: '2024-12-31', fim_estimado: false, analise_ate: null, marcos: [], nivel: 1 },
      { id: 'etapa-1', grupo: '', rotulo: 'Etapa 1', subrotulo: 'Terraplanagem', inicio: '2024-02-01', fim: '2024-06-30', fim_estimado: false, analise_ate: null, marcos: [], nivel: 2 }
    ]
    const dossie = montar(DossieDaTransferencia, { props: { dossie: respostaDossie({ cronograma }) } })
    const gantt = dossie.findComponent(LinhaDoTempo)
    expect(gantt.props('linhas').map(linha => [linha.id, linha.nivel ?? 0, linha.tom])).toEqual([
      [42, 0, 'sucesso'],
      ['meta-1', 1, 'neutra'],
      ['etapa-1', 2, 'neutra']
    ])
    const classes = gantt.findAll('.v8-linha-tempo-linha').map(linha => linha.classes())
    expect(classes[0].some(classe => classe.startsWith('v8-linha-tempo-nivel-'))).toBe(false)
    expect(classes[1]).toContain('v8-linha-tempo-nivel-1')
    expect(classes[2]).toContain('v8-linha-tempo-nivel-2')
  })
})
