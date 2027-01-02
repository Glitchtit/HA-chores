/* What the pets in the house do on their own. `step` is called twice a second
 * and decides, for each pet, whether it is time for something new. */

const BEDTIME = 22;
const MORNING = 8; // the same hours as AWAKE_HOURS in pet_brain.py
const AWAKE_AFTER_TOUCH_MS = 60_000;
const NEARBY = 22;    // percent of the scene: close enough to greet
const NOTICE = 12;    // the pointer this close catches a pet's eye
const WATCHING = 40;  // and this close makes it turn to look
const REACT = 45;     // how far a touch or a cheer is noticed

// How a pet gets somewhere: ms per step, and percent of the scene per step
const GAITS = {
  hop:    { ms: 450, length: 5 },
  waddle: { ms: 400, length: 3 },
  scurry: { ms: 220, length: 4 },
};

// How long each action takes. The keyframes are `pet-<action>` in index.css,
// unless KEYFRAMES names others.
const ACTION_MS = {
  look: 500, stretch: 1400, wiggle: 900, tilt: 1800, shake: 600, hop: 900,
  sigh: 2400, rock: 1800, wobble: 900, yawn: 2200, sniff: 1600, scratch: 1000,
  spin: 1200, dance: 1800, sit: 4000, drink: 2600, warm: 7000, bask: 7000,
  watch: 5000, roll: 2000, turn: 800, flip: 1000, bow: 1600, jump: 900,
  climb: 1600, sing: 2400,
};
const KEYFRAMES = { bask: 'warm' };

/* An action listed twice is twice as likely. `pause` is the rest in between,
 * in ms. `plans` weighs what to do next: fidget in place, roam to a free spot,
 * visit a place in the cabin, inspect a mess, go and play with someone, or
 * greet a neighbour. */
const ROUTINES = {
  happy: {
    pause: [2000, 5000], gait: 'hop',
    fidgets: ['hop', 'hop', 'wiggle', 'look', 'stretch', 'tilt', 'dance', 'spin', 'scratch'],
    plans: { fidget: 5, roam: 2, visit: 1.5, mess: 0.5, play: 2, greet: 2, hobby: 1.5 },
  },
  idle: {
    pause: [4000, 10000], gait: 'waddle',
    fidgets: ['look', 'look', 'stretch', 'tilt', 'wiggle', 'hop', 'shake', 'sniff', 'scratch', 'sit'],
    plans: { fidget: 6, roam: 1, visit: 2, mess: 1, play: 0.7, greet: 1.2, hobby: 2 },
  },
  sad: { pause: [9000, 18000], fidgets: ['sigh', 'sigh', 'look', 'sit'], plans: { fidget: 1 } },
  egg: { pause: [5000, 12000], fidgets: ['rock', 'rock', 'wobble'], plans: { fidget: 1 } },
};

// Some fidgets come with a little symbol over the head: [symbol, how often]
const FIDGET_EMOTES = {
  hop: ['♪', 0.3], dance: ['♪', 1], look: ['❓', 0.15], yawn: ['🥱', 1],
  sigh: ['☁️', 0.4], wobble: ['✨', 0.2], scratch: ['💦', 0.2], sing: ['♪', 1],
};
const DREAMS = ['🦐', '🪱', '✨', '💕'];
// A pet that learned tricks (pet_world.py TRICKS) shows them off this often
const TRICK_CHANCE = 0.25;

const distance = (a, b) => Math.hypot(a.left - b.left, (a.top - b.top) * 0.75); // the scene is 4:3
const clamp = (v, min, max) => Math.min(max, Math.max(min, v));

const routineOf = (pet) => ROUTINES[pet.stage === 'egg' ? 'egg' : pet.state] || ROUTINES.idle;
const social = (pet) => pet.stage !== 'egg' && (pet.state === 'idle' || pet.state === 'happy');

// Off the floor, a pet only fits here. Like all places: where the feet go, in percent of the scene
const SILL = { left: 19, top: 52 };
const LOFT = { left: 63, top: 22 };
const BED = { left: 91, top: 90 };
const SHELF = { left: 37, top: 41 }; // the top of the bookcase, by the bubble jar

