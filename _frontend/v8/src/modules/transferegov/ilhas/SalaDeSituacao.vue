<template>
  <div
    class="@container flex flex-col gap-4"
    data-tgv-sala
  >
    <header
      class="flex flex-wrap items-center justify-between gap-3"
      data-tgv-cabecalho-da-sala
    >
      <div class="flex flex-col">
        <h1 class="m-0 font-titulo text-2xl font-semibold">
          Sala de situação
        </h1>
        <span
          class="text-sm text-texto-suave"
          data-tgv-municipio-da-sala
        >
          {{ municipioDoCabecalho }}<template v-if="cargaMaisRecente"> · carga de {{ cargaMaisRecente }}</template>
        </span>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <span
          class="font-titulo text-xl font-semibold"
          aria-label="Hora de Brasília"
          data-tgv-relogio
        >{{ hora }}</span>
        <button
          type="button"
          class="v8-btn"
          :aria-pressed="apresentando ? 'true' : 'false'"
          data-tgv-apresentar
          @click="alternarApresentacao"
        >
          {{ apresentando ? 'Parar apresentação' : 'Apresentar' }}
        </button>
        <button
          type="button"
          class="v8-btn"
          data-tgv-botao-alertas
          :disabled="!alertas"
          @click="abrirAlertas"
        >
          Alertas
          <Etiqueta :tom="alertas?.total ? 'perigo' : 'neutra'">
            {{ formatarQuantidade(alertas?.total || 0) }}
          </Etiqueta>
        </button>
        <a
          class="v8-btn"
          :href="enderecoDoExplorador"
          data-tgv-voltar-ao-explorador
        >Transferências</a>
        <a
          v-if="enderecos.programas_abertos"
          class="v8-btn"
          :href="enderecos.programas_abertos"
        >Programas abertos</a>
      </div>
    </header>

    <p
      v-if="apresentando"
      class="m-0 flex flex-wrap items-center gap-2 text-sm"
      data-tgv-apresentacao
    >
      <Etiqueta tom="info">
        Apresentando
      </Etiqueta>
      <span>
        Troca de aba a cada {{ SEGUNDOS_POR_ABA }} s (a próxima é {{ proximaAba.rotulo }}) e atualização a cada
        {{ MINUTOS_DA_ATUALIZACAO }} min<template v-if="atualizadoEm">; atualizada às {{ horaDeBrasilia(atualizadoEm) }}</template>.
      </span>
    </p>

    <FiltrosDasTransferencias
      recolhida
      :estado="estado"
      :atual="atual"
      :confirmado="confirmado"
      @navegar="navegar"
    />

    <p
      v-if="atual?.totais"
      class="m-0 text-sm"
      aria-live="polite"
      data-tgv-totais-da-sala
    >
      {{ formatarQuantidade(atual.totais.quantidade) }} transferências · repasse {{ formatarMoeda(atual.totais.repasse) }} · contrapartida {{ formatarMoeda(atual.totais.contrapartida) }}
    </p>

    <div
      v-if="erro"
      class="v8-alerta v8-alerta-erro flex flex-wrap items-center gap-3"
      role="alert"
    >
      <span>{{ erro.mensagem || 'Não foi possível carregar a sala de situação.' }}</span>
      <button
        type="button"
        class="v8-btn"
        @click="carregar"
      >
        Tentar de novo
      </button>
    </div>
    <p
      v-if="carregando"
      class="m-0 text-sm text-texto-suave"
      role="status"
    >
      Carregando…
    </p>

    <div :aria-busy="carregando ? 'true' : undefined">
      <Abas
        :model-value="abaMostrada"
        rotulo="Abas da sala de situação"
        :itens="abas"
        @update:model-value="trocarAba"
      >
        <template #visao-geral>
          <VisaoGeralDaSala
            v-if="daAba('visao-geral')?.sala?.visao_geral"
            :dados="daAba('visao-geral').sala.visao_geral"
            @recorte="verRecorte"
          />
        </template>
        <template #carteira>
          <TabelaDeTransferencias
            v-if="daAba('carteira')?.linhas"
            :resposta="daAba('carteira')"
            @ordenar="ordem => navegar({ ordem })"
            @paginar="pagina => navegar({ pagina })"
            @selecionar="abrirDossie"
          />
        </template>
        <template #linha-do-tempo>
          <LinhaDoTempoDeTransferencias
            v-if="daAba('linha-do-tempo')?.linhas"
            :resposta="daAba('linha-do-tempo')"
            @selecionar="abrirDossie"
          />
        </template>
        <template #concentracao>
          <ConcentracaoDaSala
            v-if="daAba('concentracao')?.sala?.concentracao"
            :dados="daAba('concentracao').sala.concentracao"
          />
        </template>
        <template #diagnostico>
          <DiagnosticoDaSala
            v-if="daAba('diagnostico')?.sala?.diagnostico"
            :dados="daAba('diagnostico').sala.diagnostico"
            @destino="irPara"
            @selecionar="abrirDossie"
          />
        </template>
        <template #emendas>
          <EmendasDaSala
            v-if="daAba('emendas')?.sala?.emendas"
            :dados="daAba('emendas').sala.emendas"
          />
        </template>
        <template #execucao>
          <ExecucaoDaSala
            v-if="daAba('execucao')?.sala?.execucao"
            :dados="daAba('execucao').sala.execucao"
            @selecionar="abrirDossie"
          />
        </template>
        <template #oportunidades>
          <OportunidadesDaSala
            v-if="daAba('oportunidades')?.sala?.oportunidades"
            :dados="daAba('oportunidades').sala.oportunidades"
            :endereco-dos-programas="enderecos.programas_abertos"
          />
        </template>
      </Abas>
    </div>

    <FonteDosDados :fonte="atual?.fonte" />
  </div>
