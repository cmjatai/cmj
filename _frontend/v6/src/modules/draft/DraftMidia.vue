<template>
  <div
    :class="['draft-midia', 'p-2']"
    :style="{ maxWidth: `${100 / cols}%`, flex: `0 0 ${100 / cols}%` }"
    :aria-busy="ocupada"
    :id="`dm${elemento.id}`"
  >
    <div
      class="inner"
      @mouseenter="enterInner"
      @focusin="enterInner"
      @mouseleave="leaveInner"
    >
      <div
        :class="['inner-status', statusClass]"
      >
        {{ statusText }}
      </div>
      <div
        class="inner-action"
        ref="inneractionRef"
      >
        <div
          class="dropstart"
          ref="dropleftRef"
          v-show="!emConversao && !ocupada"
        >
          <button
            class="btn btn-sm"
            type="button"
            aria-label="Opções do arquivo"
            data-bs-toggle="dropdown"
            aria-expanded="false"
            ref="btnDropDownActionsRef"
          >
            <FontAwesomeIcon icon="ellipsis-v" />
          </button>
          <div
            class="dropdown-menu"
            ref="dropdownRef"
          >
            <button
              type="button"
              class="dropdown-item"
              title="PDF -> PDF/A-2b - Conversão rápida, pode não ser feita devido a erros no arquivo."
              @click="clickDraftmidiaAction('pdf2pdfa_rapida')"
            >
              PDF -> PDF/A-2b (Conversão Rápida)
            </button>
            <button
              type="button"
              class="dropdown-item"
              title="PDF -> PDF/A-2b - Conversão básica, pode demorar um pouco mais que a rápida por aplicar correção de possíveis erros no arquivo. Utilize caso a rápida tenha falhado."
              @click="clickDraftmidiaAction('pdf2pdfa_basica')"
            >
              PDF -> PDF/A-2b (Conversão Básica)
            </button>
            <button
              type="button"
              class="dropdown-item"
              title="PDF -> PDF/A-2b - Conversão forçada, faz OCR e é mais lenta que a básica. (útil para arquivos digitalizados.)"
              @click="clickDraftmidiaAction('pdf2pdfa_forcada')"
            >
              PDF -> PDF/A-2b (Conversão Forçada)
            </button>
            <button
              type="button"
              class="dropdown-item"
              title="PDF -> PDF/A-2b - Conversão Compacta, faz OCR, converte para preto e branco e aplica alta compactação no arquivo (ultra lenta e útil para arquivos digitalizados)."
              @click="clickDraftmidiaAction('pdf2pdfa_compacta')"
            >
              PDF -> PDF/A-2b (Conversão de Alta Compactação)
            </button>
            <button
              type="button"
              class="dropdown-item"
              title="Põe cada página numa folha A4. A página maior é reduzida inteira; a menor fica centralizada. As imagens mantêm a resolução."
              @click="clickDraftmidiaAction('padronizar_a4')"
            >
              Padronizar em A4 <FontAwesomeIcon icon="compress" />
            </button>
            <button
              v-if="elemento.metadata.uploadedfile.paginas > 1"
              type="button"
              class="dropdown-item"
              title="Tira do arquivo a página mostrada no cartão"
              @click="clickExcluirPagina"
            >
              Excluir a página {{ page }} <FontAwesomeIcon icon="trash-alt" />
            </button>
            <button
              type="button"
              class="dropdown-item"
              title="Gerar um PDF para cada página"
              @click="clickDraftmidiaAction('decompor')"
            >
              Decompor <FontAwesomeIcon icon="expand" />
            </button>
            <button
              type="button"
              class="dropdown-item"
              title="Apagar Mídia"
              @click="clickDel"
            >
              Apagar <FontAwesomeIcon icon="trash-alt" />
            </button>
          </div>
        </div>
      </div>
      <div class="innerimg">
        <a
          :href="elemento.arquivo"
          target="_blank"
        >
          <img
            :src="`${elemento.arquivo}?page=${page}&dpi=48&versao=${elemento.arquivo_versao}`"
          >
        </a>
        <div class="img-actions">
          <div v-show="elemento.metadata.uploadedfile.paginas > 1">
            <BFormSpinbutton
              :id="`spinpages${elemento.id}`"
              v-model="page"
              min="1"
              :max="elemento.metadata.uploadedfile.paginas"
            />
          </div>
          <button
            class="btn btn-sm btn-outline-primary"
            type="button"
            title="Girar para a esquerda"
            aria-label="Girar para a esquerda"
            :disabled="emConversao || ocupada"
            @click="clickRotate(-90)"
          >
            <FontAwesomeIcon icon="undo" />
          </button>
          <button
            class="btn btn-sm btn-outline-primary"
            type="button"
            title="Girar para a direita"
            aria-label="Girar para a direita"
            :disabled="emConversao || ocupada"
            @click="clickRotate(90)"
          >
            <FontAwesomeIcon icon="redo" />
          </button>
        </div>
      </div>
      <div class="innerdesc">
        <small
          v-if="ocupada"
          role="status"
        >Aguarde...</small>
        <strong>{{ elemento.metadata.uploadedfile.name }}</strong>
        <small>{{ elemento.arquivo_size[1] }} MB</small>
        <small v-if="elemento.metadata.ocrmypdf.pdfa === 99">{{ textoPdfa }}</small>
        <small
          v-if="elemento.metadata.ocrmypdf.motivo"
          class="text-danger"
        >
          {{ elemento.metadata.ocrmypdf.motivo }}
        </small>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { Dropdown } from 'bootstrap'

