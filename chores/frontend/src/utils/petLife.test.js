import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { actionAnimation, isMirrored, step } from './petLife.js';

const SPOTS = [{ left: 10, top: 80 }, { left: 25, top: 75 }, { left: 60, top: 80 }, { left: 85, top: 70 }];
const pet = (id, state = 'idle', stage = 'adult') => ({ id, state, stage });

// A repeatable stand-in for Math.random
function seeded(seed) {
  let s = seed;
  return () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
}

/* Runs the pets for some minutes and calls `look` after every half second. */
function live(pets, { minutes = 30, hour = 12, seed = 1, spots = SPOTS, still, life = {} } = {}, look = () => {}) {
  const rng = seeded(seed);
  for (let now = 0; now < minutes * 60_000; now += 500) {
    const before = life;
    life = step(life, pets, spots, { now, hour, still, rng });
    look(life, before, now);
  }
  return life;
}

test('pets roam, and two never head for the same spot', () => {
  const visited = new Set();
  live([pet('a'), pet('b', 'happy'), pet('c')], {}, (life) => {
    const spots = Object.values(life).map(l => l.spot);
    assert.equal(new Set(spots).size, spots.length);
    visited.add(life.a.spot);
  });
  assert.equal(visited.size, SPOTS.length);
});

test('a roaming pet faces where it is going', () => {
  let trips = 0;
  live([pet('a', 'happy')], {}, (life, before) => {
    if (!before.a || before.a.spot === life.a.spot) return;
    trips += 1;
    assert.equal(life.a.facesLeft, SPOTS[life.a.spot].left < SPOTS[before.a.spot].left);
  });
  assert.ok(trips > 10);
});

test('eggs and sad pets stay where they are', () => {
  live([pet('a', 'sad'), pet('b', 'idle', 'egg'), pet('c', 'happy', 'egg')], {}, (life) => {
    assert.deepEqual([life.a.spot, life.b.spot, life.c.spot], [0, 1, 2]);
  });
});

test('with no free spot, or less motion asked for, nobody roams', () => {
  const pets = ['a', 'b', 'c', 'd', 'e'].map(id => pet(id, 'happy'));
  live(pets, {}, (life) => assert.deepEqual(Object.values(life).map(l => l.spot), [0, 1, 2, 3, 4]));
  live([pet('a', 'happy')], { still: true }, (life) => assert.equal(life.a.action, null));
});

test('pets sleep at night, unless they are happy', () => {
  for (const [hour, asleep] of [[7, true], [8, false], [21, false], [22, true], [0, true]]) {
    const life = live([pet('a'), pet('b', 'happy')], { minutes: 1, hour });
    assert.deepEqual([life.a.asleep, life.b.asleep], [asleep, false], `${hour}:00`);
  }
});

test('a touch wakes a pet for a minute', () => {
  const at = (life, state, now) => step(life, [pet('a', state)], SPOTS, { now, hour: 23, rng: () => 0.5 });
  let life = at({}, 'idle', 0);
  assert.equal(life.a.asleep, true);
  life = at(life, 'petted', 1000);
  assert.equal(life.a.asleep, false);
  life = at(life, 'idle', 60_000);
  assert.equal(life.a.asleep, false);
  // it may be in the middle of something, but is asleep soon after
  life = live([pet('a')], { hour: 23, life: { a: { ...life.a, awakeUntil: 0 } } });
  assert.equal(life.a.asleep, true);
});

test('neighbours greet each other face to face', () => {
  let greetings = 0;
  live([pet('a'), pet('b')], { spots: SPOTS.slice(0, 2) }, (life, before) => {
    if (life.a.action === 'hop' && life.b.action === 'hop' && before.a?.action !== 'hop' && before.b?.action !== 'hop') {
      greetings += 1;
      assert.deepEqual([life.a.facesLeft, life.b.facesLeft], [false, true]);
    }
  });
  assert.ok(greetings > 5);
});

test('nothing changes between decisions, so the page is not redrawn', () => {
  const pets = [pet('a')];
  const life = step({}, pets, SPOTS, { now: 0, hour: 12 });
  assert.equal(step(life, pets, SPOTS, { now: 500, hour: 12 }), life);
});

test('someone who left the household no longer holds a spot', () => {
  const life = step({}, [pet('a'), pet('b')], SPOTS, { now: 0, hour: 12 });
  assert.deepEqual(Object.keys(step(life, [pet('b')], SPOTS, { now: 500, hour: 12 })), ['b']);
});

test('sprites drawn facing left are mirrored the other way round', () => {
  assert.equal(isMirrored('blue_black', 'adult', 'idle', true), false);
  assert.equal(isMirrored('blue_black', 'mythic', 'idle', true), true);
  assert.equal(isMirrored('blue_black', 'adult', 'sad', true), true);
});

test('every action has its keyframes', () => {
  const css = readFileSync(new URL('../index.css', import.meta.url), 'utf8');
  const seen = new Set();
  live([pet('a', 'happy'), pet('b'), pet('c', 'sad'), pet('d', 'idle', 'egg')], { minutes: 120 }, (life) => {
    Object.values(life).forEach(l => l.action && seen.add(actionAnimation(l).split(' ')[0]));
  });
  assert.ok(seen.size >= 8, [...seen].join());
  for (const name of seen) assert.ok(css.includes(`@keyframes ${name} `), name);
});