</template>

<script setup>
// Ilha `transferegov-sala` (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-001 a 004,
// 007 e 008): a sala de situação em tela cheia, com o cabeçalho (município, carga, relógio e
// alertas), os filtros do explorador recolhidos, as abas e a fonte. O endereço é a fonte do
// estado, como no explorador: filtros, recorte, período, a aba e o modo de apresentação. Cada
// aba pede o JSON da sala com o nome dela; os números chegam prontos do servidor (TGV-SAL-003).
// O modo de apresentação (TGV-SAL-009 e 064) troca de aba a cada 60 s e atualiza a cada 5 min,
// sem pedir nada com a página escondida.

// 1. Imports
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Abas from '~@/componentes/Abas.vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import http from '~@/http/client'
import { useDrawer } from '~@/overlays/useDrawer'
import FiltrosDasTransferencias from '~@/modules/transferegov/componentes/FiltrosDasTransferencias.vue'
import FonteDosDados from '~@/modules/transferegov/componentes/FonteDosDados.vue'
import LinhaDoTempoDeTransferencias from '~@/modules/transferegov/componentes/LinhaDoTempoDeTransferencias.vue'
import TabelaDeTransferencias from '~@/modules/transferegov/componentes/TabelaDeTransferencias.vue'
import ConcentracaoDaSala from '~@/modules/transferegov/componentes/sala/ConcentracaoDaSala.vue'
import DiagnosticoDaSala from '~@/modules/transferegov/componentes/sala/DiagnosticoDaSala.vue'
import EmendasDaSala from '~@/modules/transferegov/componentes/sala/EmendasDaSala.vue'
import ExecucaoDaSala from '~@/modules/transferegov/componentes/sala/ExecucaoDaSala.vue'
import OportunidadesDaSala from '~@/modules/transferegov/componentes/sala/OportunidadesDaSala.vue'
import VisaoGeralDaSala from '~@/modules/transferegov/componentes/sala/VisaoGeralDaSala.vue'
import { enderecoDoDossie, estadoDaQuery, parametrosDoJson, queryDoEstado, VISAO_LISTA } from '~@/modules/transferegov/endereco'
import { formatarDataHora, formatarMoeda, formatarQuantidade } from '~@/modules/transferegov/formatos'

// 2. Composables
const route = useRoute()
const router = useRouter()
const { openDrawer } = useDrawer()

// 3. Props & Emits
const props = defineProps({
  // A resposta do JSON da sala que o Django renderizou, para a aba do endereço.
  inicial: {
    type: Object,
    required: true
  },
  // Os endereços das telas e dos JSONs do transferegov (`EnderecosDasTelas.para_a_ilha`).
  enderecos: {
    type: Object,
    required: true
  }
})

// 4. State & Refs
const ABA_PADRAO = 'visao-geral'
// O relógio do cabeçalho anda a cada 30 s.
const PASSO_DO_RELOGIO = 30000
// O modo de apresentação (D7): uma aba por minuto, os dados de 5 em 5 minutos.
const SEGUNDOS_POR_ABA = 60
const MINUTOS_DA_ATUALIZACAO = 5
const abas = props.inicial.sala?.abas || [{ valor: ABA_PADRAO, rotulo: 'Visão geral' }]
const VALORES_DAS_ABAS = abas.map(aba => aba.valor)
const abaInicial = VALORES_DAS_ABAS.includes(props.inicial.sala?.aba) ? props.inicial.sala.aba : ABA_PADRAO
// A última resposta de cada aba e a chave do estado que a pediu.
const respostas = reactive({ [abaInicial]: props.inicial })
const chaves = reactive({})
const pronto = ref(false)
const carregando = ref(false)
const erro = ref(null)
const hora = ref(horaDeBrasilia())
// Quando a última resposta chegou (a inicial, renderizada pelo Django, conta como agora).
const atualizadoEm = ref(new Date())
let controlador = null
let sequencia = 0
let relogio = null
let rodizio = null
let atualizacao = null
// A atualização que venceu com a página escondida, feita quando ela volta.
let atualizacaoPendente = false

