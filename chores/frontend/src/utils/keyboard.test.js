import test from 'node:test';
import assert from 'node:assert/strict';
import { watchKeyboard } from './keyboard.js';

function setup(t, start = { height: 800 }) {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const viewport = Object.assign(new EventTarget(), { scale: 1, ...start });
  const page = new EventTarget();
  const seen = { blurs: 0, closes: 0 };
  const stop = watchKeyboard({ blur() { seen.blurs += 1; } }, () => { seen.closes += 1; }, viewport, page);
  const resize = (height, scale = 1, width = viewport.width) => {
    Object.assign(viewport, { height, scale, width });
    viewport.dispatchEvent(new Event('resize'));
  };
  const settle = () => t.mock.timers.tick(300);
  const drag = () => page.dispatchEvent(new Event('touchmove'));
  return { seen, resize, settle, drag, stop };
}

test('sees the keyboard close, not a small change while it is open', (t) => {
  const { seen, resize, settle } = setup(t);
  for (const h of [700, 450, 500]) { resize(h); settle(); }
  assert.equal(seen.closes, 0);
  resize(600);
  resize(800);
  settle();
  assert.deepEqual(seen, { blurs: 0, closes: 1 });
});

test('opening may overshoot or bounce: some apps shrink the page twice', (t) => {
  const { seen, resize, settle } = setup(t);
  [600, 200, 100, 450].forEach(h => resize(h));
  settle();
  [800, 450].forEach(h => resize(h));
  settle();
  resize(100); // slow enough to settle halfway
  settle();
  resize(450);
  settle();
  assert.deepEqual(seen, { blurs: 0, closes: 0 });
});

test('pinch zoom is not a keyboard', (t) => {
  const { seen, resize, settle } = setup(t);
  resize(400, 2);
  resize(800, 1);
  settle();
  assert.equal(seen.closes, 0);
});

test('a drag blurs only when the viewport does not show the keyboard', (t) => {
  const { seen, resize, drag } = setup(t);
  drag();
  assert.equal(seen.blurs, 1);
  resize(450);
  drag();
  assert.equal(seen.blurs, 1);
});

test('turning the phone is not the keyboard closing', (t) => {
  const { seen, resize, settle, drag } = setup(t, { height: 360, width: 800 }); // landscape, no keyboard
  resize(120); // the keyboard opens
  settle();
  resize(450, 1, 360); // turned to portrait, the keyboard is still open
  settle();
  drag();
  assert.deepEqual(seen, { blurs: 0, closes: 0 });
  resize(800); // the keyboard closes
  settle();
  assert.deepEqual(seen, { blurs: 0, closes: 1 });
});

test('stops watching', (t) => {
  const { seen, resize, settle, drag, stop } = setup(t);
  resize(450);
  resize(800);
  stop();
  settle();
  drag();
  assert.deepEqual(seen, { blurs: 0, closes: 0 });
});
