<template>
  <div
    class="v8-linha-tempo"
    role="region"
    :aria-label="rotulo"
  >
    <!-- O zoom só recorta o desenho; o rótulo visível o separa de um filtro (V8-CMP-050). -->
    <div
      v-if="comZoom && anoMin !== null"
      class="v8-linha-tempo-janela"
    >
      <span
        class="v8-rotulo"
        aria-hidden="true"
      >Janela do gráfico</span>
      <IntervaloDeAnos
        v-model="intervalo"
        v-model:atalho="zoom"
        rotulo="Janela do gráfico"
        :min="anoMin"
        :max="anoMax"
        :hoje="anoDeHoje"
      />
    </div>

    <p
      v-if="!linhas.length"
      class="v8-linha-tempo-vazia"
    >
      {{ rotuloVazio }}
    </p>

    <div
      v-else
      class="v8-linha-tempo-quadro"
      :style="{ '--v8-linha-tempo-anos': anosNaJanela }"
    >
      <div
        class="v8-linha-tempo-eixo"
        aria-hidden="true"
      >
        <span class="v8-linha-tempo-eixo-vazio" />
        <span class="v8-linha-tempo-eixo-trilho">
          <span
            v-for="marca in marcasDoEixo"
            :key="marca.ano"
            class="v8-linha-tempo-ano"
            :style="{ left: `${marca.x}%` }"
          >{{ marca.ano }}</span>
          <span
            v-if="xHoje !== null"
            class="v8-linha-tempo-hoje-rotulo"
            :style="{ left: `${xHoje}%` }"
          >Hoje</span>
        </span>
      </div>

      <component
        :is="agrupar ? Recolhivel : 'div'"
        v-for="(grupo, indiceDoGrupo) in blocos"
        :key="grupo.chave"
        v-bind="agrupar ? propsDoGrupo(grupo, indiceDoGrupo) : {}"
        class="v8-linha-tempo-grupo"
      >
        <ul class="v8-linha-tempo-linhas">
          <li
            v-for="linha in grupo.linhas"
            :key="linha.id"
          >
            <button
              type="button"
              :class="['v8-linha-tempo-linha', `v8-linha-tempo-tom-${tomDe(linha)}`, nivelDe(linha) && `v8-linha-tempo-nivel-${nivelDe(linha)}`]"
              :aria-label="resumo(linha)"
              @click="emit('selecionar', linha.id)"
            >
              <span class="v8-linha-tempo-rotulos">
                <span
                  class="v8-linha-tempo-rotulo"
                  :title="linha.rotulo"
                >{{ linha.rotulo }}</span>
                <span
                  v-if="linha.subrotulo"
                  class="v8-linha-tempo-subrotulo"
                  :title="linha.subrotulo"
                >{{ linha.subrotulo }}</span>
                <Etiqueta
                  v-if="linha.rotulo_do_tom"
                  :tom="tomDe(linha)"
                >
                  {{ linha.rotulo_do_tom }}
                </Etiqueta>
              </span>
              <span class="v8-linha-tempo-trilho">
                <span
                  v-for="segmento in segmentos(linha)"
                  :key="segmento.tipo"
                  :class="['v8-linha-tempo-segmento', `v8-linha-tempo-${segmento.tipo}`]"
                  :style="{ left: `${segmento.x}%`, width: `${segmento.largura}%` }"
                />
                <span
                  v-for="(marco, indice) in marcosVisiveis(linha)"
                  :key="`${marco.tipo}-${indice}`"
                  :class="['v8-linha-tempo-marco', `v8-linha-tempo-marco-${classeDoMarco(marco.tipo)}`]"
                  :style="{ left: `${marco.x}%` }"
                />
                <span
                  v-if="xHoje !== null"
                  class="v8-linha-tempo-hoje"
                  :style="{ left: `${xHoje}%` }"
                />
                <!-- Depois da linha de hoje, com o fundo da superfície: a linha passa por trás
                     do texto, em vez de cortá-lo (V8-CMP-049). -->
                <span
                  v-if="estimadoDe(linha)"
                  class="v8-linha-tempo-estimado-rotulo"
                  :style="{ left: `${estimadoDe(linha).x}%` }"
                >estimado</span>
              </span>
            </button>
          </li>
        </ul>
      </component>
    </div>

    <ul
      v-if="linhas.length"
      class="v8-linha-tempo-legenda"
      aria-label="Legenda"
    >
      <li
        v-for="item in legendaDosTons"
        :key="item.chave"
        class="v8-linha-tempo-legenda-item"
      >
        <span :class="['v8-linha-tempo-amostra', `v8-linha-tempo-tom-${item.tom}`]" />
        {{ item.rotulo }}
      </li>
      <li class="v8-linha-tempo-legenda-item">
        <span class="v8-linha-tempo-amostra v8-linha-tempo-amostra-analise" />
        Análise
      </li>
      <li class="v8-linha-tempo-legenda-item">
        <span class="v8-linha-tempo-amostra v8-linha-tempo-amostra-estimado" />
        Estimado
      </li>
      <li
        v-for="tipo in legendaDosMarcos"
        :key="tipo.tipo"
        class="v8-linha-tempo-legenda-item"
      >
        <span :class="['v8-linha-tempo-marco', 'v8-linha-tempo-marco-legenda', `v8-linha-tempo-marco-${classeDoMarco(tipo.tipo)}`]" />
        {{ tipo.rotulo }}
      </li>
      <li
        v-if="xHoje !== null"
        class="v8-linha-tempo-legenda-item"
      >
        <span class="v8-linha-tempo-amostra v8-linha-tempo-amostra-hoje" />
        Hoje
      </li>
    </ul>
  </div>
