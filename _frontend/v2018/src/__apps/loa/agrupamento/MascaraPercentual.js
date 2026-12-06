// Máscara do percentual dos registros contábeis do agrupamento (LOA-AGR-101). O número é
// digitado da esquerda para a direita, com a vírgula, como num campo comum: a máscara reversa
// do plugin jQuery Mask, boa para 2 casas, não deixava digitar a vírgula e obrigava a digitar
// as 7 casas para chegar a um número inteiro.
//
// Enquanto se digita, ficam o sinal de menos no início, até 4 dígitos inteiros, uma vírgula e
// até 7 casas; o resto é descartado. Sem vírgula no texto, o ponto vale como vírgula (teclado
// numérico e valor vindo do servidor); com vírgula, os pontos são separadores de milhar e saem.
// Ao sair do campo, o número é completado com as 7 casas.
export default class MascaraPercentual {
  constructor ({ inteiros = 4, casas = 7 } = {}) {
    this.inteiros = inteiros
    this.casas = casas
  }

  // Devolve o texto aceito e a posição equivalente do cursor
  limpar (texto, cursor = texto.length) {
    const separador = texto.includes(',') ? ',' : '.'
    let saida = ''
    let temVirgula = false
    let inteiros = 0
    let decimais = 0
    let novoCursor = 0

    for (let i = 0; i < texto.length; i++) {
      const caractere = texto[i]
      if (caractere === '-' && saida === '') {
        saida = '-'
      } else if (/\d/.test(caractere)) {
        if (!temVirgula && inteiros < this.inteiros) {
          saida += caractere
          inteiros++
        } else if (temVirgula && decimais < this.casas) {
          saida += caractere
          decimais++
        }
      } else if (caractere === separador && !temVirgula) {
        saida += inteiros === 0 ? '0,' : ','
        temVirgula = true
      }
      if (i < cursor) novoCursor = saida.length
    }

    return { texto: saida, cursor: novoCursor }
  }

  // Forma final do número: sem zeros à esquerda e com as 7 casas; vazio sem nenhum dígito
  normalizar (texto) {
    const limpo = this.limpar(texto || '').texto
    if (!/\d/.test(limpo)) return ''

    const sinal = limpo.startsWith('-') ? '-' : ''
    const [inteiro, decimal = ''] = limpo.replace('-', '').split(',')
    return `${sinal}${inteiro.replace(/^0+(?=\d)/, '') || '0'},${decimal.padEnd(this.casas, '0')}`
  }

  // Liga a máscara ao campo (objeto jQuery) e formata o valor que ele já tem
  aplicar (campo) {
    campo.attr('inputmode', 'decimal')
    campo.on('input', (event) => this.aoDigitar(event.target))
    campo.on('blur', (event) => {
      event.target.value = this.normalizar(event.target.value)
    })
    campo.val(this.normalizar(campo.val()))
  }

  aoDigitar (elemento) {
    const posicao = elemento.selectionStart ?? elemento.value.length
    const { texto, cursor } = this.limpar(elemento.value, posicao)
    if (texto === elemento.value) return

    elemento.value = texto
    if (elemento.ownerDocument.activeElement === elemento) {
      elemento.setSelectionRange(cursor, cursor)
    }
  }
}
