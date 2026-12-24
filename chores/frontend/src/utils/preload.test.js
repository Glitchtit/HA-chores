import test from 'node:test';
import assert from 'node:assert/strict';
import { preloadUrls } from './preload.js';

const art = {
  sprites: {
    orange_black: { idle: 'o.idle', happy: 'o.happy', sad: 'o.sad', petted: 'o.petted' },
    blue_black: { idle: 'b.idle', happy: 'b.happy', sad: 'b.sad', petted: 'b.petted' },
  },
  stageSprites: {
    orange_black: { egg: { idle: 'o.egg' }, teen: { idle: 'o.teen.idle', sleep: 'o.teen.sleep' } },
    blue_black: { egg: { idle: 'b.egg' }, teen: { idle: 'b.teen.idle', sleep: 'b.teen.sleep' } },
  },
  cosmeticImg: { hat_santa: 'santa', hat_crown: 'crown', bg_space: 'space' },
};

test('only the pets in the house: their design, their stage, what they wear', () => {
  const pets = [{ pet_design: 'blue_black', stage: 'teen', equipped: { hat: { id: 'hat_santa' } } }];
  assert.deepEqual(preloadUrls(pets, art).sort(),
    ['b.happy', 'b.idle', 'b.petted', 'b.sad', 'b.teen.idle', 'b.teen.sleep', 'santa']);
});

test('two pets share nothing twice, and a cosmetic without art is skipped', () => {
  const pets = [
    { pet_design: 'orange_black', stage: 'egg', equipped: { particle: { id: 'particle_none' } } },
    { pet_design: 'orange_black', stage: 'egg', equipped: {} },
  ];
  assert.deepEqual(preloadUrls(pets, art).sort(), ['o.egg', 'o.happy', 'o.idle', 'o.petted', 'o.sad']);
});

test('an unknown design falls back to the orange sprites, as the page does', () => {
  assert.deepEqual(preloadUrls([{ pet_design: 'green', stage: 'egg' }], art).sort(),
    ['o.happy', 'o.idle', 'o.petted', 'o.sad']);
  assert.deepEqual(preloadUrls(null, art), []);
});
