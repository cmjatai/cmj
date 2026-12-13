// Motor do mapa do v8 (docs/specs/v8/componentes.md, V8-CMP-070): a única peça que importa a MapLibre,
// o leitor de PMTiles e o estilo do Protomaps. Os testes a trocam por um dublê.
import { layers, namedFlavor } from '@protomaps/basemaps'
import { addProtocol, AttributionControl, LngLat, Map as MapaGL, NavigationControl, Popup, setWorkerUrl } from 'maplibre-gl'
import enderecoDoApoio from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { PMTiles, Protocol } from 'pmtiles'
import { prender } from '~@/componentes/mapas/geometria'
import './motor.css'

// Sem arquivo de letras no estilo, a biblioteca desenha os nomes com a fonte da página. O peso e o
// estilo saem do primeiro nome da lista; a família que existe é a segunda.
const LETRAS = { regular: 'Archivo', bold: 'Archivo Medium,Archivo', italic: 'Archivo Italic,Archivo' }

const APROXIMACAO = { menor: 8, maior: 18.5 }

const TEXTOS = {
  'AttributionControl.ToggleAttribution': 'Mostrar ou esconder o crédito',
  'CooperativeGesturesHandler.WindowsHelpText': 'Para aproximar, use Ctrl e a roda do mouse',
  'CooperativeGesturesHandler.MacHelpText': 'Para aproximar, use ⌘ e a roda do mouse',
  'CooperativeGesturesHandler.MobileHelpText': 'Use dois dedos para mover o mapa',
  'Map.Title': 'Mapa',
  'NavigationControl.ZoomIn': 'Aproximar',
  'NavigationControl.ZoomOut': 'Afastar',
  'Popup.Close': 'Fechar'
}

let recortes = null

function preparar() {
  if (recortes) {
    return
  }
  recortes = new Protocol()
  setWorkerUrl(new URL(enderecoDoApoio, import.meta.url).href)
  addProtocol('pmtiles', recortes.tile)
}

// Abre o recorte e devolve a área que ele cobre: [oeste, sul, leste, norte].
export async function abrirFundo(endereco) {
  preparar()
  if (!recortes.get(endereco)) {
    recortes.add(new PMTiles(endereco))
  }
  const { minLon, minLat, maxLon, maxLat } = await recortes.get(endereco).getHeader()
  return [minLon, minLat, maxLon, maxLat]
}

// As ruas e áreas com as cores do Protomaps, e os nomes com as do tema: `nomes` é { forte, suave, halo }.
export function camadasDoFundo(escuro, { forte, suave, halo }) {
  const nomes = {
    city_label: forte,
    city_label_halo: halo,
    subplace_label: suave,
    subplace_label_halo: halo,
    roads_label_major: suave,
    roads_label_major_halo: halo,
    roads_label_minor: suave,
    roads_label_minor_halo: halo
  }
  return layers('fundo', { ...namedFlavor(escuro ? 'dark' : 'light'), ...nomes, ...LETRAS }, { lang: 'pt' })
}

// Cria o mapa no elemento. Sem suporte gráfico no navegador, a biblioteca lança erro.
export function iniciar(elemento, { estilo, limites, vista, folga, embutido, credito }) {
  const mapa = new MapaGL({
    container: elemento,
    style: estilo,
    bounds: vista,
    fitBoundsOptions: { padding: folga },
    // O centro não sai do recorte. A borda pode sair: com o painel por cima de metade da tela, é o que
    // deixa a cidade aparecer na outra metade.
    transformConstrain: (centro, zoom) => ({
      center: new LngLat(...prender([centro.lng, centro.lat], limites)),
      zoom: Math.min(Math.max(zoom, APROXIMACAO.menor), APROXIMACAO.maior)
    }),
    attributionControl: false,
    dragRotate: false,
    pitchWithRotate: false,
    touchPitch: false,
    cooperativeGestures: embutido,
    locale: TEXTOS
  })
  mapa.touchZoomRotate.disableRotation()
  mapa.keyboard.disableRotation()
  mapa.addControl(new AttributionControl({ compact: false, customAttribution: credito }), 'bottom-right')
  mapa.addControl(new NavigationControl({ showCompass: false }), 'top-right')
  return mapa
}

// O nome da área sob o ponteiro: texto puro, nunca HTML.
export function rotuloFlutuante() {
  return new Popup({ closeButton: false, closeOnClick: false, className: 'v8-mapa-rotulo', offset: 12, maxWidth: '18rem' })
}
