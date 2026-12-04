// Visão em linha do tempo do explorador: Gantt, riscos e teto (docs/specs/transferegov/telas.md).
import fs from 'fs'
import path from 'path'
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import GrupoAlternadores from '~@/componentes/GrupoAlternadores.vue'
import LinhaDoTempo from '~@/componentes/LinhaDoTempo.vue'
import Recolhivel from '~@/componentes/Recolhivel.vue'
import Tabela from '~@/componentes/Tabela.vue'
import DossieDaTransferencia from '~@/modules/transferegov/componentes/DossieDaTransferencia.vue'
import { assentar, limparStores, overlaysAbertos } from '../demo/apoio'
import { PAGINA, montarExplorador, respostaDossie, respostaLinhaDoTempo, simularServidor, texto } from './apoio'

const NA_LINHA_DO_TEMPO = `${PAGINA}?visao=linha-do-tempo&uf=GO`
const RAIZ = path.resolve(__dirname, '../..')

describe('linha do tempo do explorador', () => {
  let montado

  afterEach(() => {
    montado?.wrapper.unmount()
    montado = null
    limparStores()
  })

  async function naLinhaDoTempo(inicial = respostaLinhaDoTempo()) {
    simularServidor()
    montado = await montarExplorador({ caminho: NA_LINHA_DO_TEMPO, inicial, visao: 'linha-do-tempo' })
    await assentar()
    return montado.wrapper
  }

  it('TGV-TEL-020: uma linha por transferência, agrupada por ano, com marcos, hoje, estimado e zoom', async () => {
    const wrapper = await naLinhaDoTempo()
    const gantt = wrapper.findComponent(LinhaDoTempo)
    expect(gantt.props('hoje')).toBe('2026-12-03')
    // A cor e o rótulo da barra são os do prazo que o servidor mandou.
    expect(gantt.props('linhas').map(l => [l.id, l.tom, l.rotulo_do_tom])).toEqual([
      [61, 'info', 'Em análise há 268 dias'],
      [62, 'sucesso', 'Em dia'],
      [63, 'perigo', 'Vencida'],
      [64, 'sucesso', 'Em dia'],
      [65, 'sucesso', 'Em dia']
    ])
    // Por ano, do mais recente; os três mais recentes abertos.
    const grupos = gantt.findAllComponents(Recolhivel)
    expect(grupos.map(g => [g.props('titulo'), g.props('open')])).toEqual([
      ['2026 (1)', true],
      ['2025 (1)', true],
      ['2024 (1)', true],
      ['2022 (1)', false],
      ['2021 (1)', false]
    ])
    const linhas = gantt.findAll('.v8-linha-tempo-linha')
    expect(linhas).toHaveLength(3)
    // Em análise: barra, trecho de análise e fim estimado, tracejado e rotulado.
    expect(linhas[0].findAll('.v8-linha-tempo-segmento').map(s => s.classes()[1])).toEqual([
      'v8-linha-tempo-barra',
      'v8-linha-tempo-analise',
      'v8-linha-tempo-estimado'
    ])
    expect(linhas[0].find('.v8-linha-tempo-estimado-rotulo').text()).toBe('estimado')
    expect(linhas[0].classes()).toContain('v8-linha-tempo-tom-info')
    expect(linhas[1].findAll('.v8-linha-tempo-marco').map(m => m.classes()[1])).toEqual([
      'v8-linha-tempo-marco-envio',
      'v8-linha-tempo-marco-resultado',
      'v8-linha-tempo-marco-celebracao',
      'v8-linha-tempo-marco-fim'
    ])
    expect(linhas[2].classes()).toContain('v8-linha-tempo-tom-perigo')
    expect(gantt.findAll('.v8-linha-tempo-hoje')).toHaveLength(3)
    expect(gantt.findComponent(GrupoAlternadores).props('itens').map(i => i.rotulo)).toEqual([
      'Tudo',
      '10 anos',
      '5 anos',
      '2 anos',
      'Ano corrente'
    ])
    // O rótulo do prazo aparece em cada linha e no resumo do botão.
    expect(linhas[2].findComponent(Etiqueta).text()).toBe('Vencida')
    expect(linhas[2].attributes('aria-label')).toContain('Vencida')

    // Clicar numa linha do Gantt abre o dossiê dela (TGV-TEL-017).
    await linhas[2].trigger('click')
    await assentar()
    expect(overlaysAbertos().at(-1).conteudo.props.endereco).toBe('/v8/transferegov/transferencias/63/')
  })

  it('TGV-TEL-021: o painel de riscos traz até 10, na ordem do servidor, e abre o dossiê', async () => {
    const wrapper = await naLinhaDoTempo()
    const painel = wrapper.find('[data-tgv-riscos]')
    expect(painel.find('h2').text()).toBe('Maiores riscos de prazo')
    // uma tabela compacta do design system: prazo, número, recebedor e repasse à direita
    const tabela = painel.findComponent(Tabela)
    expect(tabela.props('colunas').map(coluna => [coluna.rotulo, coluna.alinhar || 'esquerda'])).toEqual([
      ['Prazo', 'esquerda'],
      ['Número', 'esquerda'],
      ['Recebedor', 'esquerda'],
      ['Repasse', 'direita']
    ])
    const itens = painel.findAll('tbody tr')
    expect(itens.map(item => texto(item.findComponent(Etiqueta).text()))).toEqual([
      'Vencida',
      'A vencer em 20 dias',
      'Análise parada há 400 dias'
    ])
    expect(itens.map(item => item.findComponent(Etiqueta).props('tom'))).toEqual(['perigo', 'aviso', 'aviso'])
    expect(texto(itens[0].text())).toContain('951000/2024')
    await itens[1].trigger('click')
    await assentar()
    expect(overlaysAbertos().at(-1).conteudo.props.endereco).toBe('/v8/transferegov/transferencias/52/')
    // O painel não reordena: mostra o que veio, até o limite que o servidor aplica.
    const fonte = fs.readFileSync(path.join(RAIZ, 'src/modules/transferegov/componentes/LinhaDoTempoDeTransferencias.vue'), 'utf8')
    expect(fonte).not.toMatch(/\.sort\(|orderBy|sortBy/)
  })

  it('TGV-TEL-022: acima do teto, a tela pede mais filtro e não desenha o Gantt', async () => {
    const wrapper = await naLinhaDoTempo(
      respostaLinhaDoTempo({ acima_do_teto: true, linhas: [], riscos: [], totais: { quantidade: 4321, repasse: '0', contrapartida: '0' } })
    )
    const aviso = wrapper.find('[data-tgv-acima-do-teto]')
    expect(aviso.attributes('role')).toBe('status')
    expect(texto(aviso.text())).toBe(
      'A linha do tempo mostra até 1.000 transferências, e estes filtros trazem 4.321. Use mais filtros para vê-la.'
    )
    expect(wrapper.findComponent(LinhaDoTempo).exists()).toBe(false)
    expect(wrapper.find('[data-tgv-riscos]').exists()).toBe(false)
    // Os filtros continuam à mão para reduzir o resultado.
    expect(wrapper.find('[data-tgv-filtro="municipio"]').exists()).toBe(true)
  })

  it('TGV-TEL-023: o Gantt é o componente do design system, sem biblioteca, reaproveitado no dossiê', () => {
    const fonte = fs.readFileSync(path.join(RAIZ, 'src/componentes/LinhaDoTempo.vue'), 'utf8')
    // Sem biblioteca de gráficos e sem domínio: não sabe o que é uma transferência.
    expect([...fonte.matchAll(/from '([^']+)'/g)].map(m => m[1])).toEqual([
      'vue',
      '~@/componentes/anos',
      '~@/componentes/Etiqueta.vue',
      '~@/componentes/IntervaloDeAnos.vue',
      '~@/componentes/Recolhivel.vue'
    ])
    expect(fonte).not.toMatch(/transfer|repasse|conv[eê]nio|prazo/i)

    const dossie = mount(DossieDaTransferencia, { props: { dossie: respostaDossie() }, attachTo: document.body })
    const gantt = dossie.findComponent(LinhaDoTempo)
    expect(gantt.props('agrupar')).toBe(false)
    expect(gantt.props('linhas')).toHaveLength(1)
    expect(gantt.props('linhas')[0]).toMatchObject({ id: 42, tom: 'sucesso', rotulo_do_tom: 'Em dia', fim_estimado: '2027-06-30' })
    expect(gantt.findAll('.v8-linha-tempo-linha')).toHaveLength(1)
    expect(gantt.find('.v8-linha-tempo-estimado-rotulo').text()).toBe('estimado')
    dossie.unmount()
  })

  it('TGV-INS-044: assinatura e prazo das contas com a estrela e o triângulo, no explorador e no dossiê', async () => {
    const tipos = [
      { tipo: 'assinatura', rotulo: 'Assinatura', forma: 'estrela' },
      { tipo: 'prazo_contas', rotulo: 'Prazo das contas', forma: 'triangulo' }
    ]
    const resposta = respostaLinhaDoTempo()
    resposta.linhas[1].marcos = [
      { tipo: 'assinatura', data: '2024-01-10', rotulo: 'assinatura' },
      { tipo: 'prazo_contas', data: '2026-03-01', rotulo: 'prazo da prestação de contas' }
    ]
    const wrapper = await naLinhaDoTempo(resposta)
    const gantt = wrapper.findComponent(LinhaDoTempo)
    expect(gantt.props('tiposDeMarco')).toEqual(expect.arrayContaining(tipos))
    const formas = gantt.findAll('.v8-linha-tempo-linha .v8-linha-tempo-marco').map(m => m.classes()[1])
    expect(formas).toEqual(expect.arrayContaining(['v8-linha-tempo-marco-estrela', 'v8-linha-tempo-marco-triangulo']))
    const legenda = gantt.find('.v8-linha-tempo-legenda').text()
    expect(legenda).toContain('Assinatura')
    expect(legenda).toContain('Prazo das contas')

    const dossie = mount(DossieDaTransferencia, { props: { dossie: respostaDossie() }, attachTo: document.body })
    expect(dossie.findComponent(LinhaDoTempo).props('tiposDeMarco')).toEqual(expect.arrayContaining(tipos))
    dossie.unmount()
  })
})
