// Botão de voltar ao topo (docs/specs/v8/shell.md, V8-SHELL-067).
//
// O HTML vem do Django, escondido pelo CSS, que também cuida do lugar dele. Aqui só se decide quando
// ele aparece, depois de uma parte da página rolada, e o que o clique faz.

export const ATRIBUTO_VISIVEL = 'data-v8-visivel'
// A parte da rolagem possível, de 0 a 1, a partir da qual o botão aparece.
export const PARTE_ROLADA = 0.1

const SELETOR = '[data-v8-ao-topo]'
const CONSULTA_SEM_MOVIMENTO = '(prefers-reduced-motion: reduce)'

export class BotaoAoTopo {
  constructor(botao, { janela = window, documento = document } = {}) {
    this.botao = botao
    this.janela = janela
    this.documento = documento
    this.quadro = null
    this.agendar = this.agendar.bind(this)
    this.atualizar = this.atualizar.bind(this)
    this.subir = this.subir.bind(this)
  }

  iniciar() {
    this.botao.addEventListener('click', this.subir)
    this.janela.addEventListener('scroll', this.agendar, { passive: true })
    this.janela.addEventListener('resize', this.agendar)
    // A página que cresce ou encolhe sem rolar, como a que abre um grupo, muda a conta.
    if (typeof this.janela.ResizeObserver === 'function') {
      this.observador = new this.janela.ResizeObserver(this.agendar)
      this.observador.observe(this.documento.body)
    }
    this.atualizar()
  }

  parar() {
    this.botao.removeEventListener('click', this.subir)
    this.janela.removeEventListener('scroll', this.agendar)
    this.janela.removeEventListener('resize', this.agendar)
    this.observador?.disconnect()
    if (this.quadro !== null) {
      this.janela.cancelAnimationFrame(this.quadro)
      this.quadro = null
    }
  }

  // Uma medida por quadro, por mais eventos que a rolagem dispare.
  agendar() {
    if (this.quadro === null) {
      this.quadro = this.janela.requestAnimationFrame(this.atualizar)
    }
  }

  passou() {
    const { scrollHeight, clientHeight } = this.documento.documentElement
    const curso = scrollHeight - clientHeight
    return curso > 0 && this.janela.scrollY >= curso * PARTE_ROLADA
  }

  atualizar() {
    this.quadro = null
    this.botao.toggleAttribute(ATRIBUTO_VISIVEL, this.passou())
  }

  // O botão some no caminho: o foco volta ao começo da página antes, para o próximo Tab partir dali.
  subir() {
    const { body } = this.documento
    body.setAttribute('tabindex', '-1')
    body.addEventListener('blur', () => body.removeAttribute('tabindex'), { once: true })
    body.focus({ preventScroll: true })
    const parado = this.janela.matchMedia(CONSULTA_SEM_MOVIMENTO).matches
    this.janela.scrollTo({ top: 0, behavior: parado ? 'instant' : 'smooth' })
  }
}

// Assume o botão da página, se o layout tiver um, e devolve a função que o solta.
export function iniciarBotaoAoTopo(opcoes = {}) {
  const botao = (opcoes.documento ?? document).querySelector(SELETOR)
  if (!botao) {
    return () => {}
  }
  const controle = new BotaoAoTopo(botao, opcoes)
  controle.iniciar()
  return () => controle.parar()
}
