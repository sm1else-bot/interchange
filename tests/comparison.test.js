import assert from 'node:assert/strict';
import test from 'node:test';
import { createComparison, groundResolution, zoomForResolution } from '../src/comparison.js';

class Camera {
  zoom = 10;
  listeners = new Map();
  changes = 0;
  fits = 0;

  constructor(lng, lat) { this.center = { lng, lat }; }
  getCenter() { return this.center; }
  getZoom() { return this.zoom; }
  getMinZoom() { return 2; }
  getMaxZoom() { return 19; }
  resize() {}
  fit = () => { this.fits++; };

  on(type, listener) {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set());
    const listeners = this.listeners.get(type);
    listeners.add(listener);
    return { unsubscribe: () => listeners.delete(listener) };
  }

  emit(type, event = {}) {
    for (const listener of this.listeners.get(type) ?? []) listener({ type, ...event });
  }

  jumpTo({ zoom }, event = {}) {
    if (this.zoom === zoom) return;
    assert(++this.changes < 25, 'camera updates must not feed back');
    if (event.comparisonScale) this.emit('moveend');
    this.zoom = zoom;
    this.emit('zoom', event);
    this.emit('moveend', event);
  }

  panTo(lng, lat) {
    this.center = { lng, lat };
    this.emit('moveend');
  }

  get resolution() { return groundResolution(this.center.lat, this.zoom); }
}

const close = (actual, expected) => assert(Math.abs(actual / expected - 1) < 1e-7, `${actual} ≠ ${expected}`);

test('Web Mercator ground resolution accounts for latitude and inverts fractional zoom', () => {
  close(groundResolution(60, 10), groundResolution(0, 10) / 2);
  close(zoomForResolution(48.85, groundResolution(48.85, 10.35)), 10.35);
});

test('fit is independent and equal scale links zoom from either pane while preserving centers', () => {
  let scale;
  const comparison = createComparison((value) => { scale = value; });
  const left = new Camera(-74, 40.71);
  const right = new Camera(2.35, 48.85);
  comparison.attach('left', left, left.fit);
  comparison.attach('right', right, right.fit);
  assert.deepEqual([left.fits, right.fits], [1, 1]);
  left.jumpTo({ zoom: 11 });
  assert.equal(right.zoom, 10);

  comparison.setMode('equal');
  close(left.resolution, right.resolution);
  assert.notEqual(left.zoom, right.zoom);
  assert.deepEqual(right.center, { lng: 2.35, lat: 48.85 });
  right.jumpTo({ zoom: 12 });
  close(left.resolution, right.resolution);
  left.jumpTo({ zoom: 13 });
  close(left.resolution, right.resolution);

  left.panTo(-74.1, 40.6);
  assert.deepEqual(left.center, { lng: -74.1, lat: 40.6 });
  assert.deepEqual(right.center, { lng: 2.35, lat: 48.85 });
  close(left.resolution, scale);
  close(right.resolution, scale);

  comparison.setMode('fit');
  comparison.resize();
  assert.equal(scale, undefined);
  assert.deepEqual([left.fits, right.fits], [3, 3]);
});

test('a replacement adopts the existing scale and the pair stays equal at zoom limits', () => {
  const comparison = createComparison(() => {});
  const left = new Camera(-74, 40.71);
  const right = new Camera(2.35, 48.85);
  comparison.attach('left', left, left.fit);
  const detach = comparison.attach('right', right, right.fit);
  comparison.setMode('equal');
  const scale = left.resolution;
  detach();
  const replacement = new Camera(-74, 40.71);
  comparison.attach('right', replacement, replacement.fit);
  close(replacement.resolution, scale);
  right.jumpTo({ zoom: 15 });
  close(left.resolution, scale);

  detach(); // A stale cleanup must never remove the replacement.
  const highLatitude = new Camera(2.35, 48.85);
  comparison.attach('right', highLatitude, highLatitude.fit);
  left.jumpTo({ zoom: left.getMinZoom() });
  close(left.resolution, highLatitude.resolution);
  assert(left.zoom > left.getMinZoom());
  highLatitude.jumpTo({ zoom: highLatitude.getMaxZoom() });
  close(left.resolution, highLatitude.resolution);
  assert(highLatitude.zoom < highLatitude.getMaxZoom());
});
