import { addGatewayIcon, gatewayLayout } from './commuter-map.js';

/** @typedef {import('maplibre-gl').Map} MapLibreMap */
/** @typedef {import('maplibre-gl').FilterSpecification} Filter */
/** @typedef {{id: string, number: string, name: string, operator: string, gtfs_id: string, description: string, color: string | null,
 * stops: number, gateways: number, patterns: number, geometry: 'mapped' | 'unmapped', details_file: string}} BusRoute */
/** @typedef {{city_id: string, boundary_id: number, routes: BusRoute[]}} BusCatalog */
/** @typedef {{name: string, routeIds: string[], gateway: boolean}} BusPlace */
/** @typedef {{name: string, inside: boolean, source_stop_id: string}} PatternStop */
/** @typedef {{source: string, shape_id: string | null, direction_id: string | null, headsign: string,
 * trips: number, geometry: 'mapped' | 'unmapped' | 'missing', max_stop_offset_m?: number, stops: [number, number][]}} BusPattern */
/** @typedef {{routes: Record<string, BusPattern[]>, stops: PatternStop[]}} BusDetails */

export const busStops = 'bus-stops';
export const busLabels = 'bus-stop-labels';
export const busGatewayPlaces = 'bus-gateway-places';
export const busGateways = 'bus-gateways';
const routes = 'bus-routes';
const lines = 'bus-lines';
const focus = 'bus-selected';
const casing = 'bus-selected-casing';
const baseColor = '#c29169';

/** @param {string} id */
function directory(id) {
  return `${import.meta.env.BASE_URL}data/${id}/bus/`;
}

/** @param {string} cityId @param {number} boundaryId @param {AbortSignal} signal */
export async function loadBusCatalog(cityId, boundaryId, signal) {
  const response = await fetch(`${directory(cityId)}catalog.json`, { signal });
  if (!response.ok) throw new Error('Bus route catalog is unavailable.');
  /** @type {BusCatalog} */
  const data = await response.json();
  if (data.city_id !== cityId || data.boundary_id !== boundaryId || !data.routes.length) {
    throw new Error('Bus routes do not match the loaded urban centre.');
  }
  return data;
}

/** @param {string} cityId @param {BusRoute} route @param {AbortSignal} signal @returns {Promise<BusDetails>} */
export async function loadBusDetails(cityId, route, signal) {
  const response = await fetch(`${directory(cityId)}details/${route.details_file}`, { signal });
  if (!response.ok) throw new Error('Bus service patterns are unavailable.');
  const data = await response.json();
  if (!Array.isArray(data.routes?.[route.id]) || !Array.isArray(data.stops)) throw new Error('Bus service patterns are invalid.');
  return data;
}

/** @param {BusRoute} route */
export function busBullet(route) {
  const source = route.color?.toUpperCase();
  const color = source && !['#000000', '#FFFFFF'].includes(source) ? source : '#946341';
  const value = Number.parseInt(color.slice(1), 16);
  const brightness = ((value >> 16) * 299 + ((value >> 8) & 255) * 587 + (value & 255) * 114) / 1000;
  return {
    bullet: route.number.split(/\s/)[0].slice(0, 6), color,
    text_color: brightness >= 140 ? '#172431' : '#FFFFFF', express_bullet: false,
  };
}

