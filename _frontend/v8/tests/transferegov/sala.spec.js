// Sala de situação (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-001 a 004, 007 a 013 e
// 064). O motor do ECharts é trocado por um dublê.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import Abas from '~@/componentes/Abas.vue'
import Grafico from '~@/componentes/Grafico.vue'
import { iniciar } from '~@/componentes/graficos/motor'
import Recolhivel from '~@/componentes/Recolhivel.vue'
import { ilhas } from '~@/core/ilhas'
import FiltrosDasTransferencias from '~@/modules/transferegov/componentes/FiltrosDasTransferencias.vue'
import AlertasDaSala from '~@/modules/transferegov/componentes/sala/AlertasDaSala.vue'
import DiagnosticoDaSala from '~@/modules/transferegov/componentes/sala/DiagnosticoDaSala.vue'
import { assentar, limparStores, overlaysAbertos } from '../demo/apoio'
import {
  PAGINA,
  PAGINA_DA_SALA,
  URL_SALA,
  alertasDaSala,
  montarExplorador,
  montarSala,
  pedidosA,
  respostaSala,
  simularServidor,
  texto
} from './apoio'

vi.mock('~@/componentes/graficos/motor', () => ({ iniciar: vi.fn() }))

describe('sala de situação', () => {
  let montado

  afterEach(() => {
    vi.useRealTimers()
    montado?.wrapper.unmount()
    montado = null
    limparStores()
    vi.unstubAllGlobals()
  })

  function prepararGrafico() {
    iniciar.mockReturnValue({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() })
  }

  it('TGV-SAL-001: cabeçalho com município, relógio e alertas, filtros recolhidos e as abas do servidor', async () => {
    prepararGrafico()
    simularServidor()
    montado = await montarSala()
    await assentar()
    const { wrapper } = montado
    expect(Object.hasOwn(ilhas, 'transferegov-sala')).toBe(true)
    expect(wrapper.find('h1').text()).toBe('Sala de situação')
    expect(wrapper.find('[data-tgv-municipio-da-sala]').text()).toContain('Jataí/GO')
    expect(wrapper.find('[data-tgv-relogio]').text()).toMatch(/^\d{2}:\d{2}$/)
    expect(texto(wrapper.find('[data-tgv-botao-alertas]').text())).toBe('Alertas 3')
    // os filtros do explorador, recolhidos, com as fichas à vista
    const filtros = wrapper.findComponent(FiltrosDasTransferencias)
    expect(filtros.props('recolhida')).toBe(true)
    expect(filtros.findComponent(Recolhivel).exists()).toBe(true)
    expect(wrapper.findComponent(Abas).props('itens').map(aba => aba.rotulo)).toEqual([
      'Visão geral',
      'Carteira',
      'Linha do tempo',
      'Concentração',
      'Diagnóstico',
      'Emendas',
      'Execução',
      'Oportunidades'
    ])
    expect(wrapper.find('[data-tgv-indicador="repasse_aprovado"]').exists()).toBe(true)
    expect(texto(wrapper.find('[data-tgv-tempo-do-funil]').text())).toContain('Envio até a decisão: 80 dias')
  })

  it('TGV-SAL-002: a aba e os filtros vão ao endereço, com ida e volta ao explorador', async () => {
    prepararGrafico()
    const simulado = simularServidor()
    montado = await montarSala({ caminho: `${PAGINA_DA_SALA}?uf=GO` })
    await assentar()
    const { wrapper, router } = montado
    wrapper.findComponent(Abas).vm.$emit('update:modelValue', 'concentracao')
    await assentar()
    expect(router.currentRoute.value.query).toMatchObject({ uf: 'GO', aba: 'concentracao' })
    expect(pedidosA(simulado, URL_SALA).at(-1)).toEqual({ uf: 'GO', aba: 'concentracao' })
    expect(wrapper.find('[data-tgv-indice]').text()).toContain('6.250')
    // trocar um filtro mantém a aba
    wrapper.findComponent(FiltrosDasTransferencias).vm.$emit('navegar', { filtros: { modulo: 'convenios' } })
    await assentar()
    expect(router.currentRoute.value.query).toMatchObject({ uf: 'GO', modulo: 'convenios', aba: 'concentracao' })
    expect(wrapper.find('[data-tgv-voltar-ao-explorador]').attributes('href')).toBe('/transferencias-federais?uf=GO&modulo=convenios')
    // e o explorador leva a seleção à sala
    montado.wrapper.unmount()
    montado = await montarExplorador({ caminho: `${PAGINA}?uf=GO` })
    await assentar()
    expect(montado.wrapper.find('[data-tgv-abrir-sala]').attributes('href')).toBe(`${PAGINA_DA_SALA}?uf=GO`)
  })

  it('TGV-SAL-003: os números chegam prontos do servidor, com o calculado rotulado', async () => {
    prepararGrafico()
    simularServidor()
    montado = await montarSala()
    await assentar()
    const taxa = montado.wrapper.find('[data-tgv-indicador="taxa_de_aprovacao"]')
    expect(texto(taxa.text())).toBe('Taxa de aprovação calculado 66,7%')
  })

  it('TGV-SAL-004: o indicador leva à carteira com o recorte dele', async () => {
    prepararGrafico()
    const simulado = simularServidor()
    montado = await montarSala()
    await assentar()
    await montado.wrapper.find('[data-tgv-recorte="aprovadas"]').trigger('click')
    await assentar()
    expect(montado.router.currentRoute.value.query).toMatchObject({ recorte: 'aprovadas', aba: 'carteira' })
    expect(pedidosA(simulado, URL_SALA).at(-1)).toEqual({ recorte: 'aprovadas', aba: 'carteira' })
  })

  it('TGV-SAL-008: os alertas abrem numa gaveta, por tipo, com o caminho à carteira', async () => {
    prepararGrafico()
    simularServidor()
    montado = await montarSala()
    await assentar()
    await montado.wrapper.find('[data-tgv-botao-alertas]').trigger('click')
    await assentar()
    const gaveta = overlaysAbertos().at(-1)
    expect(gaveta.opcoes.title).toBe('Alertas')
    expect(gaveta.conteudo.props.alertas.total).toBe(3)

    const aoVerRecorte = vi.fn()
    const aoAbrirDossie = vi.fn()
    const alertas = mount(AlertasDaSala, { props: { alertas: alertasDaSala(), aoVerRecorte, aoAbrirDossie } })
    expect(alertas.findAll('[data-tgv-alerta]').map(tipo => tipo.attributes('data-tgv-alerta'))).toEqual([
      'vencidas',
      'analise_parada',
      'programas_encerrando'
    ])
    await alertas.find('[data-tgv-alerta="vencidas"] li button').trigger('click')
    expect(aoAbrirDossie).toHaveBeenCalledWith(42)
    await alertas.find('[data-tgv-ver-recorte="analise_parada"]').trigger('click')
    expect(aoVerRecorte).toHaveBeenCalledWith('analise_parada')
    alertas.unmount()
  })

  it('TGV-SAL-013: a visão geral desenha o funil e o radar dos módulos pelos tipos do design system', async () => {
    prepararGrafico()
    simularServidor()
    montado = await montarSala()
    await assentar()
    const graficos = montado.wrapper.findAllComponents(Grafico)
    const funil = graficos.find(grafico => grafico.props('tipo') === 'funil')
    expect(funil.props('categorias')).toEqual(['Cadastradas', 'Em execução ou concluídas'])
    const radar = graficos.find(grafico => grafico.props('tipo') === 'radar')
    expect(radar.props('maximo')).toBe(100)
    expect(radar.props('categorias')).toHaveLength(5)
    expect(montado.wrapper.find('[data-tgv-radar-dos-modulos] [data-tgv-nota-do-grafico]').text()).toBe('De 0 a 100.')
    // os números seguem na tabela dos módulos
    expect(montado.wrapper.find('[data-tgv-modulos-da-sala] table').exists()).toBe(true)
  })

  it('TGV-SAL-007: os achados vêm por nível, e o destino leva à carteira com o recorte ou os filtros', async () => {
    prepararGrafico()
    const simulado = simularServidor()
    montado = await montarSala({ caminho: `${PAGINA_DA_SALA}?uf=GO&aba=diagnostico`, inicial: respostaSala('diagnostico') })
    await assentar()
    const { wrapper, router } = montado
    const achados = wrapper.findAll('[data-tgv-achado]')
    expect(achados.map(achado => [achado.attributes('data-tgv-achado'), achado.attributes('data-tgv-nivel')])).toEqual([
      ['vencidas', 'perigo'],
      ['controle_abaixo', 'aviso'],
      ['objeto_evento', 'aviso']
    ])
    expect(achados[0].find('.v8-etiqueta').text()).toBe('Crítico')
    expect(achados[0].find('strong').text()).toBe('1 transferência com a vigência vencida')
    // achado sem destino não tem botão
    expect(achados[2].find('button').exists()).toBe(false)

    await wrapper.find('[data-tgv-destino="vencidas"]').trigger('click')
    await assentar()
    expect(router.currentRoute.value.query).toMatchObject({ uf: 'GO', recorte: 'vencidas', aba: 'carteira' })
    expect(pedidosA(simulado, URL_SALA).at(-1)).toEqual({ uf: 'GO', recorte: 'vencidas', aba: 'carteira' })

    await router.push(`${PAGINA_DA_SALA}?uf=GO&aba=diagnostico`)
    await assentar()
    await wrapper.find('[data-tgv-destino="controle_abaixo"]').trigger('click')
    await assentar()
    expect(router.currentRoute.value.query).toMatchObject({ uf: 'GO', situacao: 'rejeitada', ano: '2023', aba: 'carteira' })
  })

  it('TGV-SAL-010: a carta de controle traz as faixas, os pontos em destaque, os sinais e a tabela', async () => {
    prepararGrafico()
    const diagnostico = mount(DiagnosticoDaSala, { props: { dados: respostaSala('diagnostico').sala.diagnostico }, attachTo: document.body })
    const carta = diagnostico.find('[data-tgv-carta-de-controle]')
    const grafico = carta.findComponent(Grafico)
    expect(grafico.props('faixas')[0]).toMatchObject({ nome: 'Limites de 3σ', degraus: true })
    expect(grafico.props('series')[0].destaques).toEqual([{ indice: 1, cor: '--cor-perigo' }])
    expect([grafico.props('minimo'), grafico.props('maximo')]).toEqual([0, 100])
    expect(texto(carta.find('[data-tgv-sinal="dois_de_tres-abaixo"]').text())).toBe('Abaixo da média Dois de três seguidos além de 2σ: 2023')
    expect(carta.text()).toContain('ficam fora: 2021')
    // os números, numa tabela recolhível
    expect(carta.findComponent(Recolhivel).props('titulo')).toBe('Números da carta')
    diagnostico.unmount()
  })

  it('TGV-SAL-011: os motivos trazem a base e o trecho do parecer como texto, e o exemplo abre o dossiê', async () => {
    prepararGrafico()
    simularServidor()
    montado = await montarSala({ caminho: `${PAGINA_DA_SALA}?aba=diagnostico`, inicial: respostaSala('diagnostico') })
    await assentar()
    const { wrapper } = montado
    const prazo = wrapper.find('[data-tgv-motivo="prazo"]')
    expect(prazo.find('p').findAll('span').map(parte => parte.text())).toEqual(['Prazo perdido', '1 (50,0%)'])
    expect(prazo.text()).toContain('1 pelo parecer')
    await prazo.findComponent(Recolhivel).find('button').trigger('click')
    await assentar()
    const trecho = prazo.find('blockquote')
    expect(trecho.text()).toBe('…os ajustes não foram enviados no <b>prazo</b>…')
    expect(trecho.find('b').exists()).toBe(false)
    await prazo.find('[data-tgv-abrir-exemplo="42"]').trigger('click')
    await assentar()
    const gaveta = overlaysAbertos().at(-1)
    expect(gaveta.opcoes.title).toBe('Transferência')
    expect(gaveta.conteudo.props.endereco).toContain('42')
    // sem motivo registrado fica por último e sem exemplos
    const motivos = wrapper.findAll('[data-tgv-motivo]')
    expect(motivos.at(-1).attributes('data-tgv-motivo')).toBe('sem_motivo')
    expect(motivos.at(-1).findComponent(Recolhivel).exists()).toBe(false)
  })

  it('TGV-SAL-012: a rejeição por tipo de objeto vem no gráfico e na tabela, com a taxa do conjunto', async () => {
    prepararGrafico()
    const diagnostico = mount(DiagnosticoDaSala, { props: { dados: respostaSala('diagnostico').sala.diagnostico }, attachTo: document.body })
    const objetos = diagnostico.find('[data-tgv-objetos]')
    expect(objetos.findComponent(Grafico).props('horizontal')).toBe(true)
    expect(objetos.findComponent(Grafico).props('maximo')).toBe(100)
    expect(texto(objetos.text())).toContain('Taxa do conjunto: 50,0%')
    expect(objetos.find('table').text()).toContain('Obras e infraestrutura')
    diagnostico.unmount()
  })

  // Só os temporizadores são simulados: as promessas seguem pelo setImmediate.
  function relogioSimulado() {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] })
  }

  function escondida(valor) {
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => valor })
    document.dispatchEvent(new Event('visibilitychange'))
  }

  it('TGV-SAL-009: o botão Apresentar liga o rodízio de 60 s por aba e a atualização de 5 min', async () => {
    prepararGrafico()
    const simulado = simularServidor()
    montado = await montarSala({ caminho: `${PAGINA_DA_SALA}?uf=GO` })
    await assentar()
    const { wrapper, router } = montado
    relogioSimulado()
    const botao = wrapper.find('[data-tgv-apresentar]')
    expect(botao.text()).toBe('Apresentar')
    expect(botao.attributes('aria-pressed')).toBe('false')
    expect(wrapper.find('[data-tgv-apresentacao]').exists()).toBe(false)

    await botao.trigger('click')
    await assentar()
    expect(router.currentRoute.value.query).toMatchObject({ uf: 'GO', apresentar: '1' })
    expect(botao.text()).toBe('Parar apresentação')
    expect(botao.attributes('aria-pressed')).toBe('true')
    expect(texto(wrapper.find('[data-tgv-apresentacao]').text())).toContain('a próxima é Carteira')
    // o modo não vai ao JSON
    const antes = pedidosA(simulado, URL_SALA).length

    // a aba troca sozinha, sem encher o histórico
    const historico = window.history.length
    await vi.advanceTimersByTimeAsync(60000)
    await assentar()
    expect(router.currentRoute.value.query).toMatchObject({ uf: 'GO', aba: 'carteira', apresentar: '1' })
    expect(window.history.length).toBe(historico)
    expect(pedidosA(simulado, URL_SALA).at(-1)).toEqual({ uf: 'GO', aba: 'carteira' })
    expect(pedidosA(simulado, URL_SALA)).toHaveLength(antes + 1)

    // escolher outra aba recomeça a contagem
    await vi.advanceTimersByTimeAsync(30000)
    wrapper.findComponent(Abas).vm.$emit('update:modelValue', 'concentracao')
    await assentar()
    await vi.advanceTimersByTimeAsync(40000)
    await assentar()
    expect(router.currentRoute.value.query.aba).toBe('concentracao')
    await vi.advanceTimersByTimeAsync(20000)
    await assentar()
    expect(router.currentRoute.value.query.aba).toBe('diagnostico')

    // parar desliga os dois
    await wrapper.find('[data-tgv-apresentar]').trigger('click')
    await assentar()
    expect(router.currentRoute.value.query.apresentar).toBeUndefined()
    const parado = pedidosA(simulado, URL_SALA).length
    await vi.advanceTimersByTimeAsync(10 * 60000)
    await assentar()
    expect(router.currentRoute.value.query.aba).toBe('diagnostico')
    expect(pedidosA(simulado, URL_SALA)).toHaveLength(parado)
  })

  it('TGV-SAL-009: aberta com apresentar=1, a sala já apresenta e pede de novo a aba à vista a cada 5 min', async () => {
    prepararGrafico()
    relogioSimulado()
    const simulado = simularServidor()
    montado = await montarSala({ caminho: `${PAGINA_DA_SALA}?apresentar=1` })
    await assentar()
    const { wrapper, router } = montado
    expect(wrapper.find('[data-tgv-apresentacao]').exists()).toBe(true)
    // aos 30 s, quem olha escolhe Emendas; o rodízio segue de minuto em minuto a partir dali
    await vi.advanceTimersByTimeAsync(30000)
    wrapper.findComponent(Abas).vm.$emit('update:modelValue', 'emendas')
    await assentar()
    for (const aba of ['execucao', 'oportunidades', 'visao-geral', 'carteira']) {
      await vi.advanceTimersByTimeAsync(60000)
      await assentar()
      expect(router.currentRoute.value.query.aba || 'visao-geral').toBe(aba)
    }
    // aos 4 min 30 s, Carteira foi pedida uma vez; aos 5 min, de novo, sem trocar de aba
    expect(pedidosA(simulado, URL_SALA).filter(pedido => pedido.aba === 'carteira')).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(30000)
    await assentar()
    expect(router.currentRoute.value.query.aba).toBe('carteira')
    expect(pedidosA(simulado, URL_SALA).filter(pedido => pedido.aba === 'carteira')).toHaveLength(2)
    expect(texto(wrapper.find('[data-tgv-apresentacao]').text())).toMatch(/atualizada às \d{2}:\d{2}/)
  })

  it('TGV-SAL-064: com a página escondida, a apresentação não troca de aba nem pede o JSON', async () => {
    prepararGrafico()
    relogioSimulado()
    const simulado = simularServidor()
    montado = await montarSala({ caminho: `${PAGINA_DA_SALA}?apresentar=1` })
    await assentar()
    const { router } = montado
    const antes = pedidosA(simulado, URL_SALA).length
    escondida(true)
    await vi.advanceTimersByTimeAsync(5 * 60000)
    await assentar()
    expect(router.currentRoute.value.query.aba).toBeUndefined()
    expect(pedidosA(simulado, URL_SALA)).toHaveLength(antes)
    // ao voltar, a atualização vencida é feita uma vez
    escondida(false)
    await assentar()
    expect(pedidosA(simulado, URL_SALA)).toHaveLength(antes + 1)
    delete document.hidden
  })

  it('TGV-SAL-001: a resposta de cada aba alimenta o componente dela', async () => {
    prepararGrafico()
    simularServidor()
    montado = await montarSala({ caminho: `${PAGINA_DA_SALA}?aba=emendas`, inicial: respostaSala('emendas') })
    await assentar()
    expect(montado.wrapper.findAll('[data-tgv-autor]')).toHaveLength(1)
    montado.wrapper.findComponent(Abas).vm.$emit('update:modelValue', 'execucao')
    await assentar()
    expect(montado.wrapper.find('[data-tgv-execucao-da-sala]').exists()).toBe(true)
  })
})
