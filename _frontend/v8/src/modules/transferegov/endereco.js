// Estado do explorador no endereço da página (docs/specs/transferegov/telas.md, "Parâmetros do
// endereço", TGV-TEL-011). A query string é a fonte: o estado sai dela, e cada mudança vira uma
// query nova. A página do explorador e o JSON entendem os mesmos parâmetros, e o servidor ignora
// o valor que não conhece (TGV-TEL-012).

// Os filtros, na ordem da barra e das fichas. `comBusca` usa a seleção com busca, para listas
// longas.
export const FILTROS = [
  { chave: 'uf', rotulo: 'UF', comBusca: false },
  { chave: 'municipio', rotulo: 'Município', comBusca: true },
  { chave: 'modulo', rotulo: 'Módulo', comBusca: false },
  { chave: 'tipo', rotulo: 'Tipo de recebedor', comBusca: false },
  { chave: 'orgao', rotulo: 'Órgão', comBusca: true },
  { chave: 'situacao', rotulo: 'Situação', comBusca: false },
  { chave: 'parlamentar', rotulo: 'Parlamentar', comBusca: true },
  { chave: 'ano', rotulo: 'Ano', comBusca: false }
]

export const VISAO_LISTA = 'lista'
export const VISAO_LINHA_DO_TEMPO = 'linha-do-tempo'
// docs/specs/transferegov/paineis.md, TGV-PAI-001
export const VISAO_PAINEL = 'painel'
export const VISOES = [VISAO_LISTA, VISAO_LINHA_DO_TEMPO, VISAO_PAINEL]

function primeiro(valor) {
  const unico = Array.isArray(valor) ? valor[0] : valor
  return typeof unico === 'string' ? unico.trim() : ''
}

// Um ano do período (docs/specs/transferegov/paineis.md, TGV-PAI-010): quatro dígitos, ou vazio.
function ano(valor) {
  const texto = primeiro(valor)
  return /^\d{4}$/.test(texto) ? texto : ''
}

// O recorte de um indicador ou alerta da sala (docs/specs/transferegov/sala-de-situacao.md,
// TGV-SAL-004): a lista fechada fica no servidor, que ignora o valor que não conhece.
function recorte(valor) {
  const texto = primeiro(valor)
  return /^[a-z_]{1,30}$/.test(texto) ? texto : ''
}

// { visao, filtros: { uf, municipio, ... }, de, ate, recorte, busca, ordem, pagina } a partir da query.
export function estadoDaQuery(query = {}) {
  const visao = primeiro(query.visao)
  const pagina = Number.parseInt(primeiro(query.pagina), 10)
  return {
    visao: VISOES.includes(visao) ? visao : VISAO_LISTA,
    filtros: Object.fromEntries(FILTROS.map(filtro => [filtro.chave, primeiro(query[filtro.chave])])),
    de: ano(query.de),
    ate: ano(query.ate),
    recorte: recorte(query.recorte),
    busca: primeiro(query.busca),
    ordem: primeiro(query.ordem),
    pagina: Number.isInteger(pagina) && pagina > 1 ? pagina : 1
  }
}

// Os parâmetros do JSON: filtros, período, busca e ordem; a página só na lista. Vazio não vai.
export function parametrosDoJson(estado) {
  const parametros = {}
  FILTROS.forEach(filtro => {
    if (estado.filtros[filtro.chave]) {
      parametros[filtro.chave] = estado.filtros[filtro.chave]
    }
  })
  ;['de', 'ate', 'recorte'].forEach(chave => {
    if (estado[chave]) {
      parametros[chave] = estado[chave]
    }
  })
  if (estado.busca) {
    parametros.busca = estado.busca
  }
  if (estado.ordem) {
    parametros.ordem = estado.ordem
  }
  if (estado.visao === VISAO_LISTA && estado.pagina > 1) {
    parametros.pagina = String(estado.pagina)
  }
  return parametros
}

// A query da página: os parâmetros do JSON e a visão, que só aparece quando não é a lista.
export function queryDoEstado(estado) {
  const query = parametrosDoJson(estado)
  return estado.visao === VISAO_LISTA ? query : { visao: estado.visao, ...query }
}

// Identifica o que está na tela: a visão e os parâmetros pedidos ao JSON dela.
export function chaveDoEstado(estado) {
  return `${estado.visao}?${new URLSearchParams(parametrosDoJson(estado)).toString()}`
}

// O endereço do JSON do dossiê vem do servidor, com `{id}` no lugar do número.
export function enderecoDoDossie(modelo, id) {
  return String(modelo || '').replace('{id}', encodeURIComponent(id))
}
