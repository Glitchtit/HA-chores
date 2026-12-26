import test from 'node:test';
import assert from 'node:assert/strict';
import { pickPowerup } from './powerups.js';

test('pickPowerup prefers the power-up that matches the difficulty over an older "any" one', () => {
  const powerups = [
    { id: 1, powerup_type: 'xp_boost', applies_to: 'any', multiplier: 1.5 },
    { id: 2, powerup_type: 'blitz', applies_to: 'easy', multiplier: 3 },
  ];
  assert.equal(pickPowerup(powerups, 'easy').id, 2);
});

test('pickPowerup prefers the matching difficulty even with a lower multiplier', () => {
  const powerups = [
    { id: 1, powerup_type: 'xp_boost', applies_to: 'any', multiplier: 3 },
    { id: 2, powerup_type: 'blitz', applies_to: 'easy', multiplier: 2 },
  ];
  assert.equal(pickPowerup(powerups, 'easy').id, 2);
});

test('pickPowerup takes the higher multiplier between two "any" power-ups', () => {
  const powerups = [
    { id: 1, powerup_type: 'xp_boost', applies_to: 'any', multiplier: 1.5 },
    { id: 2, powerup_type: 'blitz', applies_to: 'any', multiplier: 3 },
  ];
  assert.equal(pickPowerup(powerups, 'easy').id, 2);
});

test('pickPowerup falls back to the only "any" power-up and skips a non-matching one', () => {
  const anyOnly = [{ id: 1, powerup_type: 'xp_boost', applies_to: 'any', multiplier: 1.5 }];
  assert.equal(pickPowerup(anyOnly, 'easy').id, 1);

  const hardOnly = [{ id: 2, powerup_type: 'blitz', applies_to: 'hard', multiplier: 3 }];
  assert.equal(pickPowerup(hardOnly, 'easy'), null);
});

test('pickPowerup returns null for a streak shield only and for an empty list', () => {
  assert.equal(pickPowerup([{ id: 1, powerup_type: 'streak_shield', applies_to: 'any' }], 'easy'), null);
  assert.equal(pickPowerup([], 'easy'), null);
});

test('pickPowerup leaves the input array in its original order', () => {
  const powerups = [
    { id: 1, powerup_type: 'xp_boost', applies_to: 'any', multiplier: 1.5 },
    { id: 2, powerup_type: 'blitz', applies_to: 'any', multiplier: 3 },
  ];
  pickPowerup(powerups, 'easy');
  assert.deepEqual(powerups.map(p => p.id), [1, 2]);
});