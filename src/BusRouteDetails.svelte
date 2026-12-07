<script>
  import RouteBullet from './RouteBullet.svelte';
  import { busBullet, loadBusDetails } from './bus-map.js';

  /** @type {{ cityId: string, route: import('./bus-map.js').BusRoute, close: () => void }} */
  let { cityId, route, close } = $props();
  /** @type {import('./bus-map.js').BusDetails | undefined} */
  let data = $state();
  let error = $state(false);
  let active = $state(0);

  $effect(() => {
    const controller = new AbortController();
    data = undefined;
    error = false;
    active = 0;
    loadBusDetails(cityId, route, controller.signal)
      .then((value) => { if (!controller.signal.aborted) data = value; })
      .catch(() => { if (!controller.signal.aborted) error = true; });
    return () => controller.abort();
  });

  const patterns = $derived(data?.routes[route.id] ?? []);
  const variant = $derived(patterns[active]);
</script>

<section class="station-panel rail-details bus-route-panel" aria-label="Selected bus route">
  <div class="station-panel-heading">
    <h2><RouteBullet route={busBullet(route)} /> {route.name}</h2>
    <button type="button" aria-label="Close bus route details" onclick={close}>×</button>
  </div>
  <p class="station-network">{route.operator} · GTFS {route.gtfs_id}</p>
  {#if route.description && route.description !== route.name}<p class="station-schedule">{route.description}</p>{/if}
  <p class="station-schedule">{route.stops} in-boundary stops · {route.gateways} boundary {route.gateways === 1 ? 'gateway' : 'gateways'}</p>
  {#if route.geometry === 'unmapped'}
    <p class="station-schedule">The captured service has stop records but no usable geometry inside the boundary.</p>
  {/if}
  {#if error}
    <p class="station-schedule" role="status">Could not load ordered stops.</p>
  {:else if !data}
    <p class="station-schedule" role="status">Loading ordered stops…</p>
  {:else if variant}
    <label class="bus-pattern-picker">Service pattern
      <select bind:value={active}>
        {#each patterns as item, index (index)}
          <option value={index}>{index + 1}. {item.headsign || `Pattern ${index + 1}`} · {item.stops.length} stops</option>
        {/each}
      </select>
    </label>
    {#if variant.max_stop_offset_m && variant.max_stop_offset_m > 150}
      <p class="station-schedule">Source stop-to-shape offset reaches {Math.round(variant.max_stop_offset_m)} m on this pattern.</p>
    {/if}
    <ol class="bus-pattern-stops" aria-label="Ordered bus stops">
      {#each variant.stops as [sequence, stop] (sequence)}
        {@const place = data.stops[stop]}
        <li>
          <span>{place.name}</span>
          {#if !place.inside}<small>Outside GHSL</small>{/if}
        </li>
      {/each}
    </ol>
  {:else}
    <p class="station-schedule">This route has no published stop order in the service snapshot.</p>
  {/if}
</section>
