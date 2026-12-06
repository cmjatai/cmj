// Montagem do `option` do ECharts e do tema a partir dos tokens (docs/specs/v8/componentes.md,
// V8-CMP-061, 062 e 066 a 068). Funções puras: recebem o que precisam e não tocam o DOM.

const IDIOMA = 'pt-BR'

// A paleta das séries, na ordem: só tokens que o tema já tem (D11). Primeiro as cores de matiz
// distinto, com um só azul; os outros azuis do tema (informação, realce e primária forte) ficam
// por último, porque se confundem entre si e, no modo escuro, chegam a coincidir (D13).
export const TOKENS_DA_PALETA = [
  '--cor-primaria',
  '--cor-sucesso',
  '--cor-aviso',
  '--cor-perigo',
  '--cor-texto-suave',
  '--cor-info',
  '--cor-realce',
  '--cor-primaria-forte'
]
const TOKENS_DO_TEXTO = ['--cor-texto', '--cor-texto-suave', '--cor-borda', '--cor-superficie']

// As cores do tema em vigor, lidas de um estilo computado (`getComputedStyle`).
export function temaDosTokens(estilo) {
  const cores = {}
  ;[...TOKENS_DO_TEXTO, ...TOKENS_DA_PALETA].forEach(token => {
    const valor = String(estilo?.getPropertyValue?.(token) || '').trim()
    if (valor) {
      cores[token] = valor
    }
  })
  // A fonte em vigor, para o ECharts medir o texto com a mesma fonte que desenha.
  const fonte = String(estilo?.getPropertyValue?.('font-family') || '').trim()
  return {
    cores,
    fonte: fonte || 'sans-serif',
    texto: cores['--cor-texto'] || '',
    textoSuave: cores['--cor-texto-suave'] || '',
    borda: cores['--cor-borda'] || '',
    superficie: cores['--cor-superficie'] || '',
    paleta: TOKENS_DA_PALETA.map(token => cores[token]).filter(Boolean)
  }
}

const FORMATOS = {
  moeda: {
    cheio: new Intl.NumberFormat(IDIOMA, { style: 'currency', currency: 'BRL' }),
    curto: new Intl.NumberFormat(IDIOMA, { style: 'currency', currency: 'BRL', notation: 'compact' })
  },
  quantidade: {
    cheio: new Intl.NumberFormat(IDIOMA),
    curto: new Intl.NumberFormat(IDIOMA, { notation: 'compact' })
  },
  percentual: {
    cheio: new Intl.NumberFormat(IDIOMA, { minimumFractionDigits: 1, maximumFractionDigits: 1 }),
    curto: new Intl.NumberFormat(IDIOMA, { maximumFractionDigits: 0 })
  }
}

// O texto de um valor no formato (`moeda`, `quantidade` ou `percentual`); `curto` para os eixos.
export function formatarValor(valor, formato = 'quantidade', curto = false) {
  const numero = Number(valor)
  if (valor === null || valor === undefined || valor === '' || !Number.isFinite(numero)) {
    return ''
  }
  const formatos = FORMATOS[formato] || FORMATOS.quantidade
  const texto = (curto ? formatos.curto : formatos.cheio).format(numero)
  return formato === 'percentual' ? `${texto}%` : texto
}

function corDaSerie(serie, indice, tema) {
  if (serie.cor && tema.cores[serie.cor]) {
    return tema.cores[serie.cor]
  }
  return tema.paleta.length ? tema.paleta[indice % tema.paleta.length] : undefined
}

function corDoToken(token, tema, reserva) {
  return (token && tema.cores[token]) || reserva
}

function eixoDeValor(formato, tema, extra = {}) {
  return {
    type: 'value',
    axisLabel: { color: tema.textoSuave, formatter: valor => formatarValor(valor, formato, true) },
    splitLine: { lineStyle: { color: tema.borda } },
    ...extra
  }
}

