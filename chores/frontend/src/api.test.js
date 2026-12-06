// Run with `npm test` (Node's built-in runner).
// api.js touches document/window when the module is imported, so minimal
// globals must be set before the dynamic import below. The axios defaults
// adapter is replaced with a recording stub so we can inspect request bodies.

import test from 'node:test';
import assert from 'node:assert/strict';
import axios from 'axios';

globalThis.document = { querySelector: () => null };
globalThis.window = { location: { pathname: '/' } };

let lastConfig = null;
axios.defaults.adapter = async (config) => {
  lastConfig = config;
  return { data: {}, status: 200, statusText: 'OK', headers: {}, config };
};

const api = await import('./api.js');

test('completeInstance defaults to remove_on_undo false', async () => {
  lastConfig = null;
  await api.completeInstance(5, 'person.a');
  assert.ok(lastConfig.url.endsWith('/assignments/5/complete'),
    `unexpected URL: ${lastConfig.url}`);
  const body = JSON.parse(lastConfig.data);
  assert.equal(body.completed_by, 'person.a');
  assert.equal(body.remove_on_undo, false);
});

test('completeInstance sends remove_on_undo when asked', async () => {
  lastConfig = null;
  await api.completeInstance(5, 'person.a', '', true);
  assert.ok(lastConfig.url.endsWith('/assignments/5/complete'),
    `unexpected URL: ${lastConfig.url}`);
  const body = JSON.parse(lastConfig.data);
  assert.equal(body.remove_on_undo, true);
});
test('completeInstance defaults to shown_in_app false', async () => {
  lastConfig = null;
  await api.completeInstance(5, 'person.a');
  assert.equal(JSON.parse(lastConfig.data).shown_in_app, false);
});

test('completeInstance sends shown_in_app when asked', async () => {
  lastConfig = null;
  await api.completeInstance(5, 'person.a', '', false, true);
  const body = JSON.parse(lastConfig.data);
  assert.equal(body.shown_in_app, true);
  assert.equal(body.remove_on_undo, false);
});
