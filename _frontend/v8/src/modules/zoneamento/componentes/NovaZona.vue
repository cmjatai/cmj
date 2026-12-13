<template>
  <form
    class="rounded-md border border-borda p-3"
    data-zon-nova-zona
    @submit.prevent="criar"
  >
    <p class="mt-0 font-semibold">
      Nova zona {{ tipo }}
    </p>
    <div class="v8-campo">
      <label
        class="v8-rotulo"
        :for="`${idBase}-nome`"
      >Nome</label>
      <input
        :id="`${idBase}-nome`"
        ref="campoNome"
        v-model="nome"
        class="v8-entrada"
        maxlength="160"
        required
        placeholder="Lotes da Rua Tal (§ 15)"
      >
      <p
        v-if="erros.nome"
        class="v8-erro-campo"
      >
        {{ erros.nome[0] }}
      </p>
    </div>
    <div class="v8-campo">
      <label
        class="v8-rotulo"
        :for="`${idBase}-lei`"
      >Trecho da lei que a cria</label>
      <select
        :id="`${idBase}-lei`"
        v-model="dispositivo"
        class="v8-entrada"
        required
      >
        <option :value="null">
          Escolha o trecho
        </option>
        <option
          v-for="opcao in dispositivos"
          :key="opcao.chave"
          :value="opcao.chave"
        >
          {{ opcao.rotulo }}
        </option>
      </select>
      <p
        v-if="erros.dispositivo"
        class="v8-erro-campo"
      >
        {{ erros.dispositivo[0] }}
      </p>
    </div>
    <div class="v8-campo">
      <label
        class="v8-rotulo"
        :for="`${idBase}-via`"
      >Rua ou área citada, se for uma faixa de lotes</label>
      <input
        :id="`${idBase}-via`"
        v-model="citacao"
        class="v8-entrada"
        maxlength="120"
      >
      <p class="text-sm text-texto-suave">
        Do jeito que está escrito na lei. Serve para a ficha mostrar só o trecho que fala dela.
      </p>
    </div>
    <p
      v-if="geral"
      class="v8-alerta v8-alerta-erro"
      role="alert"
    >
      {{ geral }}
    </p>
    <div class="flex gap-2">
      <button
        class="v8-btn v8-btn-primario"
        type="submit"
        :disabled="enviando"
      >
        Criar zona
      </button>
      <button
        class="v8-btn"
        type="button"
        @click="emit('fechar')"
      >
        Cancelar
      </button>
    </div>
  </form>
</template>

<script setup>
// A zona que falta para receber uma área (docs/specs/zoneamento/atualizacao.md, ZON-ATU-033).

// 1. Imports
import { onMounted, ref, useId } from 'vue'
import { mensagemDoErro } from '~@/modules/zoneamento/api'

// 3. Props & Emits
const props = defineProps({
  tipo: {
    type: String,
    required: true
  },
  dispositivos: {
    type: Array,
    required: true
  },
  // cria a zona e devolve a chave dela
  salvar: {
    type: Function,
    required: true
  }
})
const emit = defineEmits(['criada', 'fechar'])

// 4. State & Refs
const idBase = useId()
const campoNome = ref(null)
const nome = ref('')
const dispositivo = ref(null)
const citacao = ref('')
const enviando = ref(false)
const erros = ref({})
const geral = ref('')

// 7. Events & Lifecycle Hooks
// quem usa o teclado chega ao formulário por um botão que deixa de existir
onMounted(() => campoNome.value.focus())

// 8. Functions
async function criar() {
  enviando.value = true
  erros.value = {}
  geral.value = ''
  try {
    emit('criada', await props.salvar({
      tipo: props.tipo,
      nome: nome.value,
      dispositivo: dispositivo.value,
      citacao: citacao.value
    }))
  } catch (falha) {
    erros.value = falha.campos || {}
    geral.value = Object.keys(erros.value).length ? '' : mensagemDoErro(falha)
  } finally {
    enviando.value = false
  }
}
</script>
