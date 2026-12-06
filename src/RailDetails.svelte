<script>
  import RouteBullet from './RouteBullet.svelte';

  /** @type {{
   * place: import('./commuter-map.js').RailPlace,
   * metadata: import('./commuter-map.js').RailMetadata,
   * selectedId: string,
   * close: () => void,
   * select: (routeId: string) => void,
   * }} */
  let { place, metadata, selectedId, close, select } = $props();
  const routes = $derived(metadata.routes.filter((route) => place.routeIds.includes(route.id)));
  const networks = $derived(metadata.networks.filter((network) => place.networkIds.includes(network.id)));
</script>

<section class="station-panel rail-details" aria-label={place.gateway ? 'Selected boundary gateway' : 'Selected commuter rail station'} aria-live="polite">
  <div class="station-panel-heading">
    <h2>{place.name}</h2>
    <button type="button" aria-label="Close rail details" onclick={close}>×</button>
  </div>
  <p class="station-network">{networks.map((network) => network.name).join(' · ')}</p>
  {#if place.interchange && place.interchange !== place.name}
    <p class="station-network">Interchange · {place.interchange}</p>
  {/if}
  <div class="station-routes rail-serving" aria-label="Serving rail lines">
    {#each routes as route (route.id)}
      <button type="button" aria-pressed={selectedId === route.id} onclick={() => select(route.id)}>
        <RouteBullet {route} />{route.name}
      </button>
    {/each}
  </div>
  {#if place.gateway}
    <p class="station-schedule">Service continues outside the GHSL urban centre.</p>
    {#if place.continuation.length}
      <p class="station-schedule">External stops include {place.continuation.slice(0, 8).join(', ')}{place.continuation.length > 8 ? ' and others' : ''}.</p>
    {/if}
  {/if}
</section>
