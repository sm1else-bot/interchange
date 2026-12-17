import assert from 'node:assert/strict';
import test from 'node:test';
import { accessMetrics } from '../src/accessibility.js';
import { analysisModes } from '../src/workspace-analysis.js';

const data = {
  totals: { population: 100, land_km2: 4 },
  mode_order: analysisModes,
  modes: {
    subway: {status: 'available'},
    'commuter-rail': {status: 'partial'},
    bus: {status: 'unavailable'},
    tram: {status: 'no-service'},
    ferry: {status: 'no-service'},
  },
  coverage_masks: { 800: { population: [37, 18, 20, 25], land_km2: [1, 1, 1, 1] } },
  missing_population_on_land_km2: 0,
  missing_land_grid_km2: 0,
};

test('combined catchments count overlapping modes once and follow the selected modes', () => {
  assert.deepEqual(accessMetrics(data, ['subway'], 800).values, {
    access_population_share: 43, access_population: 43, access_land_share: 50,
  });
  const combined = accessMetrics(data, ['subway', 'commuter-rail'], 800);
  assert.deepEqual(combined.values, { access_population_share: 63, access_population: 63, access_land_share: 75 });
  assert.equal(combined.status, 'partial');
});

test('missing boarding data differ from confirmed no service', () => {
  assert.equal(accessMetrics(data, ['bus'], 800).status, 'unavailable');
  assert.deepEqual(accessMetrics(data, ['tram', 'ferry'], 800).values, {
    access_population_share: 0, access_population: 0, access_land_share: 0,
  });
  assert.equal(accessMetrics(data, ['subway', 'bus'], 800).status, 'partial');
  assert.equal(accessMetrics(undefined, ['tram'], 800).status, 'unavailable');
});
