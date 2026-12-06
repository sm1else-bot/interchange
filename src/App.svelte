<script>
  import { Map, NavigationControl, ScaleControl, setWorkerUrl } from 'maplibre-gl';
  import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
  import { onMount } from 'svelte';
  import SubwayControls from './SubwayControls.svelte';
  import RouteBullet from './RouteBullet.svelte';
  import { addSubwayLayers, bindStationClicks, loadSubway, updateStationHighlight, updateSubwayLayers } from './subway-map.js';
  import { initialCity, loadCity } from './city.js';
  import { BASEMAP, styleBasemap } from './basemap.js';
  const SOURCE = 'urban-centre';
  const FILL = 'urban-centre-fill';
  const OUTLINE = 'urban-centre-outline';
  const compactViewport = '(max-width: 680px)';
  const numberFormat = new Intl.NumberFormat('en-US');

  /** @type {HTMLDivElement} */
  let mapElement;
  /** @type {HTMLElement} */
  let panel;
  /** @type {HTMLElement} */
  let toolbar;
  /** @type {Map | undefined} */
  let map;
  /** @type {import('./city.js').CityMetadata | undefined} */
  let metadata = $state();
  let boundaryVisible = $state(true);
  let boundaryReady = $state(false);
  let error = $state('');
  /** @type {import('./subway-map.js').SubwayMetadata | undefined} */
  let subway = $state();
  /** @type {import('./subway-map.js').StationHit | undefined} */
  let station = $state();
  let subwayReady = $state(false);
  let subwayVisible = $state(true);
  let selectedRoute = $state('');
  let subwayError = $state('');
  const stationRoutes = $derived(subway?.routes.filter((route) => station?.route_ids.includes(route.id)) ?? []);
  const stationNetwork = $derived(subway?.networks.find((network) => network.id === station?.network_id));

  setWorkerUrl(workerUrl);

  onMount(() => {
    const controller = new AbortController();

    async function start() {
      const data = await loadCity(initialCity.id, controller.signal);
      if (controller.signal.aborted) return;
      metadata = data.metadata;
      const activeMap = new Map({
        container: mapElement,
        style: BASEMAP,
        transformStyle: styleBasemap,
        center: initialCity.center,
        zoom: matchMedia(compactViewport).matches ? initialCity.mobileZoom : initialCity.zoom,
        minZoom: 2,
        maxZoom: 19,
        renderWorldCopies: false,
        dragRotate: false,
        touchPitch: false,
      });
      map = activeMap;
      activeMap.touchZoomRotate.disableRotation();
      activeMap.addControl(new NavigationControl({ showCompass: false }), 'top-right');
      activeMap.addControl(new ScaleControl({ unit: 'metric' }), 'bottom-right');
      activeMap.on('error', (event) => {
        console.error(event.error);
        error = 'Some map resources could not be loaded.';
      });
      activeMap.once('load', () => {
        const firstLabel = activeMap.getStyle().layers.find((layer) => layer.type === 'symbol')?.id;
        activeMap.addSource(SOURCE, { type: 'geojson', data: data.boundary, tolerance: 0 });
        activeMap.addLayer({
          id: FILL,
          type: 'fill',
          source: SOURCE,
          paint: { 'fill-color': '#447bfc', 'fill-opacity': 0.14, 'fill-antialias': false },
        }, firstLabel);
        activeMap.addLayer({
          id: OUTLINE,
          type: 'line',
          source: SOURCE,
          layout: { 'line-join': 'round' },
          paint: {
            'line-color': '#9abaff',
            'line-opacity': 0.94,
            'line-width': ['interpolate', ['linear'], ['zoom'], 7, 1.25, 12, 2.15],
          },
        }, firstLabel);
        boundaryReady = true;
        loadSubway(initialCity.id, data.metadata.urban_centre_id, controller.signal)
          .then((transit) => {
            if (controller.signal.aborted) return;
            const placeLabels = activeMap.getStyle().layers.find((layer) =>
              layer.type === 'symbol' && layer.id.startsWith('place_'))?.id;
            addSubwayLayers(activeMap, initialCity.id, placeLabels);
            bindStationClicks(activeMap, (hit) => { station = hit; });
            subway = transit;
            subwayReady = true;
          })
          .catch((cause) => {
            if (controller.signal.aborted) return;
            console.error(cause);
            subwayError = 'Could not load the subway data.';
          });
      });
    }

    start().catch((cause) => {
      if (controller.signal.aborted) return;
      console.error(cause);
      error = metadata ? 'Could not initialize the map.' : 'Could not load the urban centre data.';
    });

    return () => {
      controller.abort();
      map?.remove();
    };
  });

  $effect(() => {
    if (!boundaryReady || !map) return;
    const visibility = boundaryVisible ? 'visible' : 'none';
    map.setLayoutProperty(FILL, 'visibility', visibility);
    map.setLayoutProperty(OUTLINE, 'visibility', visibility);
  });

  $effect(() => {
    if (!subwayReady || !map) return;
    updateSubwayLayers(map, subwayVisible, selectedRoute);
  });

  $effect(() => {
    if (!subwayReady || !map) return;
    updateStationHighlight(map, station);
  });

  function toggleSubway() {
    subwayVisible = !subwayVisible;
    if (!subwayVisible) station = undefined;
  }

  /** @param {string} id */
  function selectRoute(id) {
    selectedRoute = id;
  }

  function fitBoundary() {
    if (!map || !metadata || !boundaryReady) return;
    const canvas = mapElement.getBoundingClientRect();
    const overlay = panel.getBoundingClientRect();
    const toolbarBottom = toolbar.getBoundingClientRect().bottom - canvas.top;
    const compact = matchMedia(compactViewport).matches;
    const padding = {
      top: compact ? Math.min(overlay.bottom - canvas.top + 18, canvas.height * 0.65) : toolbarBottom + 24,
      left: compact ? 24 : overlay.right - canvas.left + 24,
      right: 58,
      bottom: 48,
    };
    map.fitBounds(metadata.bounds, { padding, duration: 850, maxZoom: 15 });
  }
