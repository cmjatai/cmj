<template>
  <div
    class="flex flex-col gap-4"
    data-tgv-alertas-da-sala
  >
    <p class="m-0 text-sm text-texto-suave">
      Prazos calculados pelo portal, sobre a seleção da sala.
    </p>
    <section
      v-for="tipo in alertas.tipos"
      :key="tipo.chave"
      class="flex flex-col gap-2"
      :data-tgv-alerta="tipo.chave"
    >
      <h3 class="m-0 flex items-center justify-between gap-2 font-titulo text-base font-semibold">
        <span>{{ tipo.rotulo }}</span>
        <Etiqueta :tom="tipo.quantidade ? 'perigo' : 'neutra'">
          {{ formatarQuantidade(tipo.quantidade) }}
        </Etiqueta>
      </h3>
      <ul
        v-if="tipo.itens.length"
        class="m-0 flex list-none flex-col gap-1 p-0"
      >
        <li
          v-for="(item, posicao) in tipo.itens"
          :key="item.id || `${item.id_programa}-${item.janela}-${posicao}`"
        >
          <button
            v-if="item.id"
            type="button"
            class="v8-btn v8-btn-fantasma w-full justify-start text-left"
            @click="aoAbrirDossie(item.id)"
          >
            <span class="font-semibold">{{ item.numero || 'sem número' }}</span>
            <span class="min-w-0 flex-1 truncate">{{ item.recebedor }}</span>
            <Etiqueta :tom="item.prazo.tom">
              {{ item.prazo.rotulo }}
            </Etiqueta>
          </button>
          <a
            v-else
            class="flex items-center gap-2"
            :href="enderecoDosProgramas"
          >
            <span class="min-w-0 flex-1 truncate">{{ item.nome }}</span>
            <Etiqueta :tom="item.prazo.tom">
              {{ item.prazo.rotulo }}
            </Etiqueta>
          </a>
        </li>
      </ul>
      <button
        v-if="tipo.recorte && tipo.quantidade"
        type="button"
        class="v8-btn self-start"
        :data-tgv-ver-recorte="tipo.recorte"
        @click="aoVerRecorte(tipo.recorte)"
      >
        Ver {{ formatarQuantidade(tipo.quantidade) }} na carteira
      </button>
    </section>
  </div>
</template>

<script setup>
// Os alertas da sala de situação, na gaveta (docs/specs/transferegov/sala-de-situacao.md,
// TGV-SAL-008, D6): por tipo, com os primeiros itens e o caminho à carteira com o recorte do
// tipo. Quem abre a gaveta passa as ações de abrir o dossiê e de ver o recorte.

// 1. Imports
import Etiqueta from '~@/componentes/Etiqueta.vue'
import { formatarQuantidade } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
defineProps({
  alertas: {
    type: Object,
    required: true
  },
  enderecoDosProgramas: {
    type: String,
    default: ''
  },
  aoAbrirDossie: {
    type: Function,
    required: true
  },
  aoVerRecorte: {
    type: Function,
    required: true
  }
})

// 4. State & Refs
// 5. Computed Properties
// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