export const PET_SPOTS = [
  { left: 16, top: 91 }, // on the rug
  { left: 30, top: 73 }, // in front of the bookshelf
  { left: 43, top: 75 },
  { left: 57, top: 80 },
  { left: 74, top: 70 }, // by the fire
  { left: 58, top: 65 }, // at the foot of the ladder
  { left: 76, top: 86 }, // behind the bowl
  { left: 44, top: 88 },
  SILL, LOFT, BED,
];
export const MESS_SPOTS = [
  { left: 20, top: 79 }, // along the left wall
  { left: 37, top: 65 }, // by the bookshelf
  { left: 47, top: 63 },
  { left: 69, top: 62 }, // along the back wall
  { left: 88, top: 74 }, // between the fire and the bed
  { left: 32, top: 83 },
  { left: 31, top: 93 },
  { left: 56, top: 93 },
  { left: 66, top: 86 },
];

// The unlockable rooms: what the window shows, and the light on the floor
export const THEMES = {
  bg_meadow: { outside: '🌼', light: '☀️' },
  bg_beach:  { outside: '🌊', light: '☀️' },
  bg_forest: { outside: '🍃', light: '☀️' },
  bg_space:  { outside: '🪐', light: '✨' },
  bg_aurora: { outside: '🌌', light: '✨' },
  bg_sauna:  { outside: '🦢', light: '☀️' },
  bg_teahouse:    { outside: '🌸', light: '☀️' },
  bg_gingerbread: { outside: '🍭', light: '☀️' },
  bg_haunted:     { outside: '🦇', light: '🌙' },
  bg_desert:      { outside: '🌴', light: '☀️' },
  bg_ship:        { outside: '🏝️', light: '🌅' },
  bg_city:        { outside: '🌃', light: '✨' },
  bg_wizard:      { outside: '🌙', light: '✨' },
  bg_underwater:  { outside: '🐠', light: '✨' },
};

/* Things in the room a pet can go to, and what it does there. The cabin, in
 * every season, and the unlockable rooms (`theme`, a background id) all have
 * the same furniture in the same places; positions are where the feet go, in
 * percent of the scene. */
export function landmarks({ season, isDay, isRaining, theme }) {
  const room = THEMES[theme];
  const outside = room ? room.outside : isRaining ? '🌧️' : !isDay ? '🌙'
    : { winter: '❄️', autumn: '🍂', spring: '🌸', summer: '🦋' }[season];
  const light = room ? room.light : isDay && !isRaining && '☀️';
  return [
    { key: 'bowl',   left: 68, top: 93, facesLeft: false, then: [{ action: 'drink', emote: '💧' }] },
    { key: 'bed',    ...BED, facesLeft: true,  then: [{ action: 'nap' }] },
    { key: 'window', ...SILL, facesLeft: true,  then: [{ action: 'watch', emote: outside }] },
    { key: 'rug',    left: 16, top: 91, facesLeft: false, then: [{ action: 'roll' }, { action: 'sit', emote: '😌' }] },
    // the shelf the bubble jar stands on; the pets climb up to sit by it
    { key: 'shelf',  ...SHELF, facesLeft: false, then: [{ action: 'climb' }, { action: 'sit', emote: '🫧' }] },
    // the cabin's fire is out in summer
    (room || season !== 'summer')
      && { key: 'fire', left: 81, top: 68, facesLeft: false, then: [{ action: 'warm', emote: '🔥' }] },
    light && { key: 'sun', left: 50, top: 75, facesLeft: false, then: [{ action: 'bask', emote: light }] },
  ].filter(Boolean);
}
const PLACE_KEYS = ['bowl', 'bed', 'window', 'rug', 'fire', 'sun'];

/* The nearest free floor to a point, never on a wall, the bed or the bowl, nor
 * below 93, where the room's edge would cut off its name. */
export function floorPlace({ left, top }) {
  if (left > 82 && top < 80) return { left: Math.min(left, 88), top: clamp(top, 70, 75) }; // between the fire and the bed
  const x = clamp(left, 8, left > 82 ? 78 : 82);
  const wall = Math.max(61, 99 - 1.03 * x); // the left wall runs slantwise to the front
  return { left: x, top: clamp(top, wall, x > 68 ? 88 : 93) };
}

/* Where a pet sent to a point stands: on the floor, the windowsill, the bed, the
 * bookcase or up in the loft. */
