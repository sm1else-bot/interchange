<script>
  import { modeColors, modeLabels, formatValue } from './analytics.js';
  import { formatCompositionShare, sharesOfAvailable } from './workspace-analysis.js';

  /** @typedef {import('./analytics.js').RailMode} RailMode */
  /** @typedef {import('./analytics.js').ModeTarget} ModeTarget */
  /** @type {{
   * left: import('./analytics.js').RailAnalysis,
   * right: import('./analytics.js').RailAnalysis,
   * modes: RailMode[],
   * isolated?: RailMode,
   * onPreview: (target?: ModeTarget) => void,
   * onSelect: (mode: RailMode) => void,
   * }} */
  let { left, right, modes, isolated, onPreview, onSelect } = $props();

  const metrics = /** @type {const} */ ([
    { field: 'mapped_km', label: 'Mapped route length', unit: 'km' },
    { field: 'stations', label: 'Physical stations', unit: 'stations' },
  ]);
  const pair = $derived(/** @type {const} */ ([{ side: 'left', city: left }, { side: 'right', city: right }]));
</script>

<p class="analysis-key">
  {#each modes as mode (mode)}<span style:--swatch={modeColors[mode]}>{modeLabels[mode]}</span>{/each}
</p>
<div class="drawer-composition">
  {#each metrics as { field, label, unit } (field)}
    <section aria-label={label}>
      <h3>{label}</h3>
      {#each pair as { side, city } (side)}
        {@const values = modes.map((mode) => city.modes[mode][field])}
        {@const { total, shares } = sharesOfAvailable(values)}
        <div class="drawer-composition-row">
          <strong>{city.name}</strong>
          <div class="station-composition" role="group" aria-label={`${label} shares for ${city.name}`}>
            {#each modes as mode, index (mode)}
              {@const share = shares[index]}
              {#if share}
                {@const description = `${modeLabels[mode]} · ${formatValue(values[index])} ${unit} · ${formatCompositionShare(share)}`}
                <button type="button" aria-label={description} title={description} aria-pressed={isolated === mode}
                  style:width={`${share * 100}%`} style:background={modeColors[mode]}
                  onpointerenter={() => onPreview({ side, mode })} onpointerleave={() => onPreview()}
                  onfocus={() => onPreview({ side, mode })} onblur={() => onPreview()}
                  onclick={() => onSelect(mode)}>{#if share >= 0.15}{formatCompositionShare(share)}{/if}</button>
              {/if}
            {/each}
            {#if total === 0}<span class="workspace-empty-bar">Zero across shown modes</span>{/if}
          </div>
        </div>
      {/each}
    </section>
  {/each}
</div>
<p class="analysis-note">Shares use the shown rail modes. Shared corridors or stations can contribute to both modes.</p>
