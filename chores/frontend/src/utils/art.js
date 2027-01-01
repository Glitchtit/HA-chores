/* The database stores an emoji for everything with an icon. This is the sprite drawn for it,
 * in assets/art/. An emoji that is not here is shown as it is. */
const SPRITES = {
  broom: '🧹', dishes: '🍽🍴🥣🥢', laundry: '🧺👕👚🧦', trash: '🗑🚮', pot: '🍳🍲🥘🍝👨‍🍳🧑‍🍳👩‍🍳', grocery: '🛒🛍🏪',
  toilet: '🚽🧴🪠', plant: '🪴🌱🌿🌻💐', wrench: '🔧🛠🪛🔨🧑‍🔧👨‍🔧👩‍🔧', bed: '🛏🛌', fridge: '🧊❄🥶', vacuum: '🌪', books: '📚📖🪶',
  towels: '🧖', petfood: '🐾🐈🐱🦴', window: '🪟', box: '📦', bath: '🛁🚿', soap: '🧼🫧', bucket: '🪣', iron: '♨', car: '🚗🚙',
  mail: '📬📫✉📮', shirt: '👔🥼', shovel: '⛄☃', mower: '🚜🌾', dog: '🐕🐶🦮', recycle: '♻', bulb: '💡🕯',
  sofa: '🛋', laptop: '💻🖥📟📱', glove: '🧤', diamond: '💎', muscle: '💪😤', rocket: '🚀', butterfly: '🦋', target: '🎯',
  bird: '🐦', owl: '🦉', stopwatch: '⏱', swords: '⚔', hourglass: '⌛⏳', star: '🌟⭐🌠✨', moon: '🌙🌌', tree: '🎄',
  firework: '🎆', skull: '💀', pizza: '🍕', mug: '☕', gamepad: '🎮', cake: '🎂', bat: '🧛', burst: '💥', wave: '🌊', shield: '🛡',
  party: '🎉', home: '🏠🏡', list: '📋', trophy: '🏆👑', gear: '⚙', flame: '🔥', coin: '🪙', potion: '⚡', chest: '🎁',
  medal: '🎖🏅', calendar: '📅🗓', hands: '🤝', clock: '⏰', check: '✅', stats: '📊📈', bell: '🔔',
  sponge: '🧽', poop: '💩', heart: '💖❤💕', robot: '🤖', drop: '💧💦', salt: '🧂', pinch: '🤏', raccoon: '🦝',
  washer: '🌀', paper: '🧻',
};
const plain = (emoji) => (emoji || '').replace(/\uFE0F/g, '').trim();

const BY_EMOJI = {};
for (const [name, emojis] of Object.entries(SPRITES)) {
  for (const { segment } of new Intl.Segmenter().segment(emojis)) BY_EMOJI[segment] ??= name;
}

/** The sprite for an emoji, or null. Of several emoji (🧴👕), the last one that has a sprite. */
export const artFor = (emoji) => {
  const text = plain(emoji);
  return BY_EMOJI[text]
    || [...new Intl.Segmenter().segment(text)].map(s => BY_EMOJI[s.segment]).filter(Boolean).pop() || null;
};

/** What the chore form offers: [emoji to store, sprite]. */
export const CHORE_ICONS = [
  '🧹', '🍽️', '🧺', '🗑️', '🍳', '🛒', '🚽', '🪴', '🔧', '🛏️', '🧊', '🌪️', '📚', '🧖', '🐾', '🪟', '📦', '🛁', '🧼', '🪣',
  '♨️', '🚗', '📬', '👔', '⛄', '🚜', '🐕', '♻️', '💡', '🛋️', '💻',
  '🌀', '🧻', '🧽', '💧', '🧂', '💩', '🦝', '🤖', '🤏', '💖',
].map(emoji => [emoji, artFor(emoji)]);

/** Northern-hemisphere season of an ISO date: picks which boss turns up. */
export const seasonOf = (isoDate) =>
  ['winter', 'spring', 'summer', 'autumn'][Math.floor((Number(isoDate.slice(5, 7)) % 12) / 3)];
