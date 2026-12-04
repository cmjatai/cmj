// Apoio aos testes do explorador do Transferegov: respostas de exemplo no formato do contrato
// (docs/specs/transferegov/telas.md, "Respostas do JSON"), o router da página e a montagem.
// Nomes e números são fictícios.
import { mount } from '@vue/test-utils'
import { createMemoryHistory } from 'vue-router'
import pinia from '~@/core/pinia'
import { criarRouter } from '~@/core/router'
import ExploradorDeTransferencias from '~@/modules/transferegov/ilhas/ExploradorDeTransferencias.vue'
import SalaDeSituacao from '~@/modules/transferegov/ilhas/SalaDeSituacao.vue'
import { respostaJson, simularFetch } from '../http/apoio'

export const PAGINA = '/transferencias-federais'
export const URL_LISTA = '/v8/transferegov/transferencias/'
export const URL_LINHA_DO_TEMPO = '/v8/transferegov/linha-do-tempo/'
export const URL_PAINEL = '/v8/transferegov/painel/'
// docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-001
export const URL_SALA = '/v8/transferegov/sala/'
export const PAGINA_DA_SALA = '/transferencias-federais/sala-de-situacao'
export const ENDERECOS = {
  lista: URL_LISTA,
  linha_do_tempo: URL_LINHA_DO_TEMPO,
  painel: URL_PAINEL,
  dossie: '/v8/transferegov/transferencias/{id}/',
  explorador: '/transferencias-federais',
  programas_abertos: '/transferencias-federais/programas-abertos',
  sala: PAGINA_DA_SALA,
  sala_json: URL_SALA
}

export const FACETAS = {
  uf: [{ valor: 'GO', rotulo: 'GO', quantidade: 1234 }],
  municipio: [
    { valor: '5211909', rotulo: 'Jataí/GO', quantidade: 1200 },
    { valor: '5200000', rotulo: 'Município Exemplo/GO', quantidade: 34 }
  ],
  modulo: [
    { valor: 'convenios', rotulo: 'Convênios', quantidade: 1000 },
    { valor: 'especiais', rotulo: 'Transferências especiais', quantidade: 234 }
  ],
  tipo: [{ valor: 'municipio', rotulo: 'Município', quantidade: 900 }],
  orgao: [{ valor: '36000', rotulo: 'Ministério Exemplo', quantidade: 400 }],
  situacao: [{ valor: 'em_execucao', rotulo: 'Em execução', quantidade: 300 }],
  ano: [
    { valor: 2025, rotulo: '2025', quantidade: 300 },
    { valor: 2024, rotulo: '2024', quantidade: 280 }
  ],
  parlamentar: []
}

export const FONTE = {
  modulos: [
    { modulo: 'convenios', rotulo: 'Convênios', data_da_fonte: '2026-12-01' },
    { modulo: 'especiais', rotulo: 'Transferências especiais', data_da_fonte: '2026-11-30' }
  ],
  ultima_execucao: '2026-12-02T09:15:00+00:00'
}

export const SITUACAO = { valor: 'em_execucao', rotulo: 'Em execução', tom: 'sucesso' }
export const PRAZO = { nivel: 'vencida', rotulo: 'Vencida', tom: 'perigo' }

export function linhaDaLista(id, extra = {}) {
  return {
    id,
    endereco: `${PAGINA}/${id}`,
    ano: 2024,
    numero: `9${id}000/2024`,
    modulo: 'convenios',
    modulo_rotulo: 'Convênios',
    recebedor: 'Prefeitura Exemplo',
    orgao_ou_parlamentar: 'Ministério Exemplo',
    objeto: 'Construção de unidade de exemplo',
    repasse: '150000.00',
    situacao: SITUACAO,
    prazo: PRAZO,
    envio: '2024-03-10',
    fim_vigencia: '2025-12-31',
    ausente_desde: null,
    ...extra
  }
}

