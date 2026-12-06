// Atalhos de um intervalo de anos (docs/specs/v8/componentes.md, V8-CMP-053): a regra do
// `IntervaloDeAnos`, em funções puras, também usada pela `LinhaDoTempo` quando os dados mudam.
// O domínio é `{ min, max, hoje }`, em anos; um intervalo é `[primeiro, ultimo]`, e `null` vale
// como o domínio inteiro ("Tudo").

export const ATALHOS_DE_ANOS = [
  { valor: 'tudo', rotulo: 'Tudo' },
  { valor: '10', rotulo: '10 anos' },
  { valor: '5', rotulo: '5 anos' },
  { valor: '2', rotulo: '2 anos' },
  { valor: 'ano', rotulo: 'Ano corrente' }
]

function limitar(ano, { min, max }) {
  return Math.min(Math.max(ano, min), max)
}

export function mesmoIntervalo(a, b) {
  return Array.isArray(a) && Array.isArray(b) && a[0] === b[0] && a[1] === b[1]
}

// O intervalo de um atalho: os anos que terminam no de hoje, dentro do domínio.
export function intervaloDoAtalho(atalho, dominio) {
  const { min, max } = dominio
  const hoje = dominio.hoje ?? max
  if (atalho === 'ano') {
    return [limitar(hoje, dominio), limitar(hoje, dominio)]
  }
  const anos = Number(atalho)
  if (Number.isInteger(anos) && anos > 0) {
    return [limitar(hoje - anos + 1, dominio), limitar(hoje, dominio)]
  }
  return [min, max]
}

// O intervalo dentro do domínio; `null` (ou vazio) vira o domínio inteiro.
export function intervaloNoDominio(intervalo, dominio) {
  const { min, max } = dominio
  if (!Array.isArray(intervalo)) {
    return [min, max]
  }
  const primeiro = limitar(intervalo[0] ?? min, dominio)
  const ultimo = limitar(intervalo[1] ?? max, dominio)
  return primeiro <= ultimo ? [primeiro, ultimo] : [min, max]
}

// O atalho que dá este intervalo, ou '' quando nenhum dá. `null` é "Tudo". Um intervalo escolhido
// marca primeiro o atalho de anos que o dá; só sem nenhum, o que cobre o domínio inteiro é "Tudo".
export function atalhoDoIntervalo(intervalo, dominio) {
  if (!Array.isArray(intervalo)) {
    return 'tudo'
  }
  const encontrado = ATALHOS_DE_ANOS.filter(atalho => atalho.valor !== 'tudo').find(atalho =>
    mesmoIntervalo(intervalo, intervaloDoAtalho(atalho.valor, dominio))
  )
  if (encontrado) {
    return encontrado.valor
  }
  return mesmoIntervalo(intervalo, [dominio.min, dominio.max]) ? 'tudo' : ''
}

// O valor que sai do componente: o domínio inteiro vira `null`.
export function valorDoIntervalo(intervalo, dominio) {
  return mesmoIntervalo(intervalo, [dominio.min, dominio.max]) ? null : intervalo
}
