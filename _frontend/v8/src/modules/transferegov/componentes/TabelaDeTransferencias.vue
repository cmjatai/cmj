<template>
  <div class="flex flex-col gap-3">
    <Tabela
      :ordem="resposta.ordem || ''"
      rotulo="Transferências"
      rotulo-vazio="Nenhuma transferência com estes filtros."
      :colunas="colunas"
      :linhas="resposta.linhas || []"
      @update:ordem="ordem => emit('ordenar', ordem)"
      @selecionar="linha => emit('selecionar', linha.id)"
    >
      <template #celula-numero="{ linha }">
        <span class="flex flex-col items-start gap-1">
          <span>{{ linha.numero }}</span>
          <Etiqueta
            v-if="linha.ausente_desde"
            data-tgv-ausente
          >
            ausente da fonte desde {{ formatarData(linha.ausente_desde) }}
          </Etiqueta>
        </span>
      </template>
      <template #celula-modulo="{ linha }">
        {{ linha.modulo_rotulo || linha.modulo }}
      </template>
      <template #celula-repasse="{ valor }">
        <span class="whitespace-nowrap">{{ formatarMoeda(valor) }}</span>
      </template>
      <template #celula-situacao="{ linha }">
        <Etiqueta
          v-if="linha.situacao"
          :tom="linha.situacao.tom"
        >
          {{ linha.situacao.rotulo }}
        </Etiqueta>
      </template>
      <template #celula-prazo="{ linha }">
        <Etiqueta
          v-if="linha.prazo"
          :tom="linha.prazo.tom"
        >
          {{ linha.prazo.rotulo }}
        </Etiqueta>
      </template>
      <template #celula-envio="{ valor }">
        {{ formatarData(valor) }}
      </template>
      <template #celula-fim_vigencia="{ valor }">
        {{ formatarData(valor) }}
      </template>
    </Tabela>
    <div
      v-if="pagina.paginas > 1"
      class="flex flex-wrap items-center justify-between gap-2"
    >
      <Paginacao
        :page="pagina.numero"
        :total="pagina.total"
        :por-pagina="pagina.tamanho"
        rotulo="Páginas da lista de transferências"
        @update:page="numero => emit('paginar', numero)"
      />
      <span class="text-sm text-texto-suave">
        Página {{ pagina.numero }} de {{ pagina.paginas }}
      </span>
    </div>
  </div>
</template>

<script setup>
// A visão em lista do explorador (TGV-TEL-016): a página de transferências na Tabela do design
// system, com situação e prazo como chegam do servidor, a marca de ausente da fonte e a
// paginação. Ordem e página só são pedidas: quem ordena e pagina é o servidor (TGV-TEL-014).

// 1. Imports
import { computed } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import Paginacao from '~@/componentes/Paginacao.vue'
import Tabela from '~@/componentes/Tabela.vue'
import { formatarData, formatarMoeda } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // A resposta do JSON da lista.
  resposta: {
    type: Object,
    required: true
  }
})
const emit = defineEmits(['ordenar', 'paginar', 'selecionar'])

// 4. State & Refs
const COLUNAS = [
  { chave: 'ano', rotulo: 'Ano' },
  { chave: 'numero', rotulo: 'Número' },
  { chave: 'modulo', rotulo: 'Módulo' },
  { chave: 'recebedor', rotulo: 'Recebedor' },
  { chave: 'orgao_ou_parlamentar', rotulo: 'Órgão ou parlamentar' },
  { chave: 'objeto', rotulo: 'Objeto' },
  { chave: 'repasse', rotulo: 'Repasse', alinhar: 'direita' },
  { chave: 'situacao', rotulo: 'Situação' },
  { chave: 'prazo', rotulo: 'Prazo' },
  { chave: 'envio', rotulo: 'Envio' },
  { chave: 'fim_vigencia', rotulo: 'Fim da vigência' }
]

// 5. Computed Properties
// Ordenável é a coluna que está nas ordens que o servidor oferece: pela chave do campo ou, quando
// a chave da ordem é outra (`fim` para `fim_vigencia`), pelo rótulo.
const colunas = computed(() => {
  const ordens = (props.resposta.ordens || []).map(ordem => ({ ...ordem, valor: String(ordem.valor).replace(/^-/, '') }))
  return COLUNAS.map(coluna => {
    const ordem = ordens.find(item => item.valor === coluna.chave) || ordens.find(item => item.rotulo === coluna.rotulo)
    return { ...coluna, ordenavel: Boolean(ordem), ordenarPor: ordem?.valor }
  })
})

const pagina = computed(() => ({ numero: 1, paginas: 1, tamanho: 50, total: 0, ...(props.resposta.pagina || {}) }))

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
