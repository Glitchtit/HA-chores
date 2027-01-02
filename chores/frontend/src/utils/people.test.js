import test from 'node:test';
import assert from 'node:assert/strict';
import { colorOf } from './people.js';

const a = { entity_id: 'person.a', pet_design: 'blue_black' };
const b = { entity_id: 'person.b', pet_design: 'orange_black' };
const c = { entity_id: 'person.c', pet_design: 'blue_black' };

test('a person has the colour of their pet, whatever the order of the list', () => {
  assert.equal(colorOf([a, b], 'person.a'), '#8fd6fb');
  assert.equal(colorOf([b, a], 'person.a'), '#8fd6fb');
  assert.equal(colorOf([a, b], 'person.b'), '#ff8b3d');
});

test('two people with the same pet get different shades that stay put', () => {
  assert.notEqual(colorOf([a, c], 'person.a'), colorOf([a, c], 'person.c'));
  assert.equal(colorOf([a, c], 'person.c'), colorOf([c, a], 'person.c'));
});

test('no pet chosen is orange, and someone who has left is grey', () => {
  assert.equal(colorOf([{ entity_id: 'person.d' }], 'person.d'), '#ff8b3d');
  assert.equal(colorOf([a], 'person.gone'), '#b58c80');
});
