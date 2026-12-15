import Resources from '~@/utils/resources'
import { useMessageStore } from '~@/modules/messages/store/MessageStore'

// Rótulo do app do Draft na API e chave dos drafts no cache sincronizado (`<app>_<model>`).
export const APP = 'draft'
export const CACHE_DE_DRAFTS = `${APP}_draft`

const PADRAO = 'Não foi possível concluir a operação.'

// A API responde com message, com detail ou com uma lista; a página de erro vem em HTML.
export function mensagemDeErro (error) {
  const data = error?.response?.data
  if (Array.isArray(data)) return data.join(' ')
  if (data && typeof data === 'object') return data.message || data.detail || PADRAO
  return PADRAO
}

export function useAcoesDoDraft () {
  const messageStore = useMessageStore()

  function avisarErro (error) {
    messageStore.addMessage({ type: 'danger', text: mensagemDeErro(error), timeout: 10000 })
  }

  // Executa a action. Se o servidor pedir confirmação, pergunta e repete o pedido.
  // Devolve a resposta, ou null quando não foi feita: o usuário já foi avisado.
  async function executar (model, id, action, params = {}) {
    const pedir = (extra) => Resources.Utils.patchModel({
      app: APP, model, id, action, progress: { params: { ...params, ...extra } }
    })
    try {
      return await pedir({})
    } catch (error) {
      const data = error?.response?.data
      if (error?.response?.status !== 409 || !data?.confirmar) {
        avisarErro(error)
        return null
      }
      if (!window.confirm(`${data.message} Continuar?`)) return null
    }
    try {
      return await pedir({ confirma: 1 })
    } catch (error) {
      avisarErro(error)
      return null
    }
  }

  async function excluir (model, id, pergunta) {
    if (!window.confirm(pergunta)) return false
    try {
      await Resources.Utils.deleteModel({ app: APP, model, id })
      return true
    } catch (error) {
      avisarErro(error)
      return false
    }
  }

  return { avisarErro, executar, excluir }
}
