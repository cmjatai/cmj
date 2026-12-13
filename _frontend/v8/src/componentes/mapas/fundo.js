// O mapa de fundo (docs/specs/v8/componentes.md, V8-CMP-071): um recorte do OpenStreetMap num arquivo
// só, servido pelo portal. Trocar o recorte é trocar o arquivo em `src/assets/mapas/` e o nome aqui: a
// data sai do nome, e a área coberta, do próprio arquivo.
export const FUNDO = {
  arquivo: 'mapas/jatai-20261211.pmtiles',
  // os símbolos do estilo do Protomaps (protomaps/basemaps-assets, licença MIT), no claro e no escuro
  simbolos: { claro: 'mapas/simbolos/light', escuro: 'mapas/simbolos/dark' }
}

// Endereço absoluto de um arquivo de `assets/`. Parte do endereço do próprio módulo: no
// desenvolvimento ele vem do Vite, que entrega o arquivo em pedaços, e o Django não.
export function enderecoDoArquivo(caminho, modulo = import.meta.url, base = import.meta.env.BASE_URL) {
  return new URL(`${base}${caminho}`, modulo).href
}

// O crédito exigido pelo OpenStreetMap, com a data dos dados. Texto fixo, sem nada de fora.
export function creditoDoFundo(arquivo = FUNDO.arquivo) {
  const [, ano, mes, dia] = arquivo.match(/-(\d{4})(\d{2})(\d{2})\.pmtiles$/)
  return `<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap</a>, dados de ${dia}/${mes}/${ano}`
}