// O período da resposta (docs/specs/transferegov/paineis.md, TGV-PAI-013): sem período escolhido.
export const PERIODO = {
  de: null,
  ate: null,
  rotulo: '',
  min: 2015,
  max: 2026,
  hoje: 2026,
  atalhos: [
    { chave: 'tudo', rotulo: 'Tudo', de: null, ate: null, ativo: true },
    { chave: '10', rotulo: '10 anos', de: 2017, ate: 2026, ativo: false },
    { chave: '5', rotulo: '5 anos', de: 2022, ate: 2026, ativo: false },
    { chave: '2', rotulo: '2 anos', de: 2025, ate: 2026, ativo: false },
    { chave: 'ano', rotulo: 'Ano corrente', de: 2026, ate: 2026, ativo: false }
  ]
}

export function respostaLista(extra = {}) {
  return {
    filtros: { uf: 'GO' },
    facetas: FACETAS,
    totais: { quantidade: 1234, repasse: '98765432.10', contrapartida: '1234.50' },
    fonte: FONTE,
    periodo: PERIODO,
    ordem: '-envio',
    ordens: [
      { valor: 'ano', rotulo: 'Ano' },
      { valor: 'numero', rotulo: 'Número' },
      { valor: 'repasse', rotulo: 'Repasse' },
      { valor: 'situacao', rotulo: 'Situação' },
      { valor: 'envio', rotulo: 'Envio' },
      // A chave da ordem não é a do campo da linha (`fim_vigencia`), como no serviço das telas.
      { valor: 'fim_vigencia', rotulo: 'Fim da vigência' }
    ],
    pagina: { numero: 1, paginas: 25, tamanho: 50, total: 1234 },
    linhas: [linhaDaLista(42), linhaDaLista(43, { ausente_desde: '2026-11-05', prazo: { nivel: 'a_vencer', rotulo: 'A vencer', tom: 'aviso' } })],
    ...extra
  }
}

export function linhaDoGantt(id, grupo, extra = {}) {
  return {
    id,
    endereco: `${PAGINA}/${id}`,
    grupo,
    rotulo: `9${id}000/${grupo}`,
    subrotulo: 'Prefeitura Exemplo',
    inicio: `${grupo}-03-10`,
    fim: `${Number(grupo) + 2}-12-31`,
    fim_estimado: null,
    analise_ate: `${grupo}-06-01`,
    marcos: [
      { tipo: 'envio', data: `${grupo}-03-10`, rotulo: 'Envio da proposta' },
      { tipo: 'resultado', data: `${grupo}-06-01`, rotulo: 'Aprovação' },
      { tipo: 'celebracao', data: `${grupo}-07-01`, rotulo: 'Celebração' },
      { tipo: 'fim', data: `${Number(grupo) + 2}-12-31`, rotulo: 'Fim da vigência' }
    ],
    prazo: { nivel: 'em_dia', rotulo: 'Em dia', tom: 'sucesso' },
    situacao: SITUACAO,
    repasse: '150000.00',
    ...extra
  }
}

export function respostaLinhaDoTempo(extra = {}) {
  return {
    filtros: { uf: 'GO' },
    facetas: FACETAS,
    totais: { quantidade: 5, repasse: '750000.00', contrapartida: '0.00' },
    fonte: FONTE,
    periodo: PERIODO,
    hoje: '2026-12-03',
    teto: 1000,
    acima_do_teto: false,
    riscos: [
      linhaDaLista(51, { prazo: { nivel: 'vencida', rotulo: 'Vencida', tom: 'perigo' } }),
      linhaDaLista(52, { prazo: { nivel: 'a_vencer', rotulo: 'A vencer em 20 dias', tom: 'aviso' } }),
      linhaDaLista(53, { prazo: { nivel: 'parada', rotulo: 'Análise parada há 400 dias', tom: 'aviso' } })
    ],
    linhas: [
      linhaDoGantt(61, '2026', {
        fim: null,
        fim_estimado: '2027-09-30',
        analise_ate: '2026-12-03',
        marcos: [{ tipo: 'envio', data: '2026-03-10', rotulo: 'Envio da proposta' }],
        prazo: { nivel: 'em_analise', rotulo: 'Em análise há 268 dias', tom: 'info' }
      }),
      linhaDoGantt(62, '2025'),
      linhaDoGantt(63, '2024', { prazo: { nivel: 'vencida', rotulo: 'Vencida', tom: 'perigo' } }),
      linhaDoGantt(64, '2022'),
      linhaDoGantt(65, '2021')
    ],
    ...extra
  }
}

