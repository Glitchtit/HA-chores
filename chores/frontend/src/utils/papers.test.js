import test from 'node:test';
import assert from 'node:assert/strict';
import { PAPER_SPOTS, placePapers } from './papers.js';

test('loose paintings never share a spot on the floor', () => {
  const placed = placePapers([9, 1, 17, 2].map(id => ({ id })));
  assert.equal(new Set(placed.map(p => p.spot)).size, 4);
  assert.equal(placed[0].spot, PAPER_SPOTS[1]); // the oldest keeps its own
  assert.equal(placePapers(Array.from({ length: 20 }, (_, id) => ({ id }))).length, PAPER_SPOTS.length);
});
