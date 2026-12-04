// Componentes do grupo "Dados" (docs/specs/v8/componentes.md): tabela, etiqueta, barra de filtros
// e linha do tempo.
import path from 'path'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { SliderRoot } from 'reka-ui'
import { h } from 'vue'
import { atalhoDoIntervalo, intervaloDoAtalho, intervaloNoDominio } from '~@/componentes/anos'
import BarraDeFiltros from '~@/componentes/BarraDeFiltros.vue'
import Deslizante from '~@/componentes/Deslizante.vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import GrupoAlternadores from '~@/componentes/GrupoAlternadores.vue'
import IntervaloDeAnos from '~@/componentes/IntervaloDeAnos.vue'
import LinhaDoTempo from '~@/componentes/LinhaDoTempo.vue'
import Recolhivel from '~@/componentes/Recolhivel.vue'
import Tabela from '~@/componentes/Tabela.vue'
import { ilhas } from '~@/core/ilhas'
import DsDados from '~@/modules/ds/ilhas/DsDados.vue'
import { assentar } from '../demo/apoio'
import { DADOS, OFICIAL, RAIZ, desmontarTodos, fonte, ler, montar } from './apoio'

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

const COLUNAS = [
  { chave: 'nome', rotulo: 'Nome', ordenavel: true },
  { chave: 'bairro', rotulo: 'Bairro' },
  { chave: 'valor', rotulo: 'Valor', ordenavel: true, alinhar: 'direita' }
]

const PESSOAS = [
  { id: 1, nome: 'Ana Exemplo', bairro: 'Centro', valor: '10.00' },
  { id: 2, nome: 'Bruno Exemplo', bairro: 'Norte', valor: '20.00' }
]

function linha(id, grupo, extra = {}) {
  return {
    id,
    grupo,
    rotulo: `Item ${id}`,
    subrotulo: `Unidade ${id}`,
    inicio: `${grupo}-02-01`,
    fim: null,
    fim_estimado: null,
    analise_ate: null,
    marcos: [],
    tom: 'neutra',
    rotulo_do_tom: '',
    ...extra
  }
}

// Cinco grupos, de 2020 a 2026; o de 2026 em análise, com fim estimado, e o de 2025 com marcos.
const LINHAS = [
  linha(1, '2026', {
    analise_ate: '2026-11-22',
    fim_estimado: '2027-06-30',
    tom: 'info',
    rotulo_do_tom: 'Em análise há 290 dias',
    marcos: [{ tipo: 'envio', data: '2026-02-01', rotulo: 'Envio da proposta' }]
  }),
  linha(2, '2025', {
    analise_ate: '2025-05-20',
    fim: '2026-12-31',
    tom: 'aviso',
    rotulo_do_tom: 'A vencer',
    marcos: [
      { tipo: 'envio', data: '2025-02-01', rotulo: 'Envio da proposta' },
      { tipo: 'resultado', data: '2025-05-20', rotulo: 'Aprovação' },
      { tipo: 'celebracao', data: '2025-06-10', rotulo: 'Celebração' },
      { tipo: 'assinatura', data: '2025-06-12', rotulo: 'Assinatura' },
      { tipo: 'fim', data: '2026-12-31', rotulo: 'Fim da vigência' },
      { tipo: 'entrega', data: '2027-03-01', rotulo: 'Entrega' },
      { tipo: 'outro', data: '2027-03-02', rotulo: 'Outro' }
    ]
  }),
  linha(3, '2024', { fim: '2028-03-31', tom: 'sucesso', rotulo_do_tom: 'Em dia' }),
  linha(4, '2022', { fim: '2025-12-31', tom: 'perigo', rotulo_do_tom: 'Vencida' }),
  linha(5, '2020', { fim: '2023-05-05', tom: 'cor-que-nao-existe', rotulo_do_tom: 'Encerrada' })
]

// Os quatro tipos com forma própria e dois que escolhem uma forma do componente.
const TIPOS_DE_MARCO = [
  { tipo: 'envio', rotulo: 'Envio' },
  { tipo: 'resultado', rotulo: 'Resultado' },
  { tipo: 'celebracao', rotulo: 'Celebração' },
  { tipo: 'assinatura', rotulo: 'Assinatura', forma: 'estrela' },
  { tipo: 'fim', rotulo: 'Fim' },
  { tipo: 'entrega', rotulo: 'Entrega', forma: 'triangulo' }
]