</template>

<script setup>
// Linha do tempo (docs/specs/v8/componentes.md, grupo "Dados"): um Gantt sem biblioteca, com uma
// linha por item, agrupadas, e zoom por anos (V8-CMP-049 a 051). Só desenha: datas, tom e
// rótulos chegam prontos em cada linha, e nada aqui decide regra de negócio.
//
//   <LinhaDoTempo :linhas="linhas" hoje="2026-12-03" @selecionar="abrir" />
//
// Cada linha: { id, grupo, rotulo, subrotulo, inicio, fim, fim_estimado, analise_ate,
// marcos: [{ tipo, data, rotulo }], tom, rotulo_do_tom, nivel }, com as datas em ISO.
// `fim_estimado` é a data do fim projetado; `true` diz que o próprio `fim` é projetado. `nivel`
// (0, 1 ou 2) recua o rótulo, para a linha que fica sob outra.

// 1. Imports
import { computed, reactive, ref, watch } from 'vue'
import { intervaloDoAtalho, intervaloNoDominio } from '~@/componentes/anos'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import IntervaloDeAnos from '~@/componentes/IntervaloDeAnos.vue'
import Recolhivel from '~@/componentes/Recolhivel.vue'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  linhas: {
    type: Array,
    default: () => []
  },
  // Data de hoje em ISO; sem ela, não há linha de hoje.
  hoje: {
    type: String,
    default: ''
  },
  rotulo: {
    type: String,
    default: 'Linha do tempo'
  },
  rotuloVazio: {
    type: String,
    default: 'Nada para mostrar.'
  },
  // Com `false`, as linhas vêm numa lista só, sem os grupos.
  agrupar: {
    type: Boolean,
    default: true
  },
  // Quantos grupos, dos mais recentes, começam abertos.
  gruposAbertos: {
    type: Number,
    default: 3
  },
  comZoom: {
    type: Boolean,
    default: true
  },
  // Rótulo de cada tipo de marco, na legenda, e a forma opcional (uma de FORMAS) do tipo que
  // não tem forma própria.
  tiposDeMarco: {
    type: Array,
    default: () => [
      { tipo: 'envio', rotulo: 'Envio' },
      { tipo: 'resultado', rotulo: 'Resultado' },
      { tipo: 'celebracao', rotulo: 'Celebração' },
      { tipo: 'fim', rotulo: 'Fim' }
    ]
  }
})
const emit = defineEmits(['selecionar'])

// 4. State & Refs
const DIA = 86400000
const TONS = ['neutra', 'sucesso', 'aviso', 'perigo', 'info']
const MARCOS_COM_FORMA = ['envio', 'resultado', 'celebracao', 'fim']
const FORMAS = ['estrela', 'triangulo']
const NIVEIS = [0, 1, 2]
// O zoom: o atalho marcado e o intervalo de anos, `null` para todos (IntervaloDeAnos, V8-CMP-053).
const zoom = ref('tudo')
const intervalo = ref(null)
// Grupos abertos ou fechados pelo usuário; os demais seguem `gruposAbertos`.
const escolhaDosGrupos = reactive({})

// 5. Computed Properties
const diaDeHoje = computed(() => paraDia(props.hoje))

// Todas as datas das linhas, e hoje, em dias desde 1970.
const todasAsDatas = computed(() => {
  const datas = []
  props.linhas.forEach(linha => {
    ;[linha.inicio, linha.fim, linha.analise_ate, fimEstimadoDe(linha)].forEach(valor => datas.push(paraDia(valor)))
    ;(linha.marcos || []).forEach(marco => datas.push(paraDia(marco.data)))
  })
  datas.push(diaDeHoje.value)
  return datas.filter(valor => valor !== null)
})

