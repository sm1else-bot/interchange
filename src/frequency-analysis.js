import { analysisModes } from './workspace-analysis.js';

/** @typedef {'departures' | 'per_100k' | 'peak_headway' | 'off_peak_headway' | 'span_hours'} FrequencyKey */
/** @typedef {import('./workspace-analysis.js').AnalysisMode} AnalysisMode */
/** @typedef {import('./workspace-analysis.js').AnalysisCity} AnalysisCity */
/** @typedef {import('./city.js').CityConfig} CityConfig */
/** @typedef {import('./scheduled-modes.js').Coverage['status']} Status */
/** @typedef {{
 * first_seconds: number | null, last_seconds: number | null, departures: number | null,
 * peak_headway: number | null, off_peak_headway: number | null
 * }} ScheduleStats */
/** @typedef {ScheduleStats & { status: Status, note: string, span_hours: number | null, per_100k: number | null,
 * peak_intervals: number, off_peak_intervals: number, routes: number }} ModeSchedule */
/** @typedef {ScheduleStats & { id: string, name: string, operator?: string | null, number?: string | null, headway_only_windows: number }} RouteSchedule */
/** @typedef {{file: string, modes: AnalysisMode[], retrieved_date?: string, retrieved_at_utc?: string, catalog_url?: string, url: string}} Feed */
/** @typedef {{
 * city_id: string, name: string, service_date: string, timezone: string,
 * modes: Record<AnalysisMode, ModeSchedule>, feeds: Feed[],
 * }} ScheduleSnapshot */
/** @typedef {{city_id: string, modes: Record<AnalysisMode, RouteSchedule[]>}} ScheduleRoutes */

/** @type {{id: FrequencyKey, label: string, unit: string}[]} */
export const frequencyFields = [
  { id: 'departures', label: 'Scheduled departures', unit: 'timed trips per service day' },
  { id: 'per_100k', label: 'Scheduled departures per 100,000 residents', unit: 'timed trips / 100,000 residents' },
  { id: 'peak_headway', label: 'Median peak headway', unit: 'minutes between departures' },
  { id: 'off_peak_headway', label: 'Median off-peak headway', unit: 'minutes between departures' },
  { id: 'span_hours', label: 'Daily service span', unit: 'hours between first and last boarding' },
];

/** @param {CityConfig} city @param {AbortSignal} signal @returns {Promise<ScheduleSnapshot | undefined>} */
export async function loadFrequency(city, signal) {
  try {
    const response = await fetch(`${import.meta.env.BASE_URL}data/${city.id}/frequency.json`, { signal });
    if (!response.ok) return undefined;
    const snapshot = await response.json();
    return snapshot.city_id === city.id && snapshot.service_date && snapshot.modes ? snapshot : undefined;
  } catch {
    return undefined;
  }
}

/** @param {string} cityId @param {AbortSignal} signal @returns {Promise<ScheduleRoutes>} */
export async function loadFrequencyRoutes(cityId, signal) {
  const response = await fetch(`${import.meta.env.BASE_URL}data/${cityId}/frequency-routes.json`, { signal });
  if (!response.ok) throw new Error('Route timetable metrics are unavailable.');
  const data = await response.json();
  if (data.city_id !== cityId || !data.modes) throw new Error('Route timetable metrics do not match this city.');
  return data;
}

/** @param {CityConfig} city @param {ScheduleSnapshot | undefined} snapshot @returns {AnalysisCity} */
export function frequencyCity(city, snapshot) {
  const data = analysisModes.map((mode) => {
    const schedule = snapshot?.modes[mode];
    const values = Object.fromEntries(frequencyFields.map(({ id }) => [id, schedule?.[id] ?? null]));
    return /** @type {const} */ ([mode, { values, status: schedule?.status ?? 'unavailable', file: 'frequency.json' }]);
  });
  return { id: city.id, name: city.name, data: /** @type {AnalysisCity['data']} */ (Object.fromEntries(data)) };
}

/** @param {number | null} seconds */
export function serviceTime(seconds) {
  if (seconds === null) return 'Unavailable';
  const clock = [Math.floor(seconds / 3600) % 24, Math.floor(seconds / 60) % 60]
    .map((part) => String(part).padStart(2, '0')).join(':');
  const days = Math.floor(seconds / 86400);
  return days ? `${clock} (+${days}d)` : clock;
}