/** @param {MapLibreMap} map @param {string} cityId */
export function addBusLayers(map, cityId) {
  const path = directory(cityId);
  addGatewayIcon(map);
  const below = map.getStyle().layers.find((layer) =>
    ['rail-casing', 'subway-casing'].includes(layer.id) || layer.type === 'symbol' && layer.id.startsWith('place_'))?.id;
  const credits = cityId === 'chennai' ? 'Reclaim Chennai · OpenStreetMap bus geometry' : 'Bus sources';
  const notice = cityId === 'chennai' ? 'ATTRIBUTION.txt' : 'analysis.json';
  const attribution = `<a href="${path}${notice}" target="_blank" rel="noreferrer">${credits}</a>`;
  map.addSource(routes, { type: 'geojson', data: `${path}routes.geojson`, maxzoom: 14, tolerance: 1, attribution });
  map.addSource(busStops, { type: 'geojson', data: `${path}stops.geojson`, promoteId: 'stop_id', maxzoom: 15 });
  map.addSource(busGatewayPlaces, { type: 'geojson', data: `${path}gateways.geojson`, promoteId: 'stop_id', maxzoom: 15 });
  map.addLayer({
    id: lines, source: routes, type: 'line', minzoom: 7.5,
    layout: { 'line-join': 'round', 'visibility': 'none' },
    paint: { 'line-color': baseColor, 'line-opacity': 0.45,
      'line-width': ['interpolate', ['linear'], ['zoom'], 8, 0.65, 11, 1, 14, 1.65, 18, 2.65] },
  }, below);
  for (const [id, color, width] of /** @type {const} */ ([[casing, '#f6e8d8', 4.6], [focus, baseColor, 2.7]])) {
    map.addLayer({
      id, source: routes, type: 'line', minzoom: 7.5,
      filter: ['==', ['get', 'route_id'], ''],
      layout: { 'line-join': 'round', 'line-cap': 'round', 'visibility': 'none' },
      paint: { 'line-color': color, 'line-width': ['interpolate', ['linear'], ['zoom'], 8, width * 0.65, 14, width, 18, width * 1.35], 'line-opacity': 0.95 },
    }, below);
  }
  map.addLayer({
    id: busStops, source: busStops, type: 'circle', minzoom: 13,
    layout: { visibility: 'none' },
    paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 13, 2, 16, 3.4, 19, 4.5],
      'circle-color': '#f6d0a6', 'circle-stroke-color': '#3b3028', 'circle-stroke-width': 1.1 },
  });
  map.addLayer({
    id: busGateways, source: busGatewayPlaces, type: 'symbol', minzoom: 7.5,
    layout: { ...gatewayLayout, 'icon-allow-overlap': false, 'icon-ignore-placement': false, visibility: 'none' },
  });
  map.addLayer({
    id: busLabels, source: busStops, type: 'symbol', minzoom: 15.5,
    layout: {
      'visibility': 'none', 'text-field': ['get', 'name'], 'text-font': ['Noto Sans Bold'],
      'text-size': ['interpolate', ['linear'], ['zoom'], 14, 9.5, 18, 12],
      'text-variable-anchor': ['top', 'bottom', 'right', 'left'], 'text-radial-offset': 0.6,
      'text-max-width': 16, 'text-padding': 4,
    },
    paint: { 'text-color': '#f4d6bb', 'text-halo-color': '#171c26', 'text-halo-width': 1.4 },
  });
}

/** @param {MapLibreMap} map @param {boolean} visible @param {{stops: boolean, labels: boolean, gateways: boolean}} detail @param {BusRoute | undefined} selected */
export function updateBusLayers(map, visible, detail, selected) {
  const filter = /** @type {Filter} */ (['==', ['get', 'route_id'], selected?.id ?? '']);
  for (const layer of [lines, focus, casing]) {
    map.setLayoutProperty(layer, 'visibility', visible ? 'visible' : 'none');
  }
  for (const layer of [focus, casing]) map.setFilter(layer, filter);
  map.setPaintProperty(lines, 'line-opacity', selected ? 0.13 : 0.45);
  map.setPaintProperty(focus, 'line-color', selected && selected.color ? busBullet(selected).color : baseColor);
  map.setLayoutProperty(busStops, 'visibility', visible && detail.stops ? 'visible' : 'none');
  map.setLayoutProperty(busLabels, 'visibility', visible && detail.stops && detail.labels ? 'visible' : 'none');
  map.setLayoutProperty(busGateways, 'visibility', visible && detail.gateways ? 'visible' : 'none');
  map.setLayerZoomRange(busLabels, selected ? 14 : 15.5, 24);
  const serves = /** @type {Filter | undefined} */ (selected
    ? ['in', JSON.stringify(selected.id), ['string', ['get', 'route_ids'], '']]
    : undefined);
  for (const layer of [busStops, busLabels, busGateways]) map.setFilter(layer, serves);
}

/** @param {import('maplibre-gl').MapGeoJSONFeature} hit @returns {BusPlace} */
export function readBusPlace(hit) {
  const { name, route_ids: routeIds } = hit.properties;
  return { name, gateway: hit.source === busGatewayPlaces, routeIds: typeof routeIds === 'string' ? JSON.parse(routeIds) : routeIds };
}
