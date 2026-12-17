import assert from 'node:assert/strict';
import test from 'node:test';
import { connectivityResult } from '../src/connectivity.js';

const base = { largest_component_share: 50, components: 3, walking_links: 0 };
const walked = { largest_component_share: 82, components: 2, walking_links: 6 };
const data = {
  selections: {
    1: { status: 'available', profile: 1 },
    5: { status: 'partial', profile: 5 },
    8: { status: 'no-service', profile: null },
    16: { status: 'unavailable', profile: null },
  },
  profiles: { 1: { documented: base, walking: walked }, 5: { documented: base, walking: walked } },
};

test('connectivity uses the exact mode mask and transfer policy', () => {
  assert.equal(connectivityResult(data, ['subway'], 'documented').values.components, 3);
  assert.equal(connectivityResult(data, ['subway'], 'walking').values.largest_component_share, 82);
  assert.equal(connectivityResult(data, ['bus', 'subway'], 'walking').status, 'partial');
  assert.equal(connectivityResult(data, ['subway', 'bus'], 'walking').values.walking_links, 6);
});

test('connectivity distinguishes absent service from missing components and statistics', () => {
  const absent = connectivityResult(data, ['tram'], 'walking');
  assert.equal(absent.status, 'no-service');
  assert.equal(absent.values.boarding_points, 0);
  assert.equal(absent.values.largest_component_share, null);
  assert.equal(connectivityResult(data, ['ferry'], 'walking').values.components, null);
  assert.equal(connectivityResult(undefined, ['bus'], 'walking').status, 'unavailable');
});
