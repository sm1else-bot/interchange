<script>
  import RouteBullet from './RouteBullet.svelte';

  /** @type {{
   * metadata?: import('./subway-map.js').SubwayMetadata,
   * visible: boolean,
   * ready: boolean,
   * showToggle?: boolean,
   * expanded: boolean,
   * setExpanded: (expanded: boolean) => void,
   * selectedId: string,
   * toggle: () => void,
   * networkEnabled: boolean,
   * toggleNetwork?: () => void,
   * select: (routeId: string) => void,
   * }} */
  let { showToggle = true, metadata, visible, ready, selectedId, expanded, setExpanded, toggle, select, networkEnabled, toggleNetwork } = $props();
  const menuId = $props.id();
  /** @type {HTMLButtonElement} */
  let trigger;
  const selected = $derived(metadata?.routes.find((route) => route.id === selectedId));

  /** @param {string} id */
  function choose(id) {
    select(id);
    setExpanded(false);
    trigger.focus();
  }

  /** @param {KeyboardEvent} event */
  function dismiss(event) {
    if (expanded && event.key === 'Escape') {
      event.preventDefault();
      setExpanded(false);
      trigger.focus();
    }
  }
</script>

<svelte:window onkeydown={dismiss} />

{#if showToggle}
  <button type="button" aria-pressed={visible} disabled={!ready} onclick={toggle}>
    <span class="subway-swatch" aria-hidden="true"></span> Subway
  </button>
{/if}
<button
  type="button"
  aria-label={selected ? `Routes, selected ${selected.short_name} ${selected.name}` : 'Routes'}
  aria-controls={menuId}
  aria-expanded={expanded}
  disabled={!ready || !visible}
  bind:this={trigger}
  onclick={() => setExpanded(!expanded)}
>
  {#if selected}<RouteBullet route={selected} />{/if}
  Routes <span aria-hidden="true">▾</span>
</button>

{#if metadata}
  <section id={menuId} class="route-picker" aria-label="Select a subway route" hidden={!expanded}>
    <div class="route-picker-heading">
      <h2>Subway routes</h2>
      <button type="button" aria-pressed={!selectedId} onclick={() => choose('')}>All routes</button>
    </div>
    {#each metadata.networks as network (network.id)}
      <fieldset>
        <legend>{network.name}</legend>
        {#if toggleNetwork}
          <div class="rail-network-row">
            <button type="button" aria-pressed={networkEnabled} aria-label="Métro network" onclick={toggleNetwork}>Métro</button>
          </div>
        {/if}
        <div class="route-grid">
          {#each metadata.routes.filter((route) => route.network_id === network.id) as route (route.id)}
            <button
              type="button"
              class="route-option"
              aria-label={`${route.short_name} · ${route.name}`}
              title={`${route.short_name} · ${route.name}`}
              aria-pressed={selectedId === route.id}
              disabled={!networkEnabled}
              onclick={() => choose(route.id)}
            ><RouteBullet {route} /></button>
          {/each}
        </div>
      </fieldset>
    {/each}
    {#if selected}
      <p class="route-selection">{selected.short_name} · {selected.name}</p>
    {/if}
  </section>
{/if}
