// API da revisão de um arquivo do zoneamento (docs/specs/zoneamento/atualizacao.md). Os endereços
// vêm do servidor, e os erros chegam como HttpError, do cliente HTTP.
import http from '~@/http/client'

export function apiDoArquivo(enderecos) {
  return {
    situacao: () => http.get(enderecos.situacao),
    revisao: () => http.get(enderecos.revisao),
    mapa: () => http.get(enderecos.mapa),
    escolher: escolhas => http.post(enderecos.escolhas, escolhas),
    decidir: decisao => http.post(enderecos.decisao, decisao),
    decidirGrupo: grupo => http.post(enderecos.grupo, grupo),
    criarZona: zona => http.post(enderecos.zona, zona),
    publicar: retrato => http.post(enderecos.publicar, { retrato })
  }
}

// A mensagem de um erro para mostrar junto do formulário: a do campo, a geral ou a padrão.
export function mensagemDoErro(erro) {
  const doCampo = Object.values(erro.campos || {}).flat()
  return [...(erro.gerais || []), ...doCampo].join(' ') || erro.mensagem || 'Não foi possível concluir.'
}
