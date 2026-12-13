<template>
  <article
    ref="ficha"
    data-zon-mudanca-aberta
    :aria-labelledby="idDoTitulo"
  >
    <button
      type="button"
      class="v8-btn v8-btn-fantasma -ms-2"
      data-zon-voltar
      @click="emit('fechar')"
    >
      <span aria-hidden="true">←</span> Todas as mudanças
    </button>
    <h2
      :id="idDoTitulo"
      ref="titulo"
      class="mt-2 mb-1 flex scroll-mt-28 flex-wrap items-baseline gap-2 text-lg leading-snug font-semibold outline-none"
      tabindex="-1"
    >
      {{ mudanca.ordem }}. {{ tituloDaMudanca(mudanca) }}
      <Etiqueta :tom="ESTADOS[estado].tom">
        {{ ESTADOS[estado].rotulo }}
      </Etiqueta>
    </h2>
    <p class="m-0 text-sm text-texto-suave">
      {{ emHectares(mudanca.hectares) }}
    </p>
    <p
      v-if="mudanca.diverge"
      class="v8-alerta v8-alerta-aviso mt-3"
      data-zon-diverge
    >
      O mapa já mostra aqui outro tipo, por uma lei posterior ao desenho anterior ou por uma zona desenhada por cima. Confira a lei antes de aceitar.
    </p>

    <section class="mt-4">
      <h3 class="m-0 text-sm font-semibold">
        {{ quem }}
      </h3>
      <p
        v-if="porCima"
        class="my-1 text-sm"
        data-zon-por-cima
      >
        {{ nomes.get(destino) }} é desenhada por cima das outras, que continuam como estão.
      </p>
      <details
        v-for="atingida in perdem"
        :key="atingida.zona"
        class="my-2"
      >
        <summary>{{ nomes.get(atingida.zona) }}: {{ emHectares(atingida.hectares) }}</summary>
        <p
          v-for="texto in textos[atingida.zona]"
          :key="texto"
          class="text-sm"
        >
          {{ texto }}
        </p>
      </details>
      <template v-if="continuam.length">
        <h3 class="mt-3 mb-0 text-sm font-semibold">
          Também há aqui
        </h3>
        <p
          v-for="outra in continuam"
          :key="outra.zona"
          class="my-1 text-sm"
          data-zon-sobreposta
        >
          {{ nomes.get(outra.zona) }}: {{ oQueAcontece(outra) }}
        </p>
      </template>
    </section>

    <form
      v-if="edita && estado !== 'publicada'"
      class="mt-4"
      data-zon-decisao
      @submit.prevent="decidir(ACEITA)"
    >
      <template v-if="mudanca.para">
        <CampoDestino
          v-if="!criando"
          v-model="destino"
          :zonas="zonas"
          :tipo="mudanca.para"
          :sugestoes="mudanca.sugestoes"
        />
        <p
          v-if="!criando && mudanca.indicada"
          class="my-1 text-sm"
          data-zon-indicada
        >
          O arquivo diz que a área é de {{ nomes.get(mudanca.indicada) }}.
        </p>
        <details
          v-if="!criando && textos[destino]"
          class="my-2"
        >
          <summary>O que a lei diz dessa zona</summary>
          <p
            v-for="texto in textos[destino]"
            :key="texto"
            class="text-sm"
          >
            {{ texto }}
          </p>
        </details>
        <p
          v-if="!criando"
          class="my-2"
        >
          <button
            type="button"
            class="v8-btn"
            data-zon-criar
            @click="comecarZona"
          >
            Criar uma zona {{ mudanca.para }}
          </button>
        </p>
      </template>
      <p
        v-else
        class="v8-alerta v8-alerta-aviso"
      >
        No desenho novo esta área ficou sem zona. Aceitar tira a área de quem a tem hoje.
      </p>
      <div
        v-if="!criando"
        class="v8-campo"
      >
        <label
          class="v8-rotulo"
          :for="`${idDoTitulo}-lei`"
        >Lei que ampara a mudança</label>
        <input
          :id="`${idDoTitulo}-lei`"
          v-model="lei"
          class="v8-entrada"
          maxlength="160"
          placeholder="Lei Ordinária nº 0000, de 2026"
        >
        <p
          v-if="mudanca.para"
          class="text-sm text-texto-suave"
        >
          Sem a lei, a zona aparece como divergente no mapa público.
        </p>
      </div>
    </form>
    <NovaZona
      v-if="criando"
      :tipo="mudanca.para"
      :dispositivos="dispositivos"
      :salvar="criarZona"
      @criada="usarNova"
      @fechar="voltarDaZona('[data-zon-criar]')"
    />
    <p
      v-if="erro"
      class="v8-alerta v8-alerta-erro"
      role="alert"
      data-zon-erro
    >
      {{ erro }}
    </p>
    <div
      v-if="edita && estado !== 'publicada' && !criando"
      class="flex flex-wrap gap-2"
    >
      <button
        type="button"
        class="v8-btn v8-btn-primario"
        data-zon-aceitar
        :aria-disabled="enviando"
        @click="decidir(ACEITA)"
      >
        {{ estado === ACEITA ? 'Guardar' : 'Aceitar' }}
      </button>
      <button
        v-if="estado !== RECUSADA"
        type="button"
        class="v8-btn"
        data-zon-recusar
        :aria-disabled="enviando"
        @click="decidir(RECUSADA)"
      >
        Recusar
      </button>
      <button
        v-if="estado !== PENDENTE"
        type="button"
        class="v8-btn v8-btn-fantasma"
        data-zon-pendente
        :aria-disabled="enviando"
        @click="decidir(PENDENTE)"
      >
        Deixar sem decisão
      </button>
    </div>
    <p
      v-if="estado === 'publicada' || (!edita && decisao.destino)"
      class="text-sm"
    >
      {{ resumo }}
    </p>
  </article>
