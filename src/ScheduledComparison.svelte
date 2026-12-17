<script>
  import MetricComparison from './MetricComparison.svelte';
  import { coverageLabel, metricValue, scheduledStyle } from './scheduled-modes.js';

  /**
   * @typedef {object} Metrics
   * @property {number} routes
   * @property {number} boarding_points
   * @property {number} mapped_km
   * @property {number} gateways
   * @property {number} boarding_points_per_100_km2
   * @property {number} boarding_points_per_100k
   * @property {number} mapped_km_per_100_km2
   * @property {number} mapped_km_per_100k
   * @typedef {{city_id: string, name: string, service_week: [string, string], metrics: Metrics | null, coverage?: import('./scheduled-modes.js').Coverage,
   * scheduled_routes_with_in_boundary_stops_but_no_mapped_geometry: {id: string}[]}} Snapshot
   */

  /** @type {{leftId: string, rightId: string, mode: import('./scheduled-modes.js').ScheduledMode, initialNormalized?: boolean}} */
  let { leftId, rightId, mode, initialNormalized = false } = $props();
  /** @type {[Snapshot, Snapshot] | undefined} */
  let pair = $state();
  let error = $state(false);
  let normalizedOverride = $state(/** @type {boolean | undefined} */ (undefined));
  const normalized = $derived(initialNormalized || normalizedOverride === true);
  const style = $derived(scheduledStyle[mode]);

  /** @type {{key: keyof Metrics, label: string, unit: string}[]} */
  const totals = $derived([
    { key: 'routes', label: `Mapped ${mode} routes`, unit: 'routes' },
    { key: 'boarding_points', label: 'Boarding points', unit: 'stops' },
    { key: 'mapped_km', label: `Mapped ${mode} route length`, unit: 'km' },
    { key: 'gateways', label: 'Boundary gateways', unit: 'gateways' },
  ]);
  /** @type {{key: keyof Metrics, label: string, unit: string}[]} */
  const rates = [
    { key: 'boarding_points_per_100_km2', label: 'Boarding points by area', unit: 'stops / 100 km²' },
    { key: 'mapped_km_per_100_km2', label: 'Route length by area', unit: 'km / 100 km²' },
    { key: 'boarding_points_per_100k', label: 'Boarding points by population', unit: 'stops / 100,000 residents' },
    { key: 'mapped_km_per_100k', label: 'Route length by population', unit: 'km / 100,000 residents' },
  ];

  /** @param {string} city @param {import('./scheduled-modes.js').ScheduledMode} mode @param {AbortSignal} signal @returns {Promise<Snapshot>} */
  async function load(city, mode, signal) {
    const response = await fetch(`${import.meta.env.BASE_URL}data/${city}/${mode}/analysis.json`, { signal });
    if (!response.ok) throw new Error('Could not load the network metrics.');
    const data = await response.json();
    if (data.city_id !== city || (!data.metrics && data.coverage?.status !== 'unavailable')) throw new Error('Network metrics do not match this city.');
    return data;
  }

  $effect(() => {
    const controller = new AbortController();
    pair = undefined;
    error = false;
    Promise.all([load(leftId, mode, controller.signal), load(rightId, mode, controller.signal)])
      .then((data) => {
        if (controller.signal.aborted) return;
        if (data[0].service_week.join() !== data[1].service_week.join()) throw new Error('Network snapshots have different service weeks.');
        pair = data;
      })
      .catch(() => { if (!controller.signal.aborted) error = true; });
    return () => controller.abort();
  });

  const metrics = $derived.by(() => {
    if (!pair) return [];
    const [left, right] = pair;
    return (normalized ? rates : totals).map(({ key, label, unit }) => ({
      label, unit, a: metricValue(left, key), b: metricValue(right, key),
    }));
  });
  const formatter = new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'UTC' });
</script>

{#if error}
  <p class="analysis-note" role="status">Could not load the network metrics.</p>
{:else if !pair}
  <p class="analysis-note" role="status">Loading network metrics…</p>
{:else}
  {@const [left, right] = pair}
  <div class="scale-tools bus-analysis-controls" role="group" aria-label={`${style.toggle} metric scale`}>
    {#if !initialNormalized}
      <button type="button" aria-pressed={!normalized} onclick={() => normalizedOverride = false}>Totals</button>
      <button type="button" aria-pressed={normalized} onclick={() => normalizedOverride = true}>Normalized</button>
    {/if}
    <span>Service week {formatter.formatRange(new Date(left.service_week[0]), new Date(left.service_week[1]))}</span>
  </div>
  {#if left.coverage || right.coverage}
    <p class="analysis-note">{left.name} · {left.coverage && coverageLabel(left.coverage.status)} / {right.name} · {right.coverage && coverageLabel(right.coverage.status)}</p>
  {/if}
  <MetricComparison {left} {right} {metrics} {normalized} label={`${normalized ? 'Normalized' : 'Absolute'} ${mode} comparison`} />
  <p class="analysis-note">Boarding points count published stops on mapped routes, including opposite-direction stops. Mapped length removes exact overlaps. Nearby alignments can still count separately.</p>
  <details class="analysis-method">
    <summary>{style.toggle} sources and coverage</summary>
    <p class="analysis-note">The comparison uses the full GHSL boundary and the documented feeds for each city. Changing map visibility or zoom leaves the metrics unchanged.</p>
    <ul>
      {#each [left, right] as city, index (index)}
        <li>{city.name} · {city.coverage?.note ?? `${city.scheduled_routes_with_in_boundary_stops_but_no_mapped_geometry.length} routes with in-boundary stops but no mapped geometry.`}
          <a href={`${import.meta.env.BASE_URL}data/${city.city_id}/${mode}/analysis.json`} target="_blank" rel="noreferrer">Sources and counts</a></li>
      {/each}
    </ul>
  </details>
{/if}
