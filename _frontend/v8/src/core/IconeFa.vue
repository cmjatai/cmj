<template>
  <svg
    v-if="icone"
    class="v8-icone"
    :viewBox="`0 0 ${icone.largura} ${icone.altura}`"
    :role="rotulo ? 'img' : undefined"
    :aria-label="rotulo || undefined"
    :aria-hidden="rotulo ? undefined : 'true'"
    focusable="false"
  ><path
    fill="currentColor"
    :d="icone.desenho"
  /></svg>
</template>

<script setup>
// Ícone do Font Awesome nas ilhas e zonas (docs/specs/v8/fontawesome.md, V8-FA-006): o mesmo
// `<svg>` da tag `v8_fa` do Django, a partir do desenho que o Django já resolveu e mandou nos
// dados (largura, altura e traçado). Não lê arquivo de ícones nem monta HTML.
//
//   <IconeFa :icone="cartao.icone" />

// 3. Props & Emits
defineProps({
  // { largura, altura, desenho } ou null: sem ícone, não desenha nada.
  icone: {
    type: Object,
    default: null
  },
  // Sem rótulo, o ícone é decorativo.
  rotulo: {
    type: String,
    default: ''
  }
})
</script>
