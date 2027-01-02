import test from 'node:test';
import assert from 'node:assert/strict';
import { pickOpenInstance } from './quickDone.js';

const today = '2027-01-01';
const inst = (id, extra = {}) => ({
  id, chore_id: 7, status: 'pending', due_date: today, assigned_to: null, subtasks: [], ...extra,
});
const tick = by => [{ name: 'Laundry', done: false }, { name: 'Dishes', done: true, done_by: by }];

test('pickOpenInstance takes the open occurrence a helper ticked', () => {
  const list = [inst(1, { subtasks: tick('person.b') })];
  assert.equal(pickOpenInstance(list, 7, 'person.a', today).id, 1);
});

test('pickOpenInstance prefers a ticked one, then own or unassigned, then the oldest', () => {
  const list = [
    inst(1, { assigned_to: 'person.a' }),
    inst(2, { due_date: '2026-12-30', status: 'overdue' }),
    inst(3, { assigned_to: 'person.b', subtasks: tick('person.b') }),
  ];
  assert.equal(pickOpenInstance(list, 7, 'person.a', today).id, 3);
  assert.equal(pickOpenInstance(list.slice(0, 2), 7, 'person.a', today).id, 2);
});

test("pickOpenInstance leaves someone else's untouched occurrence alone", () => {
  assert.equal(pickOpenInstance([inst(1, { assigned_to: 'person.b' })], 7, 'person.a', today), null);
});

test('pickOpenInstance returns null when nothing fits, so quick Done adds a new one', () => {
  const list = [
    inst(1, { chore_id: 8 }),
    inst(2, { due_date: '2027-01-02' }),
    inst(3, { status: 'completed' }),
  ];
  assert.equal(pickOpenInstance(list, 7, 'person.a', today), null);
  assert.equal(pickOpenInstance(undefined, 7, 'person.a', today), null);
});
