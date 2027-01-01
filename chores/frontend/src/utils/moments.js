import { bossArt } from './art.js';

const ORDER = ['boss', 'bossarrived', 'bossleft', 'monthend', 'levelup', 'badge', 'powerup'];

/* What a beaten boss paid: coins always, its item only the first time. */
export const spoilsText = ({ coins, reward }) =>
  `${coins} coins for everyone${reward ? `, and a new ${reward.slot} for your pet: ${reward.name}` : ''}.`;

export const usesText = (p) => `Good for ${p.uses_remaining === 1 ? 'one use' : `${p.uses_remaining} uses`}, for 7 days.`;

/* What waits to be celebrated, as rows for one page: the big things first, and levels in a row as one. */
export function summaryRows(items) {
  const levels = items.filter(i => i.type === 'levelup');
  return items
    .filter(i => i.type !== 'levelup' || i === levels[0])
    .sort((a, b) => ORDER.indexOf(a.type) - ORDER.indexOf(b.type))
    .map((i) => {
      switch (i.type) {
        case 'boss': return { key: i.key, art: bossArt(i.boss, 'down'), title: `${i.boss.name} is beaten`, note: spoilsText(i.boss) };
        case 'bossarrived': return { key: i.key, art: bossArt(i.boss, 'roar'), title: `${i.boss.name} moved in`, note: `${i.boss.description}. Do its chores within a week to drive it out.` };
        case 'bossleft': return { key: i.key, art: bossArt(i.boss), title: `${i.boss.name} wandered off`, note: 'Nobody drove it out, so there is no prize.' };
        case 'monthend': return { key: i.key, art: 'trophy', title: `${i.entries[0]?.name} won ${i.month_name}`, note: i.entries.map(e => `${e.name} ${e.xp_month} XP`).join(', ') };
        case 'levelup': return {
          key: i.key, art: 'coin', title: `Level ${Math.max(...levels.map(l => l.newLevel))}`,
          note: `Up from level ${Math.min(...levels.map(l => l.oldLevel))}.`,
        };
        case 'badge': return { key: i.key, icon: i.icon, title: i.name, note: `New badge. ${i.description}` };
        default: return { key: i.key, icon: i.icon, title: i.name, note: `New power-up. ${i.description}. ${usesText(i)}` };
      }
    });
}
