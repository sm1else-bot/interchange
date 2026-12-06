<script>
  import { Map, NavigationControl, ScaleControl, setWorkerUrl } from 'maplibre-gl';
  import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
  import { onMount } from 'svelte';
  import { initialCity, loadCity } from './city.js';

  const BASEMAP = 'https://tiles.openfreemap.org/styles/dark';
  const SOURCE = 'urban-centre';
  const FILL = 'urban-centre-fill';
  const OUTLINE = 'urban-centre-outline';
  const compactViewport = '(max-width: 680px)';
  const numberFormat = new Intl.NumberFormat('en-US');

  /** @type {HTMLDivElement} */
  let mapElement;
  /** @type {HTMLElement} */
  let panel;
  /** @type {Map | undefined} */
  let map;
  /** @type {import('./city.js').CityMetadata | undefined} */
  let metadata = $state();
  let boundaryVisible = $state(true);
  let boundaryReady = $state(false);
  let error = $state('');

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
        for (const label of ['place_suburb', 'place_town', 'place_city', 'place_city_large', 'water_name']) {
          if (activeMap.getLayer(label)) activeMap.setPaintProperty(label, 'text-color', '#8c9a9b');
        }
        const firstLabel = activeMap.getStyle().layers.find((layer) => layer.type === 'symbol')?.id;
        activeMap.addSource(SOURCE, { type: 'geojson', data: data.boundary, tolerance: 0 });
        activeMap.addLayer({
          id: FILL,
          type: 'fill',
          source: SOURCE,
          paint: { 'fill-color': '#4dd9bc', 'fill-opacity': 0.12, 'fill-antialias': false },
        }, firstLabel);
        activeMap.addLayer({
          id: OUTLINE,
          type: 'line',
          source: SOURCE,
          layout: { 'line-join': 'round' },
          paint: {
            'line-color': '#79ebcf',
            'line-opacity': 0.94,
            'line-width': ['interpolate', ['linear'], ['zoom'], 7, 1.25, 12, 2.15],
          },
        }, firstLabel);
        boundaryReady = true;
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

  function fitBoundary() {
    if (!map || !metadata || !boundaryReady) return;
    const canvas = mapElement.getBoundingClientRect();
    const overlay = panel.getBoundingClientRect();
    const compact = matchMedia(compactViewport).matches;
    const padding = {
      top: compact ? Math.min(overlay.bottom - canvas.top + 20, canvas.height * 0.65) : 32,
      left: compact ? 24 : overlay.right - canvas.left + 28,
      right: 58,
      bottom: 48,
    };
    map.fitBounds(metadata.bounds, { padding, duration: 850, maxZoom: 15 });
  }
</script>

<main class="map-page">
  <div class="map" bind:this={mapElement} aria-label="Interactive urban centre map"></div>

  <section class="city-panel" bind:this={panel} aria-label="Urban centre information">
    <p class="brand">Interchange</p>
    {#if metadata}
      <h1>{metadata.name}</h1>
      <p class="subtitle">{metadata.country} · {metadata.boundary_year} urban centre</p>

      <dl class="statistics">
        <div>
          <dt>Population estimate · {metadata.population.year}</dt>
          <dd>{numberFormat.format(metadata.population.value)}</dd>
        </div>
        <div>
          <dt>Area · {metadata.area_km2.year}</dt>
          <dd>{numberFormat.format(metadata.area_km2.value)} <span>km²</span></dd>
        </div>
      </dl>

      <div class="boundary-controls">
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
        <button type="button" disabled={!boundaryReady} onclick={fitBoundary}>Fit boundary</button>
      </div>

      <p class="source">
        <a href={metadata.source.catalog_url} target="_blank" rel="noreferrer">
          {metadata.source.dataset} {metadata.source.release} v{metadata.source.version}
        </a>
        <span>UC ID {metadata.urban_centre_id}</span>
      </p>
    {:else}
      <p class="subtitle" role="status">{error || 'Loading urban centre data…'}</p>
    {/if}
    {#if metadata && error}
      <p class="map-status" role="status">{error}</p>
    {/if}
  </section>
</main>
