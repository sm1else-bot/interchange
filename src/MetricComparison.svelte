<script>
  import { scaleLinear } from 'd3';
  import { cityColor, formatValue, formatDifference } from './analytics.js';

  /** @type {{
   * left: { city_id: string, name: string },
   * right: { city_id: string, name: string },
   * metrics: { label: string, unit: string, a: number, b: number }[],
   * label: string,
   * normalized: boolean,
   * }} */
  let { left, right, metrics, label, normalized } = $props();
  const rows = $derived(metrics.map(({ label, unit, a, b }) => {
    const scale = scaleLinear().domain([0, Math.max(a, b) || 1]).nice(3).range([0, 260]);
    return { label, unit, a, b, scale, ticks: scale.ticks(3) };
  }));
</script>

<div class="metric-layout">
  <div class="metric-bars" aria-label={label}>
    <p class="analysis-key">
      <span style:--swatch={cityColor(left.city_id)}>{left.name} · Left</span>
      <span style:--swatch={cityColor(right.city_id)}>{right.name} · Right</span>
    </p>
    {#each rows as { label: title, unit, a, b, scale, ticks } (title)}
      <div class="metric-row">
        <div><strong>{title}</strong><small>{unit}</small></div>
        <svg viewBox="0 0 296 39" preserveAspectRatio="xMinYMid meet" role="img" aria-label={`${title}: ${left.name} ${formatValue(a)}, ${right.name} ${formatValue(b)} ${unit}`}>
          {#each ticks as tick (tick)}
            <line x1={scale(tick) + 12} x2={scale(tick) + 12} y1="2" y2="27" stroke="#b1bac6" />
            <text x={scale(tick) + 12} y="37" text-anchor="middle">{formatValue(tick)}</text>
          {/each}
          <rect x="12" y="4" width={scale(a)} height="9" fill={cityColor(left.city_id)}><title>{left.name} · {formatValue(a)} {unit}</title></rect>
          <rect x="12" y="16" width={scale(b)} height="9" fill={cityColor(right.city_id)}><title>{right.name} · {formatValue(b)} {unit}</title></rect>
        </svg>
      </div>
    {/each}
  </div>

  <div class="analysis-table-wrap">
    <table class="analysis-table">
      <caption>{normalized ? `Difference relative to ${left.name} (left)` : 'Absolute values'}</caption>
      <thead>
        <tr><th scope="col">Metric</th><th scope="col">Unit</th><th scope="col">{left.name}</th><th scope="col">{right.name}</th>
          {#if normalized}<th scope="col">Difference</th>{/if}
        </tr>
      </thead>
      <tbody>
        {#each rows as { label: title, unit, a, b } (title)}
          <tr>
            <th scope="row">{title}</th><td>{unit}</td>
            <td title={`${formatValue(a)} ${unit}`}>{formatValue(a)}</td>
            <td title={`${formatValue(b)} ${unit}`}>{formatValue(b)}</td>
            {#if normalized}<td>{formatDifference(a, b)}</td>{/if}
          </tr>
        {/each}
      </tbody>
    </table>
    {#if normalized}<p class="analysis-note">Denominators are the whole GHSL urban centre. A zero reference has no percentage difference.</p>{/if}
  </div>
</div>