export function standingPlace({ left, top }) {
  if (top < 32 && left > 45 && left < 80) return { left: clamp(left, 56, 70), top: LOFT.top };
  if (top >= 33 && top < 46 && left >= 35 && left < 49) return { ...SHELF };
  if (top < 58 && left > 10 && left < 32) return { ...SILL };
  if (left > 82 && top >= 80) return { ...BED };
  return floorPlace({ left, top });
}

// Where to join a pet that sits somewhere with room for one
const NEXT_TO = {
  loft: [{ left: 62, top: 68 }, { left: 50, top: 70 }],
  sill: [{ left: 32, top: 78 }, { left: 26, top: 84 }],
  bed: [{ left: 78, top: 82 }, { left: 70, top: 78 }],
  shelf: [{ left: 30, top: 73 }, { left: 43, top: 75 }],
};

/* Next to something: on `side` of it (-1 is left), else on the other side, else
 * near it, and not where one of `others` stands. */
function beside(there, side, others = []) {
  const perch = there.top < 32 ? 'loft' : there.left === SHELF.left && there.top === SHELF.top ? 'shelf' : there.top < 58 ? 'sill' : there.left > 82 && there.top >= 80 ? 'bed' : null;
  const spots = [side, -side].map(s => ({ left: there.left + s * 12, top: there.top })).filter((at) => {
    const stand = standingPlace(at);
    return stand.left === at.left && stand.top === at.top;
  }).concat(NEXT_TO[perch] || floorPlace({ left: there.left + side * 12, top: there.top }));
  return spots.find(at => others.every(o => distance(o, at) > 6)) || spots[0];
}

/* Each pet is a little different, and always the same: the traits come from
 * its id. */
const WEEK_MS = 7 * 24 * 3600_000;
const DOOR = [50, 62, 38, 26, 68]; // where pets wait for their people, side by side

export function personality(id, now = 0) {
  let h = 2166136261; // FNV-1a
  for (let i = 0; i < id.length; i++) h = Math.imul(h ^ id.charCodeAt(i), 16777619);
  // mix, so ids that differ in one letter still differ in every trait
  h = Math.imul(h ^ (h >>> 16), 0x85ebca6b);
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
  h ^= h >>> 16;
  const trait = (n) => ((h >>> (n * 8)) & 255) / 255;
  return {
    energy: 0.75 + trait(0) * 0.5,             // > 1: shorter pauses
    social: 0.5 + trait(1),                    // > 1: plays and greets more
    sleepy: Math.round((trait(2) - 0.5) * 90), // minutes earlier to bed, and up
    // tastes change: the favourite place shifts from week to week
    favorite: PLACE_KEYS[(Math.floor(trait(3) * PLACE_KEYS.length) + Math.floor(Math.floor(now / WEEK_MS) * 1.7))
      % PLACE_KEYS.length],
  };
}

// Stages drawn facing left; the others face right.
const DRAWN_FACING_LEFT = {
  orange_black: ['baby'],
  blue_black: ['baby', 'teen', 'adult'],
};
const drawnLeft = (design, stage, state) =>
  state !== 'sad' && state !== 'sleep' && DRAWN_FACING_LEFT[design].includes(stage);

/* Whether to mirror a sprite to make the pet face the way it should. The sad
 * sprite is shared by all stages, and it and the sleeping ones face right. */
export function isMirrored(design, stage, state, facesLeft) {
  return facesLeft !== drawnLeft(design, stage, state);
}

/* 1 when the head is on the right of the picture, -1 when on the left:
 * keyframes that lean forward read it as --head. */
export const headSide = (design, stage, state) => (drawnLeft(design, stage, state) ? -1 : 1);

/* CSS `animation` for what the pet is doing now, or null when it is just standing. */
export function actionAnimation({ action, gait, steps }) {
  if (!action) return null;
  if (action === 'walk') {
    const { ms } = GAITS[gait];
    if (gait === 'waddle') return `pet-waddle ${ms}ms ease-in-out ${steps} alternate`;
    if (gait === 'scurry') return `pet-scurry ${ms}ms linear ${steps}`;
    return `pet-hop ${ms}ms ease-in-out ${steps}`;
  }
  if (action === 'hop') return `pet-hop ${GAITS.hop.ms}ms ease-in-out 2`;
  return `pet-${KEYFRAMES[action] || action} ${ACTION_MS[action]}ms ease-in-out`;
}

