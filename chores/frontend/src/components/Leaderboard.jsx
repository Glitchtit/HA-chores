import { useState, useEffect } from 'react';
import * as api from '../api';
import { localISODate } from '../utils/date';
import { colorOf, firstName } from '../utils/people';
import Face from './Face';
import { FEET, PetWithCosmetics } from './Pet';

/* This week, Monday first: one square per finished chore, in the colour of who did it. */
function Week({ persons }) {
  const [days, setDays] = useState({});
  const today = new Date();
  const dates = Array.from({ length: 7 }, (_, i) =>
    localISODate(new Date(today.getFullYear(), today.getMonth(), today.getDate() - ((today.getDay() + 6) % 7) + i)));
  const months = [...new Set([dates[0].slice(0, 7), dates[6].slice(0, 7)])].join();

  useEffect(() => {
    Promise.all(months.split(',').map(m => api.getStatsCalendar(Number(m.slice(0, 4)), Number(m.slice(5)))))
      .then(all => setDays(Object.assign({}, ...all.map(m => m.days))))
      .catch(() => {});
  }, [months]);

  return (
    <section>
      <h2 className="text-xl font-bold">This week</h2>
      <ol className="mt-3 grid grid-cols-7 gap-1.5">
        {dates.map(d => {
          const done = days[d] || [];
          const isToday = d === localISODate();
          return (
            <li key={d} className={`min-h-[72px] rounded-lg bg-gray-800 p-1.5 ${isToday ? 'ring-2 ring-candle' : ''}`}>
              <span className={`text-sm ${isToday ? 'font-bold text-candle' : 'text-gray-400'}`}>
                {new Date(`${d}T12:00`).toLocaleDateString('en-GB', { weekday: 'short' })}
              </span>
              <span role="img" aria-label={`${done.length} done`} className="mt-1 flex flex-wrap gap-[3px]">
                {done.map((e, i) => <i key={i} className="h-2.5 w-2.5 rounded-sm" style={{ background: colorOf(persons, e.completed_by) }} />)}
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export default function Leaderboard({ persons }) {
  const [entries, setEntries] = useState(null);
  const [pets, setPets] = useState([]);

  useEffect(() => {
    api.getLeaderboard().then(b => setEntries(b.entries || [])).catch(() => setEntries([]));
    api.getHouseholdPets().then(h => setPets(h.pets || [])).catch(() => {});
  }, []);

  if (!entries) return <p className="text-gray-400">Loading…</p>;
  if (!entries.length) return <p className="text-gray-300">Nobody here yet. Sync the household in Settings.</p>;

  const [first, second] = entries;
  const top = Math.max(1, first.xp_month);
  const podium = entries.length > 1 ? [entries[1], entries[0], entries[2]].filter(Boolean) : entries;
  const gap = second ? first.xp_month - second.xp_month : 0;

  return (
    <div className="space-y-8">
      <section>
        <ol className="-mx-4 flex items-end justify-center gap-1.5 border-b-8 border-[#8a5230] px-4 pt-8 sm:mx-0 sm:gap-3 sm:px-10">
          {podium.map(e => {
            const pet = pets.find(p => p.person_id === e.entity_id);
            const lead = e === first && e.xp_month > 0;
            const size = lead ? 148 : 112;
            return (
              <li key={e.entity_id} className="flex min-w-0 max-w-[200px] flex-1 flex-col items-center text-center text-ember-ink">
                {pet && (
                  <div className="relative z-10" style={{ width: size, marginBottom: -size * (1 - (FEET[pet.stage] ?? 0.9)) - 2 }}>
                    <PetWithCosmetics design={pet.pet_design} stage={pet.stage} state={lead ? 'happy' : 'idle'} className="w-full"
                                      equipped={lead ? { ...pet.equipped, hat: { id: 'hat_crown' } } : pet.equipped} />
                  </div>
                )}
                <div className="w-full px-1 pt-4"
                     style={{ height: 76 + 70 * (e.xp_month / top), background: colorOf(persons, e.entity_id), boxShadow: 'inset 0 8px 0 rgb(255 255 255 / .35)' }}>
                  <b className="block truncate text-lg leading-tight">{firstName(e.name)}</b>
                  <span className="font-semibold">{e.xp_month} XP</span>
                </div>
              </li>
            );
          })}
        </ol>
        {second && first.xp_month > 0 && (
          <p className="mt-3 text-gray-300">
            {gap === 0
              ? `${firstName(first.name)} and ${firstName(second.name)} are level.`
              : `${firstName(first.name)} is ${gap} XP ahead. ${firstName(second.name)} can catch up with about ${Math.ceil(gap / 10)} ${gap <= 10 ? 'chore' : 'chores'}.`}
          </p>
        )}
      </section>

      <Week persons={persons} />

      <section>
        <h2 className="text-xl font-bold">Everyone</h2>
        <ul>
          {entries.map(e => (
            <li key={e.entity_id} className="flex min-h-[70px] items-center gap-3 border-b border-gray-700 py-2">
              <span className="w-5 text-lg font-extrabold text-gray-400">{e.rank}</span>
              <Face person={e} persons={persons} />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[17px] font-semibold">{e.name}</span>
                <span className="block text-sm text-gray-400">
                  Level {e.level}, {e.current_streak} day streak, {e.badges_count} {e.badges_count === 1 ? 'badge' : 'badges'}
                </span>
              </span>
              <span className="text-right"><b className="block text-lg leading-tight">{e.xp_month} XP</b>
                <span className="text-sm text-gray-400">{e.xp_total} in all</span></span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
