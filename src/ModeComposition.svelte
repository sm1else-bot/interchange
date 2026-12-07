<script>
  import { arc, pie, scaleLinear } from 'd3';
  import { modeColors, modeLabels, cityColor, formatShare, formatValue } from './analytics.js';

  /** @typedef {import('./analytics.js').RailMode} RailMode */
  /** @typedef {import('./analytics.js').ModeTarget} ModeTarget */
  /** @typedef {{mode: RailMode, length: number, stations: number}} Slice */
  /** @type {{
   * left: import('./analytics.js').RailAnalysis,
   * right: import('./analytics.js').RailAnalysis,
   * modes: RailMode[],
   * isolated?: RailMode,
   * onPreview: (target?: ModeTarget) => void,
   * onSelect: (mode: RailMode) => void,
   * }} */
  let { left, right, modes, isolated, onPreview, onSelect } = $props();

  const layoutPie = (/** @type {() => import('d3').Pie<unknown, Slice>} */ (pie))().sort(null).value((item) => item.length);
  const donutPath = (/** @type {() => import('d3').Arc<unknown, import('d3').PieArcDatum<Slice>>} */ (arc))()
    .innerRadius(24).outerRadius(40);

  const compositions = $derived((/** @type {const} */ (['left', 'right'])).map((side) => {
    const city = side === 'left' ? left : right;
    const slices = modes.map((mode) => ({ mode, length: city.modes[mode].mapped_km, stations: city.modes[mode].stations }));
    const totalLength = slices.reduce((sum, item) => sum + item.length, 0);
    const totalStations = slices.reduce((sum, item) => sum + item.stations, 0);
    const width = scaleLinear().domain([0, totalStations || 1]).range([0, 100]);
    return { side, city, arcs: layoutPie(slices), slices, totalLength, totalStations, width };
  }));

  /** @param {number} value @param {number} total */
  const share = (value, total) => total ? formatShare(value / total) : '—';

  /** @param {KeyboardEvent} event @param {RailMode} mode */
  function activate(event, mode) {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    event.preventDefault();
    onSelect(mode);
  }
</script>

<div class="composition-layout">
  {#each compositions as { side, city, arcs, slices, totalLength, totalStations, width } (side)}
    <section class="composition-city" aria-label={`${city.name}, ${side} composition`}>
      <h3 class="composition-heading" style:--swatch={cityColor(city.city_id)}>{city.name} · {side === 'left' ? 'Left' : 'Right'}</h3>
      <div class="composition-plots">
        <figure>
          <figcaption>Mapped route length</figcaption>
          <svg class="composition-donut" viewBox="-43 -43 86 86" role="group" aria-label={`Mapped route length shares for ${city.name}`}>
            {#each arcs as slice (slice.data.mode)}
              {@const { mode, length } = slice.data}
              {@const label = `${modeLabels[mode]} · ${formatValue(length)} km · ${share(length, totalLength)}`}
              <path d={donutPath(slice) ?? ''} fill={modeColors[mode]} role="button" tabindex="0"
                aria-label={label} aria-pressed={isolated === mode}
                onpointerenter={() => onPreview({ side, mode })} onpointerleave={() => onPreview()}
                onfocus={() => onPreview({ side, mode })} onblur={() => onPreview()}
                onclick={() => onSelect(mode)} onkeydown={(event) => activate(event, mode)}>
                <title>{label}</title>
              </path>
            {/each}
          </svg>
          <small>{formatValue(totalLength, 2)} km across shown modes</small>
        </figure>
        <figure>
          <figcaption>Physical station shares</figcaption>
          <div class="station-composition" role="group" aria-label={`Station shares for ${city.name}`}>
            {#each slices as { mode, stations } (mode)}
              {@const label = `${modeLabels[mode]} · ${formatValue(stations)} stations · ${share(stations, totalStations)}`}
              <button type="button" aria-label={label} title={label} aria-pressed={isolated === mode}
                style:width={`${width(stations)}%`} style:background={modeColors[mode]}
                onpointerenter={() => onPreview({ side, mode })} onpointerleave={() => onPreview()}
                onfocus={() => onPreview({ side, mode })} onblur={() => onPreview()}
                onclick={() => onSelect(mode)}></button>
            {/each}
          </div>
          <small>{formatValue(totalStations)} station memberships across shown modes</small>
        </figure>
      </div>
      <ul class="composition-key">
        {#each slices as { mode, length, stations } (mode)}
          <li style:--swatch={modeColors[mode]}><strong>{modeLabels[mode]}</strong> {share(length, totalLength)} of length · {share(stations, totalStations)} of stations</li>
        {/each}
      </ul>
    </section>
  {/each}
</div>
<p class="analysis-note">Length shares divide each mode’s mapped kilometres by the sum across shown modes. Station shares use the sum of distinct station counts within each shown mode. Cross-mode overlaps can contribute to both shares.</p>
