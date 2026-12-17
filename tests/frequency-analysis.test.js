import assert from 'node:assert/strict';
import test from 'node:test';
import { frequencyCity, serviceTime } from '../src/frequency-analysis.js';
import { analysisValue } from '../src/workspace-analysis.js';

test('frequency charts distinguish a known absence of service from missing metrics', () => {
  const city = { id: 'chennai', name: 'Chennai' };
  const snapshot = { modes: {
    tram: { status: 'no-service', departures: 0, per_100k: 0, peak_headway: null, span_hours: null },
    bus: { status: 'partial', departures: 52450, per_100k: 457.423, peak_headway: 10 },
  } };
  const { data } = frequencyCity(city, snapshot);
  assert.equal(analysisValue(data.tram, 'departures'), 0);
  assert.equal(analysisValue(data.tram, 'span_hours'), null);
  assert.equal(analysisValue(data.ferry, 'departures'), null);
  assert.equal(analysisValue(data.bus, 'departures'), 52450);
  assert.equal(data.bus.status, 'partial');
  assert.equal(analysisValue(frequencyCity(city, undefined).data.bus, 'departures'), null);
});

test('service-day clock exposes an overnight continuation without wrapping it away', () => {
  assert.equal(serviceTime(0), '00:00');
  assert.equal(serviceTime(90660), '01:11 (+1d)');
  assert.equal(serviceTime(null), 'Unavailable');
});