const anoMin = computed(() => (todasAsDatas.value.length ? anoDoDia(Math.min(...todasAsDatas.value)) : null))
const anoMax = computed(() => (todasAsDatas.value.length ? anoDoDia(Math.max(...todasAsDatas.value)) : null))
const anoDeHoje = computed(() => (diaDeHoje.value !== null ? anoDoDia(diaDeHoje.value) : anoMax.value))

const dominio = computed(() => ({ min: anoMin.value, max: anoMax.value, hoje: anoDeHoje.value }))
// O intervalo em vigor, dentro do domínio.
const anosDaJanela = computed(() => (anoMin.value === null ? [0, 0] : intervaloNoDominio(intervalo.value, dominio.value)))
const janela = computed(() => {
  const [primeiro, ultimo] = anosDaJanela.value
  return { inicio: Date.UTC(primeiro, 0, 1) / DIA, fim: Date.UTC(ultimo + 1, 0, 1) / DIA }
})
const anosNaJanela = computed(() => anosDaJanela.value[1] - anosDaJanela.value[0] + 1)

const marcasDoEixo = computed(() => {
  const marcas = []
  for (let ano = anosDaJanela.value[0]; ano <= anosDaJanela.value[1]; ano += 1) {
    marcas.push({ ano, x: posicao(Date.UTC(ano, 0, 1) / DIA) })
  }
  return marcas
})

const xHoje = computed(() => {
  const valor = diaDeHoje.value
  return valor !== null && valor >= janela.value.inicio && valor < janela.value.fim ? posicao(valor) : null
})

// Grupos do mais recente ao mais antigo; numérico quando o grupo é um número, como um ano.
const grupos = computed(() => {
  const porChave = new Map()
  props.linhas.forEach(linha => {
    const chave = String(linha.grupo ?? '')
    if (!porChave.has(chave)) {
      porChave.set(chave, [])
    }
    porChave.get(chave).push(linha)
  })
  return [...porChave.entries()]
    .map(([chave, linhas]) => ({ chave, linhas }))
    .sort((a, b) => compararGrupos(b.chave, a.chave))
})

// Sem agrupar, um bloco só, com todas as linhas na ordem recebida.
const blocos = computed(() => (props.agrupar ? grupos.value : [{ chave: '', linhas: props.linhas }]))

// Cada par de tom e rótulo presente nas linhas, na ordem em que aparece.
const legendaDosTons = computed(() => {
  const vistos = new Map()
  props.linhas.forEach(linha => {
    const chave = `${tomDe(linha)}:${linha.rotulo_do_tom}`
    if (linha.rotulo_do_tom && !vistos.has(chave)) {
      vistos.set(chave, { chave, tom: tomDe(linha), rotulo: linha.rotulo_do_tom })
    }
  })
  return [...vistos.values()]
})

const legendaDosMarcos = computed(() => {
  const presentes = new Set(props.linhas.flatMap(linha => (linha.marcos || []).map(marco => marco.tipo)))
  return props.tiposDeMarco.filter(tipo => presentes.has(tipo.tipo))
})

// 6. Watchers
// Dados novos (outro filtro) mudam o domínio: o zoom em vigor é aplicado de novo.
// Escolher um atalho e mexer no intervalo ficam com o IntervaloDeAnos.
watch([anoMin, anoMax, anoDeHoje], () => aplicarZoom(zoom.value), { immediate: true })

// 7. Events & Lifecycle Hooks
// 8. Functions
// ISO (com ou sem hora) para dias desde 1970, lido do texto, sem fuso.
function paraDia(valor) {
  const partes = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(valor ?? ''))
  return partes ? Date.UTC(Number(partes[1]), Number(partes[2]) - 1, Number(partes[3])) / DIA : null
}

function anoDoDia(valor) {
  return new Date(valor * DIA).getUTCFullYear()
}

function formatarDia(valor) {
  const partes = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(valor ?? ''))
  return partes ? `${partes[3]}/${partes[2]}/${partes[1]}` : ''
}

function fimEstimadoDe(linha) {
  if (linha.fim_estimado === true) {
    return linha.fim || null
  }
  return typeof linha.fim_estimado === 'string' && linha.fim_estimado ? linha.fim_estimado : null
}

function fimFirmeDe(linha) {
  return linha.fim_estimado === true ? null : linha.fim || null
}

function tomDe(linha) {
  return TONS.includes(linha.tom) ? linha.tom : 'neutra'
}

// O nível da linha (0, 1 ou 2) recua o rótulo; fora disso, vale 0.
function nivelDe(linha) {
  return NIVEIS.includes(linha.nivel) ? linha.nivel : 0
}