</template>

<script setup>
// Uma mudança aberta, com a decisão (docs/specs/zoneamento/atualizacao.md, ZON-ATU-025, 026, 030 a
// 034). Tudo entra como texto.

// 1. Imports
import { computed, nextTick, ref, useId, watch } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import { mensagemDoErro } from '~@/modules/zoneamento/api'
import CampoDestino from '~@/modules/zoneamento/componentes/CampoDestino.vue'
import NovaZona from '~@/modules/zoneamento/componentes/NovaZona.vue'
import { ACEITA, emHectares, ESTADOS, estadoDaMudanca, PENDENTE, RECUSADA, tituloDaMudanca } from '~@/modules/zoneamento/revisao'

// 3. Props & Emits
const props = defineProps({
  mudanca: {
    type: Object,
    required: true
  },
  decisao: {
    type: Object,
    required: true
  },
  zonas: {
    type: Array,
    required: true
  },
  // os textos vigentes, por chave de zona
  textos: {
    type: Object,
    required: true
  },
  dispositivos: {
    type: Array,
    default: () => []
  },
  edita: {
    type: Boolean,
    default: false
  },
  salvar: {
    type: Function,
    required: true
  },
  criarZona: {
    type: Function,
    required: true
  }
})
const emit = defineEmits(['decidida', 'fechar'])

// 4. State & Refs
const idDoTitulo = useId()
const ficha = ref(null)
const titulo = ref(null)
const destino = ref(null)
const lei = ref('')
const criando = ref(false)
const enviando = ref(false)
const erro = ref('')

// 5. Computed Properties
const nomes = computed(() => new Map(props.zonas.map(zona => [zona.chave, zona.nome])))
const estado = computed(() => estadoDaMudanca(props.decisao))
// Dentro da zona desenhada por cima, as outras ficam como estão (ZON-ATU-040).
const porCima = computed(() => Boolean(daZona(destino.value)?.por_cima))
const perdem = computed(() =>
  props.mudanca.atingidas.filter(({ zona }) => zona !== destino.value && (!porCima.value || daZona(zona)?.por_cima))
)
const quem = computed(() => perdem.value.length ? 'Quem perde a área' : 'Nenhuma zona perde a área')
const continuam = computed(() => props.mudanca.sobrepostas.filter(({ zona }) => zona !== destino.value))
const resumo = computed(() => {
  const { destino: zona, lei: amparo } = props.decisao
  return `Destino: ${nomes.value.get(zona) || 'fora do mapa'}${amparo ? `, pela ${amparo}` : ''}.`
})

// 6. Watchers
watch(() => props.mudanca.chave, abrir, { immediate: true })

// 8. Functions
function daZona(chave) {
  return props.zonas.find(zona => zona.chave === chave)
}

// O que se vê no mapa, depois de aceita, de uma zona desenhada por cima das outras (ZON-ATU-039).
function oQueAcontece({ aparece }) {
  if (aparece) {
    return 'é desenhada por cima das outras e continua aparecendo.'
  }
  return props.mudanca.para ? 'continua só com o contorno.' : 'é de outro parágrafo da lei e passa a aparecer.'
}

function abrir() {
  destino.value = props.decisao.destino || props.mudanca.indicada || null
  lei.value = props.decisao.lei
  criando.value = false
  erro.value = ''
  focarTitulo()
}

// Na tela estreita o painel fica abaixo do mapa: o foco também traz a ficha para a vista.
function focarTitulo() {
  nextTick(() => titulo.value?.focus())
}

function comecarZona() {
  erro.value = ''
  criando.value = true
}

function usarNova(chave) {
  destino.value = chave
  voltarDaZona('[data-zon-destino]')
}

function voltarDaZona(seletor) {
  criando.value = false
  nextTick(() => ficha.value?.querySelector(seletor)?.focus())
}

// O botão não é desabilitado durante o pedido: perderia o foco.
async function decidir(decisao) {
  if (enviando.value) {
    return
  }
  enviando.value = true
  erro.value = ''
  try {
    await props.salvar({
      mudanca: props.mudanca.chave,
      decisao,
      destino: decisao === ACEITA ? destino.value : null,
      lei: decisao === ACEITA ? lei.value : ''
    })
    emit('decidida', { chave: props.mudanca.chave, decisao })
    if (decisao === PENDENTE) {
      focarTitulo()
    }
  } catch (falha) {
    erro.value = mensagemDoErro(falha)
  } finally {
    enviando.value = false
  }
}
</script>
