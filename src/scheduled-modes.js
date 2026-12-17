export const scheduledModes = /** @type {const} */ (['bus', 'tram', 'ferry']);
/** @typedef {typeof scheduledModes[number]} ScheduledMode */
/** @typedef {{status: 'available' | 'partial' | 'no-service' | 'unavailable', note: string, references: string[]}} Coverage */

export const scheduledStyle = {
  bus: { toggle: 'Buses', lines: 'Bus lines', routes: 'Bus routes', color: '#c29169', bullet: '#946341', stop: '#f6d0a6', label: '#f4d6bb', markerZoom: 13 },
  tram: { toggle: 'Trams', lines: 'Tram lines', routes: 'Tram routes', color: '#cd9ee9', bullet: '#744492', stop: '#e3c6f4', label: '#efdbfa', markerZoom: 11 },
  ferry: { toggle: 'Ferries', lines: 'Ferry routes', routes: 'Ferry routes', color: '#64cbdd', bullet: '#316f84', stop: '#bcecf1', label: '#d4f7fb', markerZoom: 9 },
};

/** @param {Coverage['status']} status */
export function coverageLabel(status) {
  if (status === 'no-service') return 'No operating service';
  if (status === 'unavailable') return 'Reliable data unavailable';
  return status === 'partial' ? 'Partial source coverage' : 'Published service snapshot';
}

/** Unknown coverage has no numerical value. Confirmed absence uses the published zeroes.
 * @template {string} T
 * @param {{coverage?: Coverage, metrics: Record<T, number | null> | null}} snapshot
 * @param {T} key
 */
export function metricValue(snapshot, key) {
  return snapshot.coverage?.status === 'unavailable' ? null : snapshot.metrics?.[key] ?? null;
}
