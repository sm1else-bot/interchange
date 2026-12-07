<script>
  import { Map, NavigationControl, ScaleControl, setWorkerUrl } from 'maplibre-gl';
  import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
  import { onMount, tick } from 'svelte';
  import SubwayControls from './SubwayControls.svelte';
  import RouteBullet from './RouteBullet.svelte';
  import CommuterControls from './CommuterControls.svelte';
  import RailDetails from './RailDetails.svelte';
  import BusControls from './BusControls.svelte';
  import BusRouteDetails from './BusRouteDetails.svelte';
  import { addBusLayers, busBullet, busGatewayPlaces, busStops, loadBusCatalog, readBusPlace, updateBusLayers } from './bus-map.js';
  import { bindTransitClicks } from './transit-points.js';
  import { addRailLayers, loadCommuterRail, readRailPlace, paintRailEmphasis, updateRailLayers, updateRailSelection } from './commuter-map.js';
  import { addSubwayLayers, loadSubway, readStationHit, paintSubwayEmphasis, updateStationHighlight, updateSubwayLayers } from './subway-map.js';
  import { loadCity } from './city.js';
  import { BASEMAP, styleBasemap } from './basemap.js';
  /** @type {{
   * city: import('./city.js').CityConfig,
   * citySelector: import('svelte').Snippet,
   * viewControls?: import('svelte').Snippet,
   * emphasizedMode?: import('./analytics.js').RailMode,
   * sharedLayers?: import('./comparison.js').ComparisonLayers,
   * registerMap?: (map: Map, fit: () => void) => () => void,
   * }} */
  let { city, citySelector, viewControls, sharedLayers, emphasizedMode, registerMap } = $props();
  const comparing = $derived(Boolean(registerMap));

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
  let localBoundary = $state(true);
  const boundaryVisible = $derived(sharedLayers?.boundary ?? localBoundary);
  let boundaryReady = $state(false);
  let error = $state('');
  /** @type {import('./subway-map.js').SubwayMetadata | undefined} */
  let subway = $state();
  /** @type {import('./subway-map.js').StationHit | undefined} */
  let station = $state();
  let subwayReady = $state(false);
  let localSubway = $state(true);
  const subwayVisible = $derived(sharedLayers?.subway ?? localSubway);
  let metroEnabled = $state(true);
  let selectedRoute = $state('');
  let subwayError = $state('');
  /** @type {import('./commuter-map.js').RailMetadata | undefined} */
  let rail = $state();
  /** @type {import('./commuter-map.js').RailPlace | undefined} */
  let railPlace = $state();
  let railReady = $state(false);
  let localRail = $state(true);
  const railVisible = $derived(sharedLayers?.rail ?? localRail);
  const detail = $derived({
    stations: sharedLayers?.stations ?? true,
    labels: sharedLayers?.labels ?? true,
    gateways: sharedLayers?.gateways ?? true,
  });
  /** @type {string[]} */
  let railNetworks = $state([]);
  let selectedRail = $state('');
  let railError = $state('');
  let openPicker = $state('');
  let localBus = $state(false);
  let localBusStops = $state(true);
  let localBusLabels = $state(true);
  let localBusGateways = $state(true);
  const busVisible = $derived(sharedLayers?.bus ?? localBus);
  const busDetail = $derived({
    stops: sharedLayers?.busStops ?? localBusStops,
    labels: sharedLayers?.labels ?? localBusLabels,
    gateways: sharedLayers?.gateways ?? localBusGateways,
  });
  /** @type {import('./bus-map.js').BusCatalog | undefined} */
  let busCatalog = $state();
  /** @type {import('./bus-map.js').BusPlace | undefined} */
  let busPlace = $state();
  let selectedBusId = $state('');
  let showBusRoute = $state(false);
  let busError = $state('');
  const selectedBus = $derived(busCatalog?.routes.find((route) => route.id === selectedBusId));
  const stopBusRoutes = $derived(busCatalog?.routes.filter((route) => busPlace?.routeIds.includes(route.id)) ?? []);
  const stationRoutes = $derived(subway?.routes.filter((route) => station?.route_ids.includes(route.id)) ?? []);
  const stationNetwork = $derived(subway?.networks.find((network) => network.id === station?.network_id));

  setWorkerUrl(workerUrl);

  onMount(() => {
    const controller = new AbortController();
    /** @type {(() => void) | undefined} */
    let detach;

    async function start() {
      const data = await loadCity(city.id, controller.signal);
      if (controller.signal.aborted) return;
      metadata = data.metadata;
      const activeMap = new Map({
        container: mapElement,
        style: BASEMAP,
        transformStyle: styleBasemap,
        center: city.center,
        zoom: matchMedia(compactViewport).matches ? city.mobileZoom : city.zoom,
        minZoom: 2,
        maxZoom: 19,
        renderWorldCopies: false,
        dragRotate: false,
        touchPitch: false,
        ...(comparing ? { maxPitch: 0, pitchWithRotate: false } : {}),
      });
      map = activeMap;
      activeMap.touchZoomRotate.disableRotation();
      if (comparing) activeMap.keyboard.disableRotation();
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
        if (registerMap) {
          tick().then(() => {
            if (!controller.signal.aborted) detach = registerMap?.(activeMap, fitBoundary);
          });
        }
        const placeLabels = activeMap.getStyle().layers.find((layer) =>
          layer.type === 'symbol' && layer.id.startsWith('place_'))?.id;
        bindTransitClicks(activeMap, (hit) => {
          if (hit) openPicker = '';
          const source = hit?.source;
          railPlace = hit && source === 'rail-places' ? readRailPlace(hit) : undefined;
          station = hit && source === 'subway-stations' ? readStationHit(hit) : undefined;
          busPlace = hit && (source === busStops || source === busGatewayPlaces) ? readBusPlace(hit) : undefined;
        });
        loadSubway(city.id, data.metadata.urban_centre_id, controller.signal)
          .then((transit) => {
            if (controller.signal.aborted) return;
            addSubwayLayers(activeMap, city.id, city.railAttribution.subway, placeLabels);
            subway = transit;
            subwayReady = true;
          })
          .catch((cause) => {
            if (controller.signal.aborted) return;
            console.error(cause);
            subwayError = 'Could not load the subway data.';
          });
        loadCommuterRail(city.id, data.metadata.urban_centre_id, controller.signal)
          .then((transit) => {
            if (controller.signal.aborted) return;
            addRailLayers(activeMap, city.id, city.railAttribution.rail, placeLabels);
            railNetworks = transit.networks.map((network) => network.id);
            rail = transit;
            railReady = true;
          })
          .catch((cause) => {
            if (controller.signal.aborted) return;
            console.error(cause);
            railError = 'Could not load the commuter rail data.';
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
      detach?.();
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
    updateSubwayLayers(map, subwayVisible && metroEnabled, selectedRoute, detail);
  });

  $effect(() => {
    if (!subwayReady || !map) return;
    updateStationHighlight(map, station);
  });

  $effect(() => {
    if (subwayReady && map) paintSubwayEmphasis(map, selectedRoute, emphasizedMode === 'commuter-rail' ? 0.22 : 1);
    if (railReady && map) paintRailEmphasis(map, selectedRail, emphasizedMode === 'subway' ? 0.22 : 1);
  });

  $effect(() => {
    if (!busVisible || !boundaryReady || !metadata || !map || busCatalog) return;
    const activeMap = map;
    const controller = new AbortController();
    busError = '';
    loadBusCatalog(city.id, metadata.urban_centre_id, controller.signal)
      .then((catalog) => {
        if (controller.signal.aborted) return;
        addBusLayers(activeMap, city.id);
        busCatalog = catalog;
      })
      .catch((cause) => {
        if (controller.signal.aborted) return;
        console.error(cause);
        busError = 'Could not load the bus data.';
      });
    return () => controller.abort();
  });

  $effect(() => {
    if (busCatalog && map) updateBusLayers(map, busVisible, busDetail, selectedBus);
    if (!busVisible || (busPlace?.gateway ? !busDetail.gateways : !busDetail.stops)) busPlace = undefined;
    if (!busVisible && openPicker === 'bus') openPicker = '';
  });

  /** @param {string} id */
  function selectBusRoute(id) {
    selectedBusId = id;
    if (id) openBusDetails();
    else showBusRoute = false;
  }

  function openBusDetails() {
    openPicker = '';
    station = undefined;
    railPlace = undefined;
    busPlace = undefined;
    showBusRoute = true;
  }

  function toggleSubway() {
    localSubway = !localSubway;
  }

  function toggleMetro() {
    metroEnabled = !metroEnabled;
    if (!metroEnabled) station = undefined;
  }

  /** @param {string} id */
  function selectRoute(id) {
    selectedRoute = id;
  }

  $effect(() => {
    if (railReady && map) updateRailLayers(map, railVisible, railNetworks, selectedRail, detail);
  });

  $effect(() => {
    if (railReady && map) {
      const show = railPlace?.gateway ? detail.gateways : detail.stations;
      updateRailSelection(map, show ? railPlace : undefined);
    }
  });

  function toggleRail() {
    localRail = !localRail;
  }

  /** @param {string} id */
  function toggleRailNetwork(id) {
    if (railNetworks.includes(id)) {
      railNetworks = railNetworks.filter((network) => network !== id);
      if (rail?.routes.find((route) => route.id === selectedRail)?.network_id === id) selectedRail = '';
      if (!railPlace?.networkIds.some((network) => railNetworks.includes(network))) railPlace = undefined;
    } else {
      railNetworks = [...railNetworks, id];
    }
  }

  /** @param {string} id */
  function selectRail(id) {
    const route = rail?.routes.find((candidate) => candidate.id === id);
    if (route && !railNetworks.includes(route.network_id)) railNetworks = [...railNetworks, route.network_id];
    selectedRail = id;
  }

  $effect(() => {
    if (!subwayVisible || (!detail.stations && !detail.labels)) station = undefined;
    if (!railVisible || (railPlace?.gateway ? !detail.gateways : !detail.stations && !detail.labels)) railPlace = undefined;
    if ((!subwayVisible && openPicker === 'subway') || (!railVisible && openPicker === 'rail')) openPicker = '';
  });

  function fitBoundary() {
    if (!map || !metadata || !boundaryReady) return;
    if (comparing) {
      map.resize();
      map.fitBounds(metadata.bounds, { padding: { top: 18, bottom: 34, left: 18, right: 34 }, duration: 0, maxZoom: 15 });
      return;
    }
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

<div class="map-page" class:compare-map={comparing}>
  <div class="map" bind:this={mapElement} aria-label="Interactive urban centre and transit map"></div>

  <header class="app-toolbar" bind:this={toolbar}>
    {#if !comparing}
      <div class="titlebar">
        <span class="app-icon" aria-hidden="true"></span>Interchange
        {@render viewControls?.()}
        {@render citySelector()}
      </div>
    {/if}
    <div class="boundary-controls" role="group" aria-label="Map layers and routes">
      {#if comparing}
        {@render citySelector()}
      {:else}
        <button
          type="button"
          class="boundary-toggle"
          aria-pressed={boundaryVisible}
          disabled={!boundaryReady}
          onclick={() => localBoundary = !localBoundary}
        >
          <span class="swatch" aria-hidden="true"></span>
          Boundary
        </button>
        <button type="button" disabled={!boundaryReady} onclick={fitBoundary}>
          <span class="fit-icon" aria-hidden="true"></span>
          Fit boundary
        </button>
      {/if}
      <SubwayControls
        showToggle={!comparing}
        metadata={subway}
        networkEnabled={metroEnabled}
        toggleNetwork={subway?.networks.length === 1 ? toggleMetro : undefined}
        expanded={openPicker === 'subway'}
        setExpanded={(expanded) => openPicker = expanded ? 'subway' : ''}
        visible={subwayVisible}
        ready={subwayReady}
        selectedId={selectedRoute}
        toggle={toggleSubway}
        select={selectRoute}
      />
      <CommuterControls
        showToggle={!comparing}
        metadata={rail}
        ready={railReady}
        visible={railVisible}
        enabled={railNetworks}
        selectedId={selectedRail}
        expanded={openPicker === 'rail'}
        setExpanded={(expanded) => openPicker = expanded ? 'rail' : ''}
        toggle={toggleRail}
        toggleNetwork={toggleRailNetwork}
        select={selectRail}
      />
      <BusControls
        catalog={busCatalog}
        selected={selectedBus}
        showToggle={!comparing}
        available={boundaryReady}
        visible={busVisible}
        stops={busDetail.stops}
        labels={busDetail.labels}
        gateways={busDetail.gateways}
        setLabels={comparing ? undefined : (visible) => localBusLabels = visible}
        setGateways={comparing ? undefined : (visible) => localBusGateways = visible}
        showDetails={openBusDetails}
        setStops={comparing ? undefined : (visible) => localBusStops = visible}
        expanded={openPicker === 'bus'}
        setExpanded={(expanded) => openPicker = expanded ? 'bus' : ''}
        toggle={() => localBus = !localBus}
        select={selectBusRoute}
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
        {#if comparing}
          <div><dt>GHSL year</dt><dd>{metadata.boundary_year}</dd></div>
        {/if}
        <div>
          <dt>Population · {metadata.population.year}</dt>
          <dd>{numberFormat.format(Math.round(metadata.population.value))}</dd>
        </div>
        <div>
          <dt>Area · {metadata.area_km2.year}</dt>
          <dd>{numberFormat.format(metadata.area_km2.value)} km²</dd>
        </div>
        {#if comparing}
          <div>
            <dt>Density</dt>
            <dd>{numberFormat.format(Math.round(metadata.population.value / metadata.area_km2.value))} people/km²</dd>
          </div>
        {/if}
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
    {#if metadata && (error || subwayError || railError || (busVisible && busError))}
      <p class="map-status" role="status">{error || subwayError || railError || busError}</p>
    {/if}
  </section>
  {#if station && subwayVisible && metroEnabled}
    <section class="station-panel" aria-label="Selected subway station" aria-live="polite">
      <div class="station-panel-heading">
        <h2>{station.name}</h2>
        <button type="button" aria-label="Close station details" onclick={() => station = undefined}>×</button>
      </div>
      <p class="station-network">{stationNetwork?.name}</p>
      {#if station.interchange && station.interchange !== station.name}
        <p class="station-network">Interchange · {station.interchange}</p>
      {/if}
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
      <p class="station-schedule">Scheduled service · {city.subwayCredit}</p>
    </section>
  {/if}
  {#if railPlace && railVisible && rail}
    <RailDetails place={railPlace} metadata={rail} selectedId={selectedRail}
      close={() => railPlace = undefined} select={selectRail} />
  {/if}
  {#if busPlace && busVisible && (busPlace.gateway ? busDetail.gateways : busDetail.stops)}
    <section class="station-panel rail-details" aria-label={busPlace.gateway ? 'Selected bus gateway' : 'Selected bus stop'} aria-live="polite">
      <div class="station-panel-heading">
        <h2>{busPlace.name}</h2>
        <button type="button" aria-label="Close bus stop details" onclick={() => busPlace = undefined}>×</button>
      </div>
      <p class="station-network">{busPlace.gateway ? 'Service continues outside the GHSL urban centre.' : 'Scheduled bus routes'}</p>
      <div class="station-routes rail-serving" aria-label="Serving bus routes">
        {#each stopBusRoutes as route (route.id)}
          <button type="button" aria-pressed={selectedBusId === route.id} title={route.operator}
            aria-label={`${route.number} · ${route.name}`} onclick={() => selectBusRoute(route.id)}>
            <RouteBullet route={busBullet(route)} />{route.name}
          </button>
        {/each}
      </div>
    </section>
  {:else if selectedBus && busVisible && showBusRoute && !station && !railPlace}
    <BusRouteDetails cityId={city.id} route={selectedBus} close={() => showBusRoute = false} />
  {/if}
</div>
