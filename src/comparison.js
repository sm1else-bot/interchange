/** Ground resolution for MapLibre's flat, 512-pixel Web Mercator world at zoom zero. */
const METRES_PER_WORLD_PIXEL = 2 * Math.PI * 6371008.8 / 512;
const SCALE_EVENT = { comparisonScale: true };

/** @param {number} latitude @param {number} zoom */
export function groundResolution(latitude, zoom) {
  return METRES_PER_WORLD_PIXEL * Math.cos(latitude * Math.PI / 180) / 2 ** zoom;
}

/** @param {number} latitude @param {number} metresPerPixel */
export function zoomForResolution(latitude, metresPerPixel) {
  return Math.log2(groundResolution(latitude, 0) / metresPerPixel);
}

/** @typedef {import('maplibre-gl').Map} MapLibreMap */
/** @typedef {'left' | 'right'} Side */
/** @typedef {'fit' | 'equal'} ComparisonMode */
/** @typedef {{map: MapLibreMap, fit: () => void}} Pane */
/** @typedef {{boundary: boolean, subway: boolean, rail: boolean, bus: boolean, tram: boolean, ferry: boolean, busStops: boolean, accessibility: boolean, stations: boolean, gateways: boolean, labels: boolean}} ComparisonLayers */

/** @param {(scale: number | undefined) => void} reportScale */
export function createComparison(reportScale) {
  /** @type {Partial<Record<Side, Pane>>} */
  const panes = {};
  /** @type {ComparisonMode} */
  let mode = 'fit';
  /** @type {number | undefined} */
  let scale;
  let aligning = false;

  /** @param {MapLibreMap} map @param {number} resolution */
  function align(map, resolution) {
    const zoom = Math.min(map.getMaxZoom(), Math.max(map.getMinZoom(), zoomForResolution(map.getCenter().lat, resolution)));
    if (Math.abs(zoom - map.getZoom()) <= 1e-7) return;
    // An interrupted camera animation can also emit its own moveend synchronously.
    aligning = true;
    try {
      map.jumpTo({ zoom }, SCALE_EVENT);
    } finally {
      aligning = false;
    }
  }

  /** @param {number} resolution */
  function settle(resolution) {
    const maps = Object.values(panes).map((pane) => pane.map);
    const finest = Math.max(...maps.map((map) => groundResolution(map.getCenter().lat, map.getMaxZoom())));
    const coarsest = Math.min(...maps.map((map) => groundResolution(map.getCenter().lat, map.getMinZoom())));
    scale = Math.min(coarsest, Math.max(finest, resolution));
    for (const map of maps) align(map, scale);
    reportScale(scale);
  }

  /** @param {ComparisonMode} next */
  function setMode(next) {
    mode = next;
    if (mode === 'fit') {
      scale = undefined;
      reportScale(undefined);
      for (const pane of Object.values(panes)) pane.fit();
    } else {
      const reference = (panes.left || panes.right)?.map;
      if (reference) settle(groundResolution(reference.getCenter().lat, reference.getZoom()));
    }
  }

  /** @param {Side} side @param {MapLibreMap} map @param {() => void} fit */
  function attach(side, map, fit) {
    const pane = { map, fit };
    panes[side] = pane;
    /** @param {{type: string, comparisonScale?: boolean}} event */
    const zoom = (event) => {
      if (mode !== 'equal' || aligning || event.comparisonScale) return;
      scale = groundResolution(map.getCenter().lat, map.getZoom());
      const other = panes[side === 'left' ? 'right' : 'left'];
      if (other) align(other.map, scale);
      reportScale(scale);
    };
    /** @param {{type: string, comparisonScale?: boolean}} event */
    const end = (event) => {
      if (mode === 'equal' && !aligning && !event.comparisonScale && scale !== undefined) settle(scale);
    };
    const zoomSubscription = map.on('zoom', zoom);
    const endSubscription = map.on('moveend', end);
    if (mode === 'fit') fit();
    else settle(scale ?? groundResolution(map.getCenter().lat, map.getZoom()));

    return () => {
      zoomSubscription.unsubscribe();
      endSubscription.unsubscribe();
      if (panes[side] === pane) delete panes[side];
    };
  }

  function resize() {
    for (const pane of Object.values(panes)) {
      pane.map.resize(SCALE_EVENT);
      if (mode === 'fit') pane.fit();
    }
    if (mode === 'equal' && scale !== undefined && Object.keys(panes).length) settle(scale);
  }

  return { attach, setMode, resize };
}