// 5. Computed Properties
const estado = computed(() => estadoDaQuery(route.query))
const abaDoEndereco = computed(() => {
  const aba = Array.isArray(route.query.aba) ? route.query.aba[0] : route.query.aba
  return VALORES_DAS_ABAS.includes(aba) ? aba : ABA_PADRAO
})
// O modo de apresentação fica no endereço: a TV abre a página já apresentando.
const apresentando = computed(() => [route.query.apresentar].flat()[0] === '1')
const proximaAba = computed(() => abas[(VALORES_DAS_ABAS.indexOf(abaMostrada.value) + 1) % abas.length])
// Antes de o router ler o endereço, vale a aba que o Django renderizou.
const abaMostrada = computed(() => (pronto.value ? abaDoEndereco.value : abaInicial))
// Filtros, facetas, totais, alertas e fonte vêm da resposta da aba em vigor, ou da última.
const atual = computed(() => respostas[abaMostrada.value] || Object.values(respostas).find(Boolean) || null)
const confirmado = computed(() => !carregando.value && chaves[abaMostrada.value] === chaveDo(abaMostrada.value))
const alertas = computed(() => atual.value?.sala?.alertas || null)
const municipioDoCabecalho = computed(() => atual.value?.sala?.cabecalho?.municipio || 'Municípios monitorados')
const cargaMaisRecente = computed(() => {
  const datas = (atual.value?.fonte?.modulos || []).map(modulo => modulo.data_da_fonte).filter(Boolean).sort()
  return datas.length ? formatarDataHora(datas[datas.length - 1]) : ''
})
// O explorador com os filtros da sala (TGV-SAL-002).
const enderecoDoExplorador = computed(() => {
  const consulta = new URLSearchParams(parametrosDoJson({ ...estado.value, visao: VISAO_LISTA, pagina: 1 })).toString()
  return consulta ? `${props.enderecos.explorador}?${consulta}` : props.enderecos.explorador
})

// 6. Watchers
watch(
  () => route.fullPath,
  () => {
    if (pronto.value) {
      sincronizar()
    }
  }
)

watch(apresentando, ligado => {
  if (!pronto.value) {
    return
  }
  if (ligado) {
    iniciarApresentacao()
  } else {
    pararApresentacao()
  }
})

// Toda troca de aba, pelo rodízio ou por quem olha, recomeça a contagem da próxima.
watch(abaDoEndereco, () => {
  if (pronto.value && apresentando.value) {
    programarRodizio()
  }
})

// 7. Events & Lifecycle Hooks
onMounted(async () => {
  await router.isReady()
  if (abaDoEndereco.value === abaInicial) {
    chaves[abaInicial] = chaveDo(abaInicial)
  }
  pronto.value = true
  relogio = setInterval(() => {
    hora.value = horaDeBrasilia()
  }, PASSO_DO_RELOGIO)
  sincronizar()
  if (apresentando.value) {
    iniciarApresentacao()
  }
})

onBeforeUnmount(() => {
  controlador?.abort()
  clearInterval(relogio)
  pararApresentacao()
})

// 8. Functions
function horaDeBrasilia(agora = new Date()) {
  return new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit', timeZone: 'America/Sao_Paulo' }).format(agora)
}

function parametrosDa(aba) {
  const parametros = parametrosDoJson({ ...estado.value, visao: aba === 'carteira' ? VISAO_LISTA : estado.value.visao })
  return aba === ABA_PADRAO ? parametros : { ...parametros, aba }
}

function chaveDo(aba) {
  return `${aba}?${new URLSearchParams(parametrosDa(aba)).toString()}`
}

function daAba(aba) {
  return respostas[aba] || null
}

// Leva o estado novo ao endereço, com a aba. Filtro, busca, ordem e aba voltam à primeira página.
// O rodízio da apresentação substitui o endereço, para não encher o histórico.
function navegar(mudancas, aba = abaDoEndereco.value, substituir = false) {
  const novo = {
    ...estado.value,
    ...mudancas,
    filtros: { ...estado.value.filtros, ...(mudancas.filtros || {}) },
    visao: VISAO_LISTA,
    pagina: mudancas.pagina || 1
  }
  const query = queryDoEstado(novo)
  if (aba !== ABA_PADRAO) {
    query.aba = aba
  }
  if (route.query.painel !== undefined) {
    query.painel = route.query.painel
  }
  if (apresentando.value) {
    query.apresentar = '1'
  }
  const destino = { path: route.path, query, hash: route.hash }
  return substituir ? router.replace(destino) : router.push(destino)
}

