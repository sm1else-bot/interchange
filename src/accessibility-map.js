import { accessibilityPath } from './accessibility.js';

const POPULATION = 'accessibility-population';
const CATCHMENT = 'accessibility-catchment';

/** @param {import('maplibre-gl').Map} map @param {import('./accessibility.js').AccessibilityData} data @param {string} before */
export function addAccessibilityLayers(map, data, before) {
  const path = accessibilityPath(data.city_id);
  for (const [id, filename, opacity] of /** @type {const} */ ([
    [POPULATION, 'population.png', 0.86],
    [CATCHMENT, 'catchment-800.png', 0.82],
  ])) {
    map.addSource(id, {
      type: 'image', url: path + filename, coordinates: data.image_coordinates,
    });
    map.addLayer({
      id, type: 'raster', source: id, layout: { visibility: 'none' },
      paint: { 'raster-opacity': opacity, 'raster-fade-duration': 0, 'raster-resampling': 'nearest' },
    }, before);
  }
}

/** @param {import('maplibre-gl').Map} map @param {boolean} visible */
export function showAccessibilityLayers(map, visible) {
  for (const id of [POPULATION, CATCHMENT]) map.setLayoutProperty(id, 'visibility', visible ? 'visible' : 'none');
}

/** @param {import('maplibre-gl').Map} map @param {string} cityId @param {import('./accessibility.js').AccessDistance} distance */
export function updateAccessibilityDistance(map, cityId, distance) {
  const image = /** @type {import('maplibre-gl').ImageSource} */ (map.getSource(CATCHMENT));
  image.updateImage({ url: `${accessibilityPath(cityId)}catchment-${distance}.png` });
}
