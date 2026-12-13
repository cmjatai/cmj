<template>
  <div data-zon-lista>
    <div class="v8-campo">
      <label
        class="v8-rotulo"
        :for="idDoFiltro"
      >Mostrar</label>
      <select
        :id="idDoFiltro"
        ref="campoFiltro"
        v-model="filtro"
        class="v8-entrada"
        data-zon-filtro
      >
        <option value="">
          Todas ({{ mudancas.length }})
        </option>
        <option
          v-for="(dados, nome) in ESTADOS"
          :key="nome"
          :value="nome"
        >
          {{ dados.rotulo }} ({{ contagem[nome] || 0 }})
        </option>
      </select>
    </div>
    <p
      v-if="!grupos.length"
      class="text-sm text-texto-suave"
    >
      Nenhuma mudança nesta situação.
    </p>
    <section
      v-for="grupo in grupos"
      :key="grupo.chave"
      class="mt-4"
      :aria-label="grupo.titulo"
      data-zon-grupo
    >
      <h2 class="m-0 text-sm font-semibold">
        {{ grupo.titulo }}
        <span class="font-normal text-texto-suave">{{ emHectares(grupo.hectares) }}</span>
      </h2>
      <p
        v-if="grupo.diverge"
        class="my-1 text-sm text-texto-suave"
      >
        O mapa já mostra outro tipo nestas áreas, por lei posterior ou por zona desenhada por cima: decida uma por uma.
      </p>
      <details
        v-else-if="edita && grupo.semDecisao > 1"
        class="my-1 text-sm"
        data-zon-decidir-grupo
      >
        <summary>Decidir as {{ grupo.semDecisao }} de uma vez</summary>
        <p
          v-if="grupo.para && grupo.semZona < grupo.semDecisao"
          class="my-1"
          data-zon-indicadas
        >
          {{ grupo.semZona ? `O arquivo já diz a zona de ${grupo.semDecisao - grupo.semZona}, e cada uma vai para a dela. Escolha a das outras.` : 'O arquivo já diz a zona de cada uma, e é para ela que a área vai.' }}
        </p>
        <CampoDestino
          v-if="grupo.para && grupo.semZona"
          v-model="destinos[grupo.chave]"
          :zonas="zonas"
          :tipo="grupo.para"
        />
        <div class="v8-campo">
          <label
            class="v8-rotulo"
            :for="`${idDoFiltro}-${grupo.chave}`"
          >Lei que ampara todas</label>
          <input
            :id="`${idDoFiltro}-${grupo.chave}`"
            v-model="leis[grupo.chave]"
            class="v8-entrada"
            maxlength="160"
          >
        </div>
        <p
          v-if="erros[grupo.chave]"
          class="v8-alerta v8-alerta-erro"
          role="alert"
        >
          {{ erros[grupo.chave] }}
        </p>
        <div class="flex gap-2">
          <button
            type="button"
            class="v8-btn"
            data-zon-aceitar-grupo
            @click="decidir(grupo, ACEITA)"
          >
            Aceitar as {{ grupo.semDecisao }}
          </button>
          <button
            type="button"
            class="v8-btn"
            data-zon-recusar-grupo
            @click="decidir(grupo, RECUSADA)"
          >
            Recusar as {{ grupo.semDecisao }}
          </button>
        </div>
      </details>
      <ul class="m-0 list-none p-0">
        <li
          v-for="mudanca in grupo.mudancas"
          :key="mudanca.chave"
        >
          <button
            type="button"
            class="v8-mapa-item"
            :data-zon-mudanca="mudanca.chave"
            @click="emit('escolher', String(mudanca.chave))"
          >
            <span
              class="v8-mapa-cor"
              :style="{ background: `var(${corDoTipo(tipos, mudanca.para)})` }"
              aria-hidden="true"
            />
            <span class="flex-1">Nº {{ mudanca.ordem }}, {{ emHectares(mudanca.hectares) }}</span>
            <Etiqueta :tom="ESTADOS[mudanca.estado].tom">
              {{ ESTADOS[mudanca.estado].rotulo }}
            </Etiqueta>
          </button>
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup>
// A lista das mudanças, por tipo de antes e de agora (docs/specs/zoneamento/atualizacao.md, ZON-ATU-026,
// 030, 031 e 062).

// 1. Imports
import { computed, nextTick, reactive, ref, useId } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import { mensagemDoErro } from '~@/modules/zoneamento/api'
import CampoDestino from '~@/modules/zoneamento/componentes/CampoDestino.vue'
import { ACEITA, agrupar, corDoTipo, emHectares, ESTADOS, estadoDaMudanca, RECUSADA } from '~@/modules/zoneamento/revisao'

// 3. Props & Emits
const props = defineProps({
  mudancas: {
    type: Array,
    required: true
  },
  decisoes: {
    type: Object,
    required: true
  },
  tipos: {
    type: Array,
    required: true
  },
  zonas: {
    type: Array,
    required: true
  },
  edita: {
    type: Boolean,
    default: false
  },
  salvarGrupo: {
    type: Function,
    required: true
  }
})
const emit = defineEmits(['escolher'])
const filtro = defineModel('filtro', { type: String, default: '' })

// 4. State & Refs
const idDoFiltro = useId()
const campoFiltro = ref(null)
const destinos = reactive({})
const leis = reactive({})
const erros = reactive({})

// 5. Computed Properties
const grupos = computed(() => agrupar(props.mudancas, props.decisoes, filtro.value))
const contagem = computed(() => _.countBy(props.mudancas, mudanca => estadoDaMudanca(props.decisoes[mudanca.chave])))

// 8. Functions
async function decidir(grupo, decisao) {
  erros[grupo.chave] = ''
  try {
    await props.salvarGrupo({
      de: grupo.de,
      para: grupo.para,
      decisao,
      destino: decisao === ACEITA ? destinos[grupo.chave] || null : null,
      lei: decisao === ACEITA ? leis[grupo.chave] || '' : ''
    })
    // os botões do grupo somem com a decisão: o foco vai para a contagem, que mudou
    nextTick(() => campoFiltro.value?.focus({ preventScroll: true }))
  } catch (falha) {
    erros[grupo.chave] = mensagemDoErro(falha)
  }
}
</script>