const props = defineProps({
  elemento: { type: Object, required: true },
  cols: { type: Number, default: 4 },
  ocupada: { type: Boolean, default: false }
})

// quem executa é a lista, que continua na tela quando os cartões são refeitos
const emit = defineEmits(['acao'])

const page = ref(1)

const inneractionRef = ref(null)
const dropleftRef = ref(null)
const btnDropDownActionsRef = ref(null)
const dropdownRef = ref(null)

watch(() => props.elemento.metadata.uploadedfile.paginas, (paginas) => {
  page.value = Math.max(1, Math.min(page.value, paginas))
})

const pdfa = computed(() => props.elemento.metadata.ocrmypdf.pdfa)
const emConversao = computed(() => pdfa.value === 10 || pdfa.value === 20)

const statusClass = computed(() => {
  if (pdfa.value === 99) return 'border-green'
  return emConversao.value ? 'border-yellow' : 'border-red'
})

const statusText = computed(() => {
  if (pdfa.value === 99) return 'PDF/A-2b'
  if (pdfa.value === 20) return 'Convertendo'
  if (pdfa.value === 10) return 'Conversão Agendada'
  return 'Não PDF/A-2b'
})

// o modo só é guardado desde 2026-12: sem ele, não dá para afirmar que há OCR
const textoPdfa = computed(() => {
  const modo = props.elemento.metadata.ocrmypdf.modo
  if (!modo) return 'PDF/A-2b'
  return modo === 'pdf2pdfa_rapida' ? 'PDF/A-2b sem OCR' : 'PDF/A-2b com OCR'
})

function enterInner (ev) {
  const inneraction = inneractionRef.value
  const btnDropDownActions = btnDropDownActionsRef.value
  if (!inneraction || !btnDropDownActions) return
  const rect = ev.currentTarget.getBoundingClientRect()
  inneraction.style.left = `${rect.left + rect.width - btnDropDownActions.offsetWidth - 2}px`
  inneraction.style.top = `${rect.top + 2}px`
}

function leaveInner () {
  if (btnDropDownActionsRef.value) {
    const dd = Dropdown.getInstance(btnDropDownActionsRef.value)
    if (dd) dd.hide()
  }
}

function pedir (action, params = {}, pergunta = '') {
  emit('acao', { id: props.elemento.id, action, params, pergunta })
}

function clickDel () {
  pedir('excluir', {}, 'Apagar este arquivo do draft? Não há como desfazer.')
}

function clickDraftmidiaAction (action) {
  pedir(action)
}

function clickExcluirPagina () {
  const { name } = props.elemento.metadata.uploadedfile
  if (!window.confirm(`Excluir a página ${page.value} de "${name}"? Não há como desfazer.`)) return
  pedir('delete_page', { page: page.value })
}

function clickRotate (angulo) {
  pedir('rotate', { page: page.value, angulo })
}
</script>

<style lang="scss">
.draft-midia {
  width: 100%;
  display: flex;
  .inner {
    position: relative;
    padding: 0;
    display: flex;
    width: 100%;
    height: 100%;
    gap: 0;
    overflow: hidden;
    flex-direction: column;
    align-items: center;
    background-color: #fafafa;
    border: 1px solid #ccc;
    .inner-status {
      position: absolute;
      display: inline-block;
      width: 20px;
      height: 20px;
      top: 1px;
      left: 1px;
      border-radius: 50%;
      font-size: 0;
      z-index: 1;

      &:hover {
        width: auto;
        height: auto;
        border-radius: 0%;
        top: 0px;
        left: 0px;
        padding: 2px 3px;
        color: #fff;
        font-size: 1rem;
        line-height: 1;
      }

      &.border-green, &.border-red, &.border-yellow {
        &::before {
          content: " ";
          z-index: 1;
        }
      }
      &.border-green {
        background-color: #00a65add;
      }
      &.border-red {
        background-color: #f56954dd;
      }
      &.border-yellow {
        background-color: #ffd35add;
        color: black;
      }
    }
    .inner-action {
      background-color: #fff;
      position: fixed;
      color: #444;
      border-radius: 3px;
      opacity: 0;
      z-index: 1;
      .btn {
        opacity: 0.4;
        border-width: 0px;
        color: #444;
        cursor: pointer;
        &:hover {
          opacity: 1;
        }
      }
      .dropdown-item {
        cursor: pointer;
      }
      .dropdown-menu {
        position: fixed;
      }
    }
    .innerimg {
      max-height: 35vh;
      padding: 5px;
      position: relative;
      z-index: 0;
      line-height: 1;
      img {
        border: 1px solid #ccc;
        max-width: 100%;
      }
      .img-actions {
        * {
          line-height: 1;
          height: auto;
        }
        position: absolute;
        bottom: 7px;
        right: 7px;
        opacity: 0;
        display: flex;
        gap: 2px;

        output {
          text-align: center;
        }
        .b-form-spinbutton {
          padding: 2px 1px;
        }
        .btn {
          padding: 2px 4px;
        }
      }
      &:hover, &:focus-within {
        .img-actions {
          opacity: 0.8;
        }
      }
    }
    .innerdesc {
      width: 90%;
      text-align: center;
      display: flex;
      flex-direction: column;
    }
    &:hover, &:focus-within {
      .inner-action {
        opacity: 1;
      }
    }
  }
  img {
    height: 100%;
  }
}
</style>
