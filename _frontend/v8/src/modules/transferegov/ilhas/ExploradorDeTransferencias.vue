<template>
  <div
    class="@container flex flex-col gap-4"
    data-tgv-explorador
  >
    <FiltrosDasTransferencias
      :estado="estado"
      :atual="atual"
      :confirmado="confirmado"
      @navegar="navegar"
    />

    <div class="flex flex-col gap-2">
      <!-- Três caixas iguais, como os indicadores do painel, dividindo a largura (TGV-TEL-016);
           no celular, uma por linha, porque o valor em dinheiro não cabe num terço. -->
      <dl
        v-if="atual?.totais"
        class="m-0 grid grid-cols-1 gap-3 @3xl:grid-cols-3"
        aria-live="polite"
        data-tgv-totais
      >
        <div class="v8-cartao flex flex-col gap-1">
          <dt class="-mt-2 -ml-2 mb-2 text-sm text-texto-suave">
            Transferências
          </dt>
          <dd
            class="m-0 whitespace-nowrap text-center font-titulo text-lg font-semibold"
            data-tgv-total="quantidade"
          >
            {{ formatarQuantidade(atual.totais.quantidade) }}
          </dd>
        </div>
        <div class="v8-cartao flex flex-col gap-1">
          <dt class="-mt-2 -ml-2 mb-2 text-sm text-texto-suave">
            Repasse
          </dt>
          <dd
            class="m-0 whitespace-nowrap text-center font-titulo text-lg font-semibold"
            data-tgv-total="repasse"
          >
            {{ formatarMoeda(atual.totais.repasse) }}
          </dd>
        </div>
        <div class="v8-cartao flex flex-col gap-1">
          <dt class="-mt-2 -ml-2 mb-2 text-sm text-texto-suave">
            Contrapartida
          </dt>
          <dd
            class="m-0 whitespace-nowrap text-center font-titulo text-lg font-semibold"
            data-tgv-total="contrapartida"
          >
            {{ formatarMoeda(atual.totais.contrapartida) }}
          </dd>
        </div>
      </dl>
    </div>

    <!-- A seleção vai à sala de situação (docs/specs/transferegov/sala-de-situacao.md,
         TGV-SAL-002). -->
    <p
      v-if="enderecos.sala"
      class="m-0 text-right text-sm"
    >
      <a
        :href="enderecoDaSala"
        data-tgv-abrir-sala
      >Abrir na sala de situação</a>
    </p>

    <div
      v-if="erro"
      class="v8-alerta v8-alerta-erro flex flex-wrap items-center gap-3"
      role="alert"
    >
      <span>{{ erro.mensagem || 'Não foi possível carregar as transferências.' }}</span>
      <button
        type="button"
        class="v8-btn"
        @click="carregar"
      >
        Tentar de novo
      </button>
    </div>
    <p
      v-if="carregando"
      class="m-0 text-sm text-texto-suave"
      role="status"
    >
      Carregando…
    </p>

    <div :aria-busy="carregando ? 'true' : undefined">
      <Abas
        :model-value="visaoMostrada"
        rotulo="Visão"
        :itens="ABAS"
        @update:model-value="trocarVisao"
      >
        <template #lista>
          <TabelaDeTransferencias
            v-if="respostas[VISAO_LISTA]"
            :resposta="respostas[VISAO_LISTA]"
            @ordenar="ordem => navegar({ ordem })"
            @paginar="pagina => navegar({ pagina })"
            @selecionar="abrirDossie"
          />
        </template>
        <template #linha-do-tempo>
          <LinhaDoTempoDeTransferencias
            v-if="respostas[VISAO_LINHA_DO_TEMPO]"
            :resposta="respostas[VISAO_LINHA_DO_TEMPO]"
            @selecionar="abrirDossie"
          />
        </template>
        <template #painel>
          <PainelDeTransferencias
            v-if="respostas[VISAO_PAINEL]"
            :resposta="respostas[VISAO_PAINEL]"
          />
        </template>
      </Abas>
    </div>

    <!-- A fonte fica no fim, depois das visões, como na página sem JavaScript (TGV-TEL-070). -->
    <FonteDosDados :fonte="atual?.fonte" />
  </div>
</template>

<script setup>
// Ilha `transferegov-explorador` (docs/specs/transferegov/telas.md, TGV-TEL-010 a 023): filtros
// com facetas, busca, totais, fonte e as visões em lista, em linha do tempo e de painéis, sobre a página que
// o Django já renderizou.
//
// O endereço é a fonte do estado (TGV-TEL-011): cada mudança empurra uma query nova pelo router
// do v8, e cada query nova pede o JSON da visão, pelo cliente HTTP, com os mesmos parâmetros.
// Voltar e avançar mudam a query e, por isso, a tela. Facetas, totais, ordem, prazo e situação
// chegam prontos do servidor: o Vue só desenha (TGV-TEL-077).

// 1. Imports
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Abas from '~@/componentes/Abas.vue'
import http from '~@/http/client'
import { useDrawer } from '~@/overlays/useDrawer'
import FiltrosDasTransferencias from '~@/modules/transferegov/componentes/FiltrosDasTransferencias.vue'
import FonteDosDados from '~@/modules/transferegov/componentes/FonteDosDados.vue'
import LinhaDoTempoDeTransferencias from '~@/modules/transferegov/componentes/LinhaDoTempoDeTransferencias.vue'
import PainelDeTransferencias from '~@/modules/transferegov/componentes/PainelDeTransferencias.vue'
import TabelaDeTransferencias from '~@/modules/transferegov/componentes/TabelaDeTransferencias.vue'
import {
  VISAO_LINHA_DO_TEMPO,
  VISAO_LISTA,
  VISAO_PAINEL,
  chaveDoEstado,
  enderecoDoDossie,
  estadoDaQuery,
  parametrosDoJson,
  queryDoEstado
} from '~@/modules/transferegov/endereco'
import { formatarMoeda, formatarQuantidade } from '~@/modules/transferegov/formatos'