/* The shadow shrinks while the pet is in the air. */
export function shadowAnimation({ action, gait, steps }) {
  const [hops, ms] = {
    hop: [2, GAITS.hop.ms], dance: [4, GAITS.hop.ms], jump: [1, ACTION_MS.jump], flip: [1, ACTION_MS.flip],
  }[action] || (action === 'walk' && gait !== 'waddle' ? [steps, GAITS[gait].ms] : [0]);
  if (!hops) return null;
  return `pet-shadow-hop ${ms}ms ease-in-out ${hops}`;
}

/* How long a walking pet is on its way, in ms; 0 when it is not going anywhere. */
export const tripMs = ({ action, gait, steps }) => (action === 'walk' ? steps * GAITS[gait].ms : 0);

/* Where a pet stands: a place it went to, or its spot. */
export const positionOf = (me, spots) => me.at || spots[me.spot % spots.length];

/* What has to outlive a page reload: the arrivals greeted and the rituals kept. */
export function remembrance(life) {
  return Object.fromEntries(Object.entries(life).map(([id, me]) => [id, Object.fromEntries(
    [['greetedKey', me.greetedKey], ['rituals', me.rituals]].filter(([, v]) => v !== undefined))]));
}


/* The next moment in the pets' life. Returns `life` itself when nothing changed.
 *
 * life:    { [id]: { spot, at, facesLeft, action, ... } }, as step returned it
 * pets:    [{ id, stage, state, celebrating, tricks, friends, hobbies }], state
 *          as in the sprites (idle, happy, sad, petted); tricks it has learned,
 *          friends: { [id]: closeness 0-100 }, and hobbies as pet_hobbies.py
 *          has them ({ id, place, moves, emoji, line, strength }). A pet that
 *          starts the last move of a hobby gets did: { hobby, line, at }.
 * spots:   [{ left, top }] in percent of the scene
 * places:  landmarks() of the room
 * messes:  [{ left, top }] of the mess piles
 * pointer: { left, top } of the mouse over the scene, or null
 * call:    { id, left, top, at } when someone tapped the floor to call a pet;
 *          an unknown id calls the nearest pet awake
 * meeting: { a, b, key } when two pets had a talk: a goes over to b, once per key
 * house:   { music } what the pets notice of the real house (pet_senses.py)
 * rituals: [{ id, a, b, place, moves, hour }] two pets keep together, once a day
 * A pet can also carry feelings ({ lonely, content, curious, restless }, 0-100,
 * pet_feelings.py), which lean what it does, and arrivedAt, when its person just
 * came home: it hurries to the front to greet them, once per arrival.
 * `still` keeps them in place, for people who asked for less motion. */
