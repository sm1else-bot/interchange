<script>
  import MetricComparison from './MetricComparison.svelte';

  /**
   * @typedef {object} BusMetrics
   * @property {number} routes
   * @property {number} boarding_points
   * @property {number} mapped_km
   * @property {number} gateways
   * @property {number} boarding_points_per_100_km2
   * @property {number} boarding_points_per_100k
   * @property {number} mapped_km_per_100_km2
   * @property {number} mapped_km_per_100k
   * @typedef {{city_id: string, name: string, service_week: [string, string], metrics: BusMetrics,
   * scheduled_routes_with_in_boundary_stops_but_no_mapped_geometry: {id: string}[]}} Snapshot
   */

  /** @type {{leftId: string, rightId: string}} */
  let { leftId, rightId } = $props();
  /** @type {[Snapshot, Snapshot] | undefined} */
  let pair = $state();
  let error = $state(false);
  let normalized = $state(false);

  /** @type {{key: keyof BusMetrics, label: string, unit: string}[]} */
  const totals = [
    { key: 'routes', label: 'Mapped bus routes', unit: 'routes' },
    { key: 'boarding_points', label: 'Boarding points', unit: 'stops' },
    { key: 'mapped_km', label: 'Mapped bus route length', unit: 'km' },
    { key: 'gateways', label: 'Boundary gateways', unit: 'gateways' },
  ];
  /** @type {{key: keyof BusMetrics, label: string, unit: string}[]} */
  const rates = [
    { key: 'boarding_points_per_100_km2', label: 'Boarding points by area', unit: 'stops / 100 km²' },
    { key: 'mapped_km_per_100_km2', label: 'Route length by area', unit: 'km / 100 km²' },
    { key: 'boarding_points_per_100k', label: 'Boarding points by population', unit: 'stops / 100,000 residents' },
    { key: 'mapped_km_per_100k', label: 'Route length by population', unit: 'km / 100,000 residents' },
  ];

  /** @param {string} city @param {AbortSignal} signal @returns {Promise<Snapshot>} */
  async function load(city, signal) {
    const response = await fetch(`${import.meta.env.BASE_URL}data/${city}/bus/analysis.json`, { signal });
    if (!response.ok) throw new Error('Could not load bus metrics.');
    const data = await response.json();
    if (data.city_id !== city || !data.metrics) throw new Error('Bus metrics do not match this city.');
    return data;
  }

  $effect(() => {
    const controller = new AbortController();
    pair = undefined;
    error = false;
    Promise.all([load(leftId, controller.signal), load(rightId, controller.signal)])
      .then((data) => {
        if (controller.signal.aborted) return;
        if (data[0].service_week.join() !== data[1].service_week.join()) throw new Error('Bus snapshots have different service weeks.');
        pair = data;
      })
      .catch(() => { if (!controller.signal.aborted) error = true; });
    return () => controller.abort();
  });

  const metrics = $derived.by(() => {
    if (!pair) return [];
    const [left, right] = pair;
    return (normalized ? rates : totals).map(({ key, label, unit }) => ({
      label, unit, a: left.metrics[key], b: right.metrics[key],
    }));
  });
  const formatter = new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'UTC' });
</script>

{#if error}
  <p class="analysis-note" role="status">Could not load bus metrics.</p>
{:else if !pair}
  <p class="analysis-note" role="status">Loading bus metrics…</p>
{:else}
  {@const [left, right] = pair}
  <div class="scale-tools bus-analysis-controls" role="group" aria-label="Bus metric scale">
    <button type="button" aria-pressed={!normalized} onclick={() => normalized = false}>Totals</button>
    <button type="button" aria-pressed={normalized} onclick={() => normalized = true}>Normalized</button>
    <span>Service week {formatter.formatRange(new Date(left.service_week[0]), new Date(left.service_week[1]))}</span>
  </div>
  <MetricComparison {left} {right} {metrics} {normalized} label={normalized ? 'Normalized bus comparison' : 'Absolute bus comparison'} />
  <p class="analysis-note">Boarding points count published stops on mapped routes, including opposite-direction stops. Mapped length removes exact overlaps. Nearby alignments can still count separately.</p>
  <details class="analysis-method">
    <summary>Bus sources and coverage</summary>
    <p class="analysis-note">The comparison uses the full GHSL boundary and the documented feeds for each city. Changing map visibility or zoom leaves the metrics unchanged.</p>
    <ul>
      {#each [left, right] as city, index (index)}
        <li>{city.name} · {city.scheduled_routes_with_in_boundary_stops_but_no_mapped_geometry.length} routes with in-boundary stops but no mapped geometry.
          <a href={`${import.meta.env.BASE_URL}data/${city.city_id}/bus/analysis.json`} target="_blank" rel="noreferrer">Sources and counts</a></li>
      {/each}
    </ul>
  </details>
{/if}