export function respostaDossie(extra = {}) {
  return {
    id: 42,
    endereco: `${PAGINA}/42`,
    titulo: 'Convênio 942000/2024',
    situacao: SITUACAO,
    prazo: { nivel: 'em_dia', rotulo: 'Em dia', tom: 'sucesso' },
    ausente_desde: null,
    campos: [
      { chave: 'numero', rotulo: 'Número', valor: '942000/2024', tipo: 'texto', calculado: false },
      { chave: 'situacao_fonte', rotulo: 'Situação na fonte', valor: 'EM EXECUÇÃO', tipo: 'texto', calculado: false },
      { chave: 'repasse', rotulo: 'Valor de repasse', valor: '150000.00', tipo: 'moeda', calculado: false },
      { chave: 'envio', rotulo: 'Envio', valor: '2024-03-10', tipo: 'data', calculado: false },
      { chave: 'ano', rotulo: 'Ano', valor: 2024, tipo: 'ano', calculado: false },
      { chave: 'tipo_recebedor', rotulo: 'Tipo de recebedor', valor: 'Município', tipo: 'texto', calculado: true },
      { chave: 'contrapartida', rotulo: 'Contrapartida', valor: null, tipo: 'moeda', calculado: false }
    ],
    linha: linhaDoGantt(42, '2024', { fim: null, fim_estimado: '2027-06-30' }),
    eventos: [
      { tipo: 'envio', rotulo: 'Envio da proposta', inicio: '2024-03-10', fim: null, origem: 'fonte', inconsistente: false },
      { tipo: 'vigencia', rotulo: 'Vigência', inicio: '2024-07-01', fim: '2024-06-30', origem: 'fonte', inconsistente: true },
      { tipo: 'fim_projetado', rotulo: 'Fim projetado', inicio: '2027-06-30', fim: null, origem: 'estimada', inconsistente: false }
    ],
    mudancas: [
      { campo: 'situacao', rotulo: 'Situação', antes: 'Em análise', depois: 'Aprovada', em: '2024-06-01' },
      { campo: 'repasse', rotulo: 'Valor de repasse', antes: null, depois: '150000.00', em: '2024-06-02' }
    ],
    fonte: FONTE,
    periodo: PERIODO,
    ...extra
  }
}

// Responde a lista e a linha do tempo com as funções dadas e guarda os pedidos.
export function respostaPainel(extra = {}) {
  return {
    filtros: { uf: 'GO' },
    facetas: FACETAS,
    totais: { quantidade: 3, repasse: '1500.00', contrapartida: '0.00' },
    fonte: FONTE,
    periodo: PERIODO,
    painel: {
      indicadores: [
        { chave: 'taxa_de_aprovacao', rotulo: 'Taxa de aprovação', valor: '66.7', formato: 'percentual', calculado: true },
        { chave: 'empenhado', rotulo: 'Empenhado', valor: '1500.00', formato: 'moeda', calculado: false },
        { chave: 'contas_atrasadas', rotulo: 'Prestação de contas atrasada', valor: 0, formato: 'quantidade', calculado: true }
      ],
      graficos: [
        {
          chave: 'evolucao',
          titulo: 'Evolução anual por situação e repasse',
          tipo: 'barras',
          categorias: ['2024', '2025'],
          series: [
            { nome: 'Aprovada', valores: [1, 1], cor: '--cor-aviso' },
            { nome: 'Repasse', valores: [500, 1000], tipo: 'linha', eixo: 1, cor: '--cor-texto' }
          ],
          formato: 'quantidade',
          formato_secundario: 'moeda',
          empilhado: true
        },
        { chave: 'por_modulo', titulo: 'Repasse por módulo', tipo: 'rosca', categorias: [], series: [], formato: 'moeda', formato_secundario: '', empilhado: false }
      ]
    },
    ...extra
  }
}

