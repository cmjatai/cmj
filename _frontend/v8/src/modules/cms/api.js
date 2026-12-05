// API das telas do cms no v8. Os erros chegam como HttpError, do cliente HTTP.
import http from '~@/http/client'

// O estado do pacote de fotos (docs/specs/cms/pacote-galeria.md, CMS-PAC-045), pedido ao
// mesmo endereço do arquivo: como o pedido é do cliente do v8, o servidor responde só
// { estado, imagens }, e nunca o arquivo. O estado é 'espera', 'pronto' ou 'limite'.
export function estadoDoPacote(endereco) {
  return http.get(endereco)
}
