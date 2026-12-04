<template>
  <div
    v-if="carregando"
    class="v8-overlay-estado"
    role="status"
  >
    Carregando…
  </div>
  <div
    v-else-if="erro"
    class="v8-overlay-estado"
    role="alert"
  >
    <p>{{ erro.mensagem || 'Não foi possível carregar esta transferência.' }}</p>
    <button
      type="button"
      class="v8-btn"
      @click="carregar"
    >
      Tentar de novo
    </button>
  </div>
  <template v-else-if="dossie">
    <DossieDaTransferencia
      :dossie="dossie"
      nivel="h3"
    />
    <OverlayFooter>
      <a
        class="v8-btn"
        :href="dossie.endereco"
        data-tgv-pagina-propria
      >Abrir a página desta transferência</a>
    </OverlayFooter>
  </template>
</template>

<script setup>
// Conteúdo do painel lateral do dossiê, aberto pelo explorador (TGV-TEL-017): pede o JSON do
// dossiê pelo cliente HTTP do v8, mostra o mesmo componente da página própria e oferece o
// endereço dela, que vem na resposta.

// 1. Imports
import { onBeforeUnmount, onMounted, ref } from 'vue'
import http from '~@/http/client'
import OverlayFooter from '~@/overlays/OverlayFooter.vue'
import { useOverlay } from '~@/overlays/useOverlay'
import DossieDaTransferencia from '~@/modules/transferegov/componentes/DossieDaTransferencia.vue'

// 2. Composables
const overlay = useOverlay()

// 3. Props & Emits
const props = defineProps({
  // Endereço do JSON do dossiê, já com o número da transferência.
  endereco: {
    type: String,
    required: true
  }
})

// 4. State & Refs
const dossie = ref(null)
// Começa carregando: o pedido sai ao montar.
const carregando = ref(true)
const erro = ref(null)
let controlador = null

// 5. Computed Properties
// 6. Watchers
// 7. Events & Lifecycle Hooks
onMounted(carregar)
onBeforeUnmount(() => controlador?.abort())

// 8. Functions
async function carregar() {
  controlador?.abort()
  controlador = new AbortController()
  carregando.value = true
  erro.value = null
  try {
    dossie.value = await http.get(props.endereco, { signal: controlador.signal })
    if (dossie.value?.titulo) {
      overlay.setTitle(dossie.value.titulo)
    }
  } catch (falha) {
    if (falha?.codigo === 'cancelada') {
      return
    }
    erro.value = falha
  } finally {
    carregando.value = false
  }
}
</script>
