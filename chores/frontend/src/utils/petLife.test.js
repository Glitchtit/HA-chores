import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  MESS_SPOTS, PET_SPOTS, actionAnimation, floorPlace, isMirrored, landmarks, personality, positionOf, remembrance, shadowAnimation, standingPlace, step,
} from './petLife.js';

const SPOTS = [{ left: 10, top: 80 }, { left: 25, top: 75 }, { left: 60, top: 80 }, { left: 85, top: 70 }];
const pet = (id, state = 'idle', stage = 'adult') => ({ id, state, stage });

// A repeatable stand-in for Math.random
function seeded(seed) {
  let s = seed;
  return () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
}

/* Runs the pets for some minutes and calls `look` after every half second. */
function live(pets, { minutes = 30, hour = 12, seed = 1, spots = SPOTS, still, life = {}, start = 0, ...world } = {}, look = () => {}) {
  const rng = seeded(seed);
  for (let now = start; now < start + minutes * 60_000; now += 500) {
    const before = life;
    life = step(life, pets, spots, { now, hour, still, rng, ...world });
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
  // each pet goes to bed up to 45 minutes before or after the others
  for (const [hour, asleep] of [[6.5, true], [9, false], [21, false], [23, true], [0, true]]) {
    const life = live([pet('a'), pet('b', 'happy')], { minutes: 1, hour });
    assert.deepEqual([life.a.asleep, life.b.asleep], [asleep, false], `${hour}:00`);
  }
});

test('at bedtime a pet yawns before it falls asleep, and stretches in the morning', () => {
  const seen = [];
  let life = live([pet('a')], { minutes: 1, hour: 20 });
  life = live([pet('a')], { minutes: 1, hour: 23.5, life, start: 60_000 }, (now) => {
    if (now.a.action && !seen.includes(now.a.action)) seen.push(now.a.action);
  });
  assert.ok(life.a.asleep);
  assert.ok(seen.includes('yawn'), seen.join());
  life = live([pet('a')], { minutes: 1, hour: 10, life, start: 120_000 }, (now, before) => {
    if (before.a.asleep && !now.a.asleep) assert.deepEqual([now.a.action, now.a.emote], ['stretch', '☀️']);
  });
  assert.equal(life.a.asleep, false);
});

test('sleepers turn over and dream', () => {
  let turns = 0;
  let dreams = 0;
  live([pet('a')], { minutes: 20, hour: 2 }, (life, before) => {
    if (life.a.action === 'turn' && before.a?.action !== 'turn') turns += 1;
    if (life.a.emoteAt !== before.a?.emoteAt) dreams += 1;
  });
  assert.ok(turns > 5 && dreams > 3, `${turns} ${dreams}`);
});

