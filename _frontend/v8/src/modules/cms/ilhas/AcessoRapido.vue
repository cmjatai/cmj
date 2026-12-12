<template>
  <Abas
    v-model="aba"
    :rotulo="titulo"
    :itens="abas"
  >
    <template
      v-for="grupo in grupos"
      :key="valorDe(grupo)"
      #[valorDe(grupo)]
    >
      <ul data-cms="cartoes-de-acesso">
        <li
          v-for="cartao in grupo.cartoes"
          :key="cartao.id"
          data-cms="cartao-de-acesso"
        >
          <a
            :href="cartao.url"
            :target="cartao.externo ? '_blank' : undefined"
            :rel="cartao.externo ? 'noopener noreferrer' : undefined"
          ><IconeFa
            v-if="cartao.icone"
            :icone="cartao.icone"
          /><svg
            v-else
            class="v8-icone"
            aria-hidden="true"
          ><use href="#v8-i-documento" /></svg><span>{{ cartao.rotulo }}<svg
            v-if="cartao.externo"
            class="v8-icone"
            data-cms="externo"
            role="img"
            aria-label="abre em outra aba"
          ><use href="#v8-i-externo" /></svg></span></a>
        </li>
      </ul>
    </template>
  </Abas>
</template>

<script setup>
// Bloco de Acesso Rápido em abas (docs/specs/cms/acesso-rapido.md, CMS-ARS-010 a 013): os
// grupos que o Django já escreveu na página, um por aba, com o componente Abas do design
// system. Recebe os mesmos dados do HTML, por json_script; não chama a API, não monta HTML
// de conteúdo e não mexe no endereço.

// 1. Imports
import { computed, ref } from 'vue'
import Abas from '~@/componentes/Abas.vue'
import IconeFa from '~@/core/IconeFa.vue'

// 2. Composables

// 3. Props & Emits
const props = defineProps({
  titulo: {
    type: String,
    default: ''
  },
  grupos: {
    type: Array,
    default: () => []
  }
})

// 4. State & Refs
// a primeira aba vem aberta, como na capa de hoje
const aba = ref(props.grupos.length ? valorDe(props.grupos[0]) : undefined)

// 5. Computed Properties
const abas = computed(() => props.grupos.map(grupo => ({ valor: valorDe(grupo), rotulo: grupo.rotulo })))

// 6. Watchers

// 7. Events & Lifecycle Hooks

// 8. Functions
// o valor da aba vem do número do item da navegação, nunca do rótulo
function valorDe(grupo) {
  return `grupo-${grupo.id}`
}
</script>