function classeDoMarco(tipo) {
  if (MARCOS_COM_FORMA.includes(tipo)) {
    return tipo
  }
  const forma = props.tiposDeMarco.find(item => item.tipo === tipo)?.forma
  return FORMAS.includes(forma) ? forma : 'outro'
}

function compararGrupos(a, b) {
  const numeros = [Number(a), Number(b)]
  if (a !== '' && b !== '' && numeros.every(Number.isFinite)) {
    return numeros[0] - numeros[1]
  }
  return a.localeCompare(b, 'pt-BR')
}

function grupoAberto(chave, posicao) {
  // `in`, e não Object.hasOwn: só o `in` é acompanhado pela reatividade do Vue.
  return chave in escolhaDosGrupos ? escolhaDosGrupos[chave] : posicao < props.gruposAbertos
}

// Props do Recolhivel de um grupo: título com a quantidade de linhas e o estado aberto.
function propsDoGrupo(grupo, posicao) {
  return {
    titulo: `${grupo.chave} (${grupo.linhas.length})`,
    open: grupoAberto(grupo.chave, posicao),
    'onUpdate:open': aberto => {
      escolhaDosGrupos[grupo.chave] = aberto
    }
  }
}

function aplicarZoom(valor) {
  if (anoMin.value === null) {
    return
  }
  if (valor === 'tudo') {
    intervalo.value = null
  } else if (valor) {
    intervalo.value = intervaloDoAtalho(valor, dominio.value)
  } else if (intervalo.value) {
    // Intervalo escolhido à mão: só o que saiu do domínio é ajustado.
    intervalo.value = intervaloNoDominio(intervalo.value, dominio.value)
  }
}

// Posição de um dia na janela, em porcentagem da largura do trilho.
function posicao(valor) {
  const { inicio, fim } = janela.value
  return ((valor - inicio) / (fim - inicio)) * 100
}

// Trecho [de, ate] recortado pela janela; null quando fica todo fora dela.
function trecho(tipo, de, ate) {
  if (de === null || ate === null || ate < de) {
    return null
  }
  const { inicio, fim } = janela.value
  if (ate < inicio || de >= fim) {
    return null
  }
  const x = posicao(Math.max(de, inicio))
  const xFim = posicao(Math.min(ate + 1, fim))
  return { tipo, x, largura: Math.max(xFim - x, 0) }
}

// O trecho do fim estimado da linha, para o rótulo dele; null quando não há.
function estimadoDe(linha) {
  return segmentos(linha).find(segmento => segmento.tipo === 'estimado') || null
}

// Barra firme do início ao fim, o trecho de análise por cima e o fim estimado depois.
function segmentos(linha) {
  const inicio = paraDia(linha.inicio)
  const analise = paraDia(linha.analise_ate)
  const fimFirme = paraDia(fimFirmeDe(linha))
  const fimEstimado = paraDia(fimEstimadoDe(linha))
  const ultimoFirme = fimFirme ?? analise ?? inicio
  return [
    trecho('barra', inicio, ultimoFirme),
    trecho('analise', inicio, analise),
    trecho('estimado', ultimoFirme, fimEstimado)
  ].filter(Boolean)
}

function marcosVisiveis(linha) {
  const { inicio, fim } = janela.value
  return (linha.marcos || [])
    .map(marco => ({ ...marco, dia: paraDia(marco.data) }))
    .filter(marco => marco.dia !== null && marco.dia >= inicio && marco.dia < fim)
    .map(marco => ({ ...marco, x: posicao(marco.dia) }))
}

// O que a linha mostra, em texto: é o nome acessível do botão (cor nunca é o único sinal).
function resumo(linha) {
  const titulo = [linha.rotulo, linha.subrotulo].filter(Boolean).join(', ')
  const partes = [titulo]
  const inicio = formatarDia(linha.inicio)
  const fimFirme = formatarDia(fimFirmeDe(linha))
  if (inicio && fimFirme) {
    partes.push(`de ${inicio} a ${fimFirme}`)
  } else if (inicio) {
    partes.push(`desde ${inicio}`)
  } else if (fimFirme) {
    partes.push(`até ${fimFirme}`)
  }
  if (linha.analise_ate) {
    partes.push(`análise até ${formatarDia(linha.analise_ate)}`)
  }
  const fimEstimado = formatarDia(fimEstimadoDe(linha))
  if (fimEstimado) {
    partes.push(`fim estimado em ${fimEstimado}`)
  }
  ;(linha.marcos || []).forEach(marco => {
    if (marco.data) {
      partes.push(`${marco.rotulo || marco.tipo} em ${formatarDia(marco.data)}`)
    }
  })
  if (linha.rotulo_do_tom) {
    partes.push(linha.rotulo_do_tom)
  }
  return partes.filter(Boolean).join('; ')
}
</script>
