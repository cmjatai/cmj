// Registro de ilhas (V8-ARQ-033): o nome usado em data-vue-island e quem o carrega.
// Só o que está aqui pode ser montado (V8-ARQ-064).
export const ilhas = {
  'demo-clientes-tabela': () => import('~@/modules/demo/ilhas/ClientesTabela.vue'),
  'ds-overlays': () => import('~@/modules/ds/ilhas/DsOverlays.vue'),
  'ds-componentes': () => import('~@/modules/ds/ilhas/DsComponentes.vue'),
  'ds-campos': () => import('~@/modules/ds/ilhas/DsCampos.vue'),
  'ds-estrutura': () => import('~@/modules/ds/ilhas/DsEstrutura.vue'),
  'ds-datas': () => import('~@/modules/ds/ilhas/DsDatas.vue'),
  'ds-cor': () => import('~@/modules/ds/ilhas/DsCor.vue'),
  'ds-dados': () => import('~@/modules/ds/ilhas/DsDados.vue'),
  'ds-graficos': () => import('~@/modules/ds/ilhas/DsGraficos.vue'),
  'ds-mapas': () => import('~@/modules/ds/ilhas/DsMapas.vue'),
  'transferegov-explorador': () => import('~@/modules/transferegov/ilhas/ExploradorDeTransferencias.vue'),
  'transferegov-dossie': () => import('~@/modules/transferegov/ilhas/PaginaDoDossie.vue'),
  // docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-001
  'transferegov-sala': () => import('~@/modules/transferegov/ilhas/SalaDeSituacao.vue'),
  // docs/specs/zoneamento/tela.md, ZON-TEL-001
  'zoneamento-mapa': () => import('~@/modules/zoneamento/ilhas/MapaDoZoneamento.vue'),
  // docs/specs/zoneamento/atualizacao.md, ZON-ATU-030
  'zoneamento-revisao': () => import('~@/modules/zoneamento/ilhas/RevisaoDoArquivo.vue'),
  // docs/specs/zoneamento/atualizacao.md, ZON-ATU-051
  'zoneamento-conferencia': () => import('~@/modules/zoneamento/ilhas/MapaDaConferencia.vue'),
  // docs/specs/cms/acesso-rapido.md, CMS-ARS-011
  'cms-acesso-rapido': () => import('~@/modules/cms/ilhas/AcessoRapido.vue'),
  // docs/specs/cms/pacote-galeria.md, CMS-PAC-044
  'cms-pacote-espera': () => import('~@/modules/cms/ilhas/EsperaDoPacote.vue')
}
