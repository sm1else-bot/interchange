<script>
  import { tick } from 'svelte';
  import AnalysisWorkspace from './AnalysisWorkspace.svelte';
  import CityMap from './CityMap.svelte';
  import CompareView from './CompareView.svelte';
  import { cities } from './city.js';

  /** @type {'single' | 'compare' | 'analysis'} */
  let view = $state('single');
  let activeCity = $state(cities[0]);
  /** @type {HTMLSelectElement | undefined} */
  let selector;
  /** @type {HTMLButtonElement | undefined} */
  let singleButton;
  /** @type {HTMLButtonElement | undefined} */
  let compareButton;
  /** @type {HTMLButtonElement | undefined} */
  let analysisButton;

  /** @param {'single' | 'compare' | 'analysis'} next */
  async function switchView(next) {
    if (view === next) return;
    view = next;
    await tick();
    (next === 'analysis' ? analysisButton : next === 'compare' ? compareButton : singleButton)?.focus();
  }

  /** @param {Event & { currentTarget: HTMLSelectElement }} event */
  async function changeCity(event) {
    const next = cities.find((city) => city.id === event.currentTarget.value);
    if (!next || next === activeCity) return;
    activeCity = next;
    await tick();
    selector?.focus();
  }
</script>

<svelte:head>
  <title>Interchange | {view === 'single' ? activeCity.name : view === 'analysis' ? 'Analysis' : 'Compare'}</title>
</svelte:head>

{#snippet citySelector()}
  <label class="city-selector single-city-selector">
    City
    <select value={activeCity.id} onchange={changeCity} bind:this={selector}>
      {#each cities as city (city.id)}
        <option value={city.id}>{city.name}</option>
      {/each}
    </select>
  </label>
{/snippet}

{#snippet viewControls()}
  <div class="view-controls" role="group" aria-label="View mode">
    <button type="button" aria-pressed={view === 'single'} bind:this={singleButton} onclick={() => switchView('single')}>Single City</button>
    <button type="button" aria-pressed={view === 'compare'} bind:this={compareButton} onclick={() => switchView('compare')}>Compare</button>
    <button type="button" aria-pressed={view === 'analysis'} bind:this={analysisButton} onclick={() => switchView('analysis')}>Analysis</button>
  </div>
{/snippet}

{#if view === 'analysis'}
  <AnalysisWorkspace {viewControls} />
{:else if view === 'compare'}
  <CompareView {viewControls} />
{:else}
  <main class="single-workspace">
    {#key activeCity.id}
      <CityMap city={activeCity} {citySelector} {viewControls} />
    {/key}
  </main>
{/if}
