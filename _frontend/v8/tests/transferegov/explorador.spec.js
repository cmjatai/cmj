// Explorador de transferências: endereço, facetas, lista, totais e painel do dossiê
// (docs/specs/transferegov/telas.md).
import { afterEach, describe, expect, it } from 'vitest'
import Abas from '~@/componentes/Abas.vue'
import BarraDeFiltros from '~@/componentes/BarraDeFiltros.vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import Paginacao from '~@/componentes/Paginacao.vue'
import Selecao from '~@/componentes/Selecao.vue'
import SelecaoBusca from '~@/componentes/SelecaoBusca.vue'
import Tabela from '~@/componentes/Tabela.vue'
import { ilhas } from '~@/core/ilhas'
import ExploradorDeTransferencias from '~@/modules/transferegov/ilhas/ExploradorDeTransferencias.vue'
import { assentar, limparStores, overlaysAbertos } from '../demo/apoio'
import {
  PAGINA,
  URL_LINHA_DO_TEMPO,
  URL_LISTA,
  linhaDaLista,
  montarExplorador,
  pedidosA,
  respostaLista,
  simularServidor,
  texto
} from './apoio'

const ESPERA_DA_BUSCA = 450
const esperar = ms => new Promise(resolver => setTimeout(resolver, ms))

function seletorDo(wrapper, chave) {
  return wrapper.find(`[data-tgv-filtro="${chave}"]`)
}

