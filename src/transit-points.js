import { subwayLabels, subwayMarkers } from './subway-map.js';
import { railLabels, railMarkers } from './commuter-map.js';
import { busGateways, busLabels, busStops } from './bus-map.js';

/**
 * @param {import('maplibre-gl').Map} map
 * @param {(feature?: import('maplibre-gl').MapGeoJSONFeature) => void} choose
 */
export function bindTransitClicks(map, choose) {
  const markers = [...subwayMarkers, ...railMarkers, busStops, busGateways];
  const labels = [...subwayLabels, ...railLabels, busLabels];
  /** @param {string[]} layers */
  const existing = (layers) => layers.filter((layer) => map.getLayer(layer));

  map.on('mousemove', ({ point }) => {
    if (map.isMoving()) return;
    const hits = map.queryRenderedFeatures(point, { layers: existing([...markers, ...labels]) });
    map.getCanvas().style.cursor = hits.length ? 'pointer' : '';
  });
  map.on('click', ({ point }) => {
    const markerLayers = existing(markers);
    const hits = [
      ...map.queryRenderedFeatures(point, { layers: markerLayers }),
      ...map.queryRenderedFeatures(
        [[point.x - 5, point.y - 5], [point.x + 5, point.y + 5]], { layers: markerLayers },
      ),
    ];
    // A nearby label can overlap a marker from another station.
    const nearest = hits.flatMap((hit) => {
      if (hit.geometry.type !== 'Point') return [];
      const [lng, lat] = hit.geometry.coordinates;
      return [{ hit, distance: map.project([lng, lat]).dist(point) }];
    }).sort((a, b) => a.distance - b.distance);
    choose(nearest[0]?.hit ?? map.queryRenderedFeatures(point, { layers: existing(labels) })[0]);
  });
}
