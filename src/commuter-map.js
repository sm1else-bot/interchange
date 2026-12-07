import { idfmAttribution } from './city.js';

/** @typedef {import('maplibre-gl').Map} MapLibreMap */
/** @typedef {import('maplibre-gl').FilterSpecification} Filter */
/** @typedef {import('./subway-map.js').Route} Route */
/**
 * @typedef {object} RailNetwork
 * @property {string} id
 * @property {string} name
 * @property {string} label
 * @property {string} original_mode
 */
/**
 * @typedef {object} RailMetadata
 * @property {string} city_id
 * @property {{urban_centre_id: number}} boundary
 * @property {RailNetwork[]} networks
 * @property {Route[]} routes
 */
/**
 * @typedef {object} RailPlace
 * @property {string} id
 * @property {string} name
 * @property {boolean} gateway
 * @property {string[]} networkIds
 * @property {string[]} routeIds
 * @property {string[]} continuation
 * @property {string} interchange
 */

const ROUTES = 'rail-routes';
const PLACES = 'rail-places';
const CASING = 'rail-casing';
const LINES = 'rail-lines';
const SELECTED = 'rail-selected';
const STATIONS = 'rail-stations';
const STATION_LABELS = 'rail-station-labels';
const GATEWAYS = 'rail-gateways';
const ACTIVE = 'rail-active';
export const railMarkers = [STATIONS, GATEWAYS];
export const railLabels = [STATION_LABELS];
const layers = [CASING, LINES, SELECTED, STATIONS, STATION_LABELS, GATEWAYS, ACTIVE];

/** @param {string} cityId */
const directory = (cityId) => `${import.meta.env.BASE_URL}data/${cityId}/commuter-rail/`;

/** @param {string} cityId @param {number} boundaryId @param {AbortSignal} signal */
export async function loadCommuterRail(cityId, boundaryId, signal) {
  const response = await fetch(`${directory(cityId)}metadata.json`, { signal });
  if (!response.ok) throw new Error('Commuter rail data could not be read.');
  /** @type {RailMetadata} */
  const metadata = await response.json();
  if (metadata.city_id !== cityId || metadata.boundary.urban_centre_id !== boundaryId) {
    throw new Error('Commuter rail data does not match the loaded urban centre.');
  }
  return metadata;
}

/** @param {boolean} gateway */
function markerImage(gateway) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 32;
  const draw = canvas.getContext('2d', { willReadFrequently: true });
  if (!draw) throw new Error('Could not create commuter rail symbols.');
  draw.lineJoin = 'round';
  draw.lineWidth = 3;
  draw.strokeStyle = '#18283d';
  if (gateway) {
    draw.fillStyle = '#fae4ae';
    draw.beginPath();
    draw.moveTo(16, 1);
    draw.lineTo(31, 16);
    draw.lineTo(16, 31);
    draw.lineTo(1, 16);
    draw.closePath();
    draw.fill();
    draw.stroke();
    draw.beginPath();
    draw.moveTo(11, 21);
    draw.lineTo(21, 11);
    draw.moveTo(14, 11);
    draw.lineTo(21, 11);
    draw.lineTo(21, 18);
    draw.stroke();
  } else {
    draw.fillStyle = '#cbe8ff';
    draw.fillRect(4, 4, 24, 24);
    draw.strokeRect(4, 4, 24, 24);
  }
  return draw.getImageData(0, 0, 32, 32);
}

/** @type {import('maplibre-gl').SymbolLayerSpecification['layout']} */
export const gatewayLayout = {
  'icon-image': 'rail-gateway-arrow', 'icon-allow-overlap': true, 'icon-ignore-placement': true,
  'icon-size': ['interpolate', ['linear'], ['zoom'], 7.5, 0.69, 13, 1, 16, 1.18],
};

/** @param {MapLibreMap} map */
export function addGatewayIcon(map) {
  if (!map.hasImage('rail-gateway-arrow')) map.addImage('rail-gateway-arrow', markerImage(true), { pixelRatio: 2 });
}