export function step(life, pets, spots, {
  now, hour, still = false, rng = Math.random, places = [], messes = [], pointer = null, call = null,
  meeting = null, house = {}, rituals = [],
}) {
  const pick = (list) => list[Math.floor(rng() * list.length)];
  const between = (min, max) => min + rng() * (max - min);
  const traits = Object.fromEntries(pets.map(p => [p.id, personality(p.id, now)]));
  const rest = (pet, asleep) => {
    if (asleep) return now + between(20_000, 60_000);
    const [min, max] = routineOf(pet).pause;
    return now + between(min, max) / traits[pet.id].energy;
  };

  const next = {};
  pets.forEach((pet, i) => {
    // a pet seen before, or a fresh one; remembrance() is all a reload keeps
    const known = life[pet.id];
    next[pet.id] = known?.until !== undefined ? known : {
      spot: i, at: null, facesLeft: i % 2 === 1, action: null, queue: [], asleep: false,
      awakeUntil: 0, until: rest(pet, false), ...known,
    };
  });
  const byId = Object.fromEntries(pets.map(p => [p.id, p]));
  const change = (id, patch) => { next[id] = { ...next[id], ...patch }; };
  const posOf = (id) => positionOf(next[id], spots);
  const say = (emote) => (emote ? { emote, emoteAt: now } : {});
  const doing = (action) => ({ action, until: now + ACTION_MS[action] });
  const facing = (id, target) => target.left < posOf(id).left;
  const others = (id) => pets.filter(p => p.id !== id).map(p => posOf(p.id));
  const free = (id) => !next[id].asleep && !next[id].action;

  const freeSpots = (id) => {
    const taken = new Set(pets.filter(p => p.id !== id).map(p => next[p.id].spot % spots.length));
    if (!next[id].at) taken.add(next[id].spot % spots.length);
    // nor where somebody is who went to the same bed or window as a place
    return spots.map((_, i) => i).filter(i => !taken.has(i)
      && pets.every(p => p.id === id || distance(posOf(p.id), spots[i]) > 6));
  };
  const freePlaces = (id) => places.filter(place => pets.every(p => p.id === id
    || (next[p.id].at?.key !== place.key && distance(posOf(p.id), place) > 6)));

  /* Sets off for `to`: a spot as { spot: index }, or a position. */
  const walk = (id, to, gait, extra = {}) => {
    const from = posOf(id);
    const dest = to.spot !== undefined ? spots[to.spot] : to;
    const steps = Math.max(2, Math.round(distance(from, dest) / GAITS[gait].length));
    change(id, {
      action: 'walk', gait, steps, queue: [], until: now + steps * GAITS[gait].ms,
      facesLeft: dest.left === from.left ? next[id].facesLeft : dest.left < from.left,
      ...(to.spot !== undefined
        ? { spot: to.spot, at: null }
        : { at: { left: dest.left, top: dest.top, key: to.key } }),
      ...extra,
    });
  };

  /* Starts the next thing from a queue: an action, or one of the special ones. */
  const begin = (id, item, queue) => {
    const { action, emote, with: other, ...extra } = item;
    const pet = byId[id];
    if (action === 'sleep' || action === 'nap') {
      const nap = action === 'nap';
      change(id, {
        asleep: true, nap, settling: false, action: null, queue: [],
        napUntil: nap ? now + between(30_000, 90_000) : 0, until: rest(pet, true),
      });
      return;
    }
    if (action === 'greet') {
      if (!byId[other] || !free(other)) {
        change(id, { ...doing('look'), queue, ...say('❓') });
        return;
      }
      const otherIsLeft = facing(id, posOf(other));
      const hop = doing('hop');
      const spot = rng() < 0.35 ? pick(freeSpots(other)) : undefined;
      if (spot === undefined) {
        change(id, { ...hop, facesLeft: otherIsLeft, queue, ...say('💕') });
        change(other, { ...hop, facesLeft: !otherIsLeft, queue: [] });
        return;
      }
      // tag: the other one runs off, and this one runs after it a moment later
      change(id, {
        ...hop, until: hop.until + 600, facesLeft: otherIsLeft,
        queue: [{ action: 'follow', with: other }], ...say('💕'),
      });
      change(other, { ...hop, facesLeft: !otherIsLeft, queue: [{ action: 'flee', spot }] });
      return;
    }
    if (action === 'flee') {
      const open = freeSpots(id);
      if (!open.length) change(id, { ...doing('look'), queue });
      else walk(id, { spot: open.includes(extra.spot) ? extra.spot : pick(open) }, 'scurry', say('❗'));
      return;
    }
    if (action === 'follow') {
      const there = posOf(other);
      const side = posOf(id).left < there.left ? -1 : 1;
      walk(id, { ...beside(there, side, others(id)), key: 'friend' }, 'hop',
        { queue: [{ action: 'wiggle', emote: '♪' }] });
      return;
    }
    change(id, { ...doing(action), queue, ...extra, ...say(emote) });
  };

  /* What a pet with nothing to do does next. */
  const decide = (pet, watched) => {
    const id = pet.id;
    const me = next[id];
    const routine = routineOf(pet);
    const t = traits[id];
    // feelings lean the plans: 1 at the baseline (pet_feelings.py), 0.4 at none
    const lean = (feeling, base) => (pet.feelings ? 0.4 + (0.6 * (pet.feelings[feeling] ?? base)) / base : 1);
    const w = {
      ...routine.plans,
      fidget: routine.plans.fidget * lean('content', 50),
      roam: (routine.plans.roam || 0) * lean('restless', 30),
      visit: (routine.plans.visit || 0) * lean('curious', 40),
      play: (routine.plans.play || 0) * lean('lonely', 20),
      greet: (routine.plans.greet || 0) * lean('lonely', 20),
    };
    const options = []; // [weight, plan]
    const plan = (weight, run) => { if (weight > 0) options.push([weight, run]); };
    const untilBed = (BEDTIME - (hour + t.sleepy / 60) + 48) % 24;
    const evening = untilBed < 1.5 && pet.state !== 'happy';

    plan(w.fidget, () => {
      if (pet.tricks?.length && social(pet) && rng() < TRICK_CHANCE) {
        change(id, { ...doing(pick(pet.tricks)), ...say('⭐') });
        return;
      }
      const action = evening && rng() < 0.3 ? 'yawn'
        : house.music && social(pet) && rng() < 0.5 ? 'dance' : pick(routine.fidgets);
      const [emote, chance] = FIDGET_EMOTES[action] || [];
      change(id, {
        ...doing(action),
        facesLeft: action === 'look' ? !me.facesLeft : me.facesLeft,
        ...(emote && rng() < chance ? say(emote) : {}),
      });
    });

    const gait = routine.gait;
    if (gait && !watched) {
      const open = freeSpots(id);
      if (open.length) plan(w.roam * (me.at ? 4 : 1), () => walk(id, { spot: pick(open) }, gait));

      const placesFree = freePlaces(id).filter(place => place.key !== me.at?.key);
      if (placesFree.length) plan(w.visit, () => {
        const raining = places.some(p => p.then[0].emote === '🌧️');
        const weights = placesFree.map(place => (place.key === t.favorite ? 3 : 1)
          * (place.key === 'window' && raining ? 3 : 1)
          * (evening && (place.key === 'bed' || place.key === 'fire') ? 3 : 1));
        let r = rng() * weights.reduce((a, b) => a + b, 0);
        const place = placesFree.find((_, i) => (r -= weights[i]) < 0) || placesFree[0];
        walk(id, place, gait, { queue: place.then.map(item => ({ ...item, facesLeft: place.facesLeft })) });
      });

      if (pet.hobbies?.length) plan(w.hobby, () => {
        const weights = pet.hobbies.map(h => Math.max(1, h.strength));
        let r = rng() * weights.reduce((a, b) => a + b, 0);
        const hobby = pet.hobbies.find((_, i) => (r -= weights[i]) < 0) || pet.hobbies[0];
        // a place this room doesn't have, or someone else is at: right here
        const place = placesFree.find(p => p.key === hobby.place);
        const queue = hobby.moves.map((action, i) => ({
          action,
          ...(i === 0 ? { emote: hobby.emoji } : {}),
          ...(place ? { facesLeft: place.facesLeft } : {}),
          ...(i === hobby.moves.length - 1 ? { did: { hobby: hobby.id, line: hobby.line, at: now } } : {}),
        }));
        if (place) walk(id, place, gait, { queue });
        else begin(id, queue[0], queue.slice(1));
      });

      if (messes.length) plan(w.mess, () => {
        const mess = pick(messes);
        const side = posOf(id).left < mess.left ? -1 : 1;
        const at = beside(mess, side, others(id));
        walk(id, { ...at, key: 'mess' }, gait, {
          queue: [{ action: 'sniff', facesLeft: mess.left < at.left }, { action: 'shake', emote: '💢' }],
        });
      });

      const friends = pets.filter(p => p !== pet && social(p) && free(p.id) && !next[p.id].settling);
      if (social(pet) && friends.length) plan(w.play * t.social, () => {
        // rather a good friend
        const weights = friends.map(f => 1 + (pet.friends?.[f.id] || 0) / 25);
        let r = rng() * weights.reduce((a, b) => a + b, 0);
        const friend = friends.find((_, i) => (r -= weights[i]) < 0) || friends[0];
        const there = posOf(friend.id);
        const side = posOf(id).left < there.left ? -1 : 1;
        walk(id, { ...beside(there, side, others(id)), key: 'friend' }, gait, {
          queue: [{ action: 'greet', with: friend.id }],
        });
      });
    }

    const neighbour = social(pet) && pets.find(p => p !== pet && social(p) && free(p.id)
      && !next[p.id].settling && distance(posOf(p.id), posOf(id)) < NEARBY);
    if (neighbour) plan(w.greet * t.social, () => begin(id, { action: 'greet', with: neighbour.id }, []));

    let r = rng() * options.reduce((sum, [weight]) => sum + weight, 0);
    (options.find(([weight]) => (r -= weight) < 0) || options[0])[1]();
  };

  // A touch or a cheer: everyone near enough turns to look
  const reactTo = (source, emote, action) => {
    if (still) return;
    for (const pet of pets) {
      if (pet.id === source || !free(pet.id) || next[pet.id].settling) continue;
      if (distance(posOf(pet.id), posOf(source)) > REACT) continue;
      if (pet.stage === 'egg') change(pet.id, doing('wobble'));
      else if (pet.state === 'sad') change(pet.id, { ...doing('look'), facesLeft: facing(pet.id, posOf(source)) });
      else change(pet.id, { ...doing(action), facesLeft: facing(pet.id, posOf(source)), ...say(emote) });
    }
  };
  for (const pet of pets) {
    const me = next[pet.id];
    const petted = pet.state === 'petted';
    const celebrating = !!pet.celebrating;
    if (petted === !!me.petted && celebrating === !!me.celebrating) continue;
    change(pet.id, { petted, celebrating });
    if (petted && !me.petted) reactTo(pet.id, '❗', 'tilt');
    if (celebrating && !me.celebrating) reactTo(pet.id, '🎉', 'hop');
  }

  // Someone tapped the floor
  if (call && !still) {
    const nearest = pets.filter(p => !next[p.id].asleep && p.stage !== 'egg')
      .sort((a, b) => distance(posOf(a.id), call) - distance(posOf(b.id), call))[0];
    const callee = byId[call.id] || nearest;
    if (callee && next[callee.id].calledAt !== call.at) {
      const id = callee.id;
      if (next[id].asleep) change(id, { calledAt: call.at, ...say('💤') });
      else if (callee.stage === 'egg') change(id, { calledAt: call.at, ...doing('rock'), ...say('❗') });
      else walk(id, { left: call.left, top: call.top, key: 'call' }, callee.state === 'happy' ? 'hop' : 'waddle', {
        calledAt: call.at, settling: false, ...say('❗'),
        queue: [{ action: 'look' }, { action: 'wiggle', emote: '💕' }],
      });
    }
  }

  // Two pets who just talked get together
  if (meeting && !still && byId[meeting.a] && byId[meeting.b] && next[meeting.a].metKey !== meeting.key
      && free(meeting.a) && free(meeting.b) && !next[meeting.a].settling && !next[meeting.b].settling) {
    const there = posOf(meeting.b);
    const side = posOf(meeting.a).left < there.left ? -1 : 1;
    walk(meeting.a, { ...beside(there, side, others(meeting.a)), key: 'friend' },
      routineOf(byId[meeting.a]).gait || 'waddle',
      { metKey: meeting.key, queue: [{ action: 'greet', with: meeting.b }] });
  }

  // Someone came home: their pet hurries to the front to greet them
  let greeters = 0;
  for (const pet of pets) {
    const id = pet.id;
    if (still || !pet.arrivedAt || next[id].greetedKey === pet.arrivedAt || !social(pet)
        || !free(id) || next[id].settling) continue;
    walk(id, { left: DOOR[greeters++ % DOOR.length], top: 93, key: 'door' }, 'hop', {
      greetedKey: pet.arrivedAt, ...say('❗'),
      queue: [{ action: 'hop', emote: '💕', facesLeft: false }, { action: 'dance', emote: '💕' }],
    });
  }

  // A ritual two pets keep: at its hour, once a day, they do it together
  const today = new Date(now).toDateString();
  for (const r of rituals) {
    if (still || Math.floor(hour) !== r.hour || !byId[r.a] || !byId[r.b]) continue;
    if ([r.a, r.b].some(id => next[id].rituals?.[r.id] === today || !social(byId[id]) || !free(id)
        || next[id].settling)) continue;
    const done = (id) => ({ rituals: { ...next[id].rituals, [r.id]: today } });
    // someone else at the place: right where the pet stands
    const place = places.find(p => p.key === r.place && pets.every(o => o.id === r.a || o.id === r.b
      || (next[o.id].at?.key !== p.key && distance(posOf(o.id), p) > 6)));
    const queue = r.moves.map((action, i) => ({ action, ...(i === 0 ? { emote: '🤝' } : {}),
      ...(place ? { facesLeft: place.facesLeft } : {}) }));
    if (place) walk(r.a, place, 'waddle', { queue, ...done(r.a) });
    else { change(r.a, done(r.a)); begin(r.a, queue[0], queue.slice(1)); }
    const there = posOf(r.a);
    const side = posOf(r.b).left < there.left ? -1 : 1;
    const at = beside(there, side, others(r.b));
    walk(r.b, { ...at, key: 'friend' }, 'waddle',
      // side by side at a place, face to face anywhere else
      { queue: queue.map(q => ({ ...q, facesLeft: place ? place.facesLeft : there.left < at.left })), ...done(r.b) });
  }

  for (const pet of pets) {
    const id = pet.id;
    let me = next[id];
    if (pet.state === 'petted') {
      if (me.asleep || me.settling || (me.action && me.action !== 'walk')) {
        change(id, { asleep: false, nap: false, settling: false, queue: [], action: null });
      }
      change(id, { awakeUntil: now + AWAKE_AFTER_TOUCH_MS });
      continue;
    }
    const clock = (hour + traits[id].sleepy / 60 + 24) % 24;
    const night = clock >= BEDTIME || clock < MORNING;
    const shouldSleep = night && pet.state !== 'happy' && !pet.celebrating && now >= me.awakeUntil;
    if (me.action === 'walk' && now < me.until) continue;

    if (me.asleep) {
      if (!shouldSleep && !(me.nap && now < me.napUntil)) {
        change(id, { asleep: false, nap: false, queue: [], ...doing('stretch'), ...say(me.nap ? null : '☀️') });
        continue;
      }
      if (me.nap && shouldSleep) change(id, { nap: false }); // the nap becomes the night
      if (now < me.until) continue;
      if (me.action) change(id, { action: null, until: rest(pet, true) });
      else if (still) continue;
      else if (rng() < 0.6) change(id, { ...doing('turn'), facesLeft: !me.facesLeft });
      else change(id, { until: rest(pet, true), ...say(pick(DREAMS)) });
      continue;
    }

    if (me.settling && !shouldSleep) change(id, { settling: false });
    else if (shouldSleep && !me.settling) {
      const bed = freePlaces(id).find(place => place.key === 'bed');
      // already asleep when the page opens at night
      if (!life[id] || still || pet.stage === 'egg') begin(id, { action: 'sleep' }, []);
      else if (bed && rng() < 0.5) {
        walk(id, bed, 'waddle', {
          settling: true, queue: [{ action: 'yawn', emote: '🥱', facesLeft: true }, { action: 'sleep' }],
        });
      } else change(id, { settling: true, queue: [{ action: 'sleep' }], ...doing('yawn'), ...say('🥱') });
      continue;
    }
    me = next[id];

    // The mouse: pets turn to watch it, and one close by looks up
    const watched = !still && !me.settling && !!pointer && pet.stage !== 'egg'
      && distance(pointer, posOf(id)) < WATCHING;
    if (watched && !me.action) {
      if (distance(pointer, posOf(id)) < NOTICE && !me.noticed) {
        change(id, {
          noticed: true, ...doing(pet.state === 'happy' ? 'hop' : 'tilt'),
          facesLeft: facing(id, pointer), ...say(pet.state === 'sad' ? null : '❗'),
        });
        continue;
      }
      if (facing(id, pointer) !== me.facesLeft) change(id, { facesLeft: facing(id, pointer) });
    }
    if (me.noticed && (!pointer || distance(pointer, posOf(id)) > NOTICE * 1.5)) change(id, { noticed: false });

    if (now < me.until) continue;
    if (me.action) {
      if (me.queue?.length) begin(id, me.queue[0], me.queue.slice(1));
      else change(id, { action: null, until: rest(pet, false) });
      continue;
    }
    if (still || me.settling) continue;
    decide(pet, watched);
  }

  const same = Object.keys(life).length === pets.length && pets.every(p => life[p.id] === next[p.id]);
  return same ? life : next;
}
