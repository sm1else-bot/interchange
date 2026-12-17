<script>
  import { onMount } from 'svelte';
  import { formatValue } from './analytics.js';
  import { cities } from './city.js';
  import { connectivityFields, connectivityPath, connectivityResult, loadConnectivity } from './connectivity.js';
  import { coverageLabel } from './scheduled-modes.js';
  import { modeDisplay } from './workspace-analysis.js';
  import ConnectivityDistribution from './ConnectivityDistribution.svelte';
  import WorkspaceMetricChart from './WorkspaceMetricChart.svelte';

  /** @type {{modes: import('./workspace-analysis.js').AnalysisMode[]}} */
  let { modes } = $props();
  let model = $state(/** @type {import('./connectivity.js').TransferModel} */ ('documented'));
  let metric = $state('largest_component_share');
  /** @type {(import('./connectivity.js').ConnectivityData | undefined)[] | undefined} */
  let data = $state();
  const field = $derived(connectivityFields.find((item) => item.id === metric) ?? connectivityFields[0]);
  const rows = $derived(cities.map((city, index) => {
    const result = connectivityResult(data?.[index], modes, model);
    return { ...city, ...result };
  }));
  const chartCities = $derived(rows.map(({ id, name, values, status, file }) => ({
    id, name, data: { combined: { values, status, file } },
  })));

  onMount(() => {
    const controller = new AbortController();
    Promise.all(cities.map((city) => loadConnectivity(city.id, controller.signal).catch(() => undefined))).then((result) => {
      if (!controller.signal.aborted) data = result;
    });
    return () => controller.abort();
  });

  /** @param {string} id */
  function describe(id) {
    const profile = rows.find((row) => row.id === id)?.profile;
    if (!profile) return undefined;
    if (field.id === 'largest_component_share') {
      return `${formatValue(profile.largest_component_points)} of ${formatValue(profile.boarding_points ?? 0)} points`;
    }
    if (field.id === 'median_transfers') return `${profile.sampled_pairs - profile.transfer_bins[5]} reachable pairs`;
    return undefined;
  }
</script>

{#if !data}
  <p role="status">Loading network connectivity…</p>
{:else}
  <div class="workspace-controls frequency-controls">
    <div class="scale-tools workspace-views" role="group" aria-label="Transfer model">
      <button type="button" aria-pressed={model === 'documented'} onclick={() => model = 'documented'}>Same-site and documented</button>
      <button type="button" aria-pressed={model === 'walking'} onclick={() => model = 'walking'}>Include inferred walking · 250 m</button>
    </div>
    <label class="workspace-metric-picker">Metric
      <select bind:value={metric}>
        {#each connectivityFields as option (option.id)}<option value={option.id}>{option.label}</option>{/each}
      </select>
    </label>
  </div>
  <p class="workspace-reading-note">Components group boarding points without regard to direction. The transfer sample follows ordered ride patterns.</p>
  <WorkspaceMetricChart cities={chartCities} modes={['combined']} {field} {describe} />
  <ConnectivityDistribution {rows} />

  <details class="analysis-method workspace-sources">
    <summary>Graph construction and transfer rules</summary>
    <dl>
      <div><dt>Ride links</dt><dd>Consecutive published boarding calls form directed links within each pattern. Rail aliases collapse to their existing physical station IDs. Surface stops retain their feed-scoped IDs. Exterior stops and gateways are excluded as boarding locations. A through ride can link two inside calls across an exterior segment.</dd></div>
      <div><dt>Same site and documented links</dt><dd>Separate routes can connect at a shared site. Published station complexes, documented interchanges and curated Chennai links connect distinct sites. Direction-specific GTFS links keep their direction. The location counts group sites linked by documentation, with or without the walking option.</dd></div>
      <div><dt>Inferred walking</dt><dd>The optional model adds two-way links up to 250 m straight-line WGS84 distance between different sites with a route choice. Inferred links exclude documented site pairs and published prohibitions. Street paths, fares and barriers are outside this scenario.</dd></div>
      <div><dt>Sampled transfers</dt><dd>Up to 16 origins and 24 destinations per origin are sampled from included boarding sites with a fixed seed. Both policies use the same pairs. The search starts and ends with a ride, permits one transfer link between rides, and counts every boarding after the first. Medians use reachable pairs. The distribution includes unreachable pairs.</dd></div>
      <div><dt>Component and pair counts</dt><dd>Components count structural groups in the underlying undirected graph, including isolated sites. Route pairs count distinct route combinations with at least one allowed transfer opportunity. The direction-aware sample can still contain unreachable pairs inside a weak component.</dd></div>
      <div><dt>What the graph represents</dt><dd>The graph uses scheduled pattern coverage across the pinned snapshots, with no common service day, timetable coordination, walking paths or fare rules. The results describe connectivity in this model rather than passenger travel time or operational reliability.</dd></div>
    </dl>
  </details>

  <details class="analysis-method workspace-sources">
    <summary>Included sources and coverage</summary>
    {#each cities as city, index (city.id)}
      {@const source = data[index]}
      <h2>{city.name}</h2>
      {#if source}
        <ul>
          {#each modes as mode (mode)}
            {@const coverage = source.modes[mode]}
            <li><strong>{modeDisplay[mode].label}</strong> · {coverageLabel(coverage.status)}{coverage.note ? ` · ${coverage.note}` : ''}</li>
          {/each}
        </ul>
        <a href={connectivityPath(city.id)}>Calculation and input record</a>
      {:else}
        <p>Connectivity data are unavailable for this city.</p>
      {/if}
    {/each}
  </details>
{/if}
