import { analysisModes } from './workspace-analysis.js';

/** @typedef {import('./workspace-analysis.js').AnalysisMode} AnalysisMode */
/** @typedef {import('./scheduled-modes.js').Coverage['status']} Status */
/** @typedef {'access_population_share' | 'access_population' | 'access_land_share'} AccessibilityMetric */
/** @typedef {[number, number]} Coordinate */
/** @typedef {{
 * city_id: string, boundary_id: number, mode_order: AnalysisMode[], image_coordinates: [Coordinate, Coordinate, Coordinate, Coordinate],
 * totals: {population: number, land_km2: number},
 * modes: Record<AnalysisMode, {status: Status, note: string, points: number}>,
 * coverage_masks: Record<string, {population: number[], land_km2: number[]}>,
 * missing_population_on_land_km2: number, missing_land_grid_km2: number,
 * }} AccessibilityData */

export const accessDistances = /** @type {const} */ ([400, 800, 1000]);
/** @typedef {typeof accessDistances[number]} AccessDistance */
/** @type {{id: AccessibilityMetric, label: string, unit: string}[]} */
export const accessFields = [
  { id: 'access_population_share', label: 'Residents within straight-line distance', unit: '% of raster-estimated residents' },
  { id: 'access_population', label: 'Estimated residents within straight-line distance', unit: 'residents' },
  { id: 'access_land_share', label: 'Urban-centre land within straight-line distance', unit: '% of raster-estimated land area' },
];
export const combinedMode = { label: 'Combined selected modes', code: 'Σ', color: '#304c65' };

/** @param {string} cityId */
export const accessibilityPath = (cityId) => `${import.meta.env.BASE_URL}data/${cityId}/accessibility/`;

/** @param {string} cityId @param {AbortSignal} signal @returns {Promise<AccessibilityData>} */
export async function loadAccessibility(cityId, signal) {
  const response = await fetch(`${accessibilityPath(cityId)}analysis.json`, { signal });
  if (!response.ok) throw new Error('Population proximity measurements are unavailable.');
  const data = await response.json();
  if (data.city_id !== cityId || data.mode_order?.join() !== analysisModes.join() || !data.totals ||
      !(data.totals.population > 0 && data.totals.land_km2 > 0) ||
      !accessDistances.every((distance) => ['population', 'land_km2'].every((key) => data.coverage_masks?.[distance]?.[key]?.length === 32))) {
    throw new Error('Population proximity data do not match the selected city.');
  }
  return data;
}

/** @param {AccessibilityData | undefined} data @param {AnalysisMode[]} modes @param {AccessDistance} distance @returns {import('./workspace-analysis.js').ModeData} */
export function accessMetrics(data, modes, distance) {
  const file = 'accessibility/analysis.json';
  if (!data || !modes.length) return { status: 'unavailable', values: {}, file };
  const usable = modes.filter((mode) => ['available', 'partial'].includes(data.modes[mode].status));
  const absent = modes.every((mode) => data.modes[mode].status === 'no-service');
  if (!usable.length && !absent) return { status: 'unavailable', values: {}, file };
  const includedMask = usable.reduce((mask, mode) => mask | (1 << data.mode_order.indexOf(mode)), 0);
  const blocks = data.coverage_masks[distance];
  /** @param {number[]} values */
  const sum = (values) => values.reduce((total, value, mask) => mask & includedMask ? total + value : total, 0);
  const population = sum(blocks.population);
  const land = sum(blocks.land_km2);
  const partial = modes.some((mode) => ['unavailable', 'partial'].includes(data.modes[mode].status)) ||
    data.missing_population_on_land_km2 > 0 || data.missing_land_grid_km2 > 0;
  return {
    file,
    status: absent ? 'no-service' : partial ? 'partial' : 'available',
    values: {
      access_population_share: population / data.totals.population * 100,
      access_population: Math.round(population),
      access_land_share: land / data.totals.land_km2 * 100,
    },
  };
}
