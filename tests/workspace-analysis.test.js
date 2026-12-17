import assert from 'node:assert/strict';
import test from 'node:test';
import { analysisModes, analysisValue, formatCompositionShare, sharesOfAvailable } from '../src/workspace-analysis.js';

test('composition uses the available values without assigning a share to unavailable data', () => {
  const { total, shares } = sharesOfAvailable([6, 0, null, 2, 2]);
  assert.equal(total, 10);
  assert.deepEqual(shares, [0.6, 0, null, 0.2, 0.2]);
  assert.deepEqual(sharesOfAvailable([0, null, 0]), { total: 0, shares: [null, null, null] });
  assert.equal(formatCompositionShare(0.0002), '<0.1%');
  assert.equal(formatCompositionShare(0), '0%');
});

test('coverage keeps confirmed zeros, measured subsets, and missing values distinct', () => {
  assert.equal(analysisValue({ status: 'no-service', values: { routes: 0 } }, 'routes'), 0);
  assert.equal(analysisValue({ status: 'partial', values: { routes: 20 } }, 'routes'), 20);
  assert.equal(analysisValue({ status: 'unavailable', values: { routes: 20 } }, 'routes'), null);
  assert.equal(analysisValue({ status: 'available', values: {} }, 'routes'), null);
  assert.equal(analysisValue({ status: 'available', values: { routes: -1 } }, 'routes'), null);
  assert.deepEqual(analysisModes, ['subway', 'commuter-rail', 'bus', 'tram', 'ferry']);
});
