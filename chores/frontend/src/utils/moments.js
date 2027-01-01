import { seasonOf } from './art.js';

const ORDER = ['boss', 'monthend', 'levelup', 'badge', 'powerup'];

export const usesText = (p) => `Good for ${p.uses_remaining === 1 ? 'one use' : `${p.uses_remaining} uses`}, for 7 days.`;

/* What waits to be celebrated, as rows for one page: the big things first, and levels in a row as one. */
export function summaryRows(items) {
  const levels = items.filter(i => i.type === 'levelup');
  return items
    .filter(i => i.type !== 'levelup' || i === levels[0])
    .sort((a, b) => ORDER.indexOf(a.type) - ORDER.indexOf(b.type))
    .map((i) => {
      switch (i.type) {
        case 'boss': return { key: i.key, art: `boss-${seasonOf(i.boss.start_date)}`, title: `${i.boss.name} is beaten`, note: 'The cabin is yours again.' };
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