export function simularServidor({
  lista = () => respostaLista(),
  linha = () => respostaLinhaDoTempo(),
  dossie = () => respostaDossie(),
  painel = () => respostaPainel(),
  sala = url => respostaSala(url.searchParams.get('aba') || 'visao-geral')
} = {}) {
  return simularFetch(url => {
    if (url.pathname === URL_SALA) {
      return respostaJson(sala(url))
    }
    if (url.pathname === URL_PAINEL) {
      return respostaJson(painel(url))
    }
    if (url.pathname === URL_LISTA) {
      return respostaJson(lista(url))
    }
    if (url.pathname === URL_LINHA_DO_TEMPO) {
      return respostaJson(linha(url))
    }
    if (/^\/v8\/transferegov\/transferencias\/\d+\/$/.test(url.pathname)) {
      return respostaJson(dossie(url))
    }
    return respostaJson({ detail: 'não encontrado' }, 404)
  })
}

// A resposta do JSON da sala para uma aba (docs/specs/transferegov/sala-de-situacao.md): o comum
// do explorador, o cabeçalho, os alertas e os dados da aba.
export const ABAS_DA_SALA = [
  { valor: 'visao-geral', rotulo: 'Visão geral' },
  { valor: 'carteira', rotulo: 'Carteira' },
  { valor: 'linha-do-tempo', rotulo: 'Linha do tempo' },
  { valor: 'concentracao', rotulo: 'Concentração' },
  { valor: 'diagnostico', rotulo: 'Diagnóstico' },
  { valor: 'emendas', rotulo: 'Emendas' },
  { valor: 'execucao', rotulo: 'Execução' },
  { valor: 'oportunidades', rotulo: 'Oportunidades' }
]

export function alertasDaSala() {
  return {
    total: 3,
    contas_atrasadas: 0,
    tipos: [
      { chave: 'vencidas', rotulo: 'Vigência vencida', quantidade: 1, recorte: 'vencidas', itens: [{ id: 42, numero: '100/2024', recebedor: 'Prefeitura Exemplo', prazo: { nivel: 'vencida', rotulo: 'vencida há 10 dias', tom: 'perigo', dias: 10 } }] },
      { chave: 'analise_parada', rotulo: 'Análise parada', quantidade: 2, recorte: 'analise_parada', itens: [] },
      { chave: 'programas_encerrando', rotulo: 'Programa aberto encerrando', quantidade: 0, recorte: '', itens: [] }
    ]
  }
}

