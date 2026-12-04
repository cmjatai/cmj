<template>
  <div class="v8-tabela-rolagem">
    <table class="v8-tabela">
      <caption
        v-if="rotulo"
        class="sr-only"
      >
        {{ rotulo }}
      </caption>
      <thead>
        <tr>
          <th
            v-for="coluna in colunas"
            :key="coluna.chave"
            scope="col"
            :class="classeDoAlinhamento(coluna)"
            :aria-sort="coluna.ordenavel ? sentidoAria(coluna) : undefined"
          >
            <button
              v-if="coluna.ordenavel"
              type="button"
              class="v8-tabela-ordenar"
              :data-sentido="sentidoDe(coluna) || undefined"
              @click="ordenar(coluna)"
            >
              <span>{{ coluna.rotulo }}</span>
              <svg
                class="v8-icone v8-tabela-ordenar-seta"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
                aria-hidden="true"
              >
                <path :d="sentidoDe(coluna) === 'asc' ? ICONES.acima : ICONES.abaixo" />
              </svg>
            </button>
            <template v-else>
              {{ coluna.rotulo }}
            </template>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="linha in linhas"
          :key="linha.id"
          :class="{ 'v8-tabela-linha-acao': selecionavel }"
          :tabindex="selecionavel ? 0 : undefined"
          @click="selecionavel && emit('selecionar', linha)"
          @keydown.enter.self="selecionavel && emit('selecionar', linha)"
        >
          <td
            v-for="coluna in colunas"
            :key="coluna.chave"
            :class="classeDoAlinhamento(coluna)"
          >
            <slot
              :name="`celula-${coluna.chave}`"
              :linha="linha"
              :valor="linha[coluna.chave]"
            >
              {{ linha[coluna.chave] ?? '' }}
            </slot>
          </td>
        </tr>
        <tr v-if="!linhas.length">
          <td
            class="v8-tabela-vazia"
            :colspan="colunas.length || 1"
          >
            {{ rotuloVazio }}
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup>
// Tabela (docs/specs/v8/componentes.md, grupo "Dados"): linhas de dados na classe `v8-tabela`,
// com ordenação pelo cabeçalho e seleção de linha (V8-CMP-046). Não ordena nem filtra nada: só
// diz qual ordem foi pedida, e quem a usa pede os dados nessa ordem.
//
//   <Tabela v-model:ordem="ordem" :colunas="colunas" :linhas="linhas" @selecionar="abrir">
//     <template #celula-situacao="{ linha }"><Etiqueta :tom="linha.tom">...</Etiqueta></template>
//   </Tabela>
//
// A ordem é a chave da coluna (ou o `ordenarPor` dela), com `-` na frente para o sentido
// decrescente (`-envio`).

// 1. Imports
import { ICONES } from '~@/componentes/icones'

// 2. Composables
// 3. Props & Emits
defineProps({
  // [{ chave, rotulo, ordenavel, ordenarPor, alinhar }]. `ordenarPor` é a chave da ordem, quando
  // difere da `chave` do campo; `alinhar` é `esquerda` (padrão), `centro` ou `direita`.
  colunas: {
    type: Array,
    required: true
  },
  // Objetos com `id`; cada coluna mostra `linha[chave]`, ou o slot `celula-<chave>`.
  linhas: {
    type: Array,
    default: () => []
  },
  rotuloVazio: {
    type: String,
    default: 'Nada encontrado.'
  },
  // Legenda da tabela, para leitores de tela.
  rotulo: {
    type: String,
    default: ''
  },
  // Com `false`, as linhas não recebem foco nem emitem `selecionar`.
  selecionavel: {
    type: Boolean,
    default: true
  }
})
const emit = defineEmits(['selecionar'])
const ordem = defineModel('ordem', { type: String, default: '' })

// 4. State & Refs
// 5. Computed Properties
// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
function chaveDaOrdem(coluna) {
  return coluna.ordenarPor || coluna.chave
}

function sentidoDe(coluna) {
  if (ordem.value === chaveDaOrdem(coluna)) {
    return 'asc'
  }
  return ordem.value === `-${chaveDaOrdem(coluna)}` ? 'desc' : ''
}

function sentidoAria(coluna) {
  const sentido = sentidoDe(coluna)
  if (sentido === 'asc') {
    return 'ascending'
  }
  return sentido === 'desc' ? 'descending' : 'none'
}

// Primeiro clique numa coluna ordena no sentido crescente; os seguintes alternam.
function ordenar(coluna) {
  ordem.value = sentidoDe(coluna) === 'asc' ? `-${chaveDaOrdem(coluna)}` : chaveDaOrdem(coluna)
}

function classeDoAlinhamento(coluna) {
  if (coluna.alinhar === 'direita') {
    return 'v8-tabela-direita'
  }
  return coluna.alinhar === 'centro' ? 'v8-tabela-centro' : undefined
}
</script>
