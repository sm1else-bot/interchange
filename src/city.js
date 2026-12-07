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
 * @property {string} subwayCredit
 * @property {{subway: string, rail: string}} railAttribution
 */

const mta = '<a href="https://www.mta.info/developers" target="_blank" rel="noreferrer">MTA</a>';
const idfm = '<a href="https://data.iledefrance-mobilites.fr/" target="_blank" rel="noreferrer">Île-de-France Mobilités</a>';
const chennaiTrack = '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap rail geometry</a>';

/** @type {CityConfig[]} */
export const cities = [
  {
    id: 'new-york', name: 'New York City', center: [-73.983, 40.745], zoom: 11.1, mobileZoom: 10.25,
    subwayCredit: 'MTA',
    railAttribution: {
      subway: mta,
      rail: `${mta} · <a href="https://www.njtransit.com/">NJ Transit</a> · <a href="https://www.panynj.gov/path/">PATH</a>`,
    },
  },
  {
    id: 'paris', name: 'Paris', center: [2.348, 48.858], zoom: 11.65, mobileZoom: 11.2,
    subwayCredit: 'Île-de-France Mobilités', railAttribution: { subway: idfm, rail: idfm },
  },
  {
    id: 'chennai', name: 'Chennai', center: [80.257, 13.075], zoom: 11.7, mobileZoom: 11,
    subwayCredit: 'India Metro / Reclaim Chennai',
    railAttribution: {
      subway: `<a href="https://github.com/reclaimchennai/India_GTFS" target="_blank" rel="noreferrer">India Metro / Reclaim Chennai</a> · ${chennaiTrack}`,
      rail: `<a href="https://github.com/reclaimchennai/ChennaiGTFS/tree/chennai-one-feeds" target="_blank" rel="noreferrer">Reclaim Chennai</a> · ${chennaiTrack}`,
    },
  },
];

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
