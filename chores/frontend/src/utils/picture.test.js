import test from 'node:test';
import assert from 'node:assert/strict';
import { fitSize } from './picture.js';

test('pictures shrink to fit, keep their shape and never grow', () => {
  assert.deepEqual(fitSize(4000, 3000), [1280, 960]);
  assert.deepEqual(fitSize(3000, 4000), [960, 1280]);
  assert.deepEqual(fitSize(200, 100), [200, 100]);
  assert.deepEqual(fitSize(10000, 1), [1280, 1]);
});
