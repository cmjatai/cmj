<template>
  <div class="draftmanagelist">
    <div class="row">
      <div class="col d-flex grade">
        <div class="btn-group">
          <button
            class="btn"
            title="Atualizar lista"
            aria-label="Atualizar lista"
            @click="recarregar()"
          >
            <FontAwesomeIcon icon="sync-alt" />
          </button>
        </div>
        <div class="d-flex grade">
          <BFormSpinbutton
            id="spincols"
            v-model="cols"
            min="1"
            max="12"
            inline
          />
          <BFormSpinbutton
            id="spinrows"
            v-model="rows"
            min="1"
            max="100"
            inline
          />
        </div>
        <Pagination
          :pagination="pagination"
          :page-size="rows * cols"
          @next-page="nextPage"
          @previous-page="previousPage"
          @current-page="currentPage"
        />
        <div
          v-if="draftselected"
          class="btn-toolbar"
          role="toolbar"
          aria-label="Toolbar with button groups"
        >
          <button
            type="button"
            class="btn btn-danger"
            title="Excluir Draft Atual"
            aria-label="Excluir Draft Atual"
            :disabled="barraOcupada"
            @click="clickDel"
          >
            <FontAwesomeIcon icon="trash-alt" />
          </button>
          <button
            type="button"
            class="btn btn-warning text-white ms-2"
            title="Cancela as conversões para PDF/A-2b agendadas e em andamento"
            aria-label="Cancelar conversões"
            :disabled="barraOcupada"
            @click="clickSupendeConversao"
          >
            <FontAwesomeIcon icon="stop-circle" />
          </button>
          <button
            type="button"
            class="btn btn-primary ms-2 btn-pdf2pdfa"
            title="Iniciar conversão Básica para PDF/A-2b de todos os arquivos do Draft selecionado."
            :disabled="barraOcupada"
            @click="clickPdf2Pdfa"
          >
            <span>PDF -><br>PDF/A-2b</span>
          </button>
          <a
            class="btn btn-primary ms-2"
            :href="`/api/${APP}/draft/${draftselected.id}/zipfile/?t=${Date.now()}`"
            target="_blank"
            rel="noopener noreferrer"
            title="Baixar todos os arquivos individualmente dentro de um arquivo compactado."
            aria-label="Baixar arquivo compactado"
          >
            <FontAwesomeIcon icon="file-archive" />
          </a>
          <button
            type="button"
            class="btn btn-primary ms-2"
            title="Unir PDFs do Draft em apenas um PDF"
            aria-label="Unir PDFs"
            :disabled="barraOcupada"
            @click="clickUnir"
          >
            <FontAwesomeIcon icon="layer-group" />
          </button>
        </div>
      </div>
    </div>
    <div class="container">
      <div class="row">
        <DraftMidia
          v-for="item in draftmidialistOrdered"
          :key="item.id"
          :elemento="item"
          :cols="cols"
          :ocupada="ocupadas[item.id] > 0"
          @acao="executarNaMidia"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onUnmounted } from 'vue'
import Resources from '~@/utils/resources'
import { useMessageStore } from '~@/modules/messages/store/MessageStore'
import DraftMidia from './DraftMidia.vue'
import { APP, useAcoesDoDraft } from './acoesDoDraft'
import Pagination from '~@/components/atoms/Pagination.vue'

const messageStore = useMessageStore()
const { executar, excluir } = useAcoesDoDraft()

const props = defineProps({
  draftselected: { type: Object, default: null }
})

const emit = defineEmits(['reloadDrafts'])

const INTERVALO = 5000
const INTERVALO_MAXIMO = 60000

const pagination = ref({})
const draftmidialist = ref({})
const cols = ref(4)
const rows = ref(3)
// ações pedidas e ainda sem resposta, por mídia
const ocupadas = ref({})
const barraOcupada = ref(false)

// só a resposta do último pedido vale: o draft ou a página podem ter mudado
let ultimoPedido = 0
let consulta = null
let falhas = 0

const draftmidialistOrdered = computed(() => {
  return [...Object.values(draftmidialist.value)].sort((a, b) => a.sequencia - b.sequencia)
})

watch(() => props.draftselected?.id, () => {
  draftmidialist.value = {}
  pagination.value = {}
  fetchMidias(props.draftselected)
})

watch([rows, cols], () => fetchMidias(props.draftselected))

