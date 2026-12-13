<template>
  <div data-zon-revisao>
    <EsperaDaTarefa
      v-if="esperando"
      :situacao="situacao"
      :conferir="api.situacao"
      @pronto="recarregar"
    />
    <p
      v-else-if="falha"
      class="v8-alerta v8-alerta-erro"
      role="alert"
      data-zon-falha
    >
      {{ falha }}
    </p>
    <template v-else-if="temOQueMostrar">
      <div class="zon-revisao">
        <div class="zon-revisao-mapa">
          <Mapa
            v-if="!semMapa"
            v-model:escolhida="escolhida"
            :rotulo="faltaDizer ? 'Áreas do desenho sem tipo' : 'Mudanças do desenho'"
            embutido
            :areas="areas"
            :abaixo="publicadas"
            :previa="naPrevia"
            :vista="vista"
            @falha="semMapa = true"
          />
          <p
            v-else
            class="v8-alerta v8-alerta-aviso"
          >
            O mapa não abriu neste navegador. A lista ao lado continua funcionando.
          </p>
        </div>
        <div
          ref="painel"
          class="zon-revisao-painel"
        >
          <p
            v-if="faltaDizer && !dados.refaz"
            class="m-0"
          >
            Este arquivo está só para leitura.
          </p>
          <EscolhasDoArquivo
            v-else-if="faltaDizer"
            :camadas="revisao.camadas"
            :combinacoes="revisao.combinacoes"
            :tipos="revisao.tipos"
            :salvar="api.escolher"
            @mostrar="escolhida = $event"
            @pronto="recarregar"
          />
          <template v-else>
            <Chave
              v-if="!aberta && revisao.balanco.aceitas"
              v-model="previa"
              class="mb-3"
              rotulo="Ver como o mapa fica com as aceitas"
            />
            <FichaDaMudanca
              v-if="aberta"
              :mudanca="aberta"
              :decisao="revisao.decisoes[aberta.chave]"
              :zonas="revisao.zonas"
              :textos="revisao.textos"
              :dispositivos="revisao.dispositivos"
              :edita="revisao.edita"
              :salvar="decidir"
              :criar-zona="criarZona"
              @decidida="seguir"
              @fechar="escolhida = ''"
            />
            <ListaDeMudancas
              v-else
              v-model:filtro="filtro"
              :mudancas="revisao.mudancas"
              :decisoes="revisao.decisoes"
              :tipos="revisao.tipos"
              :zonas="revisao.zonas"
              :edita="revisao.edita"
              :salvar-grupo="decidirGrupo"
              @escolher="escolhida = $event"
            />
          </template>
        </div>
      </div>
      <p
        v-if="erroDaPublicacao"
        class="v8-alerta v8-alerta-erro mt-4"
        role="alert"
        data-zon-erro-publicar
      >
        {{ erroDaPublicacao }}
      </p>
      <section
        v-if="revisao.edita && !faltaDizer"
        class="v8-cartao mt-4"
        aria-label="Publicar"
        data-zon-publicar
      >
        <p
          v-if="!revisao.balanco.aceitas"
          class="m-0"
        >
          {{ revisao.balanco.sem_decisao ? `Nada aceito à espera de publicar. Sem decisão: ${revisao.balanco.sem_decisao}.` : 'Nada à espera de publicar.' }}
        </p>
        <p
          v-for="frase in frases"
          v-else
          :key="frase"
          class="my-1"
        >
          {{ frase }}
        </p>
        <button
          v-if="revisao.balanco.aceitas"
          type="button"
          class="v8-btn v8-btn-primario mt-2"
          data-zon-publicar-botao
          :disabled="publicando"
          @click="publicar"
        >
          Publicar {{ revisao.balanco.aceitas }} {{ revisao.balanco.aceitas === 1 ? 'mudança' : 'mudanças' }} no mapa
        </button>
      </section>
    </template>
    <p
      v-else-if="!revisao && !SEM_REVISAO.includes(situacao)"
      role="status"
    >
      Carregando…
    </p>
    <TrocaDeEscolhas
      v-if="trocaEscolhas"
      :carregar="api.revisao"
      :salvar="api.escolher"
      @pronto="recarregar"
    />
  </div>
</template>

<script setup>
// A revisão de um arquivo da Prefeitura (docs/specs/zoneamento/atualizacao.md, ZON-ATU-010 a 013, 030 a
// 035, 043 e 062): o mapa, a lista das mudanças, a decisão de cada uma e a publicação. O servidor
// confere de novo cada ação.

// 1. Imports
import { computed, nextTick, onMounted, ref, shallowRef, watch } from 'vue'
import Chave from '~@/componentes/Chave.vue'
import Mapa from '~@/componentes/Mapa.vue'
import { ir } from '~@/core/navegacao'
import { apiDoArquivo, mensagemDoErro } from '~@/modules/zoneamento/api'
import EscolhasDoArquivo from '~@/modules/zoneamento/componentes/EscolhasDoArquivo.vue'
import EsperaDaTarefa from '~@/modules/zoneamento/componentes/EsperaDaTarefa.vue'
import FichaDaMudanca from '~@/modules/zoneamento/componentes/FichaDaMudanca.vue'
import ListaDeMudancas from '~@/modules/zoneamento/componentes/ListaDeMudancas.vue'
import TrocaDeEscolhas from '~@/modules/zoneamento/componentes/TrocaDeEscolhas.vue'
import { areasDaRevisao, areasPublicadas, corDoTipo, EM_ESPERA, frasesDoBalanco, PENDENTE, proximaPendente } from '~@/modules/zoneamento/revisao'
import { useModal } from '~@/overlays/useModal'

// 2. Composables
const { confirm } = useModal()

