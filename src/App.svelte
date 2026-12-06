<script>
  import { tick } from 'svelte';
  import CityMap from './CityMap.svelte';
  import { cities } from './city.js';

  let activeCity = $state(cities[0]);
  /** @type {HTMLSelectElement | undefined} */
  let selector;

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
  <title>Interchange | {activeCity.name}</title>
</svelte:head>

{#snippet citySelector()}
  <label class="city-selector">
    City
    <select value={activeCity.id} onchange={changeCity} bind:this={selector}>
      {#each cities as city (city.id)}
        <option value={city.id}>{city.name}</option>
      {/each}
    </select>
  </label>
{/snippet}

{#key activeCity.id}
  <CityMap city={activeCity} {citySelector} />
{/key}
