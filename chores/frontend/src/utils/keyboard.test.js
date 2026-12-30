import test from 'node:test';
import assert from 'node:assert/strict';
import { blurWithKeyboard } from './keyboard.js';

function setup() {
  const viewport = Object.assign(new EventTarget(), { height: 800, scale: 1 });
  const page = new EventTarget();
  const field = { blurs: 0, blur() { this.blurs += 1; } };
  const stop = blurWithKeyboard(field, viewport, page);
  const resize = (height, scale = 1) => {
    Object.assign(viewport, { height, scale });
    viewport.dispatchEvent(new Event('resize'));
  };
  return { field, page, resize, stop };
}

test('blurs when the keyboard closes, not while it opens or changes a little', () => {
  const { field, resize } = setup();
  [700, 500, 450, 500].forEach(h => resize(h));
  assert.equal(field.blurs, 0);
  resize(800);
  assert.equal(field.blurs, 1);
});

test('pinch zoom is not a keyboard', () => {
  const { field, resize } = setup();
  resize(400, 2);
  resize(800, 1);
  assert.equal(field.blurs, 0);
});

test('a drag blurs only when the viewport does not show the keyboard', () => {
  const silent = setup();
  silent.page.dispatchEvent(new Event('touchmove'));
  assert.equal(silent.field.blurs, 1);

  const { field, page, resize } = setup();
  resize(450);
  page.dispatchEvent(new Event('touchmove'));
  assert.equal(field.blurs, 0);
});

test('stops watching', () => {
  const { field, page, resize, stop } = setup();
  stop();
  resize(450);
  resize(800);
  page.dispatchEvent(new Event('touchmove'));
  assert.equal(field.blurs, 0);
});
