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
export const paneColors = { left: '#2f668e', right: '#a55c39' };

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
