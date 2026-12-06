<template>
  <DossieDaTransferencia :dossie="dossie" />
</template>

<script setup>
// Ilha `transferegov-dossie` (TGV-TEL-043): monta, sobre a página própria do dossiê que o Django
// renderizou, o mesmo componente do painel lateral, com os dados da própria página. Não pede nada
// ao servidor.

// 1. Imports
import DossieDaTransferencia from '~@/modules/transferegov/componentes/DossieDaTransferencia.vue'

// 2. Composables
// 3. Props & Emits
defineProps({
  // A resposta do JSON do dossiê, que a página entrega em json_script.
  dossie: {
    type: Object,
    required: true
  }
})

// 4. State & Refs
// 5. Computed Properties
// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
