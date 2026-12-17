<script>
  import AppLogo from './AppLogo.svelte';
  import { onMount } from 'svelte';
  import AccessibilityWorkspace from './AccessibilityWorkspace.svelte';
  import ConnectivityWorkspace from './ConnectivityWorkspace.svelte';
  import FrequencyWorkspace from './FrequencyWorkspace.svelte';
  import WorkspaceComposition from './WorkspaceComposition.svelte';
  import WorkspaceMetricChart from './WorkspaceMetricChart.svelte';
  import { cities } from './city.js';
  import { coverageLabel } from './scheduled-modes.js';
  import { absoluteFields, analysisModes, loadAnalysisCity, modeDisplay, normalizedFields } from './workspace-analysis.js';

  /** @type {{viewControls: import('svelte').Snippet}} */
  let { viewControls } = $props();
  const views = /** @type {const} */ (['Modal composition', 'Absolute metrics', 'Normalized metrics', 'Scheduled frequency', 'Population proximity', 'Network connectivity']);
  let view = $state(/** @type {typeof views[number]} */ ('Modal composition'));
  /** @type {import('./workspace-analysis.js').AnalysisMode[]} */
  let modes = $state([...analysisModes]);
  /** @type {import('./workspace-analysis.js').MetricKey} */
  let absolute = $state('mapped_km');
  /** @type {import('./workspace-analysis.js').MetricKey} */
  let normalized = $state('km_area');
  /** @type {import('./workspace-analysis.js').AnalysisCity[] | undefined} */
  let data = $state();
  const fields = $derived(view === 'Absolute metrics' ? absoluteFields : normalizedFields);
  const field = $derived(fields.find(({ id }) => id === (view === 'Absolute metrics' ? absolute : normalized)) ?? fields[0]);
  const formatter = new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'UTC' });

  onMount(() => {
    const controller = new AbortController();
    Promise.all(cities.map((city) => loadAnalysisCity(city, controller.signal))).then((result) => {
      if (!controller.signal.aborted) data = result;
    });
    return () => controller.abort();
  });

  /** @param {import('./workspace-analysis.js').AnalysisMode} mode @param {boolean} checked */
  function filterMode(mode, checked) {
    modes = analysisModes.filter((candidate) => candidate === mode ? checked : modes.includes(candidate));
  }
</script>

<main class="analysis-workspace">
  <header class="titlebar">
    <AppLogo />Interchange
    {@render viewControls()}
  </header>
  <div class="workspace-content">
    <h1>Transit analysis</h1>

    <div class="workspace-controls">
      <div class="scale-tools workspace-views" role="group" aria-label="Analysis view">
        {#each views as item (item)}
          <button type="button" aria-pressed={view === item} onclick={() => view = item}>{item}</button>
        {/each}
      </div>
      {#if view === 'Absolute metrics' || view === 'Normalized metrics'}
        <label class="workspace-metric-picker">
          Metric
          <select value={field.id} onchange={(event) => {
            const selected = fields.find(({ id }) => id === event.currentTarget.value);
            if (selected && view === 'Absolute metrics') absolute = selected.id;
            if (selected && view === 'Normalized metrics') normalized = selected.id;
          }}>
            {#each fields as item (item.id)}<option value={item.id}>{item.label}</option>{/each}
          </select>
        </label>
      {/if}
      <fieldset class="workspace-mode-filter">
        <legend>Transit modes</legend>
        {#each analysisModes as mode (mode)}
          <label>
            <input type="checkbox" checked={modes.includes(mode)} onchange={(event) => filterMode(mode, event.currentTarget.checked)} />
            <span class="workspace-mode-code" style:--series-color={modeDisplay[mode].color} aria-hidden="true">{modeDisplay[mode].code}</span>
            {modeDisplay[mode].label}
          </label>
        {/each}
      </fieldset>
    </div>

    {#if modes.length === 0}
      <p role="status">Select a transit mode to compare the three cities.</p>
    {:else if view === 'Network connectivity'}
      <ConnectivityWorkspace {modes} />
    {:else if view === 'Population proximity'}
      <AccessibilityWorkspace {modes} />
    {:else if view === 'Scheduled frequency'}
      <FrequencyWorkspace {modes} />
    {:else if !data}
      <p role="status">Loading transit metrics…</p>
    {:else}
      {#if view === 'Modal composition'}
        <p class="workspace-reading-note">Each bar shows shares of the available values for the selected modes. Stripes mark partial coverage. The modes use different snapshot dates.</p>
        <WorkspaceComposition cities={data} {modes} metric="mapped_km" heading="Share of mapped route length" />
        <WorkspaceComposition cities={data} {modes} metric="stops" heading="Share of stations and boarding points" />
      {:else}
        <p class="workspace-reading-note">Stripes mark partial coverage. The modes use different snapshot dates.</p>
        <WorkspaceMetricChart cities={data} {modes} {field} />
      {/if}
      <details class="analysis-method workspace-sources">
        <summary>Data coverage and snapshot dates</summary>
        {#each data as city (city.id)}
          <h2>{city.name}</h2>
          <ul>
            {#each modes as mode (mode)}
              {@const source = city.data[mode]}
              <li>
                <strong>{modeDisplay[mode].label}</strong> · {coverageLabel(source.status)}
                {#if source.dates} · {formatter.formatRange(new Date(source.dates[0]), new Date(source.dates[1]))}{/if}
                {#if source.note}<span> · {source.note}</span>{/if}
                {#if source.status !== 'unavailable'}
                  <a href={`${import.meta.env.BASE_URL}data/${city.id}/${source.file}`}>Source record</a>
                {/if}
              </li>
            {/each}
          </ul>
        {/each}
      </details>
      <details class="analysis-method workspace-sources">
        <summary>Counting and normalization</summary>
        <p>Metro and commuter rail use physical rail stations. Bus, tram and ferry use published boarding-point IDs, which can count opposite directions or operator records separately.</p>
        <p>Length measures mapped route geometry clipped to GHSL. Mode shares sum the separately measured modes. Shared corridors and interchanges can contribute to multiple modes. Normalized values use each full GHSL urban centre’s area or population.</p>
      </details>
    {/if}
  </div>
</main>