/** @param {MapLibreMap} map @param {string} cityId @param {string | undefined} before */
export function addRailLayers(map, cityId, before) {
  const path = directory(cityId);
  map.addImage('rail-station-square', markerImage(false), { pixelRatio: 2 });
  addGatewayIcon(map);
  map.addSource(ROUTES, {
    type: 'geojson', data: `${path}routes.geojson`, maxzoom: 15, tolerance: 0.22,
    promoteId: 'route_id',
    attribution: cityId === 'paris' ? idfmAttribution : '<a href="https://www.mta.info/developers" target="_blank" rel="noreferrer">MTA</a> · <a href="https://www.njtransit.com/">NJ Transit</a> · <a href="https://www.panynj.gov/path/">PATH</a>',
  });
  map.addSource(PLACES, {
    type: 'geojson', data: `${path}places.geojson`, maxzoom: 15, promoteId: 'marker_id',
  });
  map.addLayer({
    id: CASING, type: 'line', source: ROUTES,
    paint: {
      'line-color': '#142033',
      'line-width': ['interpolate', ['linear'], ['zoom'], 8, 3.15, 13, 5, 16, 7],
    },
  }, before);
  map.addLayer({
    id: LINES, type: 'line', source: ROUTES,
    paint: {
      'line-color': ['get', 'color'], 'line-dasharray': [2.8, 1.25],
      'line-width': ['interpolate', ['linear'], ['zoom'], 8, 1.8, 13, 3.1, 16, 4.9],
    },
  }, before);
  map.addLayer({
    id: SELECTED, type: 'line', source: ROUTES, filter: ['==', ['get', 'route_id'], ''],
    paint: {
      'line-color': ['get', 'color'], 'line-dasharray': [3, 1.05],
      'line-width': ['interpolate', ['linear'], ['zoom'], 8, 3.5, 13, 5.25, 16, 7.75],
    },
  }, before);
  map.addLayer({
    id: STATIONS, type: 'symbol', source: PLACES, minzoom: 9.7, filter: ['==', ['get', 'kind'], 'station'],
    layout: {
      'icon-image': 'rail-station-square', 'icon-allow-overlap': true, 'icon-ignore-placement': true,
      'icon-size': ['interpolate', ['linear'], ['zoom'], 9.7, 0.44, 13, 0.76, 16, 0.95],
    },
  });
  map.addLayer({
    id: STATION_LABELS, type: 'symbol', source: PLACES, minzoom: 12.5, filter: ['==', ['get', 'kind'], 'station'],
    layout: {
      'text-field': ['get', 'name'], 'text-font': ['Noto Sans Bold'],
      'text-size': ['interpolate', ['linear'], ['zoom'], 12.5, 10, 16, 13],
      'text-variable-anchor': ['top', 'bottom', 'right', 'left'], 'text-radial-offset': 0.65,
      'text-max-width': 17, 'text-padding': 3,
    },
    paint: { 'text-color': '#cbe8ff', 'text-halo-color': '#111826', 'text-halo-width': 1.4 },
  });
  map.addLayer({
    id: GATEWAYS, type: 'symbol', source: PLACES, minzoom: 7.5, filter: ['==', ['get', 'kind'], 'gateway'],
    layout: gatewayLayout,
  });
  map.addLayer({
    id: ACTIVE, type: 'circle', source: PLACES, filter: ['==', ['id'], ''],
    paint: {
      'circle-color': '#00000000', 'circle-stroke-color': '#e4eeff',
      'circle-radius': 11, 'circle-stroke-width': 1.8,
    },
  });
}

/** @param {MapLibreMap} map @param {boolean} visible @param {string[]} networks @param {string} route */
export function updateRailLayers(map, visible, networks, route, detail = { stations: true, gateways: true, labels: true }) {
  for (const id of layers) {
    const enabled = id === STATIONS ? detail.stations : id === GATEWAYS ? detail.gateways : id === STATION_LABELS ? detail.labels : true;
    map.setLayoutProperty(id, 'visibility', visible && enabled ? 'visible' : 'none');
  }
  /** @type {Filter} */
  const networkFilter = ['in', ['get', 'network_id'], ['literal', networks]];
  for (const id of [CASING, LINES]) map.setFilter(id, networkFilter);
  map.setFilter(SELECTED, ['all', networkFilter, ['==', ['get', 'route_id'], route]]);

  /** @type {import('maplibre-gl').ExpressionSpecification} */
  const byMode = ['any', ...networks.map(
    (network) => /** @type {import('maplibre-gl').ExpressionSpecification} */ (['in', network, ['get', 'network_ids']]),
  )];
  for (const [id, kind] of /** @type {const} */ ([[STATIONS, 'station'], [STATION_LABELS, 'station'], [GATEWAYS, 'gateway']])) {
    /** @type {import('maplibre-gl').ExpressionSpecification} */
    const byKind = ['==', ['get', 'kind'], kind];
    map.setFilter(id, route ? ['all', byKind, byMode, ['in', route, ['get', 'route_ids']]] : ['all', byKind, byMode]);
  }
}

/** @param {MapLibreMap} map @param {string} route @param {number} opacity */
export function paintRailEmphasis(map, route, opacity) {
  map.setPaintProperty(LINES, 'line-opacity', (route ? 0.3 : 1) * opacity);
  map.setPaintProperty(CASING, 'line-opacity', (route ? 0.42 : 1) * opacity);
  map.setPaintProperty(SELECTED, 'line-opacity', opacity);
  map.setPaintProperty(STATIONS, 'icon-opacity', opacity);
  map.setPaintProperty(GATEWAYS, 'icon-opacity', opacity);
  map.setPaintProperty(STATION_LABELS, 'text-opacity', opacity);
  map.setPaintProperty(ACTIVE, 'circle-stroke-opacity', opacity);
}

/** @param {MapLibreMap} map @param {RailPlace | undefined} place */
export function updateRailSelection(map, place) {
  map.setFilter(ACTIVE, ['==', ['id'], place?.id ?? '']);
}

/** @param {unknown} value @returns {string[]} */
function list(value) {
  const data = typeof value === 'string' ? JSON.parse(value) : value;
  return Array.isArray(data) ? data : [];
}

/** @param {import('maplibre-gl').MapGeoJSONFeature} feature @returns {RailPlace} */
export function readRailPlace({ properties }) {
  return {
    id: properties.marker_id, name: properties.name, gateway: properties.kind === 'gateway',
    networkIds: list(properties.network_ids), routeIds: list(properties.route_ids),
    continuation: list(properties.continuation), interchange: properties.interchange ?? '',
  };
}