describe('explorador de transferências', () => {
  let montado

  afterEach(() => {
    montado?.wrapper.unmount()
    montado = null
    limparStores()
  })

  it('TGV-TEL-011: filtro, busca, ordem, página e visão vão ao endereço e ao JSON, sem recarregar', async () => {
    const fetch = simularServidor()
    montado = await montarExplorador()
    const { wrapper, router } = montado
    await assentar()
    // A primeira tela é a que o Django renderizou: nada é pedido ao montar.
    expect(fetch).not.toHaveBeenCalled()
    expect(Object.hasOwn(ilhas, 'transferegov-explorador')).toBe(true)
    expect((await ilhas['transferegov-explorador']()).default).toBe(ExploradorDeTransferencias)

    // Filtro.
    seletorDo(wrapper, 'municipio').findComponent(SelecaoBusca).vm.$emit('update:modelValue', '5211909')
    await assentar()
    expect(router.currentRoute.value.path).toBe(PAGINA)
    expect(router.currentRoute.value.query).toEqual({ uf: 'GO', municipio: '5211909' })
    expect(pedidosA(fetch, URL_LISTA)).toEqual([{ uf: 'GO', municipio: '5211909' }])

    // Busca, depois de uma pausa na digitação.
    const busca = wrapper.find('[data-tgv-busca]')
    await busca.setValue('escola')
    expect(router.currentRoute.value.query.busca).toBeUndefined()
    await esperar(ESPERA_DA_BUSCA)
    await assentar()
    expect(router.currentRoute.value.query).toEqual({ uf: 'GO', municipio: '5211909', busca: 'escola' })
    expect(pedidosA(fetch, URL_LISTA).at(-1)).toEqual({ uf: 'GO', municipio: '5211909', busca: 'escola' })

    // Ordem, pelo cabeçalho da tabela.
    const envio = wrapper.findAll('th').find(th => th.text() === 'Envio')
    await envio.find('button').trigger('click')
    await assentar()
    expect(router.currentRoute.value.query.ordem).toBe('envio')
    expect(pedidosA(fetch, URL_LISTA).at(-1).ordem).toBe('envio')

    // Página.
    wrapper.findComponent(Paginacao).vm.$emit('update:page', 3)
    await assentar()
    expect(router.currentRoute.value.query.pagina).toBe('3')
    expect(pedidosA(fetch, URL_LISTA).at(-1)).toEqual({ uf: 'GO', municipio: '5211909', busca: 'escola', ordem: 'envio', pagina: '3' })

    // Visão: o JSON da linha do tempo, com os mesmos filtros e sem a página.
    wrapper.findComponent(Abas).vm.$emit('update:modelValue', 'linha-do-tempo')
    await assentar()
    expect(router.currentRoute.value.query).toEqual({
      visao: 'linha-do-tempo',
      uf: 'GO',
      municipio: '5211909',
      busca: 'escola',
      ordem: 'envio'
    })
    expect(pedidosA(fetch, URL_LINHA_DO_TEMPO)).toEqual([{ uf: 'GO', municipio: '5211909', busca: 'escola', ordem: 'envio' }])
    expect(wrapper.find('.v8-linha-tempo').exists()).toBe(true)

    // Voltar restaura a lista da página 3 sem pedir de novo, e mais um voltar pede a anterior.
    const pedidosAntes = fetch.mock.calls.length
    router.back()
    await assentar()
    expect(router.currentRoute.value.query.pagina).toBe('3')
    expect(wrapper.find('table.v8-tabela').exists()).toBe(true)
    expect(fetch.mock.calls.length).toBe(pedidosAntes)
    router.back()
    await assentar()
    expect(pedidosA(fetch, URL_LISTA).at(-1)).toEqual({ uf: 'GO', municipio: '5211909', busca: 'escola', ordem: 'envio' })
    router.back()
    router.back()
    await assentar()
    expect(router.currentRoute.value.query).toEqual({ uf: 'GO', municipio: '5211909' })
    expect(wrapper.find('[data-tgv-busca]').element.value).toBe('')
  })

  it('TGV-TEL-011: tirar uma ficha ou limpar tudo também passa pelo endereço', async () => {
    const fetch = simularServidor()
    montado = await montarExplorador({ caminho: `${PAGINA}?uf=GO&municipio=5211909&busca=escola&pagina=2` })
    const { wrapper, router } = montado
    await assentar()
    const barra = wrapper.findComponent(BarraDeFiltros)
    barra.vm.$emit('remover', 'municipio')
    await assentar()
    expect(router.currentRoute.value.query).toEqual({ uf: 'GO', busca: 'escola' })
    barra.vm.$emit('limpar')
    await assentar()
    expect(router.currentRoute.value.query).toEqual({})
    expect(pedidosA(fetch, URL_LISTA).at(-1)).toEqual({})
  })

  it('TGV-TEL-013: cada filtro oferece as opções da faceta, com a quantidade', async () => {
    simularServidor()
    montado = await montarExplorador({
      caminho: `${PAGINA}?uf=GO&municipio=5211909&tipo=desconhecido`,
      // O servidor ignorou o tipo desconhecido (TGV-TEL-012): ele não vira ficha.
      inicial: respostaLista({ filtros: { uf: 'GO', municipio: '5211909' } })
    })
    const { wrapper } = montado
    await assentar()
    expect(seletorDo(wrapper, 'uf').findComponent(Selecao).props('opcoes')).toEqual([{ valor: 'GO', rotulo: 'GO (1.234)' }])
    expect(seletorDo(wrapper, 'municipio').findComponent(SelecaoBusca).props('opcoes')).toEqual([
      { valor: '5211909', rotulo: 'Jataí/GO (1.200)' },
      { valor: '5200000', rotulo: 'Município Exemplo/GO (34)' }
    ])
    // Valor numérico da faceta vira texto, e faceta vazia desliga o filtro.
    expect(seletorDo(wrapper, 'ano').findComponent(Selecao).props('opcoes')[0]).toEqual({ valor: '2025', rotulo: '2025 (300)' })
    expect(seletorDo(wrapper, 'parlamentar').findComponent(SelecaoBusca).props('disabled')).toBe(true)
    expect(seletorDo(wrapper, 'uf').findComponent(Selecao).props('modelValue')).toBe('GO')
    // A ficha mostra o rótulo da faceta, não o código.
    const fichas = wrapper.findAll('.v8-ficha-texto').map(f => texto(f.text()))
    expect(fichas).toEqual(['UF: GO', 'Município: Jataí/GO'])
  })

  it('TGV-TEL-016: colunas da lista, totais do filtrado e marca de ausente da fonte', async () => {
    simularServidor()
    montado = await montarExplorador()
    const { wrapper } = montado
    await assentar()
    expect(wrapper.findAll('th').map(th => texto(th.text()))).toEqual([
      'Ano',
      'Número',
      'Módulo',
      'Recebedor',
      'Órgão ou parlamentar',
      'Objeto',
      'Repasse',
      'Situação',
      'Prazo',
      'Envio',
      'Fim da vigência'
    ])
    // Ordenáveis são as da lista fechada que o servidor manda.
    const ordenaveis = wrapper.findAll('th').filter(th => th.find('button').exists()).map(th => texto(th.text()))
    expect(ordenaveis).toEqual(['Ano', 'Número', 'Repasse', 'Situação', 'Envio', 'Fim da vigência'])
    expect(wrapper.findAll('th').find(th => th.text() === 'Envio').attributes('aria-sort')).toBe('descending')
    // A coluna do fim da vigência pede a ordem pela chave que o servidor oferece para ela.
    await wrapper.findAll('th').find(th => th.text() === 'Fim da vigência').find('button').trigger('click')
    await assentar()
    expect(montado.router.currentRoute.value.query.ordem).toBe('fim_vigencia')

    const [primeira, segunda] = wrapper.findAll('tbody tr')
    const celulas = primeira.findAll('td').map(td => texto(td.text()))
    expect(celulas).toEqual([
      '2024',
      '942000/2024',
      'Convênios',
      'Prefeitura Exemplo',
      'Ministério Exemplo',
      'Construção de unidade de exemplo',
      'R$ 150.000,00',
      'Em execução',
      'Vencida',
      '10/03/2024',
      '31/12/2025'
    ])
    expect(primeira.find('[data-tgv-ausente]').exists()).toBe(false)
    expect(texto(segunda.find('[data-tgv-ausente]').text())).toBe('ausente da fonte desde 05/11/2026')

    expect(texto(wrapper.find('[data-tgv-total="quantidade"]').text())).toBe('1.234')
    expect(texto(wrapper.find('[data-tgv-total="repasse"]').text())).toBe('R$ 98.765.432,10')
    expect(texto(wrapper.find('[data-tgv-total="contrapartida"]').text())).toBe('R$ 1.234,50')
    expect(wrapper.find('[data-tgv-totais]').attributes('aria-live')).toBe('polite')
    // três caixas iguais, como os indicadores do painel, dividindo a largura
    expect(wrapper.find('[data-tgv-explorador]').classes()).toContain('@container')
    expect(wrapper.find('[data-tgv-totais]').classes()).toEqual(expect.arrayContaining(['grid', 'grid-cols-1', '@3xl:grid-cols-3']))
    expect(wrapper.findAll('[data-tgv-totais] > div').map(caixa => caixa.classes('v8-cartao'))).toEqual([true, true, true])
    // o valor centralizado na caixa; o rótulo, à esquerda
    wrapper.findAll('[data-tgv-totais] > div').forEach(caixa => {
      expect(caixa.find('dd').classes()).toContain('text-center')
      expect(caixa.classes()).not.toContain('text-center')
      expect(caixa.find('dt').classes()).not.toContain('text-center')
      // o rótulo no canto superior esquerdo; a margem de baixo mantém o valor no lugar
      expect(caixa.find('dt').classes()).toEqual(expect.arrayContaining(['-mt-2', '-ml-2', 'mb-2']))
    })
    const paginacao = wrapper.findComponent(Paginacao)
    expect([paginacao.props('page'), paginacao.props('total'), paginacao.props('porPagina')]).toEqual([1, 1234, 50])
  })

  it('TGV-TEL-017: clicar numa linha abre o dossiê num painel lateral, pelo endereço do JSON', async () => {
    simularServidor()
    montado = await montarExplorador()
    const { wrapper, router } = montado
    await assentar()
    const rotaAntes = router.currentRoute.value.fullPath
    await wrapper.findAll('tbody tr')[0].trigger('click')
    await assentar()
    const [painel] = overlaysAbertos()
    expect(painel.kind).toBe('drawer')
    expect(painel.opcoes.side).toBe('right')
    expect(painel.conteudo.props).toEqual({ endereco: '/v8/transferegov/transferencias/42/' })
    const modulo = await painel.conteudo.componente()
    expect(modulo.default.__name).toBe('PainelDoDossie')
    // Abrir o painel não muda o endereço do explorador.
    expect(router.currentRoute.value.fullPath).toBe(rotaAntes)

    await wrapper.findAll('tbody tr')[1].trigger('keydown', { key: 'Enter' })
    await assentar()
    expect(overlaysAbertos().at(-1).conteudo.props.endereco).toBe('/v8/transferegov/transferencias/43/')
  })

  it('TGV-TEL-031: situação e prazo usam as classes de tom da Etiqueta, sem cor nova', async () => {
    simularServidor()
    montado = await montarExplorador()
    const { wrapper } = montado
    await assentar()
    const etiquetas = wrapper.findAll('tbody tr')[1].findAllComponents(Etiqueta)
    expect(etiquetas.map(e => [e.props('tom'), e.classes()])).toEqual([
      ['neutra', ['v8-etiqueta', 'v8-etiqueta-neutra']],
      ['sucesso', ['v8-etiqueta', 'v8-etiqueta-sucesso']],
      ['aviso', ['v8-etiqueta', 'v8-etiqueta-aviso']]
    ])
    expect(wrapper.html()).not.toMatch(/style="[^"]*(color|background)/)
  })

  it('TGV-TEL-077: prazo, situação e totais são os que o servidor manda, sem cálculo no Vue', async () => {
    // Fim da vigência já passado, mas o servidor diz "Em dia": a tela mostra "Em dia".
    const linha = linhaDaLista(70, {
      fim_vigencia: '2001-01-01',
      prazo: { nivel: 'em_dia', rotulo: 'Em dia', tom: 'sucesso' },
      situacao: { valor: 'outra', rotulo: 'Rótulo do servidor', tom: 'info' }
    })
    simularServidor()
    montado = await montarExplorador({
      inicial: respostaLista({ linhas: [linha], totais: { quantidade: 999, repasse: '1.00', contrapartida: '2.00' } })
    })
    const { wrapper } = montado
    await assentar()
    const celulas = wrapper.findAll('tbody tr')[0].findAll('td')
    expect(texto(celulas[8].text())).toBe('Em dia')
    expect(celulas[8].find('.v8-etiqueta-sucesso').exists()).toBe(true)
    expect(texto(celulas[7].text())).toBe('Rótulo do servidor')
    expect(celulas[7].find('.v8-etiqueta-info').exists()).toBe(true)
    // Uma linha só, mas os totais são os do filtrado, como o servidor os somou.
    expect(texto(wrapper.find('[data-tgv-total="quantidade"]').text())).toBe('999')
    expect(texto(wrapper.find('[data-tgv-total="repasse"]').text())).toBe('R$ 1,00')
  })

  it('TGV-TEL-079: a lista é composta pelos componentes do grupo Dados do design system', async () => {
    simularServidor()
    montado = await montarExplorador()
    const { wrapper } = montado
    await assentar()
    ;[BarraDeFiltros, Tabela, Etiqueta, Paginacao, Abas, Selecao, SelecaoBusca].forEach(componente => {
      expect(wrapper.findComponent(componente).exists(), componente.__name).toBe(true)
    })
  })

  it('TGV-TEL-070: o explorador mostra a fonte, a carga de cada módulo e a última execução', async () => {
    simularServidor()
    montado = await montarExplorador()
    const { wrapper } = montado
    await assentar()
    expect(wrapper.text()).toContain('Fonte: dados abertos do Transferegov.')
    expect(wrapper.findAll('[data-tgv-fonte-modulo]').map(m => texto(m.text()))).toEqual([
      'Convênios: carga de 01/12/2026',
      'Transferências especiais: carga de 30/11/2026'
    ])
    // A execução vem em UTC e aparece no horário de Brasília.
    expect(texto(wrapper.find('[data-tgv-fonte-execucao]').text())).toBe('Última execução concluída: 02/12/2026, 06:15')
    // no fim, depois das visões
    const abas = wrapper.findComponent(Abas).element
    const fonte = wrapper.find('[data-tgv-fonte-execucao]').element
    expect(abas.compareDocumentPosition(fonte) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(abas.contains(fonte)).toBe(false)
  })

  it('TGV-TEL-018: a barra é uma grade de 12 colunas, na ordem e nas larguras decididas', async () => {
    simularServidor()
    montado = await montarExplorador()
    await assentar()
    const grade = montado.wrapper.find('[data-tgv-grade]')
    expect(grade.classes()).toEqual(expect.arrayContaining(['grid-cols-12', '@5xl:grid-cols-[minmax(5.75rem,1fr)_repeat(11,minmax(0,1fr))]']))
    const larga = [...grade.element.children].map(campo => {
      const classe = [...campo.classList].find(nome => nome.startsWith('@5xl:col-span-'))
      return [campo.dataset.tgvFiltro, Number(classe?.replace('@5xl:col-span-', ''))]
    })
    expect(larga).toEqual([
      ['uf', 1],
      ['municipio', 2],
      ['modulo', 3],
      ['tipo', 3],
      ['orgao', 3],
      ['situacao', 3],
      ['parlamentar', 3],
      ['busca', 6],
      ['ano', 2],
      ['periodo', 10]
    ])
    // três linhas cheias de 12
    const linhas = [larga.slice(0, 5), larga.slice(5, 8), larga.slice(8)].map(linha => linha.reduce((soma, [, colunas]) => soma + colunas, 0))
    expect(linhas).toEqual([12, 12, 12])
    // na estreita, UF e município dividem a primeira linha; o resto ocupa a linha inteira
    const estreita = [...grade.element.children].map(campo => [...campo.classList].find(nome => /^col-span-\d+$/.test(nome)))
    expect(estreita.slice(0, 2)).toEqual(['col-span-4', 'col-span-8'])
    expect(new Set(estreita.slice(2))).toEqual(new Set(['col-span-12']))
    // os campos com busca enchem a coluna
    expect(seletorDo(montado.wrapper, 'orgao').find('.v8-selecao-busca').classes()).toContain('max-w-none')
  })
})
