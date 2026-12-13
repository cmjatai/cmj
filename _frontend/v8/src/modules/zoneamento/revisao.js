// Funções puras da revisão de um arquivo (docs/specs/zoneamento/atualizacao.md, ZON-ATU-030 a 035
// e 043). Nenhuma regra nova: o servidor confere tudo de novo.

export const PENDENTE = 'pendente'
export const ACEITA = 'aceita'
export const RECUSADA = 'recusada'

// Situações em que uma tarefa está rodando, e a página espera.
export const EM_ESPERA = ['recebido', 'lendo', 'publicando']

const SEM_TIPO = '--cor-texto-suave'

export function nomeDoTipo(sigla) {
  return sigla || 'sem zona'
}

export function tituloDaMudanca(mudanca) {
  if (mudanca.de === mudanca.para) {
    return `${nomeDoTipo(mudanca.de)}, de uma zona para outra`
  }
  return `${nomeDoTipo(mudanca.de)} → ${nomeDoTipo(mudanca.para)}`
}

export function emHectares(valor) {
  return `${valor.toLocaleString('pt-BR', { maximumFractionDigits: 2 })} ha`
}

// 'pendente', 'aceita', 'recusada' ou 'publicada'.
export function estadoDaMudanca(decisao) {
  return decisao?.publicada ? 'publicada' : decisao?.decisao || PENDENTE
}

export const ESTADOS = {
  pendente: { rotulo: 'Sem decisão', tom: 'neutra' },
  aceita: { rotulo: 'Aceita', tom: 'sucesso' },
  recusada: { rotulo: 'Recusada', tom: 'perigo' },
  publicada: { rotulo: 'No mapa', tom: 'info' }
}

// Os grupos por tipo de antes e de agora, na ordem da maior mudança. As de onde o mapa segue lei
// posterior ficam num grupo à parte, que não se decide de uma vez (ZON-ATU-026).
export function agrupar(mudancas, decisoes, filtro = '') {
  const grupos = new Map()
  for (const mudanca of mudancas) {
    const estado = estadoDaMudanca(decisoes[mudanca.chave])
    if (filtro && estado !== filtro) {
      continue
    }
    const chave = `${mudanca.de}|${mudanca.para}|${mudanca.diverge}`
    if (!grupos.has(chave)) {
      grupos.set(chave, {
        chave,
        de: mudanca.de,
        para: mudanca.para,
        diverge: mudanca.diverge,
        titulo: tituloDaMudanca(mudanca),
        hectares: 0,
        semDecisao: 0,
        // das sem decisão, as que o arquivo não diz de que zona são
        semZona: 0,
        mudancas: []
      })
    }
    const grupo = grupos.get(chave)
    grupo.hectares += mudanca.hectares
    grupo.semDecisao += estado === PENDENTE ? 1 : 0
    grupo.semZona += estado === PENDENTE && !mudanca.indicada ? 1 : 0
    grupo.mudancas.push({ ...mudanca, estado })
  }
  return [...grupos.values()]
}

// As zonas que podem receber a área: as do tipo novo, com as que encostam nela à frente. Nenhuma
// vem escolhida (ZON-ATU-025).
export function destinosPossiveis(zonas, tipo, sugestoes = []) {
  const doTipo = zonas.filter(zona => zona.tipo === tipo)
  const encostam = sugestoes.map(chave => doTipo.find(zona => zona.chave === chave)).filter(Boolean)
  return { encostam, outras: doTipo.filter(zona => !encostam.includes(zona)) }
}

export function corDoTipo(tipos, sigla) {
  return tipos.find(tipo => tipo.sigla === sigla)?.cor || SEM_TIPO
}

// As mudanças como áreas do mapa. Na prévia, só as aceitas.
export function areasDaRevisao(mudancas, decisoes, tipos, { previa = false } = {}) {
  return mudancas
    .filter(mudanca => !previa || estadoDaMudanca(decisoes[mudanca.chave]) === ACEITA)
    .map(mudanca => ({
      id: String(mudanca.chave),
      nome: `${mudanca.ordem}. ${tituloDaMudanca(mudanca)}`,
      cor: corDoTipo(tipos, mudanca.para),
      geometria: mudanca.geometria
    }))
}

// As zonas publicadas, para ficarem por baixo.
export function areasPublicadas(zonas, desenhos, tipos) {
  return zonas
    .filter(zona => desenhos[zona.slug])
    .map(zona => ({ id: zona.slug, nome: zona.nome, cor: corDoTipo(tipos, zona.tipo), ...desenhos[zona.slug] }))
}

// A próxima sem decisão depois desta, dando a volta na lista.
export function proximaPendente(mudancas, decisoes, atual) {
  const posicao = mudancas.findIndex(mudanca => mudanca.chave === atual)
  const seguintes = [...mudancas.slice(posicao + 1), ...mudancas.slice(0, posicao + 1)]
  return seguintes.find(mudanca => mudanca.chave !== atual && estadoDaMudanca(decisoes[mudanca.chave]) === PENDENTE)?.chave || null
}

function plural(quantidade, um, varios) {
  return `${quantidade} ${quantidade === 1 ? um : varios}`
}

// O que a publicação vai fazer, em frases (ZON-ATU-043).
export function frasesDoBalanco(balanco) {
  const frases = []
  if (balanco.mudam.length) {
    frases.push(`${plural(balanco.mudam.length, 'zona muda', 'zonas mudam')} de desenho: ${balanco.mudam.join(', ')}.`)
  }
  if (balanco.saem.length) {
    frases.push(`${plural(balanco.saem.length, 'zona fica sem desenho e sai do mapa', 'zonas ficam sem desenho e saem do mapa')}: ${balanco.saem.join(', ')}.`)
  }
  if (balanco.saem_do_mapa) {
    frases.push(`${emHectares(balanco.saem_do_mapa)} saem da zona em que estão, sem ir para outra.`)
  }
  if (balanco.sem_lei) {
    frases.push(`${plural(balanco.sem_lei, 'mudança aceita não indica', 'mudanças aceitas não indicam')} a lei: a zona que recebe a área vai aparecer como divergente.`)
  }
  if (balanco.sem_decisao) {
    frases.push(`${plural(balanco.sem_decisao, 'mudança fica sem decisão', 'mudanças ficam sem decisão')}: o mapa não muda ali, e você pode publicar de novo depois.`)
  }
  return frases
}