function trocarAba(aba) {
  if (aba && aba !== abaDoEndereco.value) {
    navegar({}, aba)
  }
}

// Um indicador ou alerta leva à carteira com o recorte dele (TGV-SAL-004 e 008).
function verRecorte(recorte) {
  navegar({ recorte }, 'carteira')
}

// Um achado do diagnóstico leva à aba dele, com o recorte ou os filtros que mostram o que ele
// conta (TGV-SAL-007). Sem recorte no destino, o da seleção fica.
function irPara(destino) {
  const mudancas = { filtros: destino.filtros || {} }
  if (destino.recorte) {
    mudancas.recorte = destino.recorte
  }
  navegar(mudancas, VALORES_DAS_ABAS.includes(destino.aba) ? destino.aba : abaDoEndereco.value)
}

function sincronizar() {
  const aba = abaDoEndereco.value
  if (chaves[aba] !== chaveDo(aba) || !respostas[aba]) {
    carregar()
  }
}

async function carregar() {
  const aba = abaDoEndereco.value
  const chave = chaveDo(aba)
  const parametros = parametrosDa(aba)
  const minha = ++sequencia
  controlador?.abort()
  controlador = new AbortController()
  carregando.value = true
  erro.value = null
  try {
    const resposta = await http.get(props.enderecos.sala_json, { params: parametros, signal: controlador.signal })
    if (minha === sequencia) {
      respostas[aba] = resposta
      chaves[aba] = chave
      atualizadoEm.value = new Date()
    }
  } catch (falha) {
    if (minha === sequencia && falha?.codigo !== 'cancelada') {
      erro.value = falha
    }
  } finally {
    if (minha === sequencia) {
      carregando.value = false
    }
  }
}

// O botão liga e desliga o modo de apresentação, pelo endereço.
function alternarApresentacao() {
  const query = { ...route.query }
  if (apresentando.value) {
    delete query.apresentar
  } else {
    query.apresentar = '1'
  }
  router.push({ path: route.path, query, hash: route.hash })
}

function iniciarApresentacao() {
  pararApresentacao()
  programarRodizio()
  atualizacao = setInterval(atualizarTudo, MINUTOS_DA_ATUALIZACAO * 60000)
  document.addEventListener('visibilitychange', aoMudarAVisibilidade)
}

function pararApresentacao() {
  clearTimeout(rodizio)
  clearInterval(atualizacao)
  rodizio = null
  atualizacao = null
  atualizacaoPendente = false
  document.removeEventListener('visibilitychange', aoMudarAVisibilidade)
}

function programarRodizio() {
  clearTimeout(rodizio)
  rodizio = setTimeout(avancarAba, SEGUNDOS_POR_ABA * 1000)
}

// Com a página escondida, a aba fica onde está, e a contagem recomeça.
function avancarAba() {
  if (document.hidden) {
    programarRodizio()
    return
  }
  navegar({}, proximaAba.value.valor, true)
}

// As respostas guardadas envelhecem, e a aba à vista é pedida de novo; as outras, quando o
// rodízio chegar a elas. Com a página escondida, espera ela voltar.
function atualizarTudo() {
  if (document.hidden) {
    atualizacaoPendente = true
    return
  }
  atualizacaoPendente = false
  Object.keys(chaves).forEach(aba => {
    delete chaves[aba]
  })
  carregar()
}

function aoMudarAVisibilidade() {
  if (!document.hidden && atualizacaoPendente) {
    atualizarTudo()
  }
}

function abrirAlertas() {
  openDrawer(
    {
      componente: () => import('~@/modules/transferegov/componentes/sala/AlertasDaSala.vue'),
      props: {
        alertas: alertas.value,
        enderecoDosProgramas: props.enderecos.programas_abertos,
        aoAbrirDossie: abrirDossie,
        aoVerRecorte: verRecorte
      }
    },
    { side: 'right', size: 'md', title: 'Alertas' }
  )
}

// O dossiê abre num painel lateral, como no explorador (TGV-TEL-017).
function abrirDossie(id) {
  openDrawer(
    {
      componente: () => import('~@/modules/transferegov/componentes/PainelDoDossie.vue'),
      props: { endereco: enderecoDoDossie(props.enderecos.dossie, id) }
    },
    { side: 'right', size: 'lg', title: 'Transferência' }
  )
}
</script>
