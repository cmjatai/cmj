<template>
  <div
    class="flex flex-col gap-3"
    data-tgv-oportunidades
  >
    <p class="m-0 text-sm text-texto-suave">
      Programas com prazo de proposta em curso, ou que abrem nos próximos 30 dias, em que os municípios da seleção se enquadram.
      <a :href="enderecoDosProgramas">Ver a página dos programas abertos</a>.
    </p>
    <Tabela
      rotulo="Programas abertos"
      rotulo-vazio="Nenhum programa aberto para estes municípios."
      :colunas="COLUNAS"
      :linhas="linhas"
    >
      <template #celula-prazo="{ linha }">
        <Etiqueta
          class="whitespace-nowrap"
          :tom="linha.prazo.tom"
        >
          {{ linha.prazo.rotulo }}
        </Etiqueta>
      </template>
      <template #celula-janela="{ linha }">
        <Etiqueta>{{ linha.rotulo_da_janela }}</Etiqueta>
      </template>
      <template #celula-nome="{ linha }">
        <span class="flex flex-col">
          <span class="font-semibold">{{ linha.nome }}</span>
          <span class="text-sm text-texto-suave">{{ linha.orgao }}</span>
          <a
            v-if="linha.transferencias"
            :href="linha.explorador"
          >já tem {{ linha.transferencias }} transferência{{ linha.transferencias === 1 ? '' : 's' }}</a>
        </span>
      </template>
    </Tabela>
  </div>
</template>

<script setup>
// As oportunidades da sala de situação: os programas abertos dos municípios da seleção
// (docs/specs/transferegov/programas-abertos.md e sala-de-situacao.md, TGV-SAL-001).

// 1. Imports
import { computed } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import Tabela from '~@/componentes/Tabela.vue'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // `sala.oportunidades` do JSON da sala.
  dados: {
    type: Array,
    required: true
  },
  enderecoDosProgramas: {
    type: String,
    default: ''
  }
})

// 4. State & Refs
const COLUNAS = [
  { chave: 'prazo', rotulo: 'Prazo' },
  { chave: 'janela', rotulo: 'Janela' },
  { chave: 'nome', rotulo: 'Programa' },
  { chave: 'municipio', rotulo: 'Município' }
]

// 5. Computed Properties
const linhas = computed(() => props.dados.map((linha, posicao) => ({ ...linha, id: `${linha.modulo}-${linha.id_programa}-${linha.janela}-${posicao}` })))

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
