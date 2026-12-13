// Funções puras da tela do zoneamento (docs/specs/zoneamento/tela.md): da resposta do Django ao que o
// mapa, o menu e a ficha usam. Nenhuma regra nova: a precedência e os textos vêm do servidor.

// Minúsculas e sem acento, para a busca (ZON-TEL-022).
export function chave(texto) {
  return texto.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
}

// As zonas numa lista só, cada uma com o tipo dela.
export function listarZonas(tipos) {
  return tipos.flatMap(tipo => tipo.zonas.map(zona => ({ ...zona, sigla: tipo.sigla, tipo: tipo.nome, cor: tipo.cor })))
}

// O que o componente Mapa recebe, a de maior precedência primeiro. Zona sem desenho fica de fora.
export function areasDoMapa(zonas, desenhos) {
  return zonas
    .filter(zona => desenhos[zona.slug])
    .sort((a, b) => a.precedencia - b.precedencia)
    .map(zona => ({ id: zona.slug, nome: zona.nome, cor: zona.cor, ...desenhos[zona.slug] }))
}

// Os tipos só com as zonas que combinam com todas as palavras da busca, no nome, no tipo ou no texto.
export function filtrarTipos(tipos, busca) {
  const palavras = chave(busca).split(/\s+/).filter(Boolean)
  if (!palavras.length) {
    return tipos
  }
  return tipos
    .map(tipo => ({ ...tipo, zonas: tipo.zonas.filter(zona => combina(tipo, zona, palavras)) }))
    .filter(tipo => tipo.zonas.length)
}

function combina(tipo, zona, palavras) {
  const textos = zona.faixa ? zona.trechos : zona.itens.map(item => item.texto)
  const alvo = chave([tipo.sigla, tipo.nome, zona.nome, ...textos].join(' '))
  return palavras.every(palavra => alvo.includes(palavra))
}

export const TOM_DA_CONFERENCIA = { conferida: 'sucesso', em_conferencia: 'info', divergente: 'aviso' }

// Boa parte dos itens da lei já começa pelo próprio título ("Memorial descritivo - ..."). O título sai
// em destaque no lugar em que está, sem mudar o texto.
const TITULO_NO_TEXTO = /^(?:\d+\s*-\s*)?(?:conceituação|memorial\s*\/?\s*descritivo)/i

export function partirTexto(texto) {
  const inicio = texto.match(TITULO_NO_TEXTO)?.[0] || ''
  return { inicio, resto: texto.slice(inicio.length) }
}

export function dataEmPortugues(iso) {
  const [ano, mes, dia] = iso.split('-')
  return dia ? `${dia}/${mes}/${ano}` : ''
}

export function hectares(valor) {
  return `${valor.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} ha`
}

// O endereço da página com a zona escolhida (ZON-TEL-024).
export function enderecoDaZona(pagina, slug) {
  return slug ? `${pagina}?zona=${encodeURIComponent(slug)}` : pagina
}
