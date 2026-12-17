<script>
  import { scaleLinear } from 'd3';
  import { cityColor, formatValue } from './analytics.js';
  import { analysisValue, modeDisplay } from './workspace-analysis.js';

  /** @type {{
   * cities: import('./workspace-analysis.js').AnalysisCity[],
   * modes: import('./workspace-analysis.js').AnalysisMode[],
   * field: {id: import('./workspace-analysis.js').ChartMetricKey, label: string, unit: string},
   * describe?: (cityId: string, mode: import('./workspace-analysis.js').AnalysisMode) => string | undefined,
   * }} */
  let { cities, modes, field, describe } = $props();
  const id = $props.id();
  let perMode = $state(false);
  const groups = $derived(modes.map((mode) => ({
    mode,
    rows: cities.map((city) => ({ city, value: analysisValue(city.data[mode], field.id), status: city.data[mode].status })),
  })));
  /** @param {(number | null)[]} values */
  const metricScale = (values) => scaleLinear().domain([0, Math.max(0, ...values.map((value) => value ?? 0)) || 1]).nice(4).range([0, 100]);
  const sharedScale = $derived(metricScale(groups.flatMap(({ rows }) => rows.map(({ value }) => value))));
  /** @param {number | null} value */
  const display = (value) => value === null ? 'Unavailable' : value > 0 && value < 0.01 ? '<0.01' :
    formatValue(value, Number.isInteger(value) ? 0 : 2);
</script>

<section class="workspace-chart" aria-labelledby={id}>
  <h2 {id}>{field.label}</h2>
  <p class="workspace-unit">{field.unit}</p>
  <div class="workspace-metric-tools">
    <div class="workspace-metric-legend analysis-key" aria-label="Cities">
      {#each cities as city (city.id)}<span style:--swatch={cityColor(city.id)}>{city.name}</span>{/each}
    </div>
    <div class="scale-tools workspace-scale" role="group" aria-label="Chart scale">
      <button type="button" aria-pressed={!perMode} onclick={() => perMode = false}>Shared scale</button>
      <button type="button" aria-pressed={perMode} onclick={() => perMode = true}>Scale by mode</button>
    </div>
  </div>
  <p class="workspace-scale-note">{perMode ? 'Each mode uses its own axis. Compare bar lengths within a mode.' : 'All bars use the same zero-based axis.'}</p>

  <div class="workspace-metrics">
    {#if !perMode}{@render axis(sharedScale)}{/if}

    {#each groups as { mode, rows } (mode)}
      {@const scale = perMode ? metricScale(rows.map(({ value }) => value)) : sharedScale}
      {@const ticks = scale.ticks(4)}
      <section class="workspace-metric-group" aria-label={modeDisplay[mode].label}>
        <h3><span class="workspace-mode-code" style:--series-color={modeDisplay[mode].color}>{modeDisplay[mode].code}</span>{modeDisplay[mode].label}</h3>
        {#if perMode}{@render axis(scale)}{/if}
        {#each rows as { city, value, status } (city.id)}
          <div class="workspace-metric-row">
            <span>{city.name}</span>
            <div class="workspace-metric-track" aria-hidden="true">
              {#each ticks as tick (tick)}<i style:left={`${scale(tick)}%`}></i>{/each}
              {#if value !== null && value > 0}
                <span class="workspace-metric-bar" class:workspace-partial={status === 'partial'}
                  style:width={`${scale(value)}%`} style:--series-color={cityColor(city.id)}></span>
              {:else if value === 0}
                <i class="workspace-zero-mark"></i>
              {/if}
            </div>
            <span class="workspace-metric-number" title={value !== null ? formatValue(value) : undefined}>
              {value === null && status === 'no-service' ? 'No service' : display(value)}
              {#if value !== null && status === 'partial'}<small>Partial</small>{/if}
              {#if value !== null && status === 'no-service'}<small>No service</small>{/if}
              {#if describe}<small>{describe(city.id, mode)}</small>{/if}
            </span>
          </div>
        {/each}
      </section>
    {/each}
  </div>
</section>


{#snippet axis(scale = sharedScale)}
  <div class="workspace-metric-axis" aria-hidden="true">
    {#each scale.ticks(4) as tick (tick)}
      <span style:left={`${scale(tick)}%`}>{formatValue(tick)}</span>
    {/each}
  </div>
{/snippet}
