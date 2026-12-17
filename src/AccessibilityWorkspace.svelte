<script>
  import { onMount } from 'svelte';
  import { accessDistances, accessFields, accessMetrics, loadAccessibility, accessibilityPath } from './accessibility.js';
  import { cities } from './city.js';
  import { formatValue } from './analytics.js';
  import { coverageLabel } from './scheduled-modes.js';
  import { analysisModes, modeDisplay } from './workspace-analysis.js';
  import WorkspaceMetricChart from './WorkspaceMetricChart.svelte';

  /** @typedef {import('./workspace-analysis.js').AnalysisMode} AnalysisMode */
  /** @type {{modes: AnalysisMode[]}} */
  let { modes } = $props();
  let distance = $state(/** @type {import('./accessibility.js').AccessDistance} */ (800));
  let metric = $state('access_population_share');
  /** @type {(import('./accessibility.js').AccessibilityData | undefined)[] | undefined} */
  let data = $state();
  const field = $derived(accessFields.find((entry) => entry.id === metric) ?? accessFields[0]);
  const chartCities = $derived(cities.map((city, index) => {
    const result = data?.[index];
    const byMode = /** @type {Record<AnalysisMode, import('./workspace-analysis.js').ModeData>} */ (
      Object.fromEntries(analysisModes.map((mode) => [mode, accessMetrics(result, [mode], distance)]))
    );
    return { id: city.id, name: city.name, data: { ...byMode, combined: accessMetrics(result, modes, distance) } };
  }));
  const chartModes = $derived([/** @type {const} */ ('combined'), ...modes]);

  onMount(() => {
    const controller = new AbortController();
    Promise.all(cities.map((city) => loadAccessibility(city.id, controller.signal).catch(() => undefined))).then((result) => {
      if (!controller.signal.aborted) data = result;
    });
    return () => controller.abort();
  });
</script>

{#if !data}
  <p role="status">Loading population proximity estimates…</p>
{:else}
  <div class="workspace-controls frequency-controls">
    <label class="workspace-metric-picker">Distance
      <select bind:value={distance}>
        {#each accessDistances as option (option)}<option value={option}>{formatValue(option)} m</option>{/each}
      </select>
    </label>
    <label class="workspace-metric-picker">Metric
      <select bind:value={metric}>
        {#each accessFields as option (option.id)}<option value={option.id}>{option.label}</option>{/each}
      </select>
    </label>
  </div>
  <p class="workspace-reading-note">Straight-line proximity estimates. The combined row counts overlapping catchments once. Stripes mark partial coverage.</p>
  <WorkspaceMetricChart cities={chartCities} modes={chartModes} {field} />

  <details class="analysis-method workspace-sources">
    <summary>Population, land and transit source coverage</summary>
    {#each cities as city, index (city.id)}
      {@const result = data[index]}
      <h2>{city.name}</h2>
      {#if result}
        <p>{formatValue(Math.round(result.totals.population))} raster-estimated residents · {formatValue(result.totals.land_km2, 2)} km² of raster-estimated land.</p>
        {#if result.missing_population_on_land_km2 > 0 || result.missing_land_grid_km2 > 0}
          <p>Land with no population value covers {formatValue(result.missing_population_on_land_km2, 2)} km². Areas without land raster values cover {formatValue(result.missing_land_grid_km2, 2)} km².</p>
        {/if}
        <ul>
          {#each modes as mode (mode)}
            {@const source = result.modes[mode]}
            <li><strong>{modeDisplay[mode].label}</strong> · {coverageLabel(source.status)} · {formatValue(source.points)} boarding locations{source.note ? ` · ${source.note}` : ''}</li>
          {/each}
        </ul>
        <a href={`${accessibilityPath(city.id)}analysis.json`}>Calculation and source record</a>
      {:else}
        <p>Population proximity data are unavailable for this city.</p>
      {/if}
    {/each}
  </details>
  <details class="analysis-method workspace-sources">
    <summary>What the estimates measure</summary>
    <p>Population comes from GHS-POP R2023A v1.0 (2025, 100 m). Land comes from GHS-LAND R2022A v1.0 (2018, 100 m). Local UTM distances define circular catchments. Within the GHSL boundary, 20 m equal-area samples distribute population and land uniformly within each source cell.</p>
    <p>Distance is measured directly to mapped stops or rail station points. It does not account for street paths, station entrances, physical barriers, service quality or access for people with disabilities.</p>
  </details>
{/if}
