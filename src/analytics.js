/** @typedef {'subway' | 'commuter-rail'} RailMode */
/** @typedef {'left' | 'right'} Side */
/** @typedef {{ side: Side, mode: RailMode }} ModeTarget */
/**
 * @typedef {object} RailMetrics
 * @property {number} lines
 * @property {number} stations
 * @property {number} gateways
 * @property {number} mapped_km
 * @property {number} stations_per_100_km2
 * @property {number} stations_per_100k
 * @property {number} mapped_km_per_100_km2
 * @property {number} mapped_km_per_100k
 */
/**
 * @typedef {object} RailAnalysis
 * @property {number} schema_version
 * @property {string} city_id
 * @property {string} name
 * @property {Record<RailMode, RailMetrics>} modes
 * @property {RailMetrics} combined
 */

export const railModes = /** @type {const} */ (['subway', 'commuter-rail']);
export const modeLabels = { subway: 'Subway', 'commuter-rail': 'Commuter rail' };
export const modeColors = { subway: '#587fa4', 'commuter-rail': '#aa7941' };
const cityColors = new Map([['new-york', '#2f668e'], ['paris', '#a55c39'], ['chennai', '#65538d']]);
/** @param {string} cityId */
export const cityColor = (cityId) => cityColors.get(cityId) ?? '#58687b';

/** @param {string} cityId @param {AbortSignal} signal @returns {Promise<RailAnalysis>} */
export async function loadRailAnalysis(cityId, signal) {
  const response = await fetch(`${import.meta.env.BASE_URL}data/${cityId}/rail-analysis.json`, { signal });
  if (!response.ok) throw new Error('Rail metrics are unavailable.');
  const data = await response.json();
  if (data.city_id !== cityId || data.schema_version !== 1) throw new Error('Rail metrics do not match this city.');
  return data;
}

/** @param {RailAnalysis} city @param {RailMode[]} modes */
export function shownMetrics(city, modes) {
  if (modes.length === 2) return city.combined;
  return modes.length ? city.modes[modes[0]] : undefined;
}

/** @param {number} reference @param {number} other */
export function percentDifference(reference, other) {
  return reference === 0 ? undefined : (other - reference) / reference;
}

/** @typedef {{ key: keyof RailMetrics, label: string, unit: string }} Metric */
/** @type {Metric[]} */
export const absoluteMetrics = [
  { key: 'stations', label: 'Physical stations', unit: 'stations' },
  { key: 'lines', label: 'Distinct lines', unit: 'lines' },
  { key: 'mapped_km', label: 'Mapped route length', unit: 'km' },
  { key: 'gateways', label: 'Boundary gateways', unit: 'gateways' },
];
/** @type {Metric[]} */
export const normalizedMetrics = [
  { key: 'stations_per_100_km2', label: 'Station density by area', unit: 'stations / 100 km²' },
  { key: 'mapped_km_per_100_km2', label: 'Route density by area', unit: 'km / 100 km²' },
  { key: 'stations_per_100k', label: 'Stations by population', unit: 'stations / 100,000 residents' },
  { key: 'mapped_km_per_100k', label: 'Route length by population', unit: 'km / 100,000 residents' },
];
const count = new Intl.NumberFormat('en-US');
const decimal = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const exact = new Intl.NumberFormat('en-US', { maximumFractionDigits: 6 });
const percentage = new Intl.NumberFormat('en-US', { style: 'percent', maximumFractionDigits: 1 });
const signed = new Intl.NumberFormat('en-US', { style: 'percent', maximumFractionDigits: 1, signDisplay: 'exceptZero' });

/** @param {number} value @param {number} [digits] */
export const formatValue = (value, digits) => (digits === 0 ? count : digits === 2 ? decimal : exact).format(value);
/** @param {number} share */
export const formatShare = (share) => percentage.format(share);
/** @param {number} reference @param {number} other */
export function formatDifference(reference, other) {
  const difference = percentDifference(reference, other);
  return difference === undefined ? '—' : signed.format(difference);
}
