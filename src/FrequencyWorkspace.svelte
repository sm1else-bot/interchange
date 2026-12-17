<script>
  import { onMount } from 'svelte';
  import { formatValue } from './analytics.js';
  import { cities } from './city.js';
  import { frequencyCity, frequencyFields, loadFrequency, loadFrequencyRoutes, serviceTime } from './frequency-analysis.js';
  import { coverageLabel } from './scheduled-modes.js';
  import { modeDisplay } from './workspace-analysis.js';
  import WorkspaceMetricChart from './WorkspaceMetricChart.svelte';

  /** @typedef {import('./workspace-analysis.js').AnalysisMode} AnalysisMode */
  /** @typedef {import('./frequency-analysis.js').ScheduleSnapshot} ScheduleSnapshot */
  /** @type {{modes: AnalysisMode[]}} */
  let { modes } = $props();
  let metric = $state('departures');
  let routeCity = $state(cities[0].id);
  /** @type {AnalysisMode} */
  let routeModeChoice = $state('subway');
  let routeOpen = $state(false);
  let query = $state('');
  let routeError = $state(false);
  /** @type {import('./frequency-analysis.js').ScheduleRoutes | undefined} */
  let routeData = $state();
  /** @type {(ScheduleSnapshot | undefined)[] | undefined} */
  let snapshots = $state();
  const field = $derived(frequencyFields.find(({ id }) => id === metric) ?? frequencyFields[0]);
  const chartCities = $derived(cities.map((city, index) => frequencyCity(city, snapshots?.[index])));
  const routeMode = $derived(modes.includes(routeModeChoice) ? routeModeChoice : modes[0]);
  const routeRows = $derived(routeData?.city_id === routeCity ? routeData.modes[routeMode] ?? [] : []);
  const matches = $derived(routeRows.filter((row) =>
    `${row.number ?? ''} ${row.name} ${row.operator ?? ''} ${row.id}`.toLowerCase().includes(query.toLowerCase().trim())));
  const dateFormat = new Intl.DateTimeFormat('en-US', { dateStyle: 'full', timeZone: 'UTC' });
  const dates = $derived([...new Set(snapshots?.flatMap((snapshot) => snapshot ? [snapshot.service_date] : []) ?? [])]);
  let page = $state(0);
  const pageSize = 25;
  const lastPage = $derived(Math.max(0, Math.ceil(matches.length / pageSize) - 1));
  const visiblePage = $derived(Math.min(page, lastPage));

  onMount(() => {
    const controller = new AbortController();
    Promise.all(cities.map((city) => loadFrequency(city, controller.signal))).then((result) => {
      if (!controller.signal.aborted) snapshots = result;
    });
    return () => controller.abort();
  });

  $effect(() => {
    if (!routeOpen) return;
    const controller = new AbortController();
    routeError = false;
    loadFrequencyRoutes(routeCity, controller.signal).then((result) => {
      if (!controller.signal.aborted) routeData = result;
    }).catch(() => {
      if (!controller.signal.aborted) routeError = true;
    });
    return () => controller.abort();
  });

  /** @param {string} city @param {AnalysisMode | 'combined'} mode */
  function describe(city, mode) {
    if (mode === 'combined') return undefined;
    const row = snapshots?.[cities.findIndex(({ id }) => id === city)]?.modes[mode];
    if (field.id === 'span_hours' && row?.first_seconds != null && row.last_seconds != null) {
      return `${serviceTime(row.first_seconds)} to ${serviceTime(row.last_seconds)}`;
    }
    if (field.id === 'peak_headway' && row?.peak_intervals) return `${formatValue(row.peak_intervals)} intervals`;
    if (field.id === 'off_peak_headway' && row?.off_peak_intervals) return `${formatValue(row.off_peak_intervals)} intervals`;
    return undefined;
  }

  /** @param {number | null} value */
  const stat = (value) => value === null ? 'Unavailable' : formatValue(value, Number.isInteger(value) ? 0 : 2);
</script>

