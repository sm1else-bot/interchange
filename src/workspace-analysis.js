import { loadRailAnalysis, formatShare } from './analytics.js';
import { loadScheduledAnalysis, metricValue, scheduledStyle } from './scheduled-modes.js';

export const analysisModes = /** @type {const} */ (['subway', 'commuter-rail', 'bus', 'tram', 'ferry']);
/** @typedef {typeof analysisModes[number]} AnalysisMode */
export const modeDisplay = {
  subway: { label: 'Metro', code: 'M', color: '#365d82' },
  'commuter-rail': { label: 'Commuter rail', code: 'CR', color: '#715031' },
  bus: { label: 'Bus', code: 'B', color: scheduledStyle.bus.bullet },
  tram: { label: 'Tram / light rail', code: 'T', color: scheduledStyle.tram.bullet },
  ferry: { label: 'Ferry', code: 'F', color: '#35777b' },
};

const fields = /** @type {const} */ ([
  { id: 'mapped_km', rail: 'mapped_km', scheduled: 'mapped_km', label: 'Mapped route length', unit: 'km' },
  { id: 'routes', rail: 'lines', scheduled: 'routes', label: 'Mapped routes and lines', unit: 'routes / lines' },
  { id: 'stops', rail: 'stations', scheduled: 'boarding_points', label: 'Stations and boarding points', unit: 'stations / boarding points' },
  { id: 'gateways', rail: 'gateways', scheduled: 'gateways', label: 'Boundary gateways', unit: 'crossings' },
  { id: 'km_area', rail: 'mapped_km_per_100_km2', scheduled: 'mapped_km_per_100_km2', label: 'Mapped route length by area', unit: 'km / 100 km²' },
  { id: 'stops_area', rail: 'stations_per_100_km2', scheduled: 'boarding_points_per_100_km2', label: 'Stations and boarding points by area', unit: 'stations / boarding points per 100 km²' },
  { id: 'km_population', rail: 'mapped_km_per_100k', scheduled: 'mapped_km_per_100k', label: 'Mapped route length by population', unit: 'km / 100,000 residents' },
  { id: 'stops_population', rail: 'stations_per_100k', scheduled: 'boarding_points_per_100k', label: 'Stations and boarding points by population', unit: 'stations / boarding points per 100,000 residents' },
]);

export const absoluteFields = fields.slice(0, 4);
export const normalizedFields = fields.slice(4);
/** @typedef {typeof fields[number]} AnalysisField */
/** @typedef {AnalysisField['id']} MetricKey */
/** @typedef {MetricKey | import('./frequency-analysis.js').FrequencyKey | import('./accessibility.js').AccessibilityMetric | import('./connectivity.js').ConnectivityMetric} ChartMetricKey */
/** @typedef {{values: Partial<Record<ChartMetricKey, number | null>>, status: import('./scheduled-modes.js').Coverage['status'], note?: string, file: string, dates?: [string, string]}} ModeData */
/** @typedef {{id: string, name: string, data: Record<AnalysisMode, ModeData>}} AnalysisCity */

/** @param {unknown} value @returns {number | null} */
function checkedValue(value) {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null;
}

/** @param {ModeData} mode @param {ChartMetricKey} key */
export function analysisValue(mode, key) {
  return mode.status === 'unavailable' ? null : checkedValue(mode.values[key]);
}

/** @param {import('./city.js').CityConfig} city @param {AbortSignal} signal @returns {Promise<AnalysisCity>} */
export async function loadAnalysisCity(city, signal) {
  const rail = loadRailAnalysis(city.id, signal).catch(() => undefined);
  const entries = await Promise.all(analysisModes.map(async (mode) => {
    const file = mode === 'subway' || mode === 'commuter-rail' ? 'rail-analysis.json' : `${mode}/analysis.json`;
    /** @type {ModeData} */
    let data = { status: 'unavailable', values: {}, file };
    if (mode === 'subway' || mode === 'commuter-rail') {
      const snapshot = await rail;
      const metrics = snapshot?.modes[mode];
      if (metrics) data = {
        status: 'available',
        values: Object.fromEntries(fields.map((field) => [field.id, metrics[field.rail]])),
        file, note: city.id === 'chennai' ? 'Community-mapped rail geometry.' : undefined,
      };
    } else {
      const snapshot = await loadScheduledAnalysis(city.id, mode, signal).catch(() => undefined);
      if (snapshot) {
        const coverage = snapshot.coverage;
        const busGap = mode === 'bus' && (city.id === 'new-york' || snapshot.scheduled_routes_with_in_boundary_stops_but_no_mapped_geometry.length > 0);
        data = {
          status: coverage?.status ?? (busGap ? 'partial' : 'available'),
          note: coverage?.note ?? (mode === 'bus' && city.id === 'new-york' ? 'The bus snapshot omits some smaller services and private carriers.' :
            busGap ? 'Some scheduled bus routes lack mapped geometry.' :
            mode === 'bus' && city.id === 'chennai' ? 'MTC community feed with documented stop-to-shape offsets.' : undefined),
          values: Object.fromEntries(fields.map((field) => [field.id, metricValue(snapshot, field.scheduled)])),
          dates: snapshot.service_week, file,
        };
      }
    }
    return /** @type {const} */ ([mode, data]);
  }));
  return { id: city.id, name: city.name, data: /** @type {AnalysisCity['data']} */ (Object.fromEntries(entries)) };
}

/** @param {(number | null)[]} values */
export function sharesOfAvailable(values) {
  const total = values.reduce((/** @type {number} */ sum, value) => sum + (value ?? 0), 0);
  return { total, shares: values.map((value) => value === null || total === 0 ? null : value / total) };
}

/** @param {number} value */
export const formatCompositionShare = (value) => value > 0 && value < 0.001 ? '<0.1%' : formatShare(value);
