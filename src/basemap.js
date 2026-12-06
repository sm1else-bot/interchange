export const BASEMAP = 'https://tiles.openfreemap.org/styles/dark';

/** @type {Record<string, string>} */
const fillColors = {
  water: '#111a26',
  landuse_residential: '#272d37',
  landcover_wood: '#303c45',
  landuse_park: '#303c45',
  building: '#323a45',
};

/** @type {Record<string, string>} */
const lineColors = {
  waterway: '#111a26',
  highway_minor: '#35404e',
  highway_major_inner: '#465264',
  highway_major_casing: '#242b35',
  highway_major_subtle: '#3c4758',
  highway_motorway_inner: '#5b677a',
  highway_motorway_casing: '#303846',
  highway_motorway_subtle: '#495564',
};

/** @type {import('maplibre-gl').TransformStyleFunction} */
export function styleBasemap(_previous, style) {
  for (const layer of style.layers) {
    if (layer.type === 'background') {
      layer.paint = { ...layer.paint, 'background-color': '#242b34' };
    }
    if (layer.type === 'fill' && fillColors[layer.id]) {
      layer.paint = { ...layer.paint, 'fill-color': fillColors[layer.id] };
      if (layer.id === 'building') layer.paint['fill-outline-color'] = '#303741';
    }
    if (layer.type === 'line' && lineColors[layer.id]) {
      layer.paint = { ...layer.paint, 'line-color': lineColors[layer.id] };
    }
    if (layer.type === 'symbol' && layer.layout?.['text-field']) {
      const place = layer.id.startsWith('place_');
      layer.layout = { ...layer.layout, 'text-font': ['Noto Sans Bold'] };
      layer.paint = {
        ...layer.paint,
        'text-color': place ? '#b1bccb' : '#8d9fb4',
        'text-halo-color': '#15202d',
        'text-halo-width': 1,
      };
    }
  }
  return style;
}