// 3. Props & Emits
const props = defineProps({
  // { situacao, refaz, enderecos }; com `refaz`, a camada e os tipos ainda podem ser trocados
  dados: {
    type: Object,
    required: true
  }
})

// 4. State & Refs
const VISTA_DA_CIDADE = [-51.775, -17.935, -51.67, -17.825]
const A_COMPLETAR = 'a_completar'
// situações sem nada a decidir nem a ver no mapa
const SEM_REVISAO = ['falhou', 'referencia', 'sem_mudancas']
const api = apiDoArquivo(props.dados.enderecos)
const situacao = ref(props.dados.situacao)
const revisao = ref(null)
const desenhos = shallowRef({})
const escolhida = ref('')
const filtro = ref('')
const previa = ref(false)
const semMapa = ref(false)
const falha = ref('')
const publicando = ref(false)
const erroDaPublicacao = ref('')
const painel = ref(null)
let lugarNaLista = 0

// 5. Computed Properties
const esperando = computed(() => EM_ESPERA.includes(situacao.value))
const faltaDizer = computed(() => situacao.value === A_COMPLETAR)
const temOQueMostrar = computed(() => Boolean(revisao.value) && (faltaDizer.value || revisao.value.mudancas.length > 0))
const aberta = computed(() => revisao.value?.mudancas.find(mudanca => String(mudanca.chave) === escolhida.value) || null)
// A prévia só vale com a lista na tela: com uma mudança aberta, é ela que precisa aparecer.
const naPrevia = computed(() => previa.value && !aberta.value && revisao.value.balanco.aceitas > 0)
// sem camada nenhuma escolhida, o próprio formulário da leitura já pergunta
const trocaEscolhas = computed(() =>
  Boolean(props.dados.refaz) && !esperando.value && !(faltaDizer.value && !revisao.value?.camadas.some(camada => camada.usada))
)
const frases = computed(() => frasesDoBalanco(revisao.value.balanco))
const publicadas = computed(() => areasPublicadas(revisao.value.zonas, desenhos.value, revisao.value.tipos))
const areas = computed(() =>
  faltaDizer.value
    ? revisao.value.combinacoes
      .filter(combinacao => combinacao.geometria)
      .map(combinacao => ({
        id: combinacao.combinacao,
        nome: `${combinacao.areas} sem tipo`,
        cor: corDoTipo(revisao.value.tipos, combinacao.tipo),
        geometria: combinacao.geometria
      }))
    : areasDaRevisao(revisao.value.mudancas, revisao.value.decisoes, revisao.value.tipos, { previa: naPrevia.value })
)
const vista = computed(() => VISTA_DA_CIDADE)

// 6. Watchers
watch(() => aberta.value?.chave || null, trocarFicha)

// 7. Events & Lifecycle Hooks
onMounted(async () => {
  if (esperando.value || SEM_REVISAO.includes(situacao.value)) {
    return
  }
  try {
    revisao.value = await api.revisao()
  } catch (erro) {
    falha.value = mensagemDoErro(erro)
    return
  }
  try {
    desenhos.value = (await api.mapa()).zonas
  } catch {
    // sem o mapa de hoje por baixo, a revisão continua
    desenhos.value = {}
  }
})

// 8. Functions
// Ao abrir uma mudança, guarda o lugar na lista; ao fechar, volta a ele, com o foco no item de onde a
// pessoa saiu (ZON-ATU-062). Se o foco estava fora do painel, como no mapa, fica onde está.
async function trocarFicha(atual, anterior) {
  if (!painel.value) {
    return
  }
  const focado = document.activeElement
  const devolveFoco = !focado || focado === document.body || painel.value.contains(focado)
  if (!anterior) {
    lugarNaLista = painel.value.scrollTop
  }
  await nextTick()
  painel.value.scrollTop = atual ? 0 : lugarNaLista
  if (!atual && devolveFoco) {
    const item = painel.value.querySelector(`[data-zon-mudanca="${anterior}"]`)
    if (item) {
      item.focus()
    } else {
      // com a lista filtrada, a mudança decidida pode não estar mais nela
      painel.value.querySelector('[data-zon-filtro]')?.focus({ preventScroll: true })
    }
  }
}

function recarregar() {
  ir(props.dados.enderecos.pagina)
}

// O servidor devolve o andamento depois de cada ação: as decisões, as zonas e o balanço.
function atualizar(resposta) {
  situacao.value = resposta.situacao
  revisao.value = { ...revisao.value, ...resposta }
  return resposta
}

async function decidir(decisao) {
  return atualizar(await api.decidir(decisao))
}

async function decidirGrupo(grupo) {
  return atualizar(await api.decidirGrupo(grupo))
}

async function criarZona(zona) {
  return atualizar(await api.criarZona(zona)).criada
}

// Decidida uma, vai para a próxima sem decisão.
function seguir({ chave, decisao }) {
  if (decisao !== PENDENTE) {
    escolhida.value = String(proximaPendente(revisao.value.mudancas, revisao.value.decisoes, chave) || '')
  }
}

async function publicar() {
  const aceito = await confirm({
    titulo: 'Publicar no mapa',
    mensagem: `${frases.value.join(' ')} O mapa público muda assim que terminar. Você pode desfazer depois.`,
    rotuloOk: 'Publicar'
  })
  if (!aceito) {
    return
  }
  publicando.value = true
  erroDaPublicacao.value = ''
  try {
    atualizar(await api.publicar(revisao.value.retrato))
  } catch (erro) {
    erroDaPublicacao.value = mensagemDoErro(erro)
    // outra pessoa pode ter mudado as decisões: a página passa a mostrar as de agora
    await api.revisao().then(atualizar).catch(() => {})
  } finally {
    publicando.value = false
  }
}
</script>
