import test from 'node:test';
import assert from 'node:assert/strict';
import { RECURRENCE_OPTIONS, recurrenceOptions } from './recurrence.js';

test('recurrenceOptions adds a custom option for an unknown recurrence, as the last one', () => {
  const opts = recurrenceOptions('weekly:tue');
  assert.ok(opts.some(o => o.value === 'weekly:tue' && o.label === 'Custom: weekly:tue'));
  assert.equal(opts.length, RECURRENCE_OPTIONS.length + 1);
  assert.deepEqual(opts[opts.length - 1], { value: 'weekly:tue', label: 'Custom: weekly:tue' });
});

test('recurrenceOptions keeps the preset list unchanged for a known recurrence', () => {
  const opts = recurrenceOptions('daily');
  assert.equal(opts.length, RECURRENCE_OPTIONS.length);
  assert.deepEqual(opts, RECURRENCE_OPTIONS);
});

test('recurrenceOptions keeps the preset list for empty or missing recurrences', () => {
  assert.deepEqual(recurrenceOptions(''), RECURRENCE_OPTIONS);
  assert.deepEqual(recurrenceOptions(null), RECURRENCE_OPTIONS);
});