</script>

<main class="map-page">
  <div class="map" bind:this={mapElement} aria-label="Interactive urban centre and subway map"></div>

  <header class="app-toolbar" bind:this={toolbar}>
    <div class="titlebar"><span class="app-icon" aria-hidden="true"></span>Interchange</div>
    <div class="boundary-controls" role="group" aria-label="Map layers and routes">
      <button
        type="button"
        class="boundary-toggle"
        aria-pressed={boundaryVisible}
        disabled={!boundaryReady}
        onclick={() => boundaryVisible = !boundaryVisible}
      >
        <span class="swatch" aria-hidden="true"></span>
        Boundary
      </button>
      <button type="button" disabled={!boundaryReady} onclick={fitBoundary}>
        <span class="fit-icon" aria-hidden="true"></span>
        Fit boundary
      </button>
      <SubwayControls
        metadata={subway}
        visible={subwayVisible}
        ready={subwayReady}
        selectedId={selectedRoute}
        toggle={toggleSubway}
        select={selectRoute}
      />
    </div>
  </header>

  <section class="city-panel" bind:this={panel} aria-label="Urban centre information">
    {#if metadata}
      <div class="city-heading">
        <h1>{metadata.name}</h1>
        <p class="subtitle">{metadata.country} · {metadata.boundary_year} urban centre</p>
      </div>

      <dl class="statistics">
        <div>
          <dt>Population · {metadata.population.year}</dt>
          <dd>{numberFormat.format(Math.round(metadata.population.value))}</dd>
        </div>
        <div>
          <dt>Area · {metadata.area_km2.year}</dt>
          <dd>{numberFormat.format(metadata.area_km2.value)} km²</dd>
        </div>
      </dl>

      <p class="source">
        <a href={metadata.source.catalog_url} target="_blank" rel="noreferrer">
          {metadata.source.dataset} {metadata.source.release} v{metadata.source.version}
        </a>
        <span>UC ID {metadata.urban_centre_id}</span>
      </p>
    {:else}
      <p class="map-status" role="status">{error || 'Loading urban centre data…'}</p>
    {/if}
    {#if metadata && (error || subwayError)}
      <p class="map-status" role="status">{error || subwayError}</p>
    {/if}
  </section>
  {#if station && subwayVisible}
    <section class="station-panel" aria-label="Selected subway station" aria-live="polite">
      <div class="station-panel-heading">
        <h2>{station.name}</h2>
        <button type="button" aria-label="Close station details" onclick={() => station = undefined}>×</button>
      </div>
      <p class="station-network">{stationNetwork?.name}</p>
      <div class="station-routes" aria-label="Scheduled routes">
        {#each stationRoutes as route (route.id)}
          <button
            type="button"
            aria-label={`Highlight ${route.short_name} · ${route.name}`}
            title={route.name}
            aria-pressed={selectedRoute === route.id}
            onclick={() => selectRoute(route.id)}
          ><RouteBullet {route} /></button>
        {/each}
      </div>
      <p class="station-schedule">Scheduled service · MTA</p>
    </section>
  {/if}
</main>