// Rótulo de categoria mais longo que isto é girado (no eixo deitado) e truncado; o nome inteiro
// fica na dica.
const ROTULO_LONGO = 10
const LARGURA_DO_ROTULO = 140

function eixoDeCategoria(categorias, tema, horizontal) {
  const rotulos = categorias.map(String)
  const longos = rotulos.some(rotulo => rotulo.length > ROTULO_LONGO)
  const ajuste = longos
    ? { interval: 0, width: LARGURA_DO_ROTULO, overflow: 'truncate', rotate: horizontal ? 0 : 35 }
    : {}
  return {
    type: 'category',
    data: rotulos,
    axisLabel: { color: tema.textoSuave, ...ajuste },
    axisLine: { lineStyle: { color: tema.borda } }
  }
}

// Linhas que a legenda ocupa na largura dada, estimadas pelo tamanho dos nomes: o topo da grade
// fica abaixo dela.
const LARGURA_PADRAO = 600
const ALTURA_DA_LINHA_DA_LEGENDA = 24

function linhasDaLegenda(nomes, largura) {
  let linhas = 1
  let ocupado = 0
  nomes.forEach(nome => {
    const item = 35 + String(nome).length * 7
    if (ocupado && ocupado + item > largura) {
      linhas += 1
      ocupado = 0
    }
    ocupado += item
  })
  return linhas
}

function opcaoDeRosca({ categorias, series, formato, largura }, tema) {
  const [serie] = series
  // A legenda fica em cima, como nos outros tipos, e a rosca ocupa o espaço abaixo dela.
  const topo = 12 + linhasDaLegenda(categorias, largura || LARGURA_PADRAO) * ALTURA_DA_LINHA_DA_LEGENDA
  return {
    tooltip: { trigger: 'item', valueFormatter: valor => formatarValor(valor, formato) },
    legend: { top: 0, textStyle: { color: tema.texto } },
    series: [
      {
        type: 'pie',
        name: serie?.nome || '',
        top: topo,
        bottom: 8,
        radius: ['45%', '70%'],
        label: { color: tema.texto },
        data: categorias.map((categoria, indice) => ({
          name: String(categoria),
          value: serie?.valores?.[indice] ?? null,
          itemStyle: { color: tema.paleta.length ? tema.paleta[indice % tema.paleta.length] : undefined }
        }))
      }
    ]
  }
}

// O funil (V8-CMP-066): uma série, as etapas na ordem das categorias, a largura proporcional ao
// valor e uma só cor. O rótulo, ao lado, traz o valor e a parte da primeira etapa.
function opcaoDeFunil({ categorias, series, formato }, tema) {
  const [serie] = series
  const valores = serie?.valores || []
  const primeiro = Number(valores[0]) || 0
  const maior = Math.max(1, ...valores.map(valor => Number(valor) || 0))
  const cor = serie ? corDaSerie(serie, 0, tema) : undefined
  return {
    tooltip: { trigger: 'item', valueFormatter: valor => formatarValor(valor, formato) },
    legend: { show: false },
    series: [
      {
        type: 'funnel',
        name: serie?.nome || '',
        sort: 'none',
        min: 0,
        max: maior,
        left: 8,
        right: '45%',
        top: 8,
        bottom: 8,
        gap: 2,
        label: {
          show: true,
          position: 'right',
          color: tema.texto,
          formatter: ({ name, value }) => {
            const parte = primeiro ? ` (${formatarValor((Number(value) * 100) / primeiro, 'percentual')})` : ''
            return `${name}: ${formatarValor(value, formato)}${parte}`
          }
        },
        labelLine: { lineStyle: { color: tema.borda } },
        itemStyle: { color: cor, borderColor: tema.superficie, borderWidth: 1 },
        data: categorias.map((categoria, indice) => ({ name: String(categoria), value: valores[indice] ?? null }))
      }
    ]
  }
}

