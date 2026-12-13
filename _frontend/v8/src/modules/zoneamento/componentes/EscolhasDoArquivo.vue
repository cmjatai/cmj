<template>
  <form
    data-zon-escolhas
    @submit.prevent="enviar"
  >
    <fieldset v-if="escolheCamada || tudo">
      <legend class="font-semibold">
        Em que camada está o zoneamento?
      </legend>
      <p class="text-sm text-texto-suave">
        Estas são as camadas do desenho que têm áreas hachuradas. Se houver dúvida, pergunte a quem fez o desenho.
      </p>
      <div
        class="grid gap-x-6 gap-y-2"
        :class="{ 'sm:grid-cols-2 lg:grid-cols-3': tudo }"
      >
        <CaixaMarcacao
          v-for="camada in camadas"
          :key="camada.nome"
          v-model="marcadas[camada.nome]"
          :rotulo="`${camada.nome} (${camada.areas} ${camada.areas === 1 ? 'área' : 'áreas'})`"
        />
      </div>
    </fieldset>
    <p
      v-if="tudo && outraCamada"
      class="text-sm"
      data-zon-outra-camada
    >
      Com outra camada, os tipos são lidos de novo. O sistema pergunta os que não reconhecer.
    </p>
    <fieldset v-if="!outraCamada && aDizer.length">
      <legend class="font-semibold">
        Que tipo de zona é cada hachura?
      </legend>
      <div
        class="grid gap-x-6"
        :class="{ 'sm:grid-cols-2 lg:grid-cols-3': tudo }"
      >
        <div
          v-for="(combinacao, indice) in aDizer"
          :key="combinacao.combinacao"
          class="v8-campo"
        >
          <label
            class="v8-rotulo flex flex-wrap items-baseline gap-x-2"
            :for="`${idBase}-${indice}`"
          >
            <span>{{ combinacao.areas }} {{ combinacao.areas === 1 ? 'área' : 'áreas' }}, {{ emHectares(combinacao.hectares) }}</span>
            <code
              v-if="tudo"
              class="text-sm font-normal"
            >{{ combinacao.combinacao }}</code>
            <span
              v-if="combinacao.sugestao"
              class="font-normal text-texto-suave"
            >(hoje, no mapa: {{ combinacao.sugestao }})</span>
          </label>
          <select
            :id="`${idBase}-${indice}`"
            v-model="escolhidos[combinacao.combinacao]"
            class="v8-entrada"
            :required="!tudo"
          >
            <option value="">
              Escolha o tipo
            </option>
            <option
              v-for="tipo in tipos"
              :key="tipo.sigla"
              :value="tipo.sigla"
            >
              {{ tipo.sigla }}, {{ tipo.nome }}
            </option>
            <option :value="IGNORAR">
              Não é zona: ignorar
            </option>
          </select>
          <button
            v-if="!tudo"
            type="button"
            class="v8-btn v8-btn-fantasma justify-self-start"
            @click="emit('mostrar', combinacao.combinacao)"
          >
            Ver no mapa
          </button>
        </div>
      </div>
    </fieldset>
    <p
      v-if="erro"
      class="v8-alerta v8-alerta-erro"
      role="alert"
    >
      {{ erro }}
    </p>
    <button
      class="v8-btn v8-btn-primario mt-3"
      type="submit"
      :disabled="enviando || !completo"
    >
      {{ tudo ? 'Ler de novo com estas escolhas' : 'Continuar a leitura' }}
    </button>
  </form>
</template>

<script setup>
// O que a leitura não conseguiu resolver sozinha (docs/specs/zoneamento/atualizacao.md, ZON-ATU-011 a
// 013): a camada do zoneamento ou o tipo de cada hachura. Com `tudo`, a troca do que já foi escolhido
// (ZON-ATU-006).

// 1. Imports
import { computed, reactive, ref, useId } from 'vue'
import CaixaMarcacao from '~@/componentes/CaixaMarcacao.vue'
import { mensagemDoErro } from '~@/modules/zoneamento/api'
import { emHectares } from '~@/modules/zoneamento/revisao'

// 3. Props & Emits
const props = defineProps({
  camadas: {
    type: Array,
    required: true
  },
  combinacoes: {
    type: Array,
    required: true
  },
  tipos: {
    type: Array,
    required: true
  },
  // todas as camadas e todas as hachuras, com o que vale hoje
  tudo: {
    type: Boolean,
    default: false
  },
  salvar: {
    type: Function,
    required: true
  }
})
const emit = defineEmits(['mostrar', 'pronto'])

// 4. State & Refs
const IGNORAR = '-'
const idBase = useId()
const marcadas = reactive(Object.fromEntries(props.camadas.map(camada => [camada.nome, camada.usada])))
const escolhidos = reactive({})
const enviando = ref(false)
const erro = ref('')

// 5. Computed Properties
const escolheCamada = computed(() => !props.camadas.some(camada => camada.usada))
const outraCamada = computed(() => escolheCamada.value || props.camadas.some(camada => camada.usada !== marcadas[camada.nome]))
// as que ninguém sabe; sem legenda, todas, para confirmar
const aDizer = computed(() => props.combinacoes.filter(combinacao => props.tudo || combinacao.geometria))
const trocados = computed(() => Object.entries(escolhidos).filter(([nome, tipo]) => tipo && tipo !== deAgora(nome)))
const completo = computed(() => {
  if (outraCamada.value) {
    return Object.values(marcadas).some(Boolean)
  }
  // na troca, o que ficar sem tipo é perguntado depois da leitura
  return props.tudo ? trocados.value.length > 0 : aDizer.value.every(combinacao => escolhidos[combinacao.combinacao])
})

// 7. Events & Lifecycle Hooks
// o tipo herdado do desenho anterior já vem escolhido: aqui a pessoa só confirma
aDizer.value.forEach(combinacao => {
  escolhidos[combinacao.combinacao] = deAgora(combinacao.combinacao)
})

// 8. Functions
// O tipo que vale hoje: com origem e sem tipo, alguém já disse que não é zona.
function deAgora(nome) {
  const { tipo, origem } = props.combinacoes.find(combinacao => combinacao.combinacao === nome)
  return tipo || (origem ? IGNORAR : '')
}

async function enviar() {
  enviando.value = true
  erro.value = ''
  const tipos = props.tudo ? trocados.value : Object.entries(escolhidos)
  try {
    await props.salvar({
      camadas: outraCamada.value ? Object.keys(marcadas).filter(nome => marcadas[nome]) : [],
      tipos: outraCamada.value ? {} : Object.fromEntries(tipos.map(([nome, tipo]) => [nome, tipo === IGNORAR ? null : tipo])),
      confirma: !outraCamada.value
    })
    emit('pronto')
  } catch (falha) {
    erro.value = mensagemDoErro(falha)
    enviando.value = false
  }
}
</script>