const css = arquivo => ler(path.join(OFICIAL, arquivo))
const anosDoEixo = wrapper => wrapper.findAll('.v8-linha-tempo-ano').map(ano => ano.text())

describe('componentes do grupo Dados', () => {
  afterEach(desmontarTodos)

  it('V8-CMP-045: cada um num arquivo, sem requisição nem HTML cru, com classes do tema e só tokens', () => {
    const definidas = new Set(
      ['dados.css', 'componentes.css', 'shell.css', 'estrutura.css', 'campos.css'].flatMap(arquivo =>
        [...css(arquivo).matchAll(/\.(v8-[a-z0-9-]+)/g)].map(m => m[1])
      )
    )
    DADOS.forEach(nome => {
      const codigo = fonte(nome)
      expect(codigo, nome).not.toMatch(/\bfetch\(|XMLHttpRequest|http\/client|Resources\.|useGlobalStore|useAuthStore/)
      expect(codigo, nome).not.toMatch(/v-html|innerHTML/)
      expect(codigo, nome).not.toMatch(/\sstyle=|<style|#[0-9a-fA-F]{3,8}\b|\brgba?\(/)
      const posicoes = SECOES.map(secao => codigo.indexOf(secao))
      expect(posicoes.every(p => p > 0), nome).toBe(true)
      expect(posicoes, nome).toEqual([...posicoes].sort((a, b) => a - b))
      ;[...codigo.matchAll(/['"`\s](v8-[a-z0-9-]+)(?![a-z0-9-]*\$\{)/g)]
        .map(m => m[1])
        .filter(classe => !classe.endsWith('-'))
        .forEach(classe => expect(definidas.has(classe), `${nome}: ${classe}`).toBe(true))
    })
    // O grupo tem o próprio CSS no oficial, importado como os demais.
    expect(css('index.css')).toMatch(/@import "\.\/dados\.css";/)
    const dados = css('dados.css')
    expect(dados).not.toMatch(/z-index/)
    ;[...dados.matchAll(/(?:transition|animation):\s*([^;]+);/g)].forEach(m => expect(m[1], m[0]).toMatch(/var\(--duracao\)/))
  })

  it('V8-CMP-046: a tabela ordena pelo cabeçalho, mostra as células pelos slots e seleciona a linha', async () => {
    const tabela = montar(Tabela, {
      // Com o v-model completo, a ordem só muda quando quem usa a tabela a devolve.
      props: { colunas: COLUNAS, linhas: PESSOAS, ordem: 'nome', 'onUpdate:ordem': () => {}, rotulo: 'Pessoas' },
      slots: { 'celula-valor': ({ linha, valor }) => h('b', { 'data-valor': linha.id }, `R$ ${valor}`) }
    })
    expect(tabela.find('table').classes()).toContain('v8-tabela')
    expect(tabela.find('caption').text()).toBe('Pessoas')
    const cabecalhos = tabela.findAll('th')
    expect(cabecalhos.map(th => th.attributes('scope'))).toEqual(['col', 'col', 'col'])
    expect(cabecalhos.map(th => th.attributes('aria-sort'))).toEqual(['ascending', undefined, 'none'])
    expect(cabecalhos[1].find('button').exists()).toBe(false)
    expect(cabecalhos[2].classes()).toContain('v8-tabela-direita')

    // Primeiro clique: crescente; na coluna já crescente: decrescente.
    await cabecalhos[2].find('button.v8-tabela-ordenar').trigger('click')
    await cabecalhos[0].find('button.v8-tabela-ordenar').trigger('click')
    expect(tabela.emitted('update:ordem')).toEqual([['valor'], ['-nome']])
    await tabela.setProps({ ordem: '-nome' })
    expect(tabela.findAll('th')[0].attributes('aria-sort')).toBe('descending')

    expect(tabela.find('[data-valor="2"]').text()).toBe('R$ 20.00')
    const linhas = tabela.findAll('tbody tr')
    expect(linhas[0].text()).toContain('Ana Exemplo')
    expect(linhas[0].attributes('tabindex')).toBe('0')
    await linhas[0].trigger('click')
    await linhas[1].trigger('keydown', { key: 'Enter' })
    expect(tabela.emitted('selecionar')).toEqual([[PESSOAS[0]], [PESSOAS[1]]])

    await tabela.setProps({ linhas: [], rotuloVazio: 'Ninguém aqui.' })
    const vazia = tabela.find('tbody td')
    expect(vazia.text()).toBe('Ninguém aqui.')
    expect(vazia.attributes('colspan')).toBe('3')

    // A ordem de uma coluna pode ter chave própria.
    const outraChave = montar(Tabela, {
      props: { colunas: [{ chave: 'valor', rotulo: 'Valor', ordenavel: true, ordenarPor: 'preco' }], linhas: PESSOAS, ordem: '-preco' }
    })
    expect(outraChave.find('th').attributes('aria-sort')).toBe('descending')
    await outraChave.find('th button').trigger('click')
    expect(outraChave.emitted('update:ordem')).toEqual([['preco']])

    const fixa = montar(Tabela, { props: { colunas: COLUNAS, linhas: PESSOAS, selecionavel: false } })
    expect(fixa.find('tbody tr').attributes('tabindex')).toBeUndefined()
    await fixa.find('tbody tr').trigger('click')
    expect(fixa.emitted('selecionar')).toBeUndefined()
  })

  it('V8-CMP-047: a etiqueta tem um modificador por tom, só com as cores semânticas que o tema já tem', () => {
    ;['neutra', 'sucesso', 'aviso', 'perigo', 'info'].forEach(tom => {
      const etiqueta = montar(Etiqueta, { props: { tom }, slots: { default: `Texto ${tom}` } })
      expect(etiqueta.classes()).toEqual(['v8-etiqueta', `v8-etiqueta-${tom}`])
      expect(etiqueta.text()).toBe(`Texto ${tom}`)
    })
    expect(montar(Etiqueta, { props: { tom: 'roxo' } }).classes()).toEqual(['v8-etiqueta', 'v8-etiqueta-neutra'])
    expect(montar(Etiqueta).classes()).toEqual(['v8-etiqueta', 'v8-etiqueta-neutra'])

    const componentes = css('componentes.css')
    const tokens = css('tokens.css')
    ;['sucesso', 'aviso', 'perigo', 'info'].forEach(tom => {
      const regra = new RegExp(`\\.v8-etiqueta-${tom}\\s*\\{([^}]*)\\}`).exec(componentes)
      expect(regra, tom).not.toBeNull()
      const usadas = [...regra[1].matchAll(/var\((--cor-[a-z0-9-]+)\)/g)].map(m => m[1])
      expect(usadas, tom).toEqual([`--cor-${tom}`, `--cor-${tom}`])
      expect(tokens).toMatch(new RegExp(`--cor-${tom}:`))
    })
  })

  it('V8-CMP-048: a barra de filtros mostra os controles e as fichas removíveis', async () => {
    const barra = montar(BarraDeFiltros, {
      props: {
        ativos: [
          { chave: 'uf', rotulo: 'UF', valor: 'GO' },
          { chave: 'busca', rotulo: 'Busca', valor: 'escola' }
        ]
      },
      slots: { default: () => h('input', { 'data-controle': '' }) }
    })
    expect(barra.find('[role="group"]').attributes('aria-label')).toBe('Filtros')
    expect(barra.find('.v8-filtros-controles [data-controle]').exists()).toBe(true)
    const fichas = barra.findAll('.v8-ficha')
    expect(fichas.map(f => f.find('.v8-ficha-texto').text())).toEqual(['UF: GO', 'Busca: escola'])
    const remover = fichas[1].find('button')
    expect(remover.attributes('aria-label')).toBe('Remover o filtro Busca: escola')
    await remover.trigger('click')
    expect(barra.emitted('remover')).toEqual([['busca']])
    await barra.findAll('button').find(b => b.text() === 'Limpar filtros').trigger('click')
    expect(barra.emitted('limpar')).toHaveLength(1)

    await barra.setProps({ ativos: [] })
    expect(barra.find('.v8-filtros-ativos').exists()).toBe(false)
  })

  it('V8-CMP-049: a linha do tempo agrupa, desenha barra, análise, estimado, marcos, hoje e legenda', async () => {
    const gantt = montar(LinhaDoTempo, { props: { linhas: LINHAS, hoje: '2026-11-22', tiposDeMarco: TIPOS_DE_MARCO } })
    await assentar()
    // Do grupo mais recente ao mais antigo; os três primeiros abertos.
    const grupos = gantt.findAllComponents(Recolhivel)
    expect(grupos.map(g => g.props('titulo'))).toEqual(['2026 (1)', '2025 (1)', '2024 (1)', '2022 (1)', '2020 (1)'])
    expect(grupos.map(g => g.props('open'))).toEqual([true, true, true, false, false])
    expect(gantt.findAll('.v8-linha-tempo-linha')).toHaveLength(3)
    await grupos[4].find('button').trigger('click')
    await assentar()
    expect(gantt.findAll('.v8-linha-tempo-linha')).toHaveLength(4)

    const linhas = gantt.findAll('.v8-linha-tempo-linha')
    const emAnalise = linhas[0]
    expect(emAnalise.findAll('.v8-linha-tempo-segmento').map(s => s.classes()[1])).toEqual([
      'v8-linha-tempo-barra',
      'v8-linha-tempo-analise',
      'v8-linha-tempo-estimado'
    ])
    expect(emAnalise.find('.v8-linha-tempo-estimado-rotulo').text()).toBe('estimado')
    // o rótulo vem depois da linha de hoje, com fundo próprio: a linha passa por trás do texto
    const filhos = [...emAnalise.find('.v8-linha-tempo-trilho').element.children].map(e => e.classList[0])
    expect(filhos.indexOf('v8-linha-tempo-estimado-rotulo')).toBeGreaterThan(filhos.indexOf('v8-linha-tempo-hoje'))
    expect(css('dados.css')).toMatch(/\.v8-linha-tempo-estimado-rotulo \{[^}]*background: var\(--cor-superficie\);/)
    expect(emAnalise.classes()).toContain('v8-linha-tempo-tom-info')
    // A barra começa no início e o estimado começa onde a análise termina.
    const [barra, , estimado] = emAnalise.findAll('.v8-linha-tempo-segmento').map(s => s.element.style)
    expect(parseFloat(estimado.left)).toBeCloseTo(parseFloat(barra.left) + parseFloat(barra.width), 1)

    const comMarcos = linhas[1]
    expect(comMarcos.findAll('.v8-linha-tempo-marco').map(m => m.classes()[1])).toEqual([
      'v8-linha-tempo-marco-envio',
      'v8-linha-tempo-marco-resultado',
      'v8-linha-tempo-marco-celebracao',
      'v8-linha-tempo-marco-estrela',
      'v8-linha-tempo-marco-fim',
      'v8-linha-tempo-marco-triangulo',
      'v8-linha-tempo-marco-outro'
    ])
    // Tom desconhecido vale como neutra.
    expect(linhas[3].classes()).toContain('v8-linha-tempo-tom-neutra')

    // A linha de hoje cruza todas as linhas e aparece no eixo.
    expect(gantt.findAll('.v8-linha-tempo-hoje')).toHaveLength(4)
    expect(gantt.find('.v8-linha-tempo-hoje-rotulo').text()).toBe('Hoje')
    expect(anosDoEixo(gantt)).toEqual(['2020', '2021', '2022', '2023', '2024', '2025', '2026', '2027', '2028'])

    const legenda = gantt.find('.v8-linha-tempo-legenda').text()
    ;['Em análise há 290 dias', 'A vencer', 'Em dia', 'Vencida', 'Encerrada', 'Análise', 'Estimado', 'Envio', 'Resultado', 'Celebração', 'Assinatura', 'Fim', 'Entrega', 'Hoje'].forEach(
      item => expect(legenda).toContain(item)
    )

    const lista = montar(LinhaDoTempo, { props: { linhas: LINHAS.slice(0, 2), agrupar: false, comZoom: false } })
    expect(lista.findAllComponents(Recolhivel)).toHaveLength(0)
    expect(lista.findAll('.v8-linha-tempo-linha')).toHaveLength(2)
    expect(lista.find('.v8-intervalo-anos').exists()).toBe(false)
    expect(lista.find('.v8-linha-tempo-hoje').exists()).toBe(false)

    const vazia = montar(LinhaDoTempo, { props: { linhas: [], rotuloVazio: 'Sem itens.' } })
    expect(vazia.find('.v8-linha-tempo-vazia').text()).toBe('Sem itens.')
  })

  it('TGV-MET-043: o nível da linha recua o rótulo, e nível desconhecido vale 0', () => {
    const linhas = [
      linha(1, '2025', { fim: '2026-12-31', nivel: 1 }),
      linha(2, '2025', { fim: '2026-12-31', nivel: 2 }),
      linha(3, '2025', { fim: '2026-12-31', nivel: 7 }),
      linha(4, '2025', { fim: '2026-12-31' })
    ]
    const gantt = montar(LinhaDoTempo, { props: { linhas, agrupar: false, comZoom: false } })
    const niveis = gantt
      .findAll('.v8-linha-tempo-linha')
      .map(item => item.classes().find(classe => classe.startsWith('v8-linha-tempo-nivel-')) || null)
    expect(niveis).toEqual(['v8-linha-tempo-nivel-1', 'v8-linha-tempo-nivel-2', null, null])
    const tema = css('dados.css')
    expect(tema).toMatch(/\.v8-linha-tempo-nivel-1 \.v8-linha-tempo-rotulos \{\s*padding-left: 1rem;/)
    expect(tema).toMatch(/\.v8-linha-tempo-nivel-2 \.v8-linha-tempo-rotulos \{\s*padding-left: 2rem;/)
  })

  it('V8-CMP-050: o zoom tem as predefinições e o intervalo de anos', async () => {
    const gantt = montar(LinhaDoTempo, { props: { linhas: LINHAS, hoje: '2026-11-22' } })
    await assentar()
    // o rótulo visível separa o zoom de um filtro
    expect(gantt.find('.v8-linha-tempo-janela .v8-rotulo').text()).toBe('Janela do gráfico')
    expect(gantt.findComponent(IntervaloDeAnos).props('rotulo')).toBe('Janela do gráfico')
    const zoom = gantt.findComponent(GrupoAlternadores)
    expect(zoom.props('itens').map(item => item.rotulo)).toEqual(['Tudo', '10 anos', '5 anos', '2 anos', 'Ano corrente'])
    expect(zoom.props('modelValue')).toBe('tudo')
    const intervalo = gantt.findComponent(Deslizante)
    expect([intervalo.props('min'), intervalo.props('max')]).toEqual([2020, 2028])

    zoom.vm.$emit('update:modelValue', 'ano')
    await assentar()
    expect(anosDoEixo(gantt)).toEqual(['2026'])
    expect(gantt.find('.v8-intervalo-anos-texto').text()).toBe('2026')

    zoom.vm.$emit('update:modelValue', '2')
    await assentar()
    expect(anosDoEixo(gantt)).toEqual(['2025', '2026'])

    zoom.vm.$emit('update:modelValue', '10')
    await assentar()
    // Os dez anos que terminam no de hoje, recortados pelo que os dados alcançam.
    expect(anosDoEixo(gantt)[0]).toBe('2020')
    expect(anosDoEixo(gantt).at(-1)).toBe('2026')

    // O intervalo escolhido à mão tira a marca da predefinição.
    gantt.findComponent(Deslizante).vm.$emit('update:modelValue', [2022, 2024])
    await assentar()
    expect(anosDoEixo(gantt)).toEqual(['2022', '2023', '2024'])
    expect(gantt.find('.v8-intervalo-anos-texto').text()).toBe('2022 a 2024')
    expect(gantt.findComponent(GrupoAlternadores).props('modelValue')).toBe('')
    // Fora da janela, a linha de hoje some.
    expect(gantt.find('.v8-linha-tempo-hoje').exists()).toBe(false)

    gantt.findComponent(GrupoAlternadores).vm.$emit('update:modelValue', 'tudo')
    await assentar()
    expect(anosDoEixo(gantt)).toHaveLength(9)
  })

  it('V8-CMP-053: IntervaloDeAnos tem os atalhos e o deslizante, contados do ano de hoje', async () => {
    const intervalo = montar(IntervaloDeAnos, { props: { modelValue: null, min: 2015, max: 2026, hoje: 2026 } })
    await assentar()
    const atalhos = intervalo.findComponent(GrupoAlternadores)
    expect(atalhos.props('itens').map(item => item.rotulo)).toEqual(['Tudo', '10 anos', '5 anos', '2 anos', 'Ano corrente'])
    expect(atalhos.props('modelValue')).toBe('tudo')
    expect(intervalo.findComponent(Deslizante).props()).toMatchObject({ min: 2015, max: 2026, modelValue: [2015, 2026] })
    expect(intervalo.find('.v8-intervalo-anos-texto').text()).toBe('2015 a 2026')

    atalhos.vm.$emit('update:modelValue', '5')
    expect(intervalo.emitted('update:modelValue').at(-1)).toEqual([[2022, 2026]])
    expect(intervalo.emitted('confirmar').at(-1)).toEqual([[2022, 2026]])
    expect(intervalo.emitted('update:atalho').at(-1)).toEqual(['5'])
    atalhos.vm.$emit('update:modelValue', 'tudo')
    expect(intervalo.emitted('confirmar').at(-1)).toEqual([null])

    // sem v-model:atalho, a marca sai do intervalo
    await intervalo.setProps({ modelValue: [2025, 2026] })
    expect(intervalo.findComponent(GrupoAlternadores).props('modelValue')).toBe('2')
    await intervalo.setProps({ modelValue: [2019, 2021] })
    expect(intervalo.findComponent(GrupoAlternadores).props('modelValue')).toBe('')
    expect(intervalo.find('.v8-intervalo-anos-texto').text()).toBe('2019 a 2021')
  })

  it('V8-CMP-053: o arraste acompanha pelo v-model, confirmar sai no fim, e o domínio inteiro vale null', async () => {
    const intervalo = montar(IntervaloDeAnos, { props: { modelValue: [2020, 2024], min: 2015, max: 2026, hoje: 2026 } })
    await assentar()
    const deslizante = intervalo.findComponent(Deslizante)
    deslizante.vm.$emit('update:modelValue', [2018, 2024])
    expect(intervalo.emitted('update:modelValue').at(-1)).toEqual([[2018, 2024]])
    expect(intervalo.emitted('confirmar')).toBeUndefined()
    deslizante.vm.$emit('confirmar', [2018, 2024])
    expect(intervalo.emitted('confirmar').at(-1)).toEqual([[2018, 2024]])
    deslizante.vm.$emit('update:modelValue', [2015, 2026])
    expect(intervalo.emitted('update:modelValue').at(-1)).toEqual([null])
    expect(intervalo.emitted('update:atalho').at(-1)).toEqual(['tudo'])

    // o Deslizante avisa o fim do arraste pelo valueCommit do Reka
    const solto = montar(Deslizante, { props: { modelValue: [1, 5], min: 0, max: 10 } })
    solto.findComponent(SliderRoot).vm.$emit('valueCommit', [2, 5])
    expect(solto.emitted('confirmar')).toEqual([[[2, 5]]])

    // a regra dos atalhos, em funções puras, a mesma que a LinhaDoTempo reaplica
    const dominio = { min: 2020, max: 2028, hoje: 2026 }
    expect(intervaloDoAtalho('10', dominio)).toEqual([2020, 2026])
    expect(intervaloDoAtalho('ano', dominio)).toEqual([2026, 2026])
    expect(intervaloNoDominio([2010, 2030], dominio)).toEqual([2020, 2028])
    expect(atalhoDoIntervalo(null, dominio)).toBe('tudo')
    expect(atalhoDoIntervalo([2020, 2028], dominio)).toBe('tudo')
  })

  it('V8-CMP-054: a coluna dos rótulos alarga no Gantt largo, e rótulo e subrótulo vão até duas linhas, inteiros no title', async () => {
    const gantt = montar(LinhaDoTempo, { props: { linhas: LINHAS.slice(0, 1), hoje: '2026-11-22' } })
    await assentar()
    const linha = LINHAS[0]
    expect(gantt.find('.v8-linha-tempo-rotulo').attributes('title')).toBe(linha.rotulo)
    expect(gantt.find('.v8-linha-tempo-subrotulo').attributes('title')).toBe(linha.subrotulo)
    const tema = css('dados.css')
    expect(tema).toMatch(/\.v8-linha-tempo \{[^}]*container-type: inline-size;/)
    expect(tema).toMatch(/@container \(min-width: 64rem\) \{\s*\.v8-linha-tempo-eixo,\s*\.v8-linha-tempo-linha \{\s*grid-template-columns: 20rem minmax\(0, 1fr\);/)
    expect(tema).toMatch(/\.v8-linha-tempo-rotulo,\s*\.v8-linha-tempo-subrotulo \{[^}]*-webkit-line-clamp: 2;/)
  })

  it('V8-CMP-051: cada linha é um botão com o resumo em texto, e a cor não é o único sinal', async () => {
    const gantt = montar(LinhaDoTempo, { props: { linhas: LINHAS.slice(0, 2), hoje: '2026-11-22' } })
    await assentar()
    const [primeira, segunda] = gantt.findAll('button.v8-linha-tempo-linha')
    expect(primeira.attributes('type')).toBe('button')
    expect(primeira.attributes('aria-label')).toBe(
      'Item 1, Unidade 1; desde 01/02/2026; análise até 22/11/2026; fim estimado em 30/06/2027; ' +
        'Envio da proposta em 01/02/2026; Em análise há 290 dias'
    )
    expect(segunda.attributes('aria-label')).toContain('de 01/02/2025 a 31/12/2026')
    expect(segunda.attributes('aria-label')).toContain('A vencer')
    // O rótulo do tom aparece na própria linha, numa etiqueta do mesmo tom.
    const etiqueta = segunda.findComponent(Etiqueta)
    expect(etiqueta.props('tom')).toBe('aviso')
    expect(etiqueta.text()).toBe('A vencer')

    await primeira.trigger('click')
    expect(gantt.emitted('selecionar')).toEqual([[1]])
    expect(gantt.find('[role="region"]').attributes('aria-label')).toBe('Linha do tempo')

    // O movimento usa --duracao, que o tema zera com prefers-reduced-motion.
    expect(css('dados.css')).toMatch(/\.v8-linha-tempo-segmento\s*\{[^}]*transition:[^;]*var\(--duracao\)/)
    expect(css('tokens.css')).toMatch(/prefers-reduced-motion:\s*reduce\)\s*\{\s*:root\s*\{\s*--duracao:\s*0ms/)
  })

  it('V8-CMP-052: a ilha ds-dados mostra os componentes do grupo Dados', async () => {
    expect(Object.hasOwn(ilhas, 'ds-dados')).toBe(true)
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    const ilha = montar(DsDados)
    await assentar()
    ;[Tabela, Etiqueta, BarraDeFiltros, LinhaDoTempo, IntervaloDeAnos].forEach(componente => {
      expect(ilha.findComponent(componente).exists(), componente.__name).toBe(true)
    })
    // Uma etiqueta de cada tom.
    const tons = ilha.findAll('.v8-etiqueta').map(e => e.classes().find(c => c !== 'v8-etiqueta'))
    ;['neutra', 'sucesso', 'info', 'aviso', 'perigo'].forEach(tom => expect(tons).toContain(`v8-etiqueta-${tom}`))
    await ilha.find('tbody tr').trigger('click')
    expect(ilha.find('[data-ds-dados-escolhida]').text()).toBe('Ana Lima')
    expect(fetch).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
  })

  it('V8-DS-019: a ilha ds-dados fica na seção "Dados", com o aviso sem JavaScript', () => {
    const parcial = ler(path.resolve(RAIZ, '../../_templates/v8/v8/partials/ds/dados.html'))
    expect(parcial).toMatch(/{% v8_island "ds-dados" %}\s*<p class="v8-alerta v8-alerta-aviso">/)
    const componentes = ler(path.resolve(RAIZ, '../../_templates/v8/v8/partials/ds/componentes.html'))
    expect(componentes).not.toContain('ds-dados')
  })
})