test('a touch wakes a pet for a minute, and the others look over', () => {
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

test('the others look over when a pet is touched, and cheer for a finished chore', () => {
  const pets = [pet('a'), pet('b'), pet('c', 'sad')];
  const SPOTS = [{ left: 10, top: 80 }, { left: 25, top: 75 }, { left: 40, top: 80 }];
  let life = step({}, pets, SPOTS, { now: 0, hour: 12, rng: () => 0.5 });
  life = { ...life, b: { ...life.b, until: 99_999 } };
  const touched = step(life, [pet('a', 'petted'), pet('b'), pet('c', 'sad')], SPOTS, { now: 500, hour: 12, rng: () => 0.5 });
  assert.deepEqual([touched.b.action, touched.b.emote, touched.b.facesLeft], ['tilt', '❗', true]);
  assert.deepEqual([touched.c.action, touched.c.emote], ['look', undefined]);
  const cheered = step(life, [{ ...pet('a', 'happy'), celebrating: true }, pet('b'), pet('c', 'sad')], SPOTS, { now: 500, hour: 12, rng: () => 0.5 });
  assert.deepEqual([cheered.b.action, cheered.b.emote], ['hop', '🎉']);
});

test('neighbours greet each other face to face', () => {
  let greetings = 0;
  live([pet('a'), pet('b')], { spots: SPOTS.slice(0, 2) }, (life, before) => {
    if (life.a.action === 'hop' && life.b.action === 'hop' && before.a?.action !== 'hop' && before.b?.action !== 'hop') {
      greetings += 1;
      const aIsLeft = positionOf(life.a, SPOTS).left < positionOf(life.b, SPOTS).left;
      assert.deepEqual([life.a.facesLeft, life.b.facesLeft], [!aIsLeft, aIsLeft]);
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
  const pets = [{ ...pet('a', 'happy'), tricks: ['flip', 'bow', 'jump'] }, pet('b'), pet('c', 'sad'), pet('d', 'idle', 'egg'), pet('e')];
  for (const hour of [12, 21.5, 23]) {
    live(pets, { minutes: 120, hour, places: CABIN, messes: [{ left: 40, top: 60 }] }, (life) => {
      Object.values(life).forEach(l => l.action && seen.add(actionAnimation(l).split(' ')[0]));
    });
  }
  assert.ok(seen.size >= 23, [...seen].join());
  seen.add('pet-shadow-hop');
  for (const name of seen) assert.ok(css.includes(`@keyframes ${name} `), name);
});

const CABIN = landmarks({ season: 'winter', isDay: true, isRaining: false });

test('the cabin has its places, the fire is out in summer, and the sun only shines by day', () => {
  assert.deepEqual(CABIN.map(p => p.key), ['bowl', 'bed', 'window', 'rug', 'shelf', 'fire', 'sun']);
  assert.deepEqual(landmarks({ season: 'summer', isDay: false, isRaining: false }).map(p => p.key), ['bowl', 'bed', 'window', 'rug', 'shelf']);
  assert.equal(landmarks({ season: 'summer', isDay: true, isRaining: true }).find(p => p.key === 'window').then[0].emote, '🌧️');
  // the unlockable rooms have the same furniture, with their own view
  const space = landmarks({ season: 'summer', isDay: false, isRaining: true, theme: 'bg_space' });
  assert.deepEqual(space.map(p => p.key), CABIN.map(p => p.key));
  assert.deepEqual([space[2].then[0].emote, space[6].then[0].emote], ['🪐', '✨']);
});

test('every pet has its own, lasting ways', () => {
  assert.deepEqual(personality('person.anna'), personality('person.anna'));
  const all = ['person.a', 'person.b', 'person.c', 'person.d', 'person.e', 'person.f'].map(personality);
  assert.ok(new Set(all.map(t => t.favorite)).size > 1);
  for (const t of all) {
    assert.ok(t.energy >= 0.75 && t.energy <= 1.25 && Math.abs(t.sleepy) <= 45);
  }
});

test('pets go to the places in the cabin and do what one does there', () => {
  const done = new Map();
  live([pet('a'), pet('b')], { minutes: 120, places: CABIN }, (life, before) => {
    for (const id of ['a', 'b']) {
      const me = life[id];
      const arrived = before[id]?.action === 'walk' && me.action !== 'walk';
      if (!arrived || !me.at || !CABIN.some(p => p.key === me.at.key)) continue;
      const place = CABIN.find(p => p.key === me.at.key);
      if (place.key === 'bed') assert.ok(me.asleep && me.nap);
      else {
        assert.equal(me.action, place.then[0].action, place.key);
        assert.equal(me.facesLeft, place.facesLeft, place.key);
      }
      done.set(place.key, (done.get(place.key) || 0) + 1);
    }
    // two pets never share a place
    if (life.a.at && life.b.at && life.a.at.key !== 'friend' && life.b.at.key !== 'friend') {
      assert.notEqual(life.a.at.key, life.b.at.key);
    }
  });
  assert.equal(done.size, CABIN.length, [...done.keys()].join());
});

test('a nap in the bed ends with a stretch', () => {
  let naps = 0;
  live([pet('a')], { minutes: 240, places: CABIN, seed: 3 }, (life, before) => {
    if (before.a?.nap && !life.a.asleep) {
      naps += 1;
      assert.equal(life.a.action, 'stretch');
    }
  });
  assert.ok(naps > 0);
});

test('pets go and sniff at a mess, and do not like it', () => {
  const mess = { left: 40, top: 65 };
  let visits = 0;
  live([pet('a')], { minutes: 60, messes: [mess] }, (life, before) => {
    if (life.a.action === 'sniff' && before.a.action === 'walk' && before.a.at?.key === 'mess') {
      visits += 1;
      const at = positionOf(life.a, SPOTS);
      assert.equal(Math.abs(at.left - mess.left), 12);
      assert.equal(life.a.facesLeft, mess.left < at.left);
    }
    if (before.a?.action === 'sniff' && before.a.queue[0]?.action === 'shake' && life.a.action !== 'sniff') {
      assert.deepEqual([life.a.action, life.a.emote], ['shake', '💢']);
    }
  });
  assert.ok(visits > 3, `${visits}`);
});

test('friends play tag: one runs off, the other runs after it', () => {
  let chases = 0;
  live([pet('a', 'happy'), pet('b', 'happy')], { minutes: 60 }, (life, before) => {
    for (const [runner, chaser] of [['a', 'b'], ['b', 'a']]) {
      if (life[runner].gait === 'scurry' && life[runner].action === 'walk' && before[runner]?.action !== 'walk') {
        assert.equal(life[runner].emote, '❗');
        assert.deepEqual(life[chaser].queue, [{ action: 'follow', with: runner }]);
        chases += 1;
      }
    }
  });
  assert.ok(chases > 2, `${chases}`);
});

test('pets watch the mouse, and one it comes close to looks up once', () => {
  const pointer = { left: 20, top: 78 }; // just right of the pet at 10, 80
  const pets = [pet('a')];
  let life = { a: { ...step({}, pets, SPOTS, { now: 0, hour: 12 }).a, facesLeft: true } };
  life = step(life, pets, SPOTS, { now: 500, hour: 12, pointer });
  assert.deepEqual([life.a.action, life.a.emote, life.a.facesLeft], ['tilt', '❗', false]);
  life = live(pets, { minutes: 1, pointer, life, start: 1000 }, (now) => {
    assert.notEqual(now.a.action, 'walk');
  });
  assert.equal(life.a.emote, '❗');
});

test('a tap on the floor calls the pet over, unless it is asleep', () => {
  const call = { id: 'a', left: 50, top: 70, at: 1 };
  let life = step({}, [pet('a'), pet('b')], SPOTS, { now: 0, hour: 12 });
  life = step(life, [pet('a'), pet('b')], SPOTS, { now: 500, hour: 12, call });
  assert.deepEqual([life.a.action, life.a.at.left, life.a.at.top, life.a.emote], ['walk', 50, 70, '❗']);
  assert.equal(step(life, [pet('a'), pet('b')], SPOTS, { now: 1000, hour: 12, call }).a.until, life.a.until);
  // nobody named: the nearest one comes
  const nearest = step(life, [pet('a'), pet('b')], SPOTS, { now: 1000, hour: 12, call: { id: null, left: 30, top: 75, at: 2 } });
  assert.deepEqual(nearest.b.at, { left: 30, top: 75, key: 'call' });
  const night = step({}, [pet('a')], SPOTS, { now: 0, hour: 23 });
  assert.equal(step(night, [pet('a')], SPOTS, { now: 500, hour: 23, call }).a.emote, '💤');
});

test('a hop lifts the shadow with it', () => {
  assert.equal(shadowAnimation({ action: 'walk', gait: 'hop', steps: 3 }), 'pet-shadow-hop 450ms ease-in-out 3');
  assert.equal(shadowAnimation({ action: 'walk', gait: 'waddle', steps: 3 }), null);
  assert.equal(shadowAnimation({ action: 'look' }), null);
});

test('a pet called to a wall stands on the floor below it, or in the loft, on the sill or on the bookcase', () => {
  assert.deepEqual(standingPlace({ left: 50, top: 40 }), { left: 50, top: 61 });
  assert.deepEqual(standingPlace({ left: 60, top: 15 }), { left: 60, top: 22 });
  assert.deepEqual(standingPlace({ left: 22, top: 45 }), { left: 19, top: 52 });
  assert.deepEqual(standingPlace({ left: 44, top: 38 }), { left: 37, top: 41 }); // up on the bookcase
  assert.deepEqual(standingPlace({ left: 99, top: 99 }), { left: 91, top: 90 }); // the bed
  assert.ok(standingPlace({ left: 12, top: 62 }).top > 85); // the left wall comes down to the front
});

test('nobody ever ends up on a wall', () => {
  const stands = (p, where) => assert.deepEqual(
    (({ left, top }) => ({ left, top }))(where(p)), { left: p.left, top: p.top });
  PET_SPOTS.forEach(p => stands(p, standingPlace));
  MESS_SPOTS.forEach(p => stands(p, floorPlace));
  CABIN.forEach(p => stands(p, standingPlace));
  const pets = [{ ...pet('a', 'happy'), arrivedAt: 1 }, { ...pet('b', 'happy'), arrivedAt: 2 }, pet('c'), pet('d')];
  let seen = 0;
  for (let seed = 1; seed < 15; seed++) {
    live(pets, { minutes: 120, seed, spots: PET_SPOTS, places: CABIN, messes: MESS_SPOTS }, (life) => {
      for (const me of Object.values(life)) if (me.at) { seen++; stands(me.at, standingPlace); }
    });
  }
  assert.ok(seen > 1000);
});

test('pets hardly ever rest on top of each other', () => {
  let ticks = 0, stacked = 0;
  for (let seed = 1; seed < 15; seed++) {
    live([pet('a'), pet('b'), pet('c')], { minutes: 120, seed, spots: PET_SPOTS, places: CABIN, messes: MESS_SPOTS }, (life) => {
      const still = Object.values(life).filter(me => me.action !== 'walk').map(me => positionOf(me, PET_SPOTS));
      ticks++;
      if (still.some((p, i) => still.some((q, j) => j > i && Math.hypot(p.left - q.left, p.top - q.top) < 3))) stacked++;
    });
  }
  assert.ok(stacked / ticks < 0.005, `${(100 * stacked / ticks).toFixed(2)}%`);
});

test('a pet shows off the tricks it learned, with a star', () => {
  const shown = new Set();
  live([{ ...pet('a', 'happy'), tricks: ['flip', 'bow'] }], { minutes: 30 }, (life, before) => {
    if (life.a.action !== before.a?.action && ['flip', 'bow'].includes(life.a.action)) {
      shown.add(life.a.action);
      assert.equal(life.a.emote, '⭐');
    }
  });
  assert.deepEqual([...shown].sort(), ['bow', 'flip']);
  // a pet that knows none, and a sad one, do not
  live([pet('b', 'happy'), { ...pet('c', 'sad'), tricks: ['flip'] }], { minutes: 30 }, (life) => {
    assert.notEqual(life.b.action, 'flip');
    assert.notEqual(life.c.action, 'flip');
  });
  assert.equal(shadowAnimation({ action: 'jump' }), 'pet-shadow-hop 900ms ease-in-out 1');
});

test('pets would rather play with a good friend', () => {
  const met = { b: 0, c: 0 };
  const pets = [{ ...pet('a', 'happy'), friends: { b: 100 } }, pet('b'), pet('c')];
  live(pets, { minutes: 240, spots: [...SPOTS, { left: 40, top: 70 }] }, (life, before) => {
    const greet = life.a.queue?.[0];
    if (greet?.action === 'greet' && before.a?.queue?.[0]?.action !== 'greet') met[greet.with] += 1;
  });
  assert.ok(met.b > met.c * 2, JSON.stringify(met));
});

test('two pets who just talked get together, once', () => {
  const meeting = { a: 'a', b: 'b', key: 7 };
  let life = step({}, [pet('a'), pet('b')], SPOTS, { now: 0, hour: 12 });
  life = step(life, [pet('a'), pet('b')], SPOTS, { now: 500, hour: 12, meeting });
  assert.deepEqual([life.a.action, life.a.at.left, life.a.queue], ['walk', 37, [{ action: 'greet', with: 'b' }]]);
  // once met, the same talk does not send it over again
  const later = { ...life, a: { ...life.a, action: null, until: 99_999 }, b: { ...life.b, action: null, until: 99_999 } };
  assert.equal(step(later, [pet('a'), pet('b')], SPOTS, { now: 9000, hour: 12, meeting }).a.action, null);
  assert.equal(step(later, [pet('a'), pet('b')], SPOTS, { now: 9000, hour: 12, meeting: { ...meeting, key: 8 } }).a.action, 'walk');
});

const VOCABULARY = JSON.parse(readFileSync(new URL('../../../app/pet_vocabulary.json', import.meta.url)));
const PAINTING = { id: 'painting', name: 'Painting', emoji: '🎨', place: 'window', moves: ['sit', 'watch', 'scratch'], line: 'I painted the rain.', strength: 90 };
const SINGING = { id: 'singing', name: 'Singing', emoji: '🎵', place: 'anywhere', moves: ['tilt', 'wiggle'], line: 'La la.', strength: 10 };
const SHELF_SONG = { id: 'shelf_song', name: 'Shelf song', emoji: '🎶', place: 'shelf', moves: ['climb', 'sing'], line: 'We sang by the jar.', strength: 90 };
const ROOM = landmarks({ season: 'winter', isDay: true, isRaining: false });

test('every vocabulary move can be played', () => {
  const css = readFileSync(new URL('../index.css', import.meta.url), 'utf8');
  for (const move of VOCABULARY.moves) {
    const animation = actionAnimation({ action: move });
    assert.ok(animation && !animation.includes('undefined'), `${move}: ${animation}`);
    const keyframe = animation.split(' ')[0];
    assert.ok(css.includes(`@keyframes ${keyframe} `) || css.includes(`@keyframes ${keyframe}{`), `${move}: no ${keyframe}`);
  }
});

test('a pet does its hobbies, stronger ones more', () => {
  const seen = { painting: 0, singing: 0 };
  const dids = new Set();
  live([{ ...pet('a', 'happy'), hobbies: [PAINTING, SINGING] }], { minutes: 240, places: ROOM }, (life, before) => {
    const me = life.a;
    if (me.did && me.did !== before.a?.did) {
      dids.add(me.did.hobby);
      seen[me.did.hobby] += 1;
      assert.equal(me.action, me.did.hobby === 'painting' ? 'scratch' : 'wiggle'); // the last move
      if (me.did.hobby === 'painting') assert.equal(me.at?.key, 'window');
      assert.equal(me.did.line, me.did.hobby === 'painting' ? 'I painted the rain.' : 'La la.');
    }
    if (me.action === 'sit' && before.a?.action === 'walk' && me.at?.key === 'window' && me.queue?.[0]?.action === 'watch') {
      assert.equal(me.emote, '🎨');
    }
  });
  assert.deepEqual([...dids].sort(), ['painting', 'singing']);
  assert.ok(seen.painting >= 3 * seen.singing, JSON.stringify(seen));
});

test('a pet climbs onto the shelf and sings by the jar', () => {
  let songs = 0;
  live([{ ...pet('a', 'happy'), hobbies: [SHELF_SONG] }], { minutes: 240, places: ROOM }, (life, before) => {
    const me = life.a;
    if (me.did && me.did !== before.a?.did) {
      songs += 1;
      assert.equal(me.action, 'sing'); // the last move
      assert.equal(me.at?.key, 'shelf');
      assert.equal(me.did.line, 'We sang by the jar.');
    }
  });
  assert.ok(songs > 0, `${songs}`);
});

test('a hobby whose place is not in the room is done on the spot', () => {
  const fireside = { ...PAINTING, id: 'knitting', place: 'fire', moves: ['scratch'] };
  const noFire = ROOM.filter(p => p.key !== 'fire');
  let done = 0;
  live([{ ...pet('a', 'happy'), hobbies: [fireside] }], { minutes: 120, places: noFire }, (life, before) => {
    if (life.a.did && life.a.did !== before.a?.did) {
      done += 1;
      assert.equal(life.a.action, 'scratch');
      assert.notEqual(before.a?.action, 'walk');
    }
  });
  assert.ok(done > 0);
});

test('sad pets and eggs do no hobbies', () => {
  live([{ ...pet('a', 'sad'), hobbies: [PAINTING] }, { ...pet('b', 'idle', 'egg'), hobbies: [PAINTING] }],
    { minutes: 120, places: ROOM }, (life) => {
      assert.equal(life.a.did, undefined);
      assert.equal(life.b.did, undefined);
    });
});

/* ── An inner life (0.15.0) ─────────────────────────────────────────────── */

test('a pet hurries to the front to greet its person coming home, once per arrival', () => {
  let greets = 0;
  live([{ ...pet('a'), arrivedAt: 1000 }], { minutes: 5 }, (life, before) => {
    if (life.a.greetedKey !== before.a?.greetedKey) {
      greets += 1;
      assert.deepEqual([life.a.action, life.a.at.key, life.a.queue.map(q => q.action)], ['walk', 'door', ['hop', 'dance']]);
    }
  });
  assert.equal(greets, 1);
  // asleep or sad pets still notice, they just don't run
  const sad = step({}, [{ ...pet('a', 'sad'), arrivedAt: 1000 }], SPOTS, { now: 0, hour: 12 });
  assert.equal(sad.a.greetedKey, undefined);
});

test('music in the house makes pets dance', () => {
  const count = (house) => {
    let dances = 0;
    live([pet('a')], { minutes: 60, house }, (life, before) => {
      if (life.a.action === 'dance' && before.a?.action !== 'dance') dances += 1;
    });
    return dances;
  };
  assert.ok(count({ music: true }) > 3 * Math.max(1, count({ music: false })));
});

test('feelings steer what a pet does: restless roams, content sits more', () => {
  const trips = (feelings) => {
    let n = 0;
    live([{ ...pet('a'), feelings }], { minutes: 120 }, (life, before) => {
      if (life.a.action === 'walk' && before.a?.action !== 'walk') n += 1;
    });
    return n;
  };
  const restless = trips({ lonely: 20, content: 50, curious: 40, restless: 95 });
  const calm = trips({ lonely: 20, content: 90, curious: 10, restless: 0 });
  assert.ok(restless > 1.5 * calm, `${restless} vs ${calm}`);
});

test('two pets keep their ritual together at its hour, once a day', () => {
  const ritual = { id: 3, a: 'a', b: 'b', place: 'window', moves: ['sit', 'watch'], hour: 16, text: 'snow at dusk' };
  let life = step({}, [pet('a'), pet('b')], SPOTS, { now: 0, hour: 16.2, places: ROOM, rituals: [ritual] });
  assert.deepEqual([life.a.action, life.a.at.key, life.a.queue.map(q => q.action)], ['walk', 'window', ['sit', 'watch']]);
  assert.deepEqual([life.b.action, life.b.at.key], ['walk', 'friend']);
  assert.equal(life.a.queue[0].emote, '🤝');
  // later the same day: not again
  const done = (me) => ({ ...me, action: null, until: 99_999, at: null, queue: [] });
  const later = { ...life, a: done(life.a), b: done(life.b) };
  const again = step(later, [pet('a'), pet('b')], SPOTS, { now: 600_000, hour: 16.4, places: ROOM, rituals: [ritual], rng: seeded(2) });
  assert.notEqual(again.a.queue?.[0]?.emote, '🤝');
  // not at another hour
  assert.equal(step({}, [pet('a'), pet('b')], SPOTS, { now: 0, hour: 10, places: ROOM, rituals: [ritual] }).a.at, null);
});

test('a pet\'s favourite place shifts from week to week', () => {
  const WEEK = 7 * 24 * 3600_000;
  const favourites = new Set([0, 1, 2, 3, 4, 5].map(w => personality('a', w * WEEK).favorite));
  assert.ok(favourites.size >= 3);
  assert.equal(personality('a', 0).favorite, personality('a', 1000).favorite);
});

test('two rituals at the same hour each happen once', () => {
  const rituals = [
    { id: 1, a: 'a', b: 'b', place: 'rug', moves: ['sit'], hour: 18, text: 'rest' },
    { id: 2, a: 'a', b: 'b', place: 'bowl', moves: ['drink'], hour: 18, text: 'tea' },
  ];
  let started = 0;
  live([pet('a'), pet('b')], { minutes: 50, hour: 18, places: ROOM, rituals }, (life, before) => {
    if (life.a.queue?.[0]?.emote === '🤝' && before.a?.queue?.[0]?.emote !== '🤝') started += 1;
  });
  assert.equal(started, 2);
});

test('two people coming home at once are greeted at different spots', () => {
  const life = step({}, [{ ...pet('a'), arrivedAt: 5 }, { ...pet('b'), arrivedAt: 6 }], SPOTS, { now: 0, hour: 12 });
  assert.equal(life.a.at.key, 'door');
  assert.notEqual(life.a.at.left, life.b.at.left);
});

test('a reload remembers what was already greeted and kept', () => {
  const ritual = { id: 3, a: 'a', b: 'b', place: 'window', moves: ['sit'], hour: 16, text: 'snow' };
  const today = new Date(0).toDateString();
  const remembered = { a: { greetedKey: 5, rituals: { 3: today } }, b: { rituals: { 3: today } } };
  const life = step(remembered, [{ ...pet('a'), arrivedAt: 5 }, pet('b')], SPOTS,
    { now: 0, hour: 16.2, places: ROOM, rituals: [ritual] });
  assert.notEqual(life.a.action, 'walk');
  assert.equal(typeof life.a.spot, 'number');
  assert.deepEqual(remembrance(life), remembered);
});

test('a ritual at a taken place happens where the pet stands, and the two face the same way at a place', () => {
  const ritual = { id: 3, a: 'a', b: 'b', place: 'window', moves: ['sit'], hour: 16, text: 'snow' };
  const window = ROOM.find(p => p.key === 'window');
  const busy = { c: { spot: 0, at: { left: window.left, top: window.top, key: 'window' }, action: 'watch', until: 99_999, queue: [] } };
  const taken = step(busy, [pet('a'), pet('b'), pet('c')], SPOTS, { now: 0, hour: 16.2, places: ROOM, rituals: [ritual] });
  assert.notEqual(taken.a.at?.key, 'window');
  assert.equal(taken.a.rituals[3], new Date(0).toDateString());
  const free = step({}, [pet('a'), pet('b')], SPOTS, { now: 0, hour: 16.2, places: ROOM, rituals: [ritual] });
  assert.deepEqual(free.b.queue.map(q => q.facesLeft), [window.facesLeft]);
});
