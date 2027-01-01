import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { artFor, CHORE_ICONS, bossArt } from './art.js';

test('an emoji finds its sprite with and without the variation selector', () => {
  assert.equal(artFor('🍽️'), 'dishes');
  assert.equal(artFor('🍽'), 'dishes');
  assert.equal(artFor('👨‍🍳'), 'pot');
  assert.equal(artFor('🔥'), 'flame');
});

test('a pair has its own sprite; of other combinations the last one with a sprite counts', () => {
  assert.deepEqual(['🧦🧺', '🍽️⬆️', '🛏️🧺', '🧽🧺', '🧺🦖', '🧑‍🔧', '🧺🧦', '🍽️ 🫧'].map(artFor),
    ['socks', 'dishwasher-full', 'bedsheets', 'laundry', 'laundry', 'wrench', 'socks', 'dishwasher']);
});

test('an unknown or missing emoji has none', () => {
  assert.equal(artFor('🦖'), null);
  assert.equal(artFor(null), null);
});

test('every icon the chore form offers is drawn, once', () => {
  for (const [emoji, name] of CHORE_ICONS) {
    assert.ok(name && existsSync(new URL(`../assets/art/${name}.webp`, import.meta.url)), emoji);
  }
  assert.equal(new Set(CHORE_ICONS.map(([, name]) => name)).size, CHORE_ICONS.length);
});

test('every type of chore has its boss, in every pose', () => {
  for (const category of ['dishes', 'laundry', 'cleaning', 'trash', 'cooking', 'upkeep', 'other']) {
    for (const pose of [undefined, 'hurt', 'roar', 'down']) {
      const name = bossArt({ category }, pose);
      assert.ok(name.includes(category) && existsSync(new URL(`../assets/art/${name}.webp`, import.meta.url)), name);
    }
  }
  assert.equal(bossArt({ category: null }), 'boss-other');
});
