<script>
  import RouteBullet from './RouteBullet.svelte';

  /** @type {{
   * metadata?: import('./commuter-map.js').RailMetadata,
   * visible: boolean,
   * ready: boolean,
   * showToggle?: boolean,
   * enabled: string[],
   * selectedId: string,
   * expanded: boolean,
   * setExpanded: (expanded: boolean) => void,
   * toggle: () => void,
   * toggleNetwork: (id: string) => void,
   * select: (routeId: string) => void,
   * }} */
  let { showToggle = true, metadata, visible, ready, enabled, selectedId, expanded, setExpanded, toggle, toggleNetwork, select } = $props();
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

<div class="rail-tools">
  {#if showToggle}
    <button type="button" aria-pressed={visible} disabled={!ready} onclick={toggle}>
      <span class="rail-swatch" aria-hidden="true"></span> Commuter Rail
    </button>
  {/if}
  <button
    type="button"
    aria-label={selected ? `Rail lines, selected ${selected.name}` : 'Rail lines and networks'}
    aria-controls={menuId}
    aria-expanded={expanded}
    disabled={!ready || !visible}
    bind:this={trigger}
    onclick={() => setExpanded(!expanded)}
  >
    {#if selected}<RouteBullet route={selected} />{/if}
    Rail lines <span aria-hidden="true">▾</span>
  </button>
</div>

{#if metadata}
  <section id={menuId} class="route-picker commuter-picker" aria-label="Commuter rail lines and networks" hidden={!expanded}>
    <div class="route-picker-heading">
      <h2>Commuter rail</h2>
      <button type="button" aria-pressed={!selectedId} onclick={() => choose('')}>All lines</button>
    </div>
    {#each metadata.networks as network (network.id)}
      <fieldset>
        <legend>{network.name}</legend>
        <div class="rail-network-row">
          <button type="button" aria-pressed={enabled.includes(network.id)} onclick={() => toggleNetwork(network.id)}>
            {network.label}
          </button>
        </div>
        <div class="route-grid">
          {#each metadata.routes.filter((route) => route.network_id === network.id) as route (route.id)}
            <button
              type="button"
              class="route-option"
              aria-label={route.name}
              title={route.name}
              aria-pressed={selectedId === route.id}
              disabled={!enabled.includes(network.id)}
              onclick={() => choose(route.id)}
            ><RouteBullet {route} /></button>
          {/each}
        </div>
      </fieldset>
    {/each}
    <p class="rail-legend"><span class="gateway-swatch" aria-hidden="true">↗</span> Continues outside the urban centre</p>
  </section>
{/if}