export function diagnosticoDaSala() {
  return {
    achados: [
      {
        chave: 'vencidas',
        nivel: 'perigo',
        titulo: '1 transferência com a vigência vencida',
        detalhe: 'O fim da vigência passou há até um ano.',
        destino: { aba: 'carteira', rotulo: 'Ver na carteira', recorte: 'vencidas', filtros: {} }
      },
      {
        chave: 'controle_abaixo',
        nivel: 'aviso',
        titulo: 'Taxa de aprovação abaixo do padrão em 2023',
        detalhe: 'Na carta de controle p: dois de três seguidos além de 2σ.',
        destino: { aba: 'carteira', rotulo: 'Ver as rejeitadas de 2023', recorte: '', filtros: { situacao: 'rejeitada', ano: '2023' } }
      },
      { chave: 'objeto_evento', nivel: 'aviso', titulo: 'Rejeição alta em eventos: 100,0%', detalhe: '5 de 5 decididas.', destino: null }
    ],
    carta: {
      media: 50,
      minimo: 3,
      fora: ['2021'],
      pontos: [
        { ano: '2022', decididas: 10, aprovadas: 6, taxa: 60, z: 0.6, sinais: [], inferior_2s: 18.4, superior_2s: 81.6, inferior_3s: 2.6, superior_3s: 97.4 },
        { ano: '2023', decididas: 10, aprovadas: 1, taxa: 10, z: -2.5, sinais: ['dois_de_tres'], inferior_2s: 18.4, superior_2s: 81.6, inferior_3s: 2.6, superior_3s: 97.4 }
      ],
      sinais: [{ chave: 'dois_de_tres', rotulo: 'dois de três seguidos além de 2σ', lado: 'abaixo', grave: false, anos: ['2023'] }],
      grafico: {
        chave: 'carta_de_controle',
        titulo: 'Carta de controle p: taxa de aprovação por ano',
        tipo: 'linhas',
        formato: 'percentual',
        minimo: 0,
        maximo: 100,
        categorias: ['2022', '2023'],
        series: [{ nome: 'Taxa de aprovação', valores: [60, 10], destaques: [{ indice: 1, cor: '--cor-perigo' }] }],
        faixas: [{ nome: 'Limites de 3σ', inferior: [2.6, 2.6], superior: [97.4, 97.4], cor: '--cor-aviso', degraus: true }]
      }
    },
    causas: {
      rejeitadas: 2,
      decididas: 4,
      com_parecer: 1,
      motivos: [
        {
          chave: 'prazo',
          rotulo: 'Prazo perdido',
          quantidade: 1,
          percentual: 50,
          por_base: { parecer: 1, fonte: 0, situacao: 0 },
          exemplos: [{ id: 42, numero: '100/2024', ano: 2024, orgao: 'Ministério Exemplo', base: 'parecer', trecho: '…os ajustes não foram enviados no <b>prazo</b>…' }]
        },
        { chave: 'sem_motivo', rotulo: 'Sem motivo registrado', quantidade: 1, percentual: 50, por_base: { parecer: 0, fonte: 0, situacao: 0 }, exemplos: [] }
      ],
      taxa_geral: 50,
      objetos: [{ chave: 'obra', rotulo: 'Obras e infraestrutura', decididas: 4, rejeitadas: 2, taxa: 50, acima: false }],
      grafico_objetos: {
        chave: 'rejeicao_por_objeto',
        titulo: 'Taxa de rejeição por tipo de objeto',
        tipo: 'barras',
        horizontal: true,
        formato: 'percentual',
        maximo: 100,
        categorias: ['Obras e infraestrutura'],
        series: [{ nome: 'Taxa de rejeição', valores: [50] }]
      }
    }
  }
}

