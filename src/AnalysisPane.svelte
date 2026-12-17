<script>
  import { tick } from 'svelte';
  import ScheduledComparison from './ScheduledComparison.svelte';
  import AnalysisMethod from './AnalysisMethod.svelte';
  import MetricComparison from './MetricComparison.svelte';
  import ModeComposition from './ModeComposition.svelte';
  import { absoluteMetrics, loadRailAnalysis, modeLabels, normalizedMetrics, shownMetrics } from './analytics.js';

  /** @typedef {import('./analytics.js').RailMode} RailMode */
  /** @typedef {import('./analytics.js').RailAnalysis} RailAnalysis */
  /** @typedef {{id: string, data?: RailAnalysis, error?: string}} Result */
  /** @type {{
   * leftId: string,
   * rightId: string,
   * modes: RailMode[],
   * isolated?: RailMode,
   * onPreview: (target?: import('./analytics.js').ModeTarget) => void,
   * onSelect: (mode: RailMode) => void,
   * onClear: () => void,
   * onResize: () => void,
   * }} */
  let { leftId, rightId, modes, isolated, onPreview, onSelect, onClear, onResize } = $props();

  const tabs = ['Overview', 'Normalized metrics', 'Modal composition', 'Bus network', 'Tram network', 'Ferry network'];
  const id = $props.id();
  let tab = $state(0);
  let expanded = $state(window.innerWidth > 600);
  let height = $state(Math.min(270, Math.round(window.innerHeight * 0.32)));
  /** @type {HTMLElement} */
  let body;
  /** @type {HTMLElement | undefined} */
  let tablist = $state();
  /** @type {{pointer: number, y: number, height: number} | undefined} */
  let drag;
  /** @type {Result | undefined} */
  let first = $state();
  /** @type {Result | undefined} */
  let second = $state();
  const left = $derived(first?.id === leftId ? first?.data : undefined);
  const right = $derived(second?.id === rightId ? second?.data : undefined);
  const error = $derived((first?.id === leftId && first.error) || (second?.id === rightId && second.error));
  /** @type {'rail' | 'tram' | 'ferry'} */
  let normalizedMode = $state('rail');
  const infrastructureModes = /** @type {const} */ (['rail', 'tram', 'ferry']);
  const scheduledTab = $derived(tab === 3 ? 'bus' : tab === 4 ? 'tram' : tab === 5 ? 'ferry' : undefined);
  const network = $derived(scheduledTab ?? (tab === 1 && normalizedMode !== 'rail' ? normalizedMode : undefined));
  const normalized = $derived(tab === 1);
  const scope = $derived(network ? `Whole-city ${network} metrics` : modes.length === 2 ? 'Whole-city rail totals' : modes.length ? `Mode filter: ${modeLabels[modes[0]]}` : 'No rail modes shown');

  const railRows = $derived.by(() => {
    const a = left && shownMetrics(left, modes);
    const b = right && shownMetrics(right, modes);
    if (!a || !b) return [];
    return (normalized ? normalizedMetrics : absoluteMetrics).map((metric) => ({
      label: metric.label, unit: metric.unit, a: a[metric.key], b: b[metric.key],
    }));
  });

  /** @param {string} cityId @param {(result: Result) => void} assign */
  function observeCity(cityId, assign) {
    const controller = new AbortController();
    loadRailAnalysis(cityId, controller.signal)
      .then((data) => { if (!controller.signal.aborted) assign({ id: cityId, data }); })
      .catch(() => { if (!controller.signal.aborted) assign({ id: cityId, error: 'Rail metrics could not be loaded.' }); });
    return () => controller.abort();
  }

  $effect(() => observeCity(leftId, (result) => { first = result; }));
  $effect(() => observeCity(rightId, (result) => { second = result; }));

  async function togglePane() {
    onPreview();
    expanded = !expanded;
    await tick();
    onResize();
  }

  /** @param {number} next */
  function chooseTab(next) {
    onPreview();
    tab = next;
  }

  /** @param {KeyboardEvent} event */
  async function navigateTabs(event) {
    const steps = { ArrowLeft: (tab + tabs.length - 1) % tabs.length, ArrowRight: (tab + 1) % tabs.length, Home: 0, End: tabs.length - 1 };
    if (!Object.hasOwn(steps, event.key)) return;
    event.preventDefault();
    chooseTab(steps[/** @type {keyof typeof steps} */ (event.key)]);
    await tick();
    tablist?.querySelectorAll('button')[tab]?.focus();
  }

  /** @param {number} next */
  function resizePane(next) {
    height = Math.round(Math.min(window.innerHeight * 0.53, Math.max(130, next)));
  }

  /** @param {PointerEvent & {currentTarget: HTMLElement}} event */
  function startResize(event) {
    if (!event.isPrimary || event.button !== 0) return;
    drag = { pointer: event.pointerId, y: event.clientY, height: body.offsetHeight };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  /** @param {PointerEvent} event */
  function moveResize(event) {
    if (drag?.pointer === event.pointerId) resizePane(drag.height + drag.y - event.clientY);
  }

  /** @param {PointerEvent} event */
  async function endResize(event) {
    if (drag?.pointer !== event.pointerId) return;
    drag = undefined;
    await tick();
    onResize();
  }

  /** @param {KeyboardEvent} event */
  async function keyboardResize(event) {
    if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
    event.preventDefault();
    resizePane(body.offsetHeight + (event.key === 'ArrowUp' ? 32 : -32));
    await tick();
    onResize();
  }
</script>

<section class="analysis-pane" aria-label="Transit analysis">
  {#if expanded}
    <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions (The focusable ARIA splitter supports arrow keys.) -->
    <div class="analysis-divider" role="separator" tabindex="0" aria-label="Analysis pane height" aria-orientation="horizontal"
      aria-controls={`${id}-body`} aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(height / window.innerHeight * 100)}
      onpointerdown={startResize} onpointermove={moveResize} onpointerup={endResize}
      onlostpointercapture={endResize} onkeydown={keyboardResize}></div>
  {/if}
  <div class="analysis-toolbar">
    <button type="button" aria-expanded={expanded} aria-controls={`${id}-body`} onclick={togglePane}>
      <span aria-hidden="true">{expanded ? '▾' : '▸'}</span> Transit analysis
    </button>
    {#if expanded}
      <div class="analysis-tabs" role="tablist" aria-label="Transit analysis views" bind:this={tablist}>
        {#each tabs as label, index (label)}
          <button type="button" role="tab" id={`${id}-tab-${index}`} aria-selected={tab === index}
            aria-controls={`${id}-content`} tabindex={tab === index ? 0 : -1}
            onclick={() => chooseTab(index)} onkeydown={navigateTabs}>{label}</button>
        {/each}
      </div>
      <span class="analysis-scope" aria-live="polite">{scope}</span>
      {#if isolated}<button type="button" onclick={onClear}>Clear mode isolation</button>{/if}
    {/if}
  </div>
  <div id={`${id}-body`} class="analysis-body" bind:this={body} hidden={!expanded} style:--analysis-height={`${height}px`}>
    {#if expanded}
      <div id={`${id}-content`} role="tabpanel" aria-labelledby={`${id}-tab-${tab}`} tabindex="0">
        {#if normalized}
          <div class="scale-tools bus-analysis-controls" role="group" aria-label="Infrastructure mode">
            {#each infrastructureModes as choice (choice)}
              <button type="button" aria-pressed={normalizedMode === choice} onclick={() => normalizedMode = choice}>
                {choice === 'rail' ? 'Rail' : choice === 'tram' ? 'Tram' : 'Ferry'}
              </button>
            {/each}
          </div>
        {/if}
        {#if network}
          {#key network}
            <ScheduledComparison {leftId} {rightId} mode={network} initialNormalized={normalized} />
          {/key}
        {:else if error}
          <p class="analysis-note" role="status">{error}</p>
        {:else if !left || !right}
          <p class="analysis-note" role="status">Loading city metrics…</p>
        {:else if modes.length === 0}
          <p class="analysis-note">Enable Subway or Commuter rail in Shared layers to compare their metrics.</p>
        {:else if tab === 2}
          <ModeComposition {left} {right} {modes} {isolated} {onPreview} {onSelect} />
        {:else}
          <MetricComparison {left} {right} metrics={railRows} {normalized}
            label={normalized ? 'Normalized rail comparison' : 'Absolute rail comparison'} />
        {/if}
      </div>
      {#if !network && (leftId === 'chennai' || rightId === 'chennai')}
        <p class="analysis-note">Chennai uses community-mapped rail geometry. Results describe the published rail snapshot.</p>
      {/if}
      {#if !network}<AnalysisMethod />{/if}
    {/if}
  </div>
</section>