// 2. Composables
const route = useRoute()
const router = useRouter()
const { openDrawer } = useDrawer()

// 3. Props & Emits
const props = defineProps({
  // A resposta do JSON da lista, ou da linha do tempo, conforme a visão da página.
  inicial: {
    type: Object,
    required: true
  },
  visao: {
    type: String,
    default: VISAO_LISTA
  },
  // { lista, linha_do_tempo, dossie }; o do dossiê tem `{id}` no lugar do número.
  enderecos: {
    type: Object,
    required: true
  }
})

// 4. State & Refs
const ABAS = [
  { valor: VISAO_LISTA, rotulo: 'Lista' },
  { valor: VISAO_LINHA_DO_TEMPO, rotulo: 'Linha do tempo' },
  { valor: VISAO_PAINEL, rotulo: 'Painéis' }
]
const VISOES_DAS_ABAS = ABAS.map(aba => aba.valor)
const visaoInicial = VISOES_DAS_ABAS.includes(props.visao) ? props.visao : VISAO_LISTA
// A última resposta de cada visão, e a chave do estado que a pediu.
const respostas = reactive({ [VISAO_LISTA]: null, [VISAO_LINHA_DO_TEMPO]: null, [VISAO_PAINEL]: null, [visaoInicial]: props.inicial })
const chaves = reactive({ [VISAO_LISTA]: '', [VISAO_LINHA_DO_TEMPO]: '', [VISAO_PAINEL]: '' })
const pronto = ref(false)
const carregando = ref(false)
const erro = ref(null)
let controlador = null
let sequencia = 0

// 5. Computed Properties
const estado = computed(() => estadoDaQuery(route.query))
// Antes de o router ler o endereço, vale a visão que o Django renderizou.
const visaoMostrada = computed(() => (pronto.value ? estado.value.visao : visaoInicial))
// Facetas, totais e fonte vêm da resposta da visão em vigor, ou da outra enquanto ela carrega.
const atual = computed(() => {
  const outra = VISOES_DAS_ABAS.find(visao => visao !== visaoMostrada.value && respostas[visao])
  return respostas[visaoMostrada.value] || respostas[outra]
})

// A resposta na tela é a do endereço (não está carregando outra): as fichas a conferem.
const confirmado = computed(() => !carregando.value && chaves[estado.value.visao] === chaveDoEstado(estado.value))
// A sala de situação com os filtros desta seleção (TGV-SAL-002).
const enderecoDaSala = computed(() => {
  const consulta = new URLSearchParams(parametrosDoJson({ ...estado.value, visao: VISAO_LISTA, pagina: 1 })).toString()
  return consulta ? `${props.enderecos.sala}?${consulta}` : props.enderecos.sala
})

// 6. Watchers
watch(
  () => route.fullPath,
  () => {
    if (pronto.value) {
      sincronizar()
    }
  }
)

// 7. Events & Lifecycle Hooks
onMounted(async () => {
  await router.isReady()
  // A resposta inicial é a do endereço que o Django renderizou.
  if (estado.value.visao === visaoInicial) {
    chaves[visaoInicial] = chaveDoEstado(estado.value)
  }
  pronto.value = true
  sincronizar()
})

onBeforeUnmount(() => {
  controlador?.abort()
})

// 8. Functions
// Leva o estado novo ao endereço. Filtro, busca, ordem e visão voltam à primeira página.
function navegar(mudancas) {
  const novo = {
    ...estado.value,
    ...mudancas,
    filtros: { ...estado.value.filtros, ...(mudancas.filtros || {}) },
    pagina: mudancas.pagina || 1
  }
  const query = queryDoEstado(novo)
  if (route.query.painel !== undefined) {
    query.painel = route.query.painel
  }
  return router.push({ path: route.path, query, hash: route.hash })
}

function trocarVisao(visao) {
  if (visao && visao !== estado.value.visao) {
    navegar({ visao })
  }
}

// Pede o JSON da visão quando o que está na tela não é o do endereço.
function sincronizar() {
  if (chaves[estado.value.visao] !== chaveDoEstado(estado.value) || !respostas[estado.value.visao]) {
    carregar()
  }
}

async function carregar() {
  const pedido = estado.value
  const minha = ++sequencia
  controlador?.abort()
  controlador = new AbortController()
  carregando.value = true
  erro.value = null
  const endereco = {
    [VISAO_LISTA]: props.enderecos.lista,
    [VISAO_LINHA_DO_TEMPO]: props.enderecos.linha_do_tempo,
    [VISAO_PAINEL]: props.enderecos.painel
  }[pedido.visao]
  try {
    const resposta = await http.get(endereco, { params: parametrosDoJson(pedido), signal: controlador.signal })
    if (minha === sequencia) {
      respostas[pedido.visao] = resposta
      chaves[pedido.visao] = chaveDoEstado(pedido)
    }
  } catch (falha) {
    if (minha === sequencia && falha?.codigo !== 'cancelada') {
      erro.value = falha
    }
  } finally {
    if (minha === sequencia) {
      carregando.value = false
    }
  }
}

// O dossiê abre num painel lateral, com os dados do JSON dele (TGV-TEL-017).
function abrirDossie(id) {
  openDrawer(
    {
      componente: () => import('~@/modules/transferegov/componentes/PainelDoDossie.vue'),
      props: { endereco: enderecoDoDossie(props.enderecos.dossie, id) }
    },
    { side: 'right', size: 'lg', title: 'Transferência' }
  )
}
</script>