{#if !snapshots}
  <p role="status">Loading scheduled service metrics…</p>
{:else}
  <div class="workspace-controls frequency-controls">
    <label class="workspace-metric-picker">
      Metric
      <select bind:value={metric}>
        {#each frequencyFields as item (item.id)}<option value={item.id}>{item.label}</option>{/each}
      </select>
    </label>
    {#each dates as date (date)}
      <span>{dateFormat.format(new Date(date))} · Local service day</span>
    {/each}
  </div>
  <p class="workspace-reading-note">Published schedules describe planned service. Peak is 07:00–10:00 and 16:00–19:00. Off-peak is 10:00–16:00. Stripes mark partial coverage.</p>
  <WorkspaceMetricChart cities={chartCities} {modes} {field} {describe} />

  <details class="analysis-method workspace-sources" bind:open={routeOpen}>
    <summary>Route headways and service spans</summary>
    {#if routeOpen}
      <div class="workspace-controls frequency-route-controls">
        <label>City <select bind:value={routeCity} onchange={() => { page = 0; query = ''; }}>
          {#each cities as city (city.id)}<option value={city.id}>{city.name}</option>{/each}
        </select></label>
        <label>Mode <select value={routeMode} onchange={(event) => {
          const selected = modes.find((mode) => mode === event.currentTarget.value);
          if (selected) routeModeChoice = selected;
          page = 0;
          query = '';
        }}>
          {#each modes as mode (mode)}<option value={mode}>{modeDisplay[mode].label}</option>{/each}
        </select></label>
        <label>Search routes <input type="search" bind:value={query} oninput={() => page = 0} /></label>
      </div>
      {#if routeError}
        <p role="status">Route timetable metrics are unavailable.</p>
      {:else if routeData?.city_id !== routeCity}
        <p role="status">Loading route schedules…</p>
      {:else if matches.length === 0}
        <p role="status">{routeRows.length ? 'No matching routes.' : 'No published route timetable metrics for this city and mode.'}</p>
      {:else}
        <div class="analysis-table-wrap">
          <table class="analysis-table frequency-route-table">
            <caption>Scheduled departures and headways by route. Span endpoints are local times.</caption>
            <thead><tr>
              <th scope="col">Route</th><th scope="col">Departures</th><th scope="col">Peak (min)</th>
              <th scope="col">Off-peak (min)</th><th scope="col">First boarding</th><th scope="col">Last boarding</th>
            </tr></thead>
            <tbody>
              {#each matches.slice(visiblePage * pageSize, (visiblePage + 1) * pageSize) as route (route.id)}
                <tr>
                  <th scope="row">{#if route.number && route.number !== route.name}{route.number} · {/if}{route.name}{#if route.operator}<small>{route.operator}</small>{/if}</th>
                  <td>{stat(route.departures)}{#if route.headway_only_windows && route.departures !== null}<small>Partial</small>{/if}</td>
                  <td>{stat(route.peak_headway)}</td><td>{stat(route.off_peak_headway)}</td>
                  <td>{serviceTime(route.first_seconds)}</td><td>{serviceTime(route.last_seconds)}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
        <div class="scale-tools frequency-pagination" role="group" aria-label="Route results">
          <button type="button" disabled={visiblePage === 0} onclick={() => page = visiblePage - 1}>Previous</button>
          <span>{visiblePage * pageSize + 1}–{Math.min((visiblePage + 1) * pageSize, matches.length)} of {matches.length} routes</span>
          <button type="button" disabled={visiblePage === lastPage} onclick={() => page = visiblePage + 1}>Next</button>
        </div>
      {/if}
    {/if}
  </details>

  <details class="analysis-method workspace-sources">
    <summary>Timetable sources and coverage</summary>
    {#each cities as city, index (city.id)}
      {@const snapshot = snapshots[index]}
      <h2>{city.name}</h2>
      {#if snapshot}
        <ul>
          {#each modes as mode (mode)}
            {@const source = snapshot.modes[mode]}
            <li><strong>{modeDisplay[mode].label}</strong> · {coverageLabel(source.status)}{source.note ? ` · ${source.note}` : ''}</li>
          {/each}
        </ul>
        <ul>
          {#each snapshot.feeds.filter((feed) => feed.modes.some((mode) => modes.includes(mode))) as feed (feed.file + feed.url)}
            <li>{feed.file} · {(feed.retrieved_at_utc ?? feed.retrieved_date)?.slice(0, 10)} · <a href={feed.catalog_url ?? feed.url}>Source</a></li>
          {/each}
        </ul>
        <a href={`${import.meta.env.BASE_URL}data/${city.id}/frequency.json`}>Calculation and source record</a>
      {:else}
        <p>Timetable metrics are unavailable for this city.</p>
      {/if}
    {/each}
  </details>

  <details class="analysis-method workspace-sources">
    <summary>How frequency is calculated</summary>
    <p>A scheduled trip counts once if it boards at a stop inside the GHSL urban centre with an onward alighting call. Calendar exceptions apply to the Wednesday service date. Times after 24:00 remain attached to that service day and appear with a day offset.</p>
    <p>Headways use the busiest in-boundary boarding stop per route and direction. The median pools successive intervals with both departures inside the same peak or off-peak window. Daily span measures earliest to latest boarding across covered services, including gaps between runs.</p>
    <p>Exact GTFS frequency schedules expand to timed departures. Headway-only windows contribute nominal intervals and a service window, without adding inferred timed trips. Per-resident rates use the full GHSL population.</p>
  </details>
{/if}
