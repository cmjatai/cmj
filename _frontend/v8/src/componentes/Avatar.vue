<template>
  <AvatarRoot
    class="v8-avatar-base"
    :data-tamanho="tamanhoValido"
    :data-contorno="contorno ? '' : undefined"
  >
    <AvatarImage
      v-if="src"
      class="v8-avatar-base-imagem"
      :src="src"
      :alt="decorativo ? '' : nome"
      :width="LADO"
      :height="LADO"
    />
    <AvatarFallback
      class="v8-avatar-base-iniciais"
      :delay-ms="src ? 300 : undefined"
      :role="decorativo ? undefined : 'img'"
      :aria-label="decorativo ? undefined : nome || undefined"
      :aria-hidden="decorativo ? 'true' : undefined"
    >
      {{ iniciais }}
    </AvatarFallback>
  </AvatarRoot>
</template>

<script setup>
// Avatar (docs/specs/v8/componentes.md e avatar.md), sobre o Avatar do Reka UI: a imagem da pessoa
// e, enquanto ela não carrega ou se falhar, as iniciais do nome. A mesma marcação da tag
// `v8_avatar` do Django. Decorativo quando o nome aparece ao lado (V8-AVT-005).
//
//   <Avatar :src="usuario.avatar" :nome="usuario.nome" tamanho="lg" />
//   <Avatar :src="foto" :nome="nome" tamanho="xl" decorativo contorno />

// 1. Imports
import { computed } from 'vue'
import { AvatarFallback, AvatarImage, AvatarRoot } from 'reka-ui'

// 3. Props & Emits
const props = defineProps({
  src: {
    type: String,
    default: ''
  },
  nome: {
    type: String,
    default: ''
  },
  // `sm`, `md`, `lg` ou `xl`; outro valor vale `md` (V8-AVT-002).
  tamanho: {
    type: String,
    default: 'md'
  },
  // O nome aparece ao lado: a imagem e as iniciais ficam fora do leitor de tela.
  decorativo: {
    type: Boolean,
    default: false
  },
  // Borda na cor da superfície, para o avatar sobre fundo colorido (V8-AVT-003).
  contorno: {
    type: Boolean,
    default: false
  }
})

// 4. State & Refs
// O lado do arquivo pedido pelas fontes do servidor (V8-AVT-013).
const LADO = 256
const TAMANHOS = ['sm', 'md', 'lg', 'xl']

// 5. Computed Properties
const tamanhoValido = computed(() => (TAMANHOS.includes(props.tamanho) ? props.tamanho : 'md'))

// Primeira letra do primeiro e do último nome.
const iniciais = computed(() => {
  const partes = props.nome.trim().split(/\s+/).filter(Boolean)
  if (!partes.length) {
    return '?'
  }
  const ultima = partes.length > 1 ? partes[partes.length - 1] : ''
  return `${partes[0][0]}${ultima ? ultima[0] : ''}`.toUpperCase()
})
</script>
