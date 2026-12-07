<script>
  import { tick } from 'svelte';
  import CityMap from './CityMap.svelte';
  import CompareView from './CompareView.svelte';
  import { cities } from './city.js';

  let comparing = $state(false);
  let activeCity = $state(cities[0]);
  /** @type {HTMLSelectElement | undefined} */
  let selector;
  /** @type {HTMLButtonElement | undefined} */
  let singleButton;
  /** @type {HTMLButtonElement | undefined} */
  let compareButton;

  /** @param {boolean} next */
  async function switchView(next) {
    if (comparing === next) return;
    comparing = next;
    await tick();
    (next ? compareButton : singleButton)?.focus();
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
  <title>Interchange | {comparing ? 'Compare' : activeCity.name}</title>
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
    <button type="button" aria-pressed={!comparing} bind:this={singleButton} onclick={() => switchView(false)}>Single City</button>
    <button type="button" aria-pressed={comparing} bind:this={compareButton} onclick={() => switchView(true)}>Compare</button>
  </div>
{/snippet}

{#if comparing}
  <CompareView {viewControls} />
{:else}
  <main class="single-workspace">
    {#key activeCity.id}
      <CityMap city={activeCity} {citySelector} {viewControls} />
    {/key}
  </main>
{/if}
