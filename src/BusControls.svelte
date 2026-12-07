<script>
  import RouteBullet from './RouteBullet.svelte';
  import { busBullet } from './bus-map.js';
  /** @typedef {import('./bus-map.js').BusCatalog} BusCatalog */
  /** @typedef {import('./bus-map.js').BusRoute} BusRoute */
  /** @type {{
   * catalog?: BusCatalog, selected?: BusRoute, showToggle: boolean, visible: boolean,
   * available: boolean, stops: boolean, setStops?: (visible: boolean) => void,
   * labels: boolean, setLabels?: (visible: boolean) => void,
   * gateways: boolean, setGateways?: (visible: boolean) => void,
   * showDetails: () => void, expanded: boolean, setExpanded: (value: boolean) => void,
   * toggle: () => void, select: (id: string) => void,
   * }} */
  let { catalog, selected, showToggle, available, visible, stops, setStops, labels, setLabels, gateways, setGateways, showDetails, expanded, setExpanded, toggle, select } = $props();
  const id = $props.id();
  let query = $state('');
  /** @type {HTMLButtonElement | undefined} */
  let trigger = $state();

  /** @param {string} value */
  const normalized = (value) => value.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase().trim();
  const index = $derived((catalog?.routes ?? []).map((route) => ({
    route, text: normalized(`${route.number} ${route.name} ${route.operator} ${route.gtfs_id}`),
  })));
  const matches = $derived.by(() => {
    const terms = normalized(query).split(/\s+/).filter(Boolean);
    const number = normalized(query);
    const results = index.filter(({ text }) => terms.every((term) => text.includes(term)));
    return results.sort((a, b) => Number(normalized(b.route.number) === number) - Number(normalized(a.route.number) === number));
  });

  /** @param {string} route */
  function choose(route) {
    select(route);
    setExpanded(false);
    trigger?.focus();
  }

  /** @param {KeyboardEvent} event */
  function dismiss(event) {
    if (expanded && event.key === 'Escape') {
      event.preventDefault();
      setExpanded(false);
      trigger?.focus();
    }
  }
</script>

<svelte:window onkeydown={dismiss} />

<div class="bus-tools">
  {#if showToggle}
    <button type="button" aria-pressed={visible} disabled={!available} onclick={toggle}>
      <span class="bus-swatch" aria-hidden="true"></span> Buses
    </button>
  {/if}
  {#if visible}
    <button type="button" bind:this={trigger} aria-expanded={expanded} aria-controls={id}
      aria-label={selected ? `Bus lines, selected ${selected.number} · ${selected.operator}` : 'Bus lines'}
      disabled={!catalog} onclick={() => setExpanded(!expanded)}>
      {#if selected}<RouteBullet route={busBullet(selected)} />{/if}Bus lines <span aria-hidden="true">▾</span>
    </button>
  {/if}
</div>

{#if catalog && expanded}
  <section id={id} class="route-picker bus-picker" aria-label="Bus route selection">
    <div class="route-picker-heading">
      <h2>Bus routes</h2>
      <div class="bus-picker-actions">
        {#if selected}<button type="button" onclick={showDetails}>Route details</button>{/if}
        <button type="button" aria-pressed={!selected} onclick={() => choose('')}>All routes</button>
      </div>
    </div>
    {#if setStops}
      <div class="bus-layer-options">
        <label class="bus-stop-toggle"><input type="checkbox" checked={stops} onchange={(event) => setStops?.(event.currentTarget.checked)} /> Bus stops</label>
        <label class="bus-stop-toggle"><input type="checkbox" checked={labels} onchange={(event) => setLabels?.(event.currentTarget.checked)} /> Stop names</label>
        <label class="bus-stop-toggle"><input type="checkbox" checked={gateways} onchange={(event) => setGateways?.(event.currentTarget.checked)} /> Gateways</label>
      </div>
    {/if}
    <input type="search" aria-label="Search bus routes" placeholder="Route number, name or operator" bind:value={query} />
    <p class="bus-search-status" aria-live="polite">{matches.length} {matches.length === 1 ? 'route' : 'routes'}{matches.length > 40 ? ' · showing first 40' : ''}</p>
    <div class="bus-results">
      {#each matches.slice(0, 40) as { route } (route.id)}
        <button type="button" aria-pressed={selected?.id === route.id}
          aria-label={`${route.number} · ${route.name} · ${route.operator}`} onclick={() => choose(route.id)}>
          <RouteBullet route={busBullet(route)} />
          <span>{route.name}<small>{route.operator}{route.geometry === 'unmapped' ? ' · Stops only' : ''}</small></span>
        </button>
      {/each}
    </div>
  </section>
{/if}
