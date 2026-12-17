<script>
  import { formatValue } from './analytics.js';
  import { analysisValue, formatCompositionShare, modeDisplay, sharesOfAvailable } from './workspace-analysis.js';

  /** @type {{
   * cities: import('./workspace-analysis.js').AnalysisCity[],
   * modes: import('./workspace-analysis.js').AnalysisMode[],
   * metric: 'mapped_km' | 'stops', heading: string,
   * }} */
  let { cities, modes, metric, heading } = $props();
  const id = $props.id();
  const unit = $derived(metric === 'mapped_km' ? 'km' : 'stations / boarding points');
  const rows = $derived(cities.map((city) => {
    const values = modes.map((mode) => analysisValue(city.data[mode], metric));
    const { shares, total } = sharesOfAvailable(values);
    const entries = modes.map((mode, index) => ({
      mode, value: values[index], share: shares[index], partial: city.data[mode].status === 'partial',
    }));
    return { city, entries, total, limited: entries.some((entry) => entry.value === null || entry.partial) };
  }));
</script>

<section class="workspace-chart" aria-labelledby={id}>
  <h2 {id}>{heading}</h2>
  <div class="workspace-stack" aria-label={heading}>
    <div class="workspace-stack-axis" aria-hidden="true">
      {#each [0, 25, 50, 75, 100] as tick (tick)}
        <span style:left={`${tick}%`}>{tick}%</span>
      {/each}
    </div>
    {#each rows as { city, entries, total, limited } (city.id)}
      <div class="workspace-stack-row">
        <strong>{city.name}</strong>
        <div class="workspace-stack-track" role="img" aria-label={`${city.name} · ${entries.map(({ mode, value, share, partial }) =>
          `${modeDisplay[mode].label} ${value === null ? 'unavailable' : share === null ? '0' : formatCompositionShare(share)}${partial ? ', partial' : ''}`).join('; ')}`}>
          {#if total === 0}
            <span class="workspace-empty-bar">{entries.some((entry) => entry.value === null) ? 'No positive values available' : 'Zero across selected modes'}</span>
          {:else}
            {#each entries as { mode, share, partial } (mode)}
              {#if share}
                <span class="workspace-segment" class:workspace-partial={partial}
                  style:width={`${share * 100}%`} style:--series-color={modeDisplay[mode].color}
                  title={`${modeDisplay[mode].label} · ${formatCompositionShare(share)}${partial ? ' · Partial' : ''}`}>
                  {#if share >= 0.09}{modeDisplay[mode].code}{#if share >= 0.24} · {formatCompositionShare(share)}{/if}{/if}
                </span>
              {/if}
            {/each}
          {/if}
        </div>
        <span class="workspace-stack-total">
          {entries.every((entry) => entry.value === null) ? 'Unavailable' : `${formatValue(total, metric === 'mapped_km' && total > 0 ? 2 : 0)}${metric === 'mapped_km' ? ' km' : ''}`}
          {#if limited && entries.some((entry) => entry.value !== null)}<small>Available data only</small>{/if}
        </span>
      </div>
    {/each}
  </div>

  <details class="analysis-method">
    <summary>Shares and values</summary>
    <table class="analysis-table workspace-data-table">
      <caption>Share and measured value in {unit}</caption>
      <thead><tr><th scope="col">Mode</th>{#each cities as city (city.id)}<th scope="col">{city.name}</th>{/each}</tr></thead>
      <tbody>
        {#each modes as mode, index (mode)}
          <tr>
            <th scope="row">{modeDisplay[mode].label}</th>
            {#each rows as { city, entries } (city.id)}
              {@const entry = entries[index]}
              <td>
                {#if entry.value === null}
                  Unavailable
                {:else}
                  {entry.share === null ? '—' : formatCompositionShare(entry.share)}
                  <small>{formatValue(entry.value, metric === 'mapped_km' && entry.value > 0 ? 2 : 0)}{entry.partial ? ' · Partial' : ''}</small>
                {/if}
              </td>
            {/each}
          </tr>
        {/each}
      </tbody>
    </table>
  </details>
</section>
