import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { THEMES } from './petLife.js';

const at = (path) => new URL(path, import.meta.url);
const catalog = readFileSync(at('../../../app/database.py'), 'utf8').split('SEED_COSMETICS = [')[1].split('\n]')[0];
const ids = [...catalog.matchAll(/^ {4}\("(\w+)"/gm)].map(m => m[1]);

test('everything in the shop has a picture', () => {
  const pictures = ['hats', 'backgrounds', 'nameplates', 'particles'].flatMap(dir =>
    readdirSync(at(`../assets/pets/cosmetics/${dir}/`))
      .filter(f => dir !== 'particles' || f.endsWith('.webp'))
      .map(f => f.replace(/\.\w+$/, '')));
  assert.deepEqual([...ids].sort(), pictures.sort());
});

test('pets know every room', () => {
  assert.deepEqual(Object.keys(THEMES).sort(), ids.filter(id => id.startsWith('bg_')).sort());
});