onUnmounted(() => {
  ultimoPedido++
  clearTimeout(consulta)
})

function avisar (text) {
  messageStore.addMessage({ type: 'danger', text, timeout: 10000 })
}

// silencioso: a consulta periódica, que não avisa falha passageira
async function fetchMidias (draft, page = 1, silencioso = false) {
  const pedido = ++ultimoPedido
  clearTimeout(consulta)
  if (!(draft?.id > 0)) return
  let response = null
  try {
    response = await Resources.Utils.fetch({
      app: APP,
      model: 'draftmidia',
      query_string: `o=sequencia&page=${page}&draft=${draft.id}&page_size=${rows.value * cols.value}`
    })
  } catch (error) {
    if (pedido === ultimoPedido) tratarFalha(error, draft, page, silencioso)
    return
  }
  if (pedido !== ultimoPedido) return
  falhas = 0
  pagination.value = response.data.pagination
  const results = response.data.results || response.data
  draftmidialist.value = Object.fromEntries(results.map((item) => [item.id, item]))
  acompanhar(draft, page, INTERVALO)
}

function tratarFalha (error, draft, page, silencioso) {
  const status = error?.response?.status
  if (status === 404 && page > 1) {
    // a última página deixou de existir
    fetchMidias(draft, page - 1, silencioso)
  } else if (status === 401 || status === 403) {
    avisar('Sua sessão terminou ou você não tem acesso ao Draft. Entre de novo para continuar.')
  } else if (silencioso) {
    falhas++
    acompanhar(draft, page, Math.min(INTERVALO * 2 ** falhas, INTERVALO_MAXIMO))
  } else {
    avisar('Não foi possível recuperar a lista...')
  }
}

// enquanto houver conversão na página, consulta a lista de tempos em tempos
function acompanhar (draft, page, espera) {
  const emConversao = Object.values(draftmidialist.value).some(
    (item) => [10, 20].includes(item.metadata?.ocrmypdf?.pdfa)
  )
  if (emConversao) consulta = setTimeout(() => fetchMidias(draft, page, true), espera)
}

function recarregar () {
  return fetchMidias(props.draftselected, pagination.value.page || 1)
}

async function executarNaMidia ({ id, action, params, pergunta }) {
  const draft = props.draftselected
  ocupadas.value[id] = (ocupadas.value[id] || 0) + 1
  let feita = null
  try {
    feita = action === 'excluir'
      ? await excluir('draftmidia', id, pergunta)
      : await executar('draftmidia', id, action, params)
  } finally {
    ocupadas.value[id]--
  }
  if (feita && props.draftselected?.id === draft.id) recarregar()
}

async function executarNoDraft (action) {
  const draft = props.draftselected
  barraOcupada.value = true
  let feita = null
  try {
    feita = await executar('draft', draft.id, action)
  } finally {
    barraOcupada.value = false
  }
  if (feita && props.draftselected?.id === draft.id) fetchMidias(draft)
}

function clickUnir () {
  executarNoDraft('unirmidias')
}

function clickSupendeConversao () {
  executarNoDraft('cancela_pdf2pdfa')
}

function clickPdf2Pdfa () {
  executarNoDraft('pdf2pdfa')
}

async function clickDel () {
  const id = props.draftselected.id
  const pergunta = 'Excluir este draft e todos os arquivos dele? Não há como desfazer.'
  barraOcupada.value = true
  try {
    if (await excluir('draft', id, pergunta)) emit('reloadDrafts', id)
  } finally {
    barraOcupada.value = false
  }
}

function currentPage (value) {
  if (value > 0 && value !== pagination.value.page) {
    fetchMidias(props.draftselected, value)
  }
}

function nextPage () {
  fetchMidias(props.draftselected, pagination.value.next_page)
}

function previousPage () {
  fetchMidias(props.draftselected, pagination.value.previous_page)
}

defineExpose({ fetchMidias })
</script>

<style lang="scss">
.draftmanagelist {
  .grade {
    gap: 1em;
  }
  .b-form-spinbutton {
    output {
      padding: 0 10px;
    }
  }
  .widget-pagination {
    flex: 1 1 auto;
  }
  .btn-pdf2pdfa {
    font-size: 10px;
    line-height: 1;
    display: flex;
    align-items: center;
    padding: 3px;
  }
}
</style>
