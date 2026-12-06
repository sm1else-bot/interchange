/**
 * @typedef {object} CityMetadata
 * @property {string} name
 * @property {string} country
 * @property {number} urban_centre_id
 * @property {number} boundary_year
 * @property {[number, number, number, number]} bounds
 * @property {{value: number, year: number}} population
 * @property {{value: number, year: number}} area_km2
 * @property {{dataset: string, release: string, version: string, catalog_url: string}} source
 */

/**
 * @typedef {object} CityConfig
 * @property {string} id
 * @property {string} name
 * @property {[number, number]} center
 * @property {number} zoom
 * @property {number} mobileZoom
 */

/** @type {CityConfig[]} */
export const cities = [
  { id: 'new-york', name: 'New York City', center: [-73.983, 40.745], zoom: 11.1, mobileZoom: 10.25 },
  { id: 'paris', name: 'Paris', center: [2.348, 48.858], zoom: 11.65, mobileZoom: 11.2 },
];

export const idfmAttribution = '<a href="https://data.iledefrance-mobilites.fr/" target="_blank" rel="noreferrer">Île-de-France Mobilités</a>';

/** @param {string} cityId @param {AbortSignal} signal */
export async function loadCity(cityId, signal) {
  const path = `${import.meta.env.BASE_URL}data/${cityId}/`;
  const [statsResponse, boundaryResponse] = await Promise.all([
    fetch(`${path}metadata.json`, { signal }),
    fetch(`${path}boundary.geojson`, { signal }),
  ]);
  if (!statsResponse.ok || !boundaryResponse.ok) {
    throw new Error(`Could not load geographic data for ${cityId}.`);
  }
  /** @type {CityMetadata} */
  const metadata = await statsResponse.json();
  /** @type {import('geojson').Feature<import('geojson').Polygon | import('geojson').MultiPolygon>} */
  const boundary = await boundaryResponse.json();
  if (metadata.urban_centre_id !== boundary.id) {
    throw new Error('The boundary and metadata refer to different urban centres.');
  }
  return { metadata, boundary };
}
