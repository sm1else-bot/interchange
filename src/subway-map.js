/** @typedef {import('maplibre-gl').Map} MapLibreMap */
/** @typedef {import('maplibre-gl').FilterSpecification} Filter */
/**
 * @typedef {object} Route
 * @property {string} id
 * @property {string} gtfs_id
 * @property {string} network_id
 * @property {string} name
 * @property {string} short_name
 * @property {string} bullet
 * @property {boolean} express_bullet
 * @property {string} color
 * @property {string} text_color
 */
/**
 * @typedef {object} SubwayMetadata
 * @property {string} city_id
 * @property {{urban_centre_id: number}} boundary
 * @property {{id: string, name: string, mode: string}[]} networks
 * @property {Route[]} routes
 */
/**
 * @typedef {object} StationHit
 * @property {string} name
 * @property {string} complex_id
 * @property {string | undefined} station_id
 * @property {string[]} route_ids
 * @property {string} network_id
 * @property {string} kind
 */

const ROUTES = 'subway-routes';
const STATIONS = 'subway-stations';
const CASING = 'subway-casing';
const LINES = 'subway-lines';
const SELECTED_CASING = 'subway-selected-casing';
const SELECTED = 'subway-selected';
const DOTS = 'subway-complexes';
const PLATFORMS = 'subway-constituent-stations';
const LABELS = 'subway-station-labels';
const ACTIVE_STATION = 'subway-active-station';
const TRAIN_LAYERS = [CASING, LINES, SELECTED_CASING, SELECTED, DOTS, PLATFORMS, LABELS, ACTIVE_STATION];

/** @type {import('maplibre-gl').ExpressionSpecification} */
const lane = ['get', 'lane'];
/** @type {import('maplibre-gl').ExpressionSpecification} */
const offset = ['interpolate', ['linear'], ['zoom'], 8, ['*', ['number', lane], 1.65],
  12, ['*', ['number', lane], 2.9], 16, ['*', ['number', lane], 5.2]];
/** @type {import('maplibre-gl').ExpressionSpecification} */
const edgeColor = ['match', ['get', 'network_id'], 'staten-island-railway', '#a5b5dc', '#121a27'];

/** @param {string} cityId */
function directory(cityId) {
  return `${import.meta.env.BASE_URL}data/${cityId}/subway/`;
}

/** @param {string} cityId @param {number} boundaryId @param {AbortSignal} signal */
export async function loadSubway(cityId, boundaryId, signal) {
  const response = await fetch(`${directory(cityId)}metadata.json`, { signal });
  if (!response.ok) throw new Error('Subway metadata could not be read.');
  /** @type {SubwayMetadata} */
  const data = await response.json();
  if (data.city_id !== cityId || data.boundary.urban_centre_id !== boundaryId || !data.routes.length) {
    throw new Error('Subway data does not match the loaded urban centre.');
  }
  return data;
}

/** @param {string} routeId @returns {Filter} */
function routeFilter(routeId) {
  return ['==', ['get', 'route_id'], routeId];
}

/** @param {string} kind @param {string} routeId @returns {Filter} */
function stationFilter(kind, routeId) {
  /** @type {import('maplibre-gl').ExpressionSpecification} */
  const isKind = ['==', ['get', 'kind'], kind];
  if (!routeId) return isKind;
  return ['all', isKind, ['in', routeId, ['get', 'route_ids']]];
}

