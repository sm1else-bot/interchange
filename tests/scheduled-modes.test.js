import assert from 'node:assert/strict';
import test from 'node:test';
import { scheduledLayers, updateScheduledLayers } from '../src/scheduled-map.js';
import { coverageLabel, metricValue, scheduledModes } from '../src/scheduled-modes.js';

test('unknown network metrics differ from a confirmed zero', () => {
  assert.equal(metricValue({ coverage: { status: 'unavailable' }, metrics: null }, 'routes'), null);
  assert.equal(metricValue({ coverage: { status: 'no-service' }, metrics: { routes: 0 } }, 'routes'), 0);
  assert.equal(metricValue({ coverage: { status: 'partial' }, metrics: { routes: 20 } }, 'routes'), 20);
  assert.notEqual(coverageLabel('unavailable'), coverageLabel('no-service'));
});

test('scheduled transit modes have distinct map layer and source identifiers', () => {
  const ids = scheduledModes.flatMap((mode) => Object.values(scheduledLayers(mode)));
  assert.equal(new Set(ids).size, ids.length);
});

test('route selection filters only its own mode and respects the local detail controls', () => {
  const layout = new Map();
  const filters = new Map();
  const map = {
    setLayoutProperty(layer, property, value) { layout.set(layer + ':' + property, value); },
    setFilter(layer, filter) { filters.set(layer, filter); },
    setPaintProperty() {},
    setLayerZoomRange() {},
  };
  const ferry = scheduledLayers('ferry');
  const tram = scheduledLayers('tram');
  updateScheduledLayers(map, 'ferry', true, { stops: true, labels: false, gateways: false },
    { id: 'nycdot-ferry:SIF', number: 'SIF', color: '#FF8330' });
  updateScheduledLayers(map, 'tram', true, { stops: true, labels: true, gateways: true }, undefined);

  assert.deepEqual(filters.get(ferry.focus), ['==', ['get', 'route_id'], 'nycdot-ferry:SIF']);
  assert.equal(filters.get(tram.focus)[2], '');
  assert.equal(filters.get(tram.stops), undefined);
  assert.equal(filters.get(ferry.stops)[1], '"nycdot-ferry:SIF"');
  assert.equal(layout.get(ferry.labels + ':visibility'), 'none');
  assert.equal(layout.get(ferry.gateways + ':visibility'), 'none');
  assert.equal(layout.get(tram.labels + ':visibility'), 'visible');
  assert.equal(layout.get(tram.gateways + ':visibility'), 'visible');
});
