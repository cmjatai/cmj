// Apresentação dos dados do Transferegov (docs/specs/transferegov/telas.md, "Respostas do JSON").
// O servidor manda dinheiro como texto decimal ('1234.50') e datas em ISO; aqui só se formata
// para pt-BR. Nenhuma regra é calculada (TGV-TEL-077).

const IDIOMA = 'pt-BR'
const FUSO = 'America/Sao_Paulo'

const moeda = new Intl.NumberFormat(IDIOMA, { style: 'currency', currency: 'BRL' })
const inteiro = new Intl.NumberFormat(IDIOMA)
const percentual = new Intl.NumberFormat(IDIOMA, { minimumFractionDigits: 1, maximumFractionDigits: 1 })
// Data sem hora: lida em UTC, para não mudar de dia com o fuso de quem vê.
const data = new Intl.DateTimeFormat(IDIOMA, { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'UTC' })
const dataHora = new Intl.DateTimeFormat(IDIOMA, { dateStyle: 'short', timeStyle: 'short', timeZone: FUSO })

const vazio = valor => valor === null || valor === undefined || valor === ''

export function formatarMoeda(valor) {
  const numero = Number(valor)
  return vazio(valor) || !Number.isFinite(numero) ? '' : moeda.format(numero)
}

export function formatarQuantidade(valor) {
  const numero = Number(valor)
  return vazio(valor) || !Number.isFinite(numero) ? '' : inteiro.format(numero)
}

// Percentual que o servidor manda como texto decimal ('45.3').
export function formatarPercentual(valor) {
  const numero = Number(valor)
  return vazio(valor) || !Number.isFinite(numero) ? '' : `${percentual.format(numero)}%`
}

export function formatarData(valor) {
  const partes = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(valor ?? ''))
  return partes ? data.format(new Date(Date.UTC(Number(partes[1]), Number(partes[2]) - 1, Number(partes[3])))) : ''
}

// Data e hora (ISO com hora e fuso) no horário de Brasília; data sem hora sai como data.
export function formatarDataHora(valor) {
  const texto = String(valor ?? '')
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(texto)) {
    return formatarData(texto)
  }
  const instante = new Date(texto)
  return Number.isNaN(instante.getTime()) ? formatarData(texto) : dataHora.format(instante)
}

// Hoje, em ISO, no horário de Brasília. Só desenha a linha de hoje quando a resposta não a traz.
export function hojeEmBrasilia(agora = new Date()) {
  const partes = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: FUSO })
      .formatToParts(agora)
      .map(parte => [parte.type, parte.value])
  )
  return `${partes.year}-${partes.month}-${partes.day}`
}

// Uma linha do tempo do JSON no formato da LinhaDoTempo: a cor e o rótulo da barra são os do
// prazo, que chega pronto do servidor.
// Os tipos de marco das transferências, na legenda: assinatura e prazo da prestação de contas
// com as formas do componente (docs/specs/transferegov/instrumento.md, TGV-INS-044).
export const TIPOS_DE_MARCO = [
  { tipo: 'envio', rotulo: 'Envio' },
  { tipo: 'resultado', rotulo: 'Resultado' },
  { tipo: 'celebracao', rotulo: 'Celebração' },
  { tipo: 'assinatura', rotulo: 'Assinatura', forma: 'estrela' },
  { tipo: 'fim', rotulo: 'Fim' },
  { tipo: 'prazo_contas', rotulo: 'Prazo das contas', forma: 'triangulo' }
]

export function paraLinhaDoTempo(linha) {
  return { ...linha, tom: linha.prazo?.tom || 'neutra', rotulo_do_tom: linha.prazo?.rotulo || '' }
}

// Um campo do dossiê: `tipo` é texto, moeda, data ou ano.
export function formatarCampo(campo) {
  const valor = campo?.valor
  if (vazio(valor)) {
    return ''
  }
  if (campo.tipo === 'moeda') {
    return formatarMoeda(valor)
  }
  if (campo.tipo === 'data') {
    return formatarData(valor)
  }
  return String(valor)
}
