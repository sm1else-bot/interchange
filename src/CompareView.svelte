<script>
  import AppLogo from './AppLogo.svelte';
  import { tick } from 'svelte';
  import AnalysisPane from './AnalysisPane.svelte';
  import { accessDistances } from './accessibility.js';
  import { railModes } from './analytics.js';
  import CityMap from './CityMap.svelte';
  import { cities } from './city.js';
  import { createComparison } from './comparison.js';

  /** @type {{viewControls: import('svelte').Snippet}} */
  let { viewControls } = $props();

  let leftCity = $state(cities[0]);
  let rightCity = $state(cities[1]);
  /** @type {import('./comparison.js').ComparisonMode} */
  let mode = $state('fit');
  /** @type {import('./comparison.js').ComparisonLayers} */
  let layers = $state({ boundary: true, subway: true, rail: true, bus: false, tram: false, ferry: false, busStops: true, accessibility: false, stations: true, gateways: true, labels: true });
  let accessDistance = $state(/** @type {import('./accessibility.js').AccessDistance} */ (800));
  /** @type {import('./analytics.js').RailMode | undefined} */
  let isolated = $state();
  /** @type {import('./analytics.js').ModeTarget | undefined} */
  let preview = $state();
  const mapLayers = $derived({
    ...layers,
    subway: layers.subway && (!isolated || isolated === 'subway'),
    rail: layers.rail && (!isolated || isolated === 'commuter-rail'),
    bus: layers.bus && !isolated,
    tram: layers.tram && !isolated,
    ferry: layers.ferry && !isolated,
  });
  const shownModes = $derived(railModes.filter((item) => item === 'subway' ? mapLayers.subway : mapLayers.rail));
  /** @type {number | undefined} */
  let resolution = $state();
  let split = $state(50);
  /** @type {HTMLElement} */
  let panes;
  /** @type {number | undefined} */
  let drag;
  const comparison = createComparison((scale) => { resolution = scale; });
  const precision = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 3 });
  /** @type {[keyof typeof layers, string][]} */
  const controls = [
    ['boundary', 'Urban centre boundary'], ['subway', 'Subway'], ['rail', 'Commuter rail'],
    ['bus', 'Buses'], ['tram', 'Trams'], ['ferry', 'Ferries'], ['stations', 'Stations'], ['busStops', 'Bus stops'], ['gateways', 'Gateways'], ['labels', 'Stop and station labels'], ['accessibility', 'Population overlay'],
  ];

  /** @param {import('./comparison.js').ComparisonMode} next */
  function changeMode(next) {
    mode = next;
    comparison.setMode(next);
  }

  /** @param {import('./comparison.js').Side} side @param {string} id */
  async function selectCity(side, id) {
    const city = cities.find((item) => item.id === id);
    if (!city) return;
    preview = undefined;
    if (side === 'left') leftCity = city;
    else rightCity = city;
    await tick();
    panes.querySelector(`[data-side="${side}"]`)?.querySelector('select')?.focus();
  }

  function clearMode() {
    isolated = undefined;
    preview = undefined;
  }

  /** @param {import('./analytics.js').RailMode} mode */
  function isolateMode(mode) {
    preview = undefined;
    isolated = isolated === mode ? undefined : mode;
  }

  /** @param {keyof typeof layers} key @param {boolean} checked */
  function changeLayer(key, checked) {
    layers[key] = checked;
    if (['subway', 'rail', 'bus', 'tram', 'ferry'].includes(key)) clearMode();
  }

  /** @param {number} next */
  function moveSplit(next) {
    split = Math.max(24, Math.min(76, next));
  }

  /** @param {PointerEvent} event */
  function dragDivider(event) {
    if (event.pointerId !== drag) return;
    const bounds = panes.getBoundingClientRect();
    moveSplit((event.clientX - bounds.left) * 100 / bounds.width);
  }

  /** @param {PointerEvent & {currentTarget: HTMLElement}} event */
  function startDrag(event) {
    if (!event.isPrimary || event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag = event.pointerId;
  }

  /** @param {PointerEvent} event */
  async function endDrag(event) {
    if (event.pointerId !== drag) return;
    drag = undefined;
    await tick();
    comparison.resize();
  }

  /** @param {KeyboardEvent} event */
  async function resizeWithKeys(event) {
    const sizes = { ArrowLeft: split - 4, ArrowRight: split + 4, Home: 24, End: 76 };
    if (!Object.hasOwn(sizes, event.key)) return;
    event.preventDefault();
    moveSplit(sizes[/** @type {keyof typeof sizes} */ (event.key)]);
    await tick();
    comparison.resize();
  }
</script>

<main class="compare-workspace">
  <header class="compare-header">
    <div class="titlebar">
      <AppLogo />Interchange
      {@render viewControls()}
    </div>
    <div class="comparison-toolbar">
      <div class="scale-tools" role="group" aria-label="Geographic comparison">
        <button type="button" aria-pressed={mode === 'fit'} onclick={() => changeMode('fit')}>Fit to boundaries</button>
        <button type="button" aria-pressed={mode === 'equal'} onclick={() => changeMode('equal')}>Equal physical scale</button>
      </div>
      <div class="shared-layers" role="group" aria-label="Shared layers">
        {#each controls as [key, label] (key)}
          <label><input type="checkbox" checked={mapLayers[key]} onchange={(event) => changeLayer(key, event.currentTarget.checked)} />{label}</label>
        {/each}
        {#if layers.accessibility}
          <label>Catchment distance
            <select class="access-distance-select" bind:value={accessDistance}>
              {#each accessDistances as distance (distance)}<option value={distance}>{distance} m</option>{/each}
            </select>
          </label>
        {/if}
      </div>
      {#if mode === 'equal' && resolution !== undefined}
        <output class="comparison-resolution">{precision.format(resolution)} m/px at map centers</output>
      {/if}
    </div>
  </header>

  <div class="compare-panes" bind:this={panes} style:grid-template-columns={`minmax(0, ${split}fr) 9px minmax(0, ${100 - split}fr)`}>
    <section id="comparison-left-map" class="compare-pane" data-side="left" aria-label="Left map">
      {#key leftCity.id}
        <CityMap city={leftCity} sharedLayers={mapLayers} {accessDistance} emphasizedMode={preview?.side === 'left' ? preview.mode : undefined}
          registerMap={(map, fit) => comparison.attach('left', map, fit)}>
          {#snippet citySelector()}
            <label class="city-selector">
              <span>City</span>
              <select aria-label="Left city" value={leftCity.id} onchange={(event) => selectCity('left', event.currentTarget.value)}>
                {#each cities as city (city.id)}<option value={city.id}>{city.name}</option>{/each}
              </select>
            </label>
          {/snippet}
        </CityMap>
      {/key}
    </section>
    <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions (A movable ARIA separator is a keyboard-operable splitter.) -->
    <div
      class="map-divider"
      role="separator"
      tabindex="0"
      aria-label="Map pane divider"
      aria-orientation="vertical"
      aria-controls="comparison-left-map"
      aria-valuemin="24"
      aria-valuemax="76"
      aria-valuenow={Math.round(split)}
      onpointerdown={startDrag}
      onpointermove={dragDivider}
      onpointerup={endDrag}
      onlostpointercapture={endDrag}
      onkeydown={resizeWithKeys}
    ></div>
    <section class="compare-pane" data-side="right" aria-label="Right map">
      {#key rightCity.id}
        <CityMap city={rightCity} sharedLayers={mapLayers} {accessDistance} emphasizedMode={preview?.side === 'right' ? preview.mode : undefined}
          registerMap={(map, fit) => comparison.attach('right', map, fit)}>
          {#snippet citySelector()}
            <label class="city-selector">
              <span>City</span>
              <select aria-label="Right city" value={rightCity.id} onchange={(event) => selectCity('right', event.currentTarget.value)}>
                {#each cities as city (city.id)}<option value={city.id}>{city.name}</option>{/each}
              </select>
            </label>
          {/snippet}
        </CityMap>
      {/key}
    </section>
  </div>
  <AnalysisPane leftId={leftCity.id} rightId={rightCity.id} modes={shownModes} {isolated}
    onPreview={(target) => preview = target} onSelect={isolateMode} onClear={clearMode} onResize={comparison.resize} />
</main>
