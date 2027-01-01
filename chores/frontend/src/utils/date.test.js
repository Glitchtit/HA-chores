// Run with `npm test` (Node's built-in runner). TZ must be set before any Date is built.
process.env.TZ = 'Europe/Helsinki';

import test from 'node:test';
import assert from 'node:assert/strict';
import { daysLeft, dueText, localISODate } from './date.js';

test('localISODate gives the local date after midnight, not the UTC one', () => {
  assert.equal(localISODate(new Date('2026-11-16T23:30:00Z')), '2026-11-17'); // 01:30 EET
  assert.equal(localISODate(new Date('2026-07-15T22:30:00Z')), '2026-07-16'); // 01:30 EEST
  assert.equal(localISODate(new Date('2026-11-16T21:30:00Z')), '2026-11-16'); // 23:30 EET
});

test('dueText says when in words', () => {
  const day = (due) => dueText(due, '2026-12-31', 'Tonight');
  assert.equal(day('2026-12-29'), 'Overdue by 2 days');
  assert.equal(day('2026-12-30'), 'Overdue since yesterday');
  assert.equal(day('2026-12-31'), 'Tonight');
  assert.equal(day('2027-01-01'), 'Tomorrow');
  assert.equal(day('2027-01-04'), 'Monday');
  assert.equal(day('2027-01-07'), '07/01/2027');
});

test('daysLeft counts down to the last day', () => {
  assert.equal(daysLeft('2027-01-03', '2026-12-31'), '3 days left');
  assert.equal(daysLeft('2027-01-01', '2026-12-31'), '1 day left');
  assert.equal(daysLeft('2026-12-31', '2026-12-31'), 'Last day');
});
