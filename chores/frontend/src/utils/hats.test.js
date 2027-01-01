import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync } from 'node:fs';
import { HATS, HEADS, hatBox } from './hats.js';

const centre = (box, hatId) => parseFloat(box.left) + HATS[hatId][0] * parseFloat(box.width);

test('the hat is centred on the head, wherever the sprite has it', () => {
  for (const [design, stages] of Object.entries(HEADS)) {
    for (const [stage, states] of Object.entries(stages)) {
      for (const [state, [x]] of Object.entries(states)) {
        for (const hatId of Object.keys(HATS)) {
          const got = centre(hatBox(design, stage, state, hatId), hatId);
          assert.ok(Math.abs(got - x * 100) < 1e-6, `${design} ${stage} ${state} ${hatId}`);
        }
      }
    }
  }
});

test('a sad pet has no stage sprite, so the hat follows the base one', () => {
  assert.deepEqual(hatBox('blue_black', 'mythic', 'sad', 'hat_santa'), hatBox('blue_black', 'base', 'sad', 'hat_santa'));
  assert.deepEqual(hatBox('blue_black', undefined, 'idle', 'hat_santa'), hatBox('blue_black', 'base', 'idle', 'hat_santa'));
});

test('every hat with art is measured', () => {
  const withArt = readdirSync(new URL('../assets/pets/cosmetics/hats/', import.meta.url)).map(f => f.replace('.png', ''));
  assert.deepEqual(Object.keys(HATS).sort(), withArt.sort());
});
