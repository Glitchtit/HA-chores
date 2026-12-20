import test from 'node:test';
import assert from 'node:assert/strict';
import { placeBubble } from './bubble.js';

const scene = { width: 800, height: 600 };
const size = { width: 190, height: 70 };
const pet = (left, top) => ({ left, top, width: 78, height: 78 });
const head = (p) => ({ x: p.left + p.width / 2, y: p.top });
const hits = (p, o) => p.left < o.left + o.width && o.left < p.left + size.width
  && p.top < o.top + o.height && o.top < p.top + size.height;

test('sits centred just above a pet with free space', () => {
  const p = pet(360, 350);
  const at = placeBubble(size, scene, head(p), [p]);
  assert.ok(Math.abs(at.left + size.width / 2 - 399) <= 6);
  assert.ok(at.top + size.height <= 350 && at.top + size.height > 330);
});

test('avoids a nameplate above the pet and the pet next to it', () => {
  const me = pet(330, 350);
  const plate = { left: 340, top: 270, width: 128, height: 50 };
  const other = pet(550, 350);
  const at = placeBubble(size, scene, head(me), [me, plate, other]);
  for (const o of [me, plate, other]) assert.ok(!hits(at, o));
  assert.equal(at.hidden, 0);
});

test('stays inside the scene for pets at every edge', () => {
  for (const p of [pet(0, 5), pet(722, 5), pet(0, 522), pet(722, 522)]) {
    const at = placeBubble(size, scene, head(p), [p]);
    assert.ok(!hits(at, p));
    assert.ok(at.left >= 0 && at.left + size.width <= 800);
    assert.ok(at.top >= 0 && at.top + size.height <= 600);
  }
});

test('still answers when the scene is full', () => {
  const at = placeBubble(size, scene, { x: 400, y: 300 }, [{ left: 0, top: 0, ...scene }]);
  assert.ok(at.left >= 0 && at.top >= 0);
  assert.ok(at.hidden > 0);
});
