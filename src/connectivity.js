import { analysisModes } from './workspace-analysis.js';

/** @typedef {import('./workspace-analysis.js').AnalysisMode} AnalysisMode */
/** @typedef {import('./scheduled-modes.js').Coverage['status']} Status */
/** @typedef {'documented' | 'walking'} TransferModel */
/** @typedef {'boarding_points' | 'largest_component_share' | 'components' | 'interchanges' |
 * 'multimodal_interchanges' | 'same_site_interchanges' | 'documented_links' | 'walking_links' |
 * 'route_pairs' | 'median_transfers'} ConnectivityMetric */
/** @typedef {Record<ConnectivityMetric, number | null> & {
 * largest_component_points: number, sampled_pairs: number, transfer_bins: number[]
 * }} ConnectivityProfile */
/** @typedef {{
 * city_id: string, mode_order: AnalysisMode[], walking_metres: number,
 * modes: Record<AnalysisMode, {status: Status, note: string}>,
 * selections: Record<string, {status: Status, profile: number | null}>,
 * profiles: Record<string, Record<TransferModel, ConnectivityProfile>>
 * }} ConnectivityData */

/** @type {{id: ConnectivityMetric, label: string, unit: string}[]} */
export const connectivityFields = [
  { id: 'largest_component_share', label: 'Boarding points in the largest component', unit: '% of included boarding points' },
  { id: 'components', label: 'Connected components', unit: 'weakly connected groups' },
  { id: 'boarding_points', label: 'Boarding points in the network', unit: 'distinct boarding sites' },
  { id: 'interchanges', label: 'Same-site and documented interchange locations', unit: 'locations connecting distinct routes' },
  { id: 'multimodal_interchanges', label: 'Multimodal interchange locations', unit: 'same-site and documented locations' },
  { id: 'same_site_interchanges', label: 'Shared boarding-site interchanges', unit: 'sites serving more than one route' },
  { id: 'documented_links', label: 'Documented links between boarding points', unit: 'directional links' },
  { id: 'walking_links', label: 'Inferred walking links between boarding points', unit: 'two-way links within 250 m' },
  { id: 'route_pairs', label: 'Route pairs with a transfer opportunity', unit: 'unique pairs of different routes' },
  { id: 'median_transfers', label: 'Median transfers among reachable sampled pairs', unit: 'additional boardings' },
];

export const transferBins = [
  { label: 'Direct', short: 'Direct', color: '#365d82' },
  { label: '1 transfer', short: '1', color: '#4b6850' },
  { label: '2 transfers', short: '2', color: '#71602d' },
  { label: '3 transfers', short: '3', color: '#93603f' },
  { label: '4+ transfers', short: '4+', color: '#655083' },
  { label: 'Unreachable', short: 'Unreachable', color: '#38424f' },
];

/** @param {string} cityId */
export const connectivityPath = (cityId) => `${import.meta.env.BASE_URL}data/${cityId}/connectivity.json`;

/** @param {string} cityId @param {AbortSignal} signal @returns {Promise<ConnectivityData>} */
export async function loadConnectivity(cityId, signal) {
  const response = await fetch(connectivityPath(cityId), { signal });
  if (!response.ok) throw new Error('Connectivity data are unavailable.');
  const data = await response.json();
  if (data.city_id !== cityId || data.mode_order?.join() !== analysisModes.join() || data.walking_metres !== 250 ||
      !data.selections || !data.profiles || !data.modes) {
    throw new Error('Connectivity data do not match this city.');
  }
  return data;
}

/** @param {ConnectivityData | undefined} data @param {AnalysisMode[]} modes @param {TransferModel} model */
export function connectivityResult(data, modes, model) {
  const mask = analysisModes.reduce((total, mode, index) => modes.includes(mode) ? total | (1 << index) : total, 0);
  const selection = data?.selections[mask];
  const profile = selection?.profile ? data?.profiles[selection.profile]?.[model] : undefined;
  /** @type {Status} */
  const status = profile || !selection?.profile ? selection?.status ?? 'unavailable' : 'unavailable';
  const values = Object.fromEntries(connectivityFields.map(({ id }) => [
    id, profile?.[id] ?? (status === 'no-service' && id !== 'largest_component_share' && id !== 'median_transfers' ? 0 : null),
  ]));
  return { profile, status, values, file: 'connectivity.json' };
}
