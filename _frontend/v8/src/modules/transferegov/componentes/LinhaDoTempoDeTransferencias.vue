<template>
  <div class="flex flex-col gap-6">
    <p
      v-if="resposta.acima_do_teto"
      class="v8-alerta v8-alerta-aviso"
      role="status"
      data-tgv-acima-do-teto
    >
      A linha do tempo mostra até {{ formatarQuantidade(resposta.teto) }} transferências, e estes
      filtros trazem {{ formatarQuantidade(resposta.totais?.quantidade) }}. Use mais filtros para vê-la.
    </p>

    <template v-else>
      <section
        v-if="riscos.length"
        aria-labelledby="tgv-riscos-titulo"
        data-tgv-riscos
      >
        <h2
          id="tgv-riscos-titulo"
          class="mb-2 font-titulo text-base font-semibold"
        >
          Maiores riscos de prazo
        </h2>
        <!-- Uma tabela compacta, na caixa da Tabela do design system; cada linha abre o dossiê
             (TGV-TEL-021). -->
        <Tabela
          rotulo="Maiores riscos de prazo"
          :colunas="COLUNAS_DOS_RISCOS"
          :linhas="riscos"
          selecionavel
          @selecionar="risco => emit('selecionar', risco.id)"
        >
          <template #celula-prazo="{ linha }">
            <Etiqueta
              v-if="linha.prazo"
              class="whitespace-nowrap"
              :tom="linha.prazo.tom"
            >
              {{ linha.prazo.rotulo }}
            </Etiqueta>
          </template>
          <template #celula-numero="{ valor }">
            <span class="font-semibold">{{ valor }}</span>
          </template>
          <template #celula-repasse="{ valor }">
            <span class="whitespace-nowrap">{{ formatarMoeda(valor) }}</span>
          </template>
        </Tabela>
      </section>

      <LinhaDoTempo
        rotulo="Linha do tempo das transferências"
        rotulo-vazio="Nenhuma transferência com estes filtros."
        :linhas="linhas"
        :hoje="resposta.hoje || ''"
        :tipos-de-marco="TIPOS_DE_MARCO"
        @selecionar="id => emit('selecionar', id)"
      />
    </template>
  </div>
</template>

<script setup>
// A visão em linha do tempo do explorador (TGV-TEL-020 a 022): o painel com os maiores riscos de
// prazo, na ordem que o servidor mandou, e o Gantt do design system. Acima do teto de linhas, o
// servidor não manda linhas e a tela pede mais filtro.

// 1. Imports
import { computed } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import LinhaDoTempo from '~@/componentes/LinhaDoTempo.vue'
import Tabela from '~@/componentes/Tabela.vue'
import { TIPOS_DE_MARCO, formatarMoeda, formatarQuantidade, paraLinhaDoTempo } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // A resposta do JSON da linha do tempo.
  resposta: {
    type: Object,
    required: true
  }
})
const emit = defineEmits(['selecionar'])

// 4. State & Refs
const COLUNAS_DOS_RISCOS = [
  { chave: 'prazo', rotulo: 'Prazo' },
  { chave: 'numero', rotulo: 'Número' },
  { chave: 'recebedor', rotulo: 'Recebedor' },
  { chave: 'repasse', rotulo: 'Repasse', alinhar: 'direita' }
]

// 5. Computed Properties
const riscos = computed(() => props.resposta.riscos || [])
const linhas = computed(() => (props.resposta.linhas || []).map(paraLinhaDoTempo))

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
