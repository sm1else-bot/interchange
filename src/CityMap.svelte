<script>
  import AppLogo from './AppLogo.svelte';
  import { Map, NavigationControl, ScaleControl, setWorkerUrl } from 'maplibre-gl';
  import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
  import { onMount, tick } from 'svelte';
  import SubwayControls from './SubwayControls.svelte';
  import RouteBullet from './RouteBullet.svelte';
  import CommuterControls from './CommuterControls.svelte';
  import RailDetails from './RailDetails.svelte';
  import ScheduledControls from './ScheduledControls.svelte';
  import ScheduledRouteDetails from './ScheduledRouteDetails.svelte';
  import { addScheduledLayers, scheduledBullet, scheduledLayers, loadCatalog, readPlace, updateScheduledLayers } from './scheduled-map.js';
  import { coverageLabel, scheduledModes, scheduledStyle } from './scheduled-modes.js';
  import { bindTransitClicks } from './transit-points.js';
  import { addRailLayers, loadCommuterRail, readRailPlace, paintRailEmphasis, updateRailLayers, updateRailSelection } from './commuter-map.js';
  import { addSubwayLayers, loadSubway, readStationHit, paintSubwayEmphasis, updateStationHighlight, updateSubwayLayers } from './subway-map.js';
  import { accessDistances, loadAccessibility } from './accessibility.js';
  import { addAccessibilityLayers, showAccessibilityLayers, updateAccessibilityDistance } from './accessibility-map.js';
  import { loadCity } from './city.js';
  import { BASEMAP, styleBasemap } from './basemap.js';
  /** @type {{
   * city: import('./city.js').CityConfig,
   * citySelector: import('svelte').Snippet,
   * viewControls?: import('svelte').Snippet,
   * emphasizedMode?: import('./analytics.js').RailMode,
   * accessDistance?: import('./accessibility.js').AccessDistance,
   * sharedLayers?: import('./comparison.js').ComparisonLayers,
   * registerMap?: (map: Map, fit: () => void) => () => void,
   * }} */
  let { city, citySelector, viewControls, sharedLayers, accessDistance, emphasizedMode, registerMap } = $props();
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
  let toolbarHeight = $state(0);
  /** @type {Map | undefined} */
  let map;
  /** @type {import('./city.js').CityMetadata | undefined} */
  let metadata = $state();
  let localBoundary = $state(true);
  const boundaryVisible = $derived(sharedLayers?.boundary ?? localBoundary);
  let boundaryReady = $state(false);
  let localAccessibility = $state(false);
  let localAccessDistance = $state(/** @type {import('./accessibility.js').AccessDistance} */ (800));
  const accessVisible = $derived(sharedLayers?.accessibility ?? localAccessibility);
  const overlayDistance = $derived(accessDistance ?? localAccessDistance);
  /** @type {import('./accessibility.js').AccessDistance} */
  let appliedDistance = 800;
  let accessReady = $state(false);
  let accessError = $state(false);
  let accessPartial = $state(false);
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
  /** @typedef {import('./scheduled-modes.js').ScheduledMode} ScheduledMode */
  /** @typedef {{
   * localVisible: boolean, stops: boolean, labels: boolean, gateways: boolean,
   * selectedId: string, catalog?: import('./scheduled-map.js').Catalog,
   * error: string, place?: import('./scheduled-map.js').Place,
   * }} ScheduledState */
  /** @returns {ScheduledState} */
  const scheduledState = () => ({ localVisible: false, stops: true, labels: true, gateways: true, selectedId: '', error: '' });
  const scheduled = $state({ bus: scheduledState(), tram: scheduledState(), ferry: scheduledState() });
  /** @type {ScheduledMode | undefined} */
  let activeScheduled = $state();
  const scheduledSources = scheduledModes.flatMap((mode) => {
    const { stops, gatewayPlaces } = scheduledLayers(mode);
    return [stops, gatewayPlaces].map((source) => ({ mode, source }));
  });

  /** @param {ScheduledMode} mode */
  const modeVisible = (mode) => sharedLayers?.[mode] ?? scheduled[mode].localVisible;
  /** @param {ScheduledMode} mode */
  const modeDetail = (mode) => ({
    stops: (mode === 'bus' ? sharedLayers?.busStops : sharedLayers?.stations) ?? scheduled[mode].stops,
    labels: sharedLayers?.labels ?? scheduled[mode].labels,
    gateways: sharedLayers?.gateways ?? scheduled[mode].gateways,
  });
  /** @param {ScheduledMode} mode */
  const modeRoute = (mode) => scheduled[mode].catalog?.routes.find((route) => route.id === scheduled[mode].selectedId);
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
          for (const mode of scheduledModes) scheduled[mode].place = undefined;
          const picked = scheduledSources.find((item) => item.source === source);
          if (hit && picked) {
            activeScheduled = picked.mode;
            scheduled[picked.mode].place = readPlace(hit);
          }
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
    if (!accessVisible || !boundaryReady || !map || !metadata || accessReady) return;
    const activeMap = map;
    const boundaryId = metadata.urban_centre_id;
    const controller = new AbortController();
    accessError = false;
    loadAccessibility(city.id, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      if (data.boundary_id !== boundaryId) throw new Error('Population overlay boundary does not match this city.');
      addAccessibilityLayers(activeMap, data, OUTLINE);
      accessPartial = Object.values(data.modes).some(({ status }) => status === 'partial' || status === 'unavailable');
      accessReady = true;
    }).catch((cause) => {
      if (controller.signal.aborted) return;
      console.error(cause);
      accessError = true;
    });
    return () => controller.abort();
  });

  $effect(() => {
    if (!accessReady || !map) return;
    showAccessibilityLayers(map, accessVisible);
    if (accessVisible && appliedDistance !== overlayDistance) {
      updateAccessibilityDistance(map, city.id, overlayDistance);
      appliedDistance = overlayDistance;
    }
  });

  for (const mode of scheduledModes) {
    const state = scheduled[mode];
    $effect(() => {
      if (!modeVisible(mode) || !boundaryReady || !metadata || !map || state.catalog) return;
      const activeMap = map;
      const controller = new AbortController();
      state.error = '';
      loadCatalog(city.id, metadata.urban_centre_id, mode, controller.signal)
        .then((catalog) => {
          if (controller.signal.aborted) return;
          if (catalog.routes.length) addScheduledLayers(activeMap, city.id, mode);
          state.catalog = catalog;
        })
        .catch((cause) => {
          if (controller.signal.aborted) return;
          console.error(cause);
          state.error = `Could not load the ${mode} data.`;
        });
      return () => controller.abort();
    });

    $effect(() => {
      const visible = modeVisible(mode);
      const details = modeDetail(mode);
      if (state.catalog?.routes.length && map) updateScheduledLayers(map, mode, visible, details, modeRoute(mode));
      if (!visible || (state.place?.gateway ? !details.gateways : !details.stops)) state.place = undefined;
      if (!visible && openPicker === mode) openPicker = '';
    });
  }

  /** @param {ScheduledMode} mode @param {string} id */
  function selectScheduledRoute(mode, id) {
    scheduled[mode].selectedId = id;
    if (id) openScheduledDetails(mode);
    else if (activeScheduled === mode) activeScheduled = undefined;
  }

  /** @param {ScheduledMode} mode */
  function openScheduledDetails(mode) {
    openPicker = '';
    station = undefined;
    railPlace = undefined;
    scheduled[mode].place = undefined;
    activeScheduled = mode;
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

<div class="map-page" class:compare-map={comparing} style:--toolbar-height={!comparing && toolbarHeight ? `${toolbarHeight}px` : undefined}>
  <div class="map" bind:this={mapElement} aria-label="Interactive urban centre and transit map"></div>

  <header class="app-toolbar" bind:this={toolbar} bind:offsetHeight={toolbarHeight}>
    {#if !comparing}
      <div class="titlebar">
        <AppLogo />Interchange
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
      {#each scheduledModes as mode (mode)}
        {@const state = scheduled[mode]}
        {@const details = modeDetail(mode)}
        <ScheduledControls
          {mode} catalog={state.catalog} selected={modeRoute(mode)}
          showToggle={!comparing} available={boundaryReady} visible={modeVisible(mode)}
          stops={details.stops} labels={details.labels} gateways={details.gateways}
          setStops={comparing ? undefined : (visible) => state.stops = visible}
          setLabels={comparing ? undefined : (visible) => state.labels = visible}
          setGateways={comparing ? undefined : (visible) => state.gateways = visible}
          showDetails={() => openScheduledDetails(mode)} expanded={openPicker === mode}
          setExpanded={(expanded) => openPicker = expanded ? mode : ''}
          toggle={() => state.localVisible = !state.localVisible}
          select={(id) => selectScheduledRoute(mode, id)}
        />
      {/each}
      {#if !comparing}
        <button type="button" aria-pressed={localAccessibility} disabled={!boundaryReady}
          onclick={() => localAccessibility = !localAccessibility}>Population overlay</button>
        {#if localAccessibility}
          <select class="access-distance-select" aria-label="Catchment distance" bind:value={localAccessDistance}>
            {#each accessDistances as distance (distance)}<option value={distance}>{distance} m</option>{/each}
          </select>
        {/if}
      {/if}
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
    {#if metadata && (error || subwayError || railError)}
      <p class="map-status" role="status">{error || subwayError || railError}</p>
    {/if}
    {#each scheduledModes as mode (mode)}
      {@const state = scheduled[mode]}
      {@const coverage = state.catalog?.coverage}
      {#if modeVisible(mode) && (state.error || (coverage && !state.catalog?.routes.length))}
        <p class="map-status" role="status">{state.error || `${scheduledStyle[mode].toggle} · ${coverage && coverageLabel(coverage.status)}`}</p>
      {/if}
    {/each}
    {#if accessVisible}
      {#if accessReady}
        <div class="access-map-key" aria-label="Population overlay legend">
          <span class="access-density-key"><a href="https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php" target="_blank" rel="noreferrer">GHS-POP 2025</a> · brighter means more residents</span>
          <span class="access-catchment-key">{numberFormat.format(overlayDistance)} m straight-line catchment · all mapped modes</span>
          {#if accessPartial}<span class="access-partial-key">Partial transit coverage</span>{/if}
        </div>
      {:else}
        <p class="map-status" role="status">{accessError ? 'Population overlay unavailable.' : 'Loading population overlay…'}</p>
      {/if}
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
  {#if activeScheduled && modeVisible(activeScheduled) && !station && !railPlace}
    {@const mode = activeScheduled}
    {@const state = scheduled[mode]}
    {@const place = state.place}
    {@const selected = modeRoute(mode)}
    {#if place}
      <section class="station-panel rail-details" aria-label={`Selected ${mode} ${place.gateway ? 'gateway' : 'stop'}`} aria-live="polite">
        <div class="station-panel-heading">
          <h2>{place.name}</h2>
          <button type="button" aria-label={`Close ${mode} stop details`} onclick={() => state.place = undefined}>×</button>
        </div>
        <p class="station-network">{place.gateway ? 'Service continues outside the GHSL urban centre.' : `Scheduled ${mode} routes`}</p>
        <div class="station-routes rail-serving" aria-label={`Serving ${mode} routes`}>
          {#each state.catalog?.routes.filter((route) => place.routeIds.includes(route.id)) ?? [] as route (route.id)}
            <button type="button" aria-pressed={state.selectedId === route.id} title={route.operator}
              aria-label={`${route.number} · ${route.name}`} onclick={() => selectScheduledRoute(mode, route.id)}>
              <RouteBullet route={scheduledBullet(route, mode)} />{route.name}
            </button>
          {/each}
        </div>
      </section>
    {:else if selected}
      <ScheduledRouteDetails cityId={city.id} {mode} route={selected} close={() => activeScheduled = undefined} />
    {/if}
  {/if}
</div>
