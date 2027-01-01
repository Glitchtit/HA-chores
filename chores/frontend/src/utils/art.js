/* The database stores an emoji for everything with an icon. This is the sprite drawn for it,
 * in assets/art/. An emoji that is not here is shown as it is. */
const SPRITES = {
  broom: '🧹', dishes: '🍽🍴🥢', laundry: '🧺👕👚🧦', trash: '🗑🚮', pot: '🍳🍲🥘🍝👨‍🍳🧑‍🍳👩‍🍳', grocery: '🛍',
  toilet: '🚽', plant: '🪴🌱🌿🌻', wrench: '🔧🛠🪛🔨🧑‍🔧👨‍🔧👩‍🔧', bed: '🛏🛌', fridge: '🧊❄🥶', vacuum: '🌪', books: '📚📖🪶',
  towels: '🧖', petfood: '🐾🐈🐱🦴', window: '🪟', box: '📦', bath: '🛁🚿', soap: '🧼🫧', bucket: '🪣', iron: '♨', car: '🚗🚙',
  mail: '📬📫✉📮', shirt: '👔🥼', shovel: '⛄☃', mower: '🚜🌾', dog: '🐕🐶🦮', recycle: '♻', bulb: '💡🕯',
  sofa: '🛋', laptop: '💻🖥📱', glove: '🧤', diamond: '💎', muscle: '💪😤', rocket: '🚀', butterfly: '🦋', target: '🎯',
  bird: '🐦', owl: '🦉', stopwatch: '⏱', swords: '⚔', hourglass: '⌛⏳', star: '🌟⭐🌠✨', moon: '🌙🌌', tree: '🎄',
  firework: '🎆', skull: '💀', pizza: '🍕', mug: '☕', gamepad: '🎮', cake: '🎂', bat: '🧛', burst: '💥', wave: '🌊', shield: '🛡',
  party: '🎉', home: '🏠🏡', list: '📋', trophy: '🏆👑', gear: '⚙', flame: '🔥', coin: '🪙', potion: '⚡', chest: '🎁',
  medal: '🎖🏅', calendar: '📅🗓', hands: '🤝', clock: '⏰', check: '✅', stats: '📊📈', bell: '🔔',
  sponge: '🧽', poop: '💩', heart: '💖❤💕', robot: '🤖', drop: '💧💦', salt: '🧂', pinch: '🤏', raccoon: '🦝',
  washer: '🌀', paper: '🧻', bouquet: '💐', cart: '🛒🏪', plunger: '🪠', tray: '🥣', 'hand-soap': '🧴', meeting: '📟', shelf: '🗄',
};
/* There is no emoji for a dishwasher or a doom pile, so two together also name a sprite. */
const PAIRS = {
  '🧦🧺': 'socks', '🧴👕': 'detergent', '🧽🥣': 'handwash', '🛏🧺': 'bedsheets', '🗑🛍': 'fresh-bag', '🧽🚰': 'sink', '🧽🪞': 'washbasin',
  '🍽🫧': 'dishwasher', '🍽⬆': 'dishwasher-full', '🍽⬇': 'dishwasher-load', '🍽✨': 'dishwasher-clean', '💧🍽': 'rinse-aid',
  '🌀🧺': 'washer-open', '🫧🧺': 'suds', '👕👔': 'folded-clothes', '💩📦': 'clutter', '🛋☕': 'coffee-table', '☕🥐': 'fika',
  '♻🍾': 'bottles', '🤏🧦': 'pick-up', '🌪🤏': 'hand-vacuum', '🌪🏠': 'vacuum-house', '✨🏠': 'clean-house', '🍳🧽': 'stovetop', '🧊🤢': 'old-food',
};
const plain = (emoji) => (emoji || '').replace(/[\uFE0F\s]/g, '');

const BY_EMOJI = { ...PAIRS };
for (const [name, emojis] of Object.entries(SPRITES)) {
  for (const { segment } of new Intl.Segmenter().segment(emojis)) BY_EMOJI[segment] ??= name;
}

/** The sprite for an emoji or a pair in either order, or null. Of other combinations, the last emoji that has one. */
export const artFor = (emoji) => {
  const parts = [...new Intl.Segmenter().segment(plain(emoji))].map(s => s.segment);
  return BY_EMOJI[parts.join('')] || BY_EMOJI[[...parts].reverse().join('')]
    || parts.map(s => BY_EMOJI[s]).filter(Boolean).pop() || null;
};

/** What the chore form offers: [emoji to store, sprite]. */
export const CHORE_ICONS = [
  '🧹', '🌪️', '🌪️🤏', '🌪️🏠', '🧽', '🧼', '🪣', '🪟', '🧽🚰', '🧽🪞', '🚽', '🪠', '🛁', '🍳🧽', '📚', '🗄️', '✨🏠', '🤏', '🤏🧦', '💩📦', '💩',
  '🍽️', '🍽️🫧', '🍽️⬆️', '🍽️⬇️', '🍽️✨', '💧🍽️', '🧂', '🥣', '🧽🥣', '🍳', '☕🥐', '🧊', '🧊🤢', '🛍️', '🛒',
  '🧺', '🧦🧺', '🫧🧺', '🌀', '🌀🧺', '🧴👕', '👕👔', '👔', '♨️', '🛏️', '🛏️🧺', '🧖', '🧻', '🧴',
  '🗑️', '🗑️🛍️', '♻️', '♻️🍾', '🦝', '📦', '🛋️', '🛋️☕', '🪴', '💐', '🐾', '🐕', '🔧', '💡', '💧', '🚗', '📬', '⛄', '🚜',
  '💻', '📟', '🤖', '💖',
].map(emoji => [emoji, artFor(emoji)]);

const BOSSES = ['dishes', 'laundry', 'cleaning', 'trash', 'cooking', 'upkeep', 'other'];

/** The sprite of a boss, by the chore type it grew out of; `pose` is 'hurt', 'roar', 'down' or none. */
export const bossArt = (boss, pose) =>
  `boss-${BOSSES.includes(boss.category) ? boss.category : 'other'}${pose ? `-${pose}` : ''}`;