// O radar (V8-CMP-067): um eixo por categoria, uma área por série, com as cores da paleta. Cada
// eixo vai de `minimo` (ou 0) a `maximo` ou, sem ele, ao maior valor das séries naquele eixo.
const ESPACO_DOS_NOMES_DO_RADAR = 36

function opcaoDeRadar({ categorias, series, formato, minimo, maximo, largura, alturaEmPx }, tema) {
  const legenda = series.length > 1
  const topo = legenda ? 12 + linhasDaLegenda(series.map(serie => serie.nome), largura || LARGURA_PADRAO) * ALTURA_DA_LINHA_DA_LEGENDA : 8
  const maiores = categorias.map((_, indice) => Math.max(0, ...series.map(serie => Number(serie.valores?.[indice]) || 0)))
  const radar = {
    indicator: categorias.map((nome, indice) => ({
      name: String(nome),
      min: minimo ?? 0,
      max: maximo ?? (maiores[indice] || 1)
    })),
    axisName: { color: tema.textoSuave },
    axisLine: { lineStyle: { color: tema.borda } },
    splitLine: { lineStyle: { color: tema.borda } },
    splitArea: { show: false }
  }
  // Com o tamanho da área, o radar fica abaixo da legenda, com espaço para os nomes dos eixos.
  if (largura && alturaEmPx) {
    const raio = Math.max(20, Math.min(largura, alturaEmPx - topo) / 2 - ESPACO_DOS_NOMES_DO_RADAR)
    radar.center = [largura / 2, topo + (alturaEmPx - topo) / 2]
    radar.radius = raio
  }
  return {
    tooltip: { trigger: 'item', valueFormatter: valor => formatarValor(valor, formato) },
    legend: { show: legenda, top: 0, textStyle: { color: tema.texto } },
    radar,
    series: [
      {
        type: 'radar',
        data: series.map((serie, indice) => {
          const cor = corDaSerie(serie, indice, tema)
          return {
            name: serie.nome,
            value: serie.valores,
            itemStyle: { color: cor },
            lineStyle: { color: cor, width: 2 },
            areaStyle: { color: cor, opacity: 0.08 }
          }
        })
      }
    ]
  }
}

// As faixas (V8-CMP-068): cada uma é um par de séries de linha empilhadas, invisíveis na dica,
// a de baixo em `inferior` e a de cima, preenchida, com a diferença até `superior`. Ficam atrás
// das séries, e só a de cima aparece na legenda.
function seriesDasFaixas(faixas, tema) {
  return faixas.flatMap((faixa, indice) => {
    const pilha = `faixa-${indice}`
    const cor = corDoToken(faixa.cor, tema, tema.textoSuave)
    const inferior = faixa.inferior || []
    const comum = {
      type: 'line',
      stack: pilha,
      symbol: 'none',
      silent: true,
      z: 1,
      step: faixa.degraus ? 'middle' : false,
      lineStyle: { opacity: 0 },
      tooltip: { show: false }
    }
    return [
      { ...comum, name: `${pilha}-base`, data: inferior },
      {
        ...comum,
        name: faixa.nome,
        data: (faixa.superior || []).map((superior, posicao) => {
          const base = inferior[posicao]
          return superior === null || superior === undefined || base === null || base === undefined ? null : superior - base
        }),
        itemStyle: { color: cor },
        areaStyle: { color: cor, opacity: 0.14 }
      }
    ]
  })
}

// Os pontos em destaque de uma série: maiores e na cor pedida (perigo, sem ela).
function dadosComDestaques(serie, tema) {
  const destaques = new Map(
    (serie.destaques || []).map(destaque => (typeof destaque === 'number' ? [destaque, null] : [destaque.indice, destaque.cor]))
  )
  if (!destaques.size) {
    return serie.valores
  }
  return (serie.valores || []).map((valor, indice) =>
    destaques.has(indice)
      ? { value: valor, symbolSize: 11, itemStyle: { color: corDoToken(destaques.get(indice) || '--cor-perigo', tema, undefined) } }
      : valor
  )
}

