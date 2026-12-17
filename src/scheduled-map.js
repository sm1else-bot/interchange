import { addGatewayIcon, gatewayLayout } from './commuter-map.js';
import { scheduledStyle } from './scheduled-modes.js';

/** @typedef {import('./scheduled-modes.js').ScheduledMode} ScheduledMode */

/** @typedef {import('maplibre-gl').Map} MapLibreMap */
/** @typedef {import('maplibre-gl').FilterSpecification} Filter */
/** @typedef {{id: string, number: string, name: string, operator: string, gtfs_id: string | null, source_id?: string, description: string, color: string | null,
 * stops: number, gateways: number, patterns: number, geometry: 'mapped' | 'unmapped', details_file: string}} Route */
/** @typedef {{city_id: string, boundary_id: number, routes: Route[], coverage?: import('./scheduled-modes.js').Coverage}} Catalog */
/** @typedef {{name: string, routeIds: string[], gateway: boolean}} Place */
/** @typedef {{name: string, inside: boolean, source_stop_id: string}} PatternStop */
/** @typedef {{source: string, shape_id: string | null, direction_id: string | null, headsign: string,
 * trips: number | null, geometry: 'mapped' | 'unmapped' | 'missing', max_stop_offset_m?: number, stops: [number, number][]}} ServicePattern */
/** @typedef {{routes: Record<string, ServicePattern[]>, stops: PatternStop[]}} RouteDetails */

/** @param {ScheduledMode} mode */
export function scheduledLayers(mode) {
  return {
    routes: `${mode}-routes`, lines: `${mode}-lines`, focus: `${mode}-selected`,
    casing: `${mode}-selected-casing`, stops: `${mode}-stops`, labels: `${mode}-stop-labels`,
    gatewayPlaces: `${mode}-gateway-places`, gateways: `${mode}-gateways`,
  };
}

/** @param {string} id @param {ScheduledMode} mode */
function directory(id, mode) {
  return `${import.meta.env.BASE_URL}data/${id}/${mode}/`;
}

/** @param {string} cityId @param {number} boundaryId @param {ScheduledMode} mode @param {AbortSignal} signal */
export async function loadCatalog(cityId, boundaryId, mode, signal) {
  const response = await fetch(`${directory(cityId, mode)}catalog.json`, { signal });
  if (!response.ok) throw new Error('Route catalog is unavailable.');
  /** @type {Catalog} */
  const data = await response.json();
  if (data.city_id !== cityId || data.boundary_id !== boundaryId || !Array.isArray(data.routes) || (mode !== 'bus' && !data.coverage)) {
    throw new Error('Routes do not match the loaded urban centre.');
  }
  return data;
}

/** @param {string} cityId @param {Route} route @param {ScheduledMode} mode @param {AbortSignal} signal @returns {Promise<RouteDetails>} */
export async function loadRouteDetails(cityId, route, mode, signal) {
  const response = await fetch(`${directory(cityId, mode)}details/${route.details_file}`, { signal });
  if (!response.ok) throw new Error('Service patterns are unavailable.');
  const data = await response.json();
  if (!Array.isArray(data.routes?.[route.id]) || !Array.isArray(data.stops)) throw new Error('Service patterns are invalid.');
  return data;
}

/** @param {Route} route @param {ScheduledMode} mode */
export function scheduledBullet(route, mode) {
  const source = route.color?.toUpperCase();
  const color = source && !['#000000', '#FFFFFF'].includes(source) ? source : scheduledStyle[mode].bullet;
  const value = Number.parseInt(color.slice(1), 16);
  const brightness = ((value >> 16) * 299 + ((value >> 8) & 255) * 587 + (value & 255) * 114) / 1000;
  return {
    bullet: route.number.split(/\s/)[0].slice(0, 6), color,
    text_color: brightness >= 140 ? '#172431' : '#FFFFFF', express_bullet: false,
  };
}

