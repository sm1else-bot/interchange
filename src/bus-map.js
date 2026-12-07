/** @typedef {import('maplibre-gl').Map} MapLibreMap */
/** @typedef {import('maplibre-gl').FilterSpecification} Filter */
/** @typedef {{id: string, number: string, name: string, operator: string, color: string | null, stops: number}} BusRoute */
/** @typedef {{city_id: string, boundary_id: number, routes: BusRoute[]}} BusCatalog */
/** @typedef {{name: string, routeIds: string[]}} BusStop */

export const busStops = 'bus-stops';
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

/** @param {MapLibreMap} map @param {string} cityId */
export function addBusLayers(map, cityId) {
  const path = directory(cityId);
  const below = map.getStyle().layers.find((layer) =>
    ['rail-casing', 'subway-casing'].includes(layer.id) || layer.type === 'symbol' && layer.id.startsWith('place_'))?.id;
  const credits = cityId === 'chennai' ? 'Reclaim Chennai · OpenStreetMap bus geometry' : 'Bus sources';
  const notice = cityId === 'chennai' ? 'ATTRIBUTION.txt' : 'analysis.json';
  const attribution = `<a href="${path}${notice}" target="_blank" rel="noreferrer">${credits}</a>`;
  map.addSource(routes, { type: 'geojson', data: `${path}routes.geojson`, maxzoom: 14, tolerance: 1, attribution });
  map.addSource(busStops, { type: 'geojson', data: `${path}stops.geojson`, promoteId: 'stop_id', maxzoom: 15 });
  map.addLayer({
    id: lines, source: routes, type: 'line', minzoom: 8,
    layout: { 'line-join': 'round', 'visibility': 'none' },
    paint: { 'line-color': baseColor, 'line-opacity': 0.45,
      'line-width': ['interpolate', ['linear'], ['zoom'], 8, 0.75, 13, 1.35, 17, 2.5] },
  }, below);
  for (const [id, color, width] of /** @type {const} */ ([[casing, '#f6e8d8', 4.6], [focus, baseColor, 2.7]])) {
    map.addLayer({
      id, source: routes, type: 'line', minzoom: 8,
      filter: ['==', ['get', 'route_id'], ''],
      layout: { 'line-join': 'round', 'line-cap': 'round', 'visibility': 'none' },
      paint: { 'line-color': color, 'line-width': width, 'line-opacity': 0.95 },
    }, below);
  }
  map.addLayer({
    id: busStops, source: busStops, type: 'circle', minzoom: 13,
    layout: { visibility: 'none' },
    paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 13, 2, 16, 3.4, 19, 4.5],
      'circle-color': '#f6d0a6', 'circle-stroke-color': '#3b3028', 'circle-stroke-width': 1.1 },
  });
}

/** @param {MapLibreMap} map @param {boolean} visible @param {boolean} stopsVisible @param {BusRoute | undefined} selected */
export function updateBusLayers(map, visible, stopsVisible, selected) {
  const filter = /** @type {Filter} */ (['==', ['get', 'route_id'], selected?.id ?? '']);
  for (const layer of [lines, focus, casing]) {
    map.setLayoutProperty(layer, 'visibility', visible ? 'visible' : 'none');
  }
  for (const layer of [focus, casing]) map.setFilter(layer, filter);
  map.setPaintProperty(lines, 'line-opacity', selected ? 0.13 : 0.45);
  const color = selected?.color?.toUpperCase();
  map.setPaintProperty(focus, 'line-color', color && !['#000000', '#FFFFFF'].includes(color) ? color : baseColor);
  map.setLayoutProperty(busStops, 'visibility', visible && stopsVisible ? 'visible' : 'none');
  map.setFilter(busStops, selected ? ['in', JSON.stringify(selected.id), ['string', ['get', 'route_ids'], '']] : undefined);
}

/** @param {import('maplibre-gl').MapGeoJSONFeature} hit @returns {BusStop} */
export function readBusStop(hit) {
  const { name, route_ids: routeIds } = hit.properties;
  return { name, routeIds: typeof routeIds === 'string' ? JSON.parse(routeIds) : routeIds };
}
