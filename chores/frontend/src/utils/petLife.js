/* What the pets in the house do on their own. `step` is called twice a second
 * and decides, for each pet, whether it is time for something new. */

const BEDTIME = 22;
const MORNING = 8; // the same hours as AWAKE_HOURS in pet_brain.py
const AWAKE_AFTER_TOUCH_MS = 60_000;
const HOP_MS = 450;
const HOP_LENGTH = 5; // percent of the scene's width
const NEARBY = 22;

// How long each action takes. The keyframes are `pet-<action>` in index.css.
const ACTION_MS = {
  look: 500, stretch: 1400, wiggle: 900, tilt: 1800, shake: 600, hop: 2 * HOP_MS,
  sigh: 2400, rock: 1800, wobble: 900,
};

// An action listed twice is twice as likely. `pause` is the rest in between, in ms.
const ROUTINES = {
  happy: { pause: [2000, 5000], actions: ['hop', 'hop', 'wiggle', 'look', 'stretch', 'tilt', 'roam', 'roam'] },
  idle:  { pause: [4000, 10000], actions: ['look', 'look', 'stretch', 'tilt', 'wiggle', 'hop', 'shake', 'roam'] },
  sad:   { pause: [9000, 18000], actions: ['sigh', 'sigh', 'look'] },
  egg:   { pause: [5000, 12000], actions: ['rock', 'rock', 'wobble'] },
};

const routineOf = (pet) => ROUTINES[pet.stage === 'egg' ? 'egg' : pet.state];

// Stages drawn facing left; the others face right.
const DRAWN_FACING_LEFT = {
  orange_black: ['baby'],
  blue_black: ['baby', 'teen', 'adult'],
};

/* Whether to mirror a sprite to make the pet face the way it should. The sad
 * sprite is shared by all stages, and it and the sleeping ones face right. */
export function isMirrored(design, stage, state, facesLeft) {
  const drawnLeft = state !== 'sad' && state !== 'sleep' && DRAWN_FACING_LEFT[design].includes(stage);
  return facesLeft !== drawnLeft;
}

/* CSS `animation` for what the pet is doing now, or null when it is just standing. */
export function actionAnimation({ action, hops }) {
  if (!action) return null;
  if (action === 'roam' || action === 'hop') return `pet-hop ${HOP_MS}ms ease-in-out ${hops || 2}`;
  return `pet-${action} ${ACTION_MS[action]}ms ease-in-out`;
}

/* How long a roaming pet is on its way, in ms; 0 when it is not going anywhere. */
export const tripMs = ({ action, hops }) => (action === 'roam' ? hops * HOP_MS : 0);

/* The next moment in the pets' life. Returns `life` itself when nothing changed.
 *
 * life:  { [id]: { spot, facesLeft, action, hops, asleep, awakeUntil, until } }
 * pets:  [{ id, stage, state }], state as in the sprites (idle, happy, sad, petted)
 * spots: [{ left, top }] in percent of the scene
 * `still` keeps them in place, for people who asked for less motion. */
export function step(life, pets, spots, { now, hour, still = false, rng = Math.random }) {
  const pick = (list) => list[Math.floor(rng() * list.length)];
  const rest = (pet) => {
    const [min, max] = (routineOf(pet) || ROUTINES.idle).pause;
    return now + min + rng() * (max - min);
  };
  const next = {};
  pets.forEach((pet, i) => {
    next[pet.id] = life[pet.id] || {
      spot: i, facesLeft: i % 2 === 1, action: null, asleep: false, awakeUntil: 0, until: rest(pet),
    };
  });
  const change = (id, patch) => { next[id] = { ...next[id], ...patch }; };
  const spotIndex = (id) => next[id].spot % spots.length;
  const spotOf = (id) => spots[spotIndex(id)];
  const night = hour >= BEDTIME || hour < MORNING;

  for (const pet of pets) {
    const me = next[pet.id];
    if (pet.state === 'petted') {
      change(pet.id, { asleep: false, awakeUntil: now + AWAKE_AFTER_TOUCH_MS });
      continue;
    }
    const arrived = me.action !== 'roam' || now >= me.until;
    const asleep = night && pet.state !== 'happy' && now >= me.awakeUntil && arrived;
    if (asleep !== me.asleep) {
      change(pet.id, { asleep, action: null, until: rest(pet) });
      continue;
    }
    if (asleep || now < me.until) continue;
    if (me.action) {
      change(pet.id, { action: null, until: rest(pet) });
      continue;
    }
    if (still) continue;

    const routine = routineOf(pet);
    const social = (p) => p.stage !== 'egg' && (p.state === 'idle' || p.state === 'happy');
    const friend = social(pet) && pets.find(p => p !== pet && social(p)
      && !next[p.id].asleep && !next[p.id].action
      && Math.hypot(spotOf(p.id).left - spotOf(pet.id).left, spotOf(p.id).top - spotOf(pet.id).top) < NEARBY);
    if (friend && rng() < 0.25) {
      const friendIsLeft = spotOf(friend.id).left < spotOf(pet.id).left;
      const greeting = { action: 'hop', hops: 2, until: now + ACTION_MS.hop };
      change(pet.id, { ...greeting, facesLeft: friendIsLeft });
      change(friend.id, { ...greeting, facesLeft: !friendIsLeft });
      continue;
    }

    let action = pick(routine.actions);
    if (action === 'roam') {
      const taken = new Set(pets.map(p => spotIndex(p.id)));
      const free = spots.map((_, i) => i).filter(i => !taken.has(i));
      if (free.length) {
        const spot = pick(free);
        const dx = spots[spot].left - spotOf(pet.id).left;
        const dy = (spots[spot].top - spotOf(pet.id).top) * 0.75; // the scene is 4:3
        const hops = Math.max(2, Math.round(Math.hypot(dx, dy) / HOP_LENGTH));
        change(pet.id, { action, spot, hops, facesLeft: dx < 0, until: now + hops * HOP_MS });
        continue;
      }
      action = 'look'; // nowhere to go
    }
    change(pet.id, {
      action,
      hops: 2,
      facesLeft: action === 'look' ? !me.facesLeft : me.facesLeft,
      until: now + ACTION_MS[action],
    });
  }

  const same = Object.keys(life).length === pets.length && pets.every(p => life[p.id] === next[p.id]);
  return same ? life : next;
}