/** @param {MapLibreMap} map @param {string} cityId @param {ScheduledMode} mode */
export function addScheduledLayers(map, cityId, mode) {
  const { routes, lines, focus, casing, stops, labels, gatewayPlaces, gateways } = scheduledLayers(mode);
  const style = scheduledStyle[mode];
  const baseColor = style.color;
  const dash = mode === 'ferry' ? { 'line-dasharray': [3, 1.5] } : {};
  const path = directory(cityId, mode);
  addGatewayIcon(map);
  const below = map.getStyle().layers.find((layer) =>
    ['rail-casing', 'subway-casing'].includes(layer.id) || layer.type === 'symbol' && layer.id.startsWith('place_'))?.id;
  const credits = mode === 'bus' && cityId === 'chennai' ? 'Reclaim Chennai · OpenStreetMap bus geometry' : `${scheduledStyle[mode].routes} sources`;
  const notice = mode === 'bus' && cityId === 'chennai' ? 'ATTRIBUTION.txt' : 'analysis.json';
  const attribution = `<a href="${path}${notice}" target="_blank" rel="noreferrer">${credits}</a>`;
  map.addSource(routes, { type: 'geojson', data: `${path}routes.geojson`, maxzoom: 14, tolerance: 1, attribution });
  map.addSource(stops, { type: 'geojson', data: `${path}stops.geojson`, promoteId: 'stop_id', maxzoom: 15 });
  map.addSource(gatewayPlaces, { type: 'geojson', data: `${path}gateways.geojson`, promoteId: 'stop_id', maxzoom: 15 });
  map.addLayer({
    id: lines, source: routes, type: 'line', minzoom: 7.5,
    layout: { 'line-join': 'round', 'visibility': 'none' },
    paint: { ...dash, 'line-color': baseColor, 'line-opacity': 0.45,
      'line-width': ['interpolate', ['linear'], ['zoom'], 8, 0.65, 11, 1, 14, 1.65, 18, 2.65] },
  }, below);
  for (const [id, color, width] of /** @type {const} */ ([[casing, '#f6e8d8', 4.6], [focus, baseColor, 2.7]])) {
    map.addLayer({
      id, source: routes, type: 'line', minzoom: 7.5,
      filter: ['==', ['get', 'route_id'], ''],
      layout: { 'line-join': 'round', 'line-cap': 'round', 'visibility': 'none' },
      paint: { ...(id === focus ? dash : {}), 'line-color': color, 'line-width': ['interpolate', ['linear'], ['zoom'], 8, width * 0.65, 14, width, 18, width * 1.35], 'line-opacity': 0.95 },
    }, below);
  }
  map.addLayer({
    id: stops, source: stops, type: 'circle', minzoom: style.markerZoom,
    layout: { visibility: 'none' },
    paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], style.markerZoom, 2, 16, 3.4, 19, 4.5],
      'circle-color': style.stop, 'circle-stroke-color': '#3b3028', 'circle-stroke-width': 1.1 },
  });
  map.addLayer({
    id: gateways, source: gatewayPlaces, type: 'symbol', minzoom: 7.5,
    layout: { ...gatewayLayout, 'icon-allow-overlap': false, 'icon-ignore-placement': false, visibility: 'none' },
  });
  map.addLayer({
    id: labels, source: stops, type: 'symbol', minzoom: 15.5,
    layout: {
      'visibility': 'none', 'text-field': ['get', 'name'], 'text-font': ['Noto Sans Bold'],
      'text-size': ['interpolate', ['linear'], ['zoom'], 14, 9.5, 18, 12],
      'text-variable-anchor': ['top', 'bottom', 'right', 'left'], 'text-radial-offset': 0.6,
      'text-max-width': 16, 'text-padding': 4,
    },
    paint: { 'text-color': style.label, 'text-halo-color': '#171c26', 'text-halo-width': 1.4 },
  });
}

/** @param {MapLibreMap} map @param {ScheduledMode} mode @param {boolean} visible @param {{stops: boolean, labels: boolean, gateways: boolean}} detail @param {Route | undefined} selected */
export function updateScheduledLayers(map, mode, visible, detail, selected) {
  const { lines, focus, casing, stops, labels, gateways } = scheduledLayers(mode);
  const baseColor = scheduledStyle[mode].color;
  const filter = /** @type {Filter} */ (['==', ['get', 'route_id'], selected?.id ?? '']);
  for (const layer of [lines, focus, casing]) {
    map.setLayoutProperty(layer, 'visibility', visible ? 'visible' : 'none');
  }
  for (const layer of [focus, casing]) map.setFilter(layer, filter);
  map.setPaintProperty(lines, 'line-opacity', selected ? 0.13 : 0.45);
  map.setPaintProperty(focus, 'line-color', selected && selected.color ? scheduledBullet(selected, mode).color : baseColor);
  map.setLayoutProperty(stops, 'visibility', visible && detail.stops ? 'visible' : 'none');
  map.setLayoutProperty(labels, 'visibility', visible && detail.stops && detail.labels ? 'visible' : 'none');
  map.setLayoutProperty(gateways, 'visibility', visible && detail.gateways ? 'visible' : 'none');
  map.setLayerZoomRange(labels, mode === 'bus' ? (selected ? 14 : 15.5) : (selected ? 11 : 13), 24);
  const serves = /** @type {Filter | undefined} */ (selected
    ? ['in', JSON.stringify(selected.id), ['string', ['get', 'route_ids'], '']]
    : undefined);
  for (const layer of [stops, labels, gateways]) map.setFilter(layer, serves);
}

/** @param {import('maplibre-gl').MapGeoJSONFeature} hit @returns {Place} */
export function readPlace(hit) {
  const { name, route_ids: routeIds } = hit.properties;
  return { name, gateway: hit.properties.kind === 'gateway', routeIds: typeof routeIds === 'string' ? JSON.parse(routeIds) : routeIds };
}