export function respostaSala(aba = 'visao-geral', extra = {}) {
  const dados = {
    'visao-geral': {
      visao_geral: {
        indicadores: [
          { chave: 'repasse_aprovado', rotulo: 'Repasse aprovado', valor: '300.00', formato: 'moeda', calculado: false, recorte: 'aprovadas' },
          { chave: 'taxa_de_aprovacao', rotulo: 'Taxa de aprovação', valor: '66.7', formato: 'percentual', calculado: true, recorte: '' }
        ],
        evolucao: { chave: 'evolucao', titulo: 'Evolução anual', tipo: 'barras', categorias: [], series: [], formato: 'quantidade' },
        por_modulo: { chave: 'por_modulo', titulo: 'Repasse por módulo', tipo: 'rosca', categorias: [], series: [], formato: 'moeda' },
        funil: {
          etapas: [
            { chave: 'cadastradas', rotulo: 'Cadastradas', quantidade: 3, percentual: 100 },
            { chave: 'executadas', rotulo: 'Em execução ou concluídas', quantidade: 1, percentual: 33.3 }
          ],
          tempos: [{ rotulo: 'Envio até a decisão', mediana_em_dias: 80, quantidade: 2 }],
          conversao: 33.3
        },
        modulos: [{ modulo: 'discricionarias', rotulo: 'Discricionárias e legais', quantidade: 3, valor: '300.00', aprovacao: 66.7, execucao: 33.3, regularidade: 2 }],
        radar_dos_modulos: {
          chave: 'radar_dos_modulos',
          titulo: 'Módulos em cinco eixos',
          tipo: 'radar',
          formato: 'percentual',
          maximo: 100,
          nota: 'De 0 a 100.',
          categorias: ['Volume', 'Valor', 'Aprovação', 'Execução', 'Regularidade'],
          series: [{ nome: 'Discricionárias e legais', valores: [100, 100, 66.7, 33.3, 100] }]
        }
      }
    },
    diagnostico: { diagnostico: diagnosticoDaSala() },
    concentracao: {
      concentracao: {
        indice: 6250,
        faixa: 'concentrado',
        orgaos: 2,
        lider: { orgao: 'Ministério Exemplo', percentual: 75 },
        rejeicoes: { categorias: ['2024'], rejeitadas: [1], taxa: [33.3] },
        pareto_orgaos: { chave: 'pareto_orgaos', titulo: 'Pareto do repasse por órgão', categorias: [], series: [] },
        pareto_autores: { chave: 'pareto_parlamentares', titulo: 'Pareto das emendas por autor', categorias: [], series: [] }
      }
    },
    emendas: { emendas: { autores: [{ chave: 'AUTOR', rotulo: 'Autor Exemplo', total: '70.00', quantidade: 1, transferencias: 1, tipos: ['Individual'] }] } },
    execucao: { execucao: { meses: ['01/2026'], series: [{ nome: 'Empenhado', valores: [10], cor: '--cor-primaria' }], ultimos: [{ transferencia: 42, numero: '100/2024', tipo: 'Empenho', data: '2026-01-10', valor: '10.00' }] } },
    oportunidades: { oportunidades: [] }
  }[aba] || {}
  const base = aba === 'carteira' ? respostaLista() : aba === 'linha-do-tempo' ? respostaLinhaDoTempo() : respostaPainel()
  return {
    ...base,
    recorte: null,
    sala: {
      aba,
      abas: ABAS_DA_SALA,
      hoje: '2026-12-04',
      cabecalho: { municipio: 'Jataí/GO', municipios: 2 },
      alertas: alertasDaSala(),
      ...dados
    },
    ...extra
  }
}

export async function montarSala({ caminho = PAGINA_DA_SALA, inicial = respostaSala() } = {}) {
  const router = await routerNaPagina(caminho)
  const wrapper = mount(SalaDeSituacao, {
    props: { inicial, enderecos: ENDERECOS },
    global: { plugins: [pinia, router] },
    attachTo: document.body
  })
  return { wrapper, router }
}

// O router do v8 na página do explorador, como o boot o cria.
export async function routerNaPagina(caminho) {
  const router = await criarRouter({}, { historico: createMemoryHistory(), registroDeZonas: {}, registroDePaineis: {} })
  router.push(caminho)
  await router.isReady()
  return router
}

export async function montarExplorador({ caminho = `${PAGINA}?uf=GO`, inicial = respostaLista(), visao = 'lista' } = {}) {
  const router = await routerNaPagina(caminho)
  const wrapper = mount(ExploradorDeTransferencias, {
    props: { inicial, visao, enderecos: ENDERECOS },
    global: { plugins: [pinia, router] },
    attachTo: document.body
  })
  return { wrapper, router }
}

// Os pedidos feitos a um caminho, com os parâmetros como objeto.
export function pedidosA(simulado, caminho) {
  return simulado.mock.calls
    .map(([url]) => new URL(url))
    .filter(url => url.pathname === caminho)
    .map(url => Object.fromEntries(url.searchParams))
}

// Texto com os espaços do Intl (inclusive o inseparável) trocados por espaço comum.
export const texto = valor => valor.replace(/\s+/g, ' ').trim()
