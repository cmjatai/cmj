<template>
  <div class="draft-manage container-fluid py-3">
    <div class="row">
      <div class="col-3 d-flex">
        <div class="d-flex flex-column w-100">
          <div class="d-flex">
            <div>
              <button
                type="button"
                class="btn btn-primary"
                title="Novo Draft"
                @click="clickAdd"
              >
                +
              </button>
            </div>
            <h1 class="ms-2">
              Draft
            </h1>
          </div>
          <ModelSelect
            @change="handleDraftChange"
            class="form-opacity d-flex w-100"
            :app="APP"
            model="draft"
            choice="descricao"
            label="Selecione um Draft"
            ordering="descricao"
            :height="8"
            :value="draftselected?.id ?? null"
          />
          <div
            v-if="draftselected"
            class="d-flex flex-column"
          >
            <span>Título do Draft:
              <small><em>(edição do draft selecionado acima)</em></small>
            </span>
            <BFormInput
              v-model="draftselected.descricao"
              @change="val => changeDescricao(draftselected.descricao)"
            />
          </div>
          <div class="drop-area">
            <DropZone
              v-show="draftselected"
              :app="APP"
              model="draft"
              :pk="draftselected?.id || 0"
              :multiple="true"
              @uploaded="uploadedFiles"
              @interrompido="recarregarLista"
            />
          </div>
        </div>
      </div>
      <div class="col-9 container-manage-list">
        <div v-show="draftselected">
          <div
            v-if="avisoExclusao"
            class="alert alert-warning"
            role="alert"
          >
            {{ avisoExclusao }}
          </div>
          <DraftManageList
            :draftselected="draftselected"
            @reload-drafts="reloadDrafts"
            ref="listdraftRef"
          />
        </div>
        <DraftHelp />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import Resources from '~@/utils/resources'
import { useSyncStore } from '~@/stores/SyncStore'
import ModelSelect from '~@/components/selects/ModelSelect.vue'
import DropZone from '~@/components/utils/DropZone.vue'
import DraftManageList from './DraftManageList.vue'
import DraftHelp from './DraftHelp.vue'
import { APP, CACHE_DE_DRAFTS, useAcoesDoDraft } from './acoesDoDraft'

const syncStore = useSyncStore()
const { avisarErro, executar } = useAcoesDoDraft()

const draftselected = ref(null)
const listdraftRef = ref(null)

const avisoExclusao = computed(() => {
  const dias = draftselected.value?.dias_para_exclusao ?? null
  if (dias === null) return ''
  if (dias === 0) return 'Este draft passou do prazo e será excluído automaticamente na próxima limpeza.'
  return `Este draft será excluído automaticamente em ${dias} ${dias === 1 ? 'dia' : 'dias'}.`
})

async function fetchDrafts () {
  await syncStore.fetchSync({
    app: APP,
    model: 'draft',
    params: { o: 'descricao', get_all: 'True' }
  })
}

function handleDraftChange (id) {
  if (id === null) {
    draftselected.value = null
    return
  }
  if (id === draftselected.value?.id) return
  const cache = syncStore.data_cache[CACHE_DE_DRAFTS] || {}
  draftselected.value = cache[id] ? { ...cache[id] } : null
}

async function reloadDrafts (excluido) {
  // outro draft pode ter sido escolhido enquanto este era excluído
  if (draftselected.value?.id === excluido) draftselected.value = null
  syncStore.data_cache[CACHE_DE_DRAFTS] = {}
  await fetchDrafts()
}

async function clickAdd () {
  try {
    await Resources.Utils.postModel({
      app: APP,
      model: 'draft',
      form: { descricao: `New Draft ${(new Date()).toLocaleString()}` }
    })
    syncStore.data_cache[CACHE_DE_DRAFTS] = {}
    await fetchDrafts()
  } catch (error) {
    avisarErro(error)
  }
}

function recarregarLista (id) {
  if (draftselected.value?.id === id) listdraftRef.value?.fetchMidias(draftselected.value, 1)
}

async function uploadedFiles (response, id) {
  recarregarLista(id)
  if (await padronizarGrandes(response.data.grandes || [])) recarregarLista(id)
}

// página bem maior que A4, como a de uma planta: pergunta uma vez por envio
async function padronizarGrandes (ids) {
  if (ids.length === 0) return false
  const quais = ids.length === 1 ? 'Um arquivo enviado tem' : `${ids.length} arquivos enviados têm`
  const pergunta = `${quais} página maior que A4. Padronizar em A4? ` +
    'A página é reduzida para caber na folha, e as imagens mantêm a resolução.'
  if (!window.confirm(pergunta)) return false
  for (const id of ids) await executar('draftmidia', id, 'padronizar_a4')
  return true
}

async function changeDescricao (event) {
  try {
    await Resources.Utils.patchModel({
      app: APP,
      model: 'draft',
      id: draftselected.value.id,
      form: { descricao: event }
    })
  } catch (error) {
    avisarErro(error)
    return
  }
  syncStore.data_cache[CACHE_DE_DRAFTS] = {}
  await fetchDrafts()
}

onMounted(() => {
  fetchDrafts()
})
</script>

<style lang="scss">
.draft-manage {
  min-height: 100vh;
  .flex-column {
    gap: 0.5rem;
  }
  .drop-area {
    position: relative;
    flex-grow: 2;
    .drop_files {
      height: 100%;
      label {
        position: sticky;
        padding: 15vh 0;
      }
    }
  }
  .container-manage-list {
    padding-left: 0;
  }
}

.btn-group-vertical {
  align-content: center;
}
</style>
