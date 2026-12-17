<script>
  import { formatCompositionShare } from './workspace-analysis.js';
  import { transferBins } from './connectivity.js';

  /** @type {{
   * rows: {name: string, profile?: import('./connectivity.js').ConnectivityProfile, status: import('./scheduled-modes.js').Coverage['status']}[],
   * }} */
  let { rows } = $props();
  const id = $props.id();

  /** @param {number} count @param {number} total */
  const percentage = (count, total) => total ? formatCompositionShare(count / total) : '—';
  /** @param {number} index @param {number} count @param {number} total */
  const description = (index, count, total) => `${transferBins[index].label} · ${count} pairs · ${percentage(count, total)}`;
</script>

<section class="workspace-chart" aria-labelledby={id}>
  <h2 {id}>Transfers between sampled boarding points</h2>
  <div class="analysis-key" aria-label="Transfer distribution key">
    {#each transferBins as bin (bin.label)}
      <span style:--swatch={bin.color}>{bin.label}</span>
    {/each}
  </div>
  <p class="analysis-note">Shares include unreachable pairs. Reboarding counts as one transfer.</p>
  <div class="workspace-stack">
    <div class="workspace-stack-axis" aria-hidden="true">
      {#each [0, 25, 50, 75, 100] as tick (tick)}
        <span style:left={`${tick}%`}>{tick}%</span>
      {/each}
    </div>
    {#each rows as {name, profile, status} (name)}
      <div class="workspace-stack-row">
        <strong>{name}</strong>
        <div class="workspace-stack-track" role="img"
          aria-label={`${name}. ${profile?.sampled_pairs ? profile.transfer_bins.map((count, index) =>
            description(index, count, profile.sampled_pairs)).join('. ') : status === 'no-service' ? 'No service' : 'No pair sample available'}`}>
          {#if profile?.sampled_pairs}
            {#each profile.transfer_bins as count, index (index)}
              {@const share = count / profile.sampled_pairs}
              {#if count}
                <span class="workspace-segment"
                  style:width={`${share * 100}%`} style:--series-color={transferBins[index].color}
                  title={description(index, count, profile.sampled_pairs)}>
                  {#if share >= 0.09}<span>{transferBins[index].short}{#if share >= 0.20} · {percentage(count, profile.sampled_pairs)}{/if}</span>{/if}
                </span>
              {/if}
            {/each}
          {:else}
            <span class="workspace-empty-bar">{status === 'no-service' ? 'No service' : 'No pair sample available'}</span>
          {/if}
        </div>
        <span class="workspace-stack-total">
          {#if profile?.sampled_pairs}{profile.sampled_pairs} pairs{/if}
          {#if status === 'partial'}<small>Partial coverage</small>{/if}
        </span>
      </div>
    {/each}
  </div>

  <details class="analysis-method">
    <summary>Exact counts and shares</summary>
    <table class="analysis-table workspace-data-table">
      <caption>Sampled pairs and share of each city’s sample</caption>
      <thead><tr><th scope="col">Transfers</th>{#each rows as row (row.name)}<th scope="col">{row.name}</th>{/each}</tr></thead>
      <tbody>
        {#each transferBins as bin, index (bin.label)}
          <tr>
            <th scope="row">{bin.label}</th>
            {#each rows as {name, profile, status} (name)}
              <td>
                {#if profile?.sampled_pairs}
                  {profile.transfer_bins[index]}<small>{percentage(profile.transfer_bins[index], profile.sampled_pairs)}</small>
                {:else}
                  {status === 'no-service' ? 'No service' : 'Unavailable'}
                {/if}
              </td>
            {/each}
          </tr>
        {/each}
      </tbody>
    </table>
  </details>
</section>
