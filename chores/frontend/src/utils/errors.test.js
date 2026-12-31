import test from 'node:test';
import assert from 'node:assert/strict';
import { errorMessage } from './errors.js';

test('a 422 shows the check that failed', () => {
  const e = { response: { data: { detail: [{ msg: 'Value error, Each task needs its own name: "Tidy room" is there twice.' }] } } };
  assert.equal(errorMessage(e, 'Failed'), 'Each task needs its own name: "Tidy room" is there twice.');
});

test('a plain detail is shown as is', () => {
  assert.equal(errorMessage({ response: { data: { detail: 'Chore not found' } } }, 'Failed'), 'Chore not found');
});

test('no detail falls back', () => {
  assert.equal(errorMessage(new Error('Network Error'), 'Failed'), 'Failed');
  assert.equal(errorMessage({ response: { data: '<html>' } }, 'Failed'), 'Failed');
});
