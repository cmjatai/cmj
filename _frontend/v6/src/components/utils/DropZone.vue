<template>
  <div
    class="drop_files"
    @drop.prevent="dropHandler"
    @dragover.prevent
    @dragend="dragendHandler"
  >
    <div
      class="progress"
      :style="`width: ${progress}`"
    />
    <label
      class="drop_zone"
      for="input_file_dropzone"
    >
      <span
        class="inner"
        v-if="enviando"
      >
        Enviando e convertendo...<br>
        <small>aguarde o fim para enviar outros arquivos</small>
      </span>
      <span
        class="inner"
        v-else-if="multiple"
      >
        Arraste seus arquivos e solte aqui,<br>
        <small>ou clique para selecionar</small>
      </span>
      <span
        class="inner"
        v-else
      >
        Arraste seu arquivo e solte aqui,<br>
        <small>ou clique para selecionar</small>
      </span>
      <input
        :multiple="multiple || null"
        type="file"
        name="file"
        id="input_file_dropzone"
        :disabled="enviando"
        @change="selectFiles"
      >
    </label>
    <div class="view">
      <img
        :src="srcLocal"
        v-if="src"
      >
    </div>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import Resources from '~@/utils/resources'
import { useMessageStore } from '~@/modules/messages/store/MessageStore'

const messageStore = useMessageStore()

const props = defineProps({
  app: { type: String, required: true },
  model: { type: String, required: true },
  src: { type: String, default: '' },
  multiple: { type: Boolean, default: false },
  pk: { type: [Number, String], required: true }
})

const emit = defineEmits(['uploaded', 'interrompido'])

const srcLocal = ref(props.src)
const progress = ref('0%')
const enviando = ref(false)

watch(() => props.src, (nv) => {
  srcLocal.value = nv
})

function selectFiles (ev) {
  const files = ev.currentTarget.files
  sendFiles(files)
  // sem limpar, escolher de novo o mesmo arquivo não dispara outro envio
  ev.currentTarget.value = ''
}

function avisar (type, text) {
  messageStore.addMessage({ type, text, timeout: type === 'success' ? 5000 : 20000 })
}

function sendFiles (files) {
  if (files.length === 0 || enviando.value) return
  const form = new FormData()
  for (let i = 0; i < files.length; i++) {
    form.append('arquivos', files[i])
  }
  enviando.value = true
  // o destino pode mudar na tela durante o envio
  const destino = props.pk
  Resources.Utils.postModel({
    app: props.app,
    model: props.model,
    action: `${destino}/uploadfiles`,
    form,
    progress: {
      onUploadProgress: (event) => {
        const _progress = Math.round((event.loaded * 100) / event.total)
        progress.value = `${_progress}%`
      }
    }
  })
    .then((response) => {
      srcLocal.value = props.src + '?' + Date.now()
      emit('uploaded', response, destino)
      const falhas = response.data.falhas || []
      falhas.forEach((falha) => avisar('danger', falha))
      avisar('success', falhas.length ? 'Os demais arquivos foram incluídos.' : 'Envio de Arquivos concluído...')
    })
    .catch((error) => {
      const data = error.response?.data
      if (Array.isArray(data) || data?.detail) {
        [].concat(Array.isArray(data) ? data : data.detail).forEach((falha) => avisar('danger', falha))
        return
      }
      // cortado no meio: cada arquivo já convertido entrou no draft
      avisar('danger', 'O envio foi interrompido, e parte dos arquivos pode ter sido incluída. Confira a lista antes de enviar de novo.')
      emit('interrompido', destino)
    })
    .finally(() => {
      progress.value = '0%'
      enviando.value = false
    })
}

function dropHandler (ev) {
  const dt = ev.dataTransfer
  sendFiles(dt.files)
}

function dragendHandler (ev) {
  const dt = ev.dataTransfer
  if (dt.items) {
    for (let i = 0; i < dt.items.length; i++) {
      dt.items.remove(i)
    }
  } else {
    ev.dataTransfer.clearData()
  }
}
</script>

<style lang="scss">
.drop_files {
  width: 100%;
  text-align: center;
  background: transparentize(#fff, 0.5);
  position: relative;
  min-height: 120px;
  border: 3px dashed #cccfcc;
  .progress {
    background: #3390fa;
    line-height: 7px;
    height: 7px;
  }
  input {
    visibility: hidden;
    position: fixed;
    top: -100px;
    left: -100px;
    height: 0px;
    width: 0px;
  }
}
.drop_zone {
  cursor: pointer;
  position: absolute;
  line-height: 1;
  margin: 0;
  top: 0;
  left: 0;
  bottom: 0;
  right: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  background: transparentize(#fff, 0.5);
  opacity: 0.5;
  span {
    color: black;
    small {
      color: #000080;
    }
  }
  &:hover {
    opacity: 1;
  }
}
</style>
