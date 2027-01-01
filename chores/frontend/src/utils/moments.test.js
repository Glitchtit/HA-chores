import test from 'node:test';
import assert from 'node:assert/strict';
import { summaryRows } from './moments.js';

test('the summary puts the big things first and joins levels', () => {
  const rows = summaryRows([
    { key: 1, type: 'levelup', oldLevel: 3, newLevel: 4 },
    { key: 2, type: 'badge', icon: '🦉', name: 'Night Owl', description: 'Late.' },
    { key: 3, type: 'powerup', icon: '⚡', name: 'Boost', description: '2x XP', uses_remaining: 1 },
    { key: 4, type: 'levelup', oldLevel: 4, newLevel: 5 },
    { key: 5, type: 'boss', boss: { name: 'Dust Yeti', category: 'cleaning', coins: 30, reward: { slot: 'background', name: 'Aurora' } } },
  ]);
  assert.deepEqual(rows.map(r => r.title), ['Dust Yeti is beaten', 'Level 5', 'Night Owl', 'Boost']);
  assert.equal(rows[0].art, 'boss-cleaning-down');
  assert.equal(rows[0].note, '30 coins for everyone, and a new background for your pet: Aurora.');
  assert.equal(rows[1].note, 'Up from level 3.');
  assert.equal(rows[3].note, 'New power-up. 2x XP. Good for one use, for 7 days.');
});