function opcaoDeEixos({ tipo, categorias, series, faixas = [], minimo, maximo, empilhado, horizontal, formato, formatoSecundario, largura }, tema) {
  const segundo = series.some(serie => serie.eixo === 1)
  const limites = {}
  if (minimo !== null && minimo !== undefined) {
    limites.min = minimo
  }
  if (maximo !== null && maximo !== undefined) {
    limites.max = maximo
  }
  const eixosDeValor = [eixoDeValor(formato, tema, limites)]
  if (segundo) {
    eixosDeValor.push(eixoDeValor(formatoSecundario || formato, tema, { splitLine: { show: false } }))
  }
  const categoria = eixoDeCategoria(categorias, tema, horizontal)
  const nomesDaLegenda = [...series.map(serie => serie.nome), ...faixas.map(faixa => faixa.nome)]
  const legenda = nomesDaLegenda.length > 1
  const topo = legenda ? 12 + linhasDaLegenda(nomesDaLegenda, largura || LARGURA_PADRAO) * ALTURA_DA_LINHA_DA_LEGENDA : 16
  return {
    tooltip: {
      trigger: 'axis',
      valueFormatter: valor => formatarValor(valor, formato)
    },
    legend: { show: legenda, top: 0, data: nomesDaLegenda, textStyle: { color: tema.texto } },
    // Os rótulos dos eixos ficam dentro da área (o `containLabel` do ECharts 6).
    grid: { left: 8, right: 8, bottom: 8, top: topo, outerBoundsMode: 'same', outerBoundsContain: 'axisLabel' },
    xAxis: horizontal ? eixosDeValor[0] : categoria,
    yAxis: horizontal ? categoria : eixosDeValor,
    series: [
      ...seriesDasFaixas(faixas, tema),
      ...series.map((serie, indice) => {
        const linha = serie.tipo === 'linha' || (tipo === 'linhas' && serie.tipo !== 'barra')
        return {
          name: serie.nome,
          type: linha ? 'line' : 'bar',
          data: dadosComDestaques(serie, tema),
          yAxisIndex: !horizontal && serie.eixo === 1 ? 1 : 0,
          stack: empilhado && !linha ? 'total' : undefined,
          smooth: false,
          z: 2,
          itemStyle: { color: corDaSerie(serie, indice, tema) },
          // a linha tracejada é de referência: sem os marcadores dos pontos (a chave só entra
          // nela, porque o ECharts lê `showSymbol: undefined` como desligado)
          ...(serie.tracejado ? { lineStyle: { type: 'dashed' }, showSymbol: false } : {}),
          tooltip:
            serie.eixo === 1 && formatoSecundario
              ? { valueFormatter: valor => formatarValor(valor, formatoSecundario) }
              : undefined
        }
      })
    ]
  }
}

// O `option` do ECharts a partir dos atalhos, com o `opcao` recebido mesclado por cima (V8-CMP-061).
export function montarOpcao(entrada, tema) {
  const dados = {
    tipo: 'barras',
    categorias: [],
    series: [],
    empilhado: false,
    horizontal: false,
    formato: 'quantidade',
    formatoSecundario: '',
    faixas: [],
    minimo: null,
    maximo: null,
    ...entrada
  }
  const montadores = { rosca: opcaoDeRosca, funil: opcaoDeFunil, radar: opcaoDeRadar }
  const base = (montadores[dados.tipo] || opcaoDeEixos)(dados, tema)
  const comum = {
    aria: { enabled: true },
    animationDuration: 300,
    textStyle: { color: tema.texto, fontFamily: tema.fonte || 'sans-serif' },
    backgroundColor: 'transparent',
    color: tema.paleta
  }
  return _.merge({}, comum, base, dados.opcao || {})
}