/** @param {MapLibreMap} map @param {string} cityId @param {string | undefined} beforeLabel */
export function addSubwayLayers(map, cityId, beforeLabel) {
  const path = directory(cityId);
  map.addSource(ROUTES, {
    type: 'geojson', data: `${path}routes.geojson`, tolerance: 0.22, buffer: 96, maxzoom: 15,
    attribution: '<a href="https://www.mta.info/developers" target="_blank" rel="noreferrer">MTA</a>',
  });
  map.addSource(STATIONS, {
    type: 'geojson', data: `${path}stations.geojson`, promoteId: 'marker_id', maxzoom: 15,
  });
  const lineLayout = /** @type {const} */ ({ 'line-join': 'round', 'line-cap': 'round' });
  map.addLayer({
    id: CASING, type: 'line', minzoom: 7.5, source: ROUTES, layout: lineLayout,
    paint: {
      'line-offset': offset, 'line-color': edgeColor,
      'line-width': ['interpolate', ['linear'], ['zoom'], 8, 1.7, 12, 2.75, 16, 5],
    },
  }, beforeLabel);
  map.addLayer({
    id: LINES, type: 'line', minzoom: 7.5, source: ROUTES, layout: lineLayout,
    paint: {
      'line-offset': offset, 'line-color': ['get', 'color'],
      'line-width': ['interpolate', ['linear'], ['zoom'], 8, 1.15, 12, 1.9, 16, 3.55],
    },
  }, beforeLabel);
  map.addLayer({
    id: SELECTED_CASING, type: 'line', minzoom: 7.5, source: ROUTES, layout: lineLayout, filter: routeFilter(''),
    paint: {
      'line-offset': offset, 'line-color': '#f1f5ff', 'line-opacity': 0.9,
      'line-width': ['interpolate', ['linear'], ['zoom'], 8, 3.8, 12, 5.3, 16, 7.7],
    },
  }, beforeLabel);
  map.addLayer({
    id: SELECTED, type: 'line', minzoom: 7.5, source: ROUTES, layout: lineLayout, filter: routeFilter(''),
    paint: {
      'line-offset': offset, 'line-color': ['get', 'color'],
      'line-width': ['interpolate', ['linear'], ['zoom'], 8, 2.15, 12, 3.45, 16, 5.7],
    },
  }, beforeLabel);
  map.addLayer({
    id: DOTS, type: 'circle', minzoom: 10, source: STATIONS, filter: stationFilter('complex', ''),
    paint: {
      'circle-color': ['case', ['>', ['number', ['get', 'constituent_count'], 1], 1], '#f7fafc', '#d2dbe9'],
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 2.65, 13, 4.2, 17, 6],
      'circle-stroke-color': '#162233', 'circle-stroke-width': 1.2,
    },
  });
  map.addLayer({
    id: PLATFORMS, type: 'circle', minzoom: 15, source: STATIONS, filter: stationFilter('station', ''),
    paint: {
      'circle-radius': 3, 'circle-color': '#92b1db', 'circle-stroke-color': '#152332', 'circle-stroke-width': 1,
    },
  });
  map.addLayer({
    id: ACTIVE_STATION, type: 'circle', minzoom: 10, source: STATIONS, filter: ['==', ['id'], ''],
    paint: {
      'circle-radius': 7, 'circle-color': '#f4f8ff',
      'circle-stroke-color': '#649eff', 'circle-stroke-width': 2.5,
    },
  });
  map.addLayer({
    id: LABELS, type: 'symbol', minzoom: 12.5, source: STATIONS, filter: stationFilter('complex', ''),
    layout: {
      'text-field': ['step', ['zoom'],
        ['case', ['>', ['number', ['get', 'constituent_count'], 1], 1], ['get', 'name'], ''],
        14, ['get', 'name']],
      'text-font': ['Noto Sans Bold'], 'text-size': ['interpolate', ['linear'], ['zoom'], 12.5, 9.5, 16, 12],
      'text-variable-anchor': ['top', 'bottom', 'right'], 'text-radial-offset': 0.55,
      'symbol-sort-key': ['-', 0, ['number', ['get', 'constituent_count'], 1]],
      'text-max-width': 20, 'text-padding': 3,
    },
    paint: { 'text-color': '#e9eff7', 'text-halo-color': '#111826', 'text-halo-width': 1.35 },
  });
}

/** @param {MapLibreMap} map @param {boolean} visible @param {string} routeId */
export function updateSubwayLayers(map, visible, routeId) {
  for (const layer of TRAIN_LAYERS) map.setLayoutProperty(layer, 'visibility', visible ? 'visible' : 'none');
  for (const layer of [SELECTED, SELECTED_CASING]) map.setFilter(layer, routeFilter(routeId));
  map.setPaintProperty(LINES, 'line-opacity', routeId ? 0.3 : 1);
  map.setPaintProperty(CASING, 'line-opacity', routeId ? 0.4 : 1);
  map.setFilter(DOTS, stationFilter('complex', routeId));
  map.setFilter(LABELS, stationFilter('complex', routeId));
  map.setFilter(PLATFORMS, stationFilter('station', routeId));
}

/** @param {MapLibreMap} map @param {StationHit | undefined} station */
export function updateStationHighlight(map, station) {
  const id = station ? station.station_id ? `station:${station.station_id}` : `complex:${station.complex_id}` : '';
  map.setFilter(ACTIVE_STATION, ['==', ['id'], id]);
}

/** @param {MapLibreMap} map @param {(station?: StationHit) => void} select */
export function bindStationClicks(map, select) {
  const layers = [DOTS, PLATFORMS, LABELS];
  map.on('mousemove', (event) => {
    const target = event.point;
    const features = map.queryRenderedFeatures(target, { layers });
    map.getCanvas().style.cursor = features.length ? 'pointer' : '';
  });
  map.on('click', ({ point }) => {
    const markers = map.queryRenderedFeatures(
      [[point.x - 4, point.y - 4], [point.x + 4, point.y + 4]], { layers: [DOTS, PLATFORMS] },
    );
    // A label can overlap a dot from another station. Prefer the nearest visible marker.
    const nearest = markers.flatMap((marker) => {
      if (marker.geometry.type !== 'Point') return [];
      const [lng, lat] = marker.geometry.coordinates;
      return [{ marker, distance: map.project([lng, lat]).dist(point) }];
    }).sort((a, b) => a.distance - b.distance);
    const hit = nearest[0]?.marker.properties ??
      map.queryRenderedFeatures(point, { layers: [LABELS] })[0]?.properties;
    if (!hit) {
      select();
      return;
    }
    const ids = typeof hit.route_ids === 'string' ? JSON.parse(hit.route_ids) : hit.route_ids;
    select({
      name: hit.name, kind: hit.kind, complex_id: hit.complex_id, station_id: hit.station_id,
      network_id: hit.network_id, route_ids: Array.isArray(ids) ? ids : [],
    });
  });
}
