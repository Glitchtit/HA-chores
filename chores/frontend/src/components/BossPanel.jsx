import { useCallback, useEffect, useRef, useState } from 'react';
import * as api from '../api';
import { seasonOf } from '../utils/art';
import { daysLeft } from '../utils/date';
import aurora from '../assets/pets/cosmetics/backgrounds/bg_aurora.png';
import { artUrl } from './Art';
import { PetSprite } from './Pet';
import { useGameEffects } from './effects/GameEffects';

const PIPS = 12;
const sum = (boss, key) => boss.objectives.reduce((n, o) => n + Math.min(o[key], o.target_count), 0);

/** The boss that is here now, or null. `undefined` until we know. */
export function useBoss() {
  const [boss, setBoss] = useState(undefined);
  const last = useRef(null);
  const { triggerBossDefeat } = useGameEffects();

  const load = useCallback(async () => {
    try {
      const now = await api.getActiveBoss();
      const before = last.current;
      last.current = now;
      setBoss(now);
      // Gone after a chore: beaten, if the list says so
      if (before && !now) {
        const then = (await api.listBosses()).find(b => b.id === before.id);
        if (then?.status === 'defeated') triggerBossDefeat(before);
      }
    } catch {
      setBoss(b => b ?? null);
    }
  }, [triggerBossDefeat]);

  useEffect(() => {
    load();
    window.addEventListener('chore-completed', load);
    return () => window.removeEventListener('chore-completed', load);
  }, [load]);

  return boss;
}

/* Boss week: the boss has taken over the cabin. */
export default function BossScene({ boss, children }) {
  const [pets, setPets] = useState([]);
  const hits = sum(boss, 'progress');
  const total = sum(boss, 'target_count');
  const first = useRef(hits);
  const left = total ? Math.ceil(PIPS * (1 - hits / total)) : PIPS;

  useEffect(() => { api.getHouseholdPets().then(d => setPets(d.pets || [])).catch(() => {}); }, []);

  return (
    <div className="relative overflow-hidden bg-[#14506b]" data-cabin>
      <img src={aurora} alt="" className="pixelated absolute inset-0 h-full w-full object-cover opacity-50" />
      <div className="relative flex h-[440px] flex-col px-4 pt-3 lg:h-auto lg:aspect-[4/3] lg:px-6 lg:pt-5">
        {children}
        <div className="mt-1 flex items-end justify-between gap-3">
          <h1 className="text-3xl font-extrabold leading-none lg:text-5xl">{boss.name}</h1>
          <span className="shrink-0 font-bold">{daysLeft(boss.end_date)}</span>
        </div>
        <div role="img" aria-label={`${total - hits} of ${total} hits left`}
             className="mt-2 grid grid-cols-12 gap-[3px] rounded-md bg-[#0b2b3b] p-1">
          {Array.from({ length: PIPS }, (_, i) => (
            <i key={i} className="h-3.5" style={i < left ? { background: '#ff5f4a', boxShadow: 'inset 0 5px 0 #ff9a7c' } : undefined} />
          ))}
        </div>
        <div className="relative min-h-0 flex-1">
          <img key={hits} src={artUrl(`boss-${seasonOf(boss.start_date)}`)} alt=""
               className={`absolute inset-x-0 bottom-4 mx-auto h-[92%] object-contain lg:bottom-8 ${hits !== first.current ? 'boss-hit' : ''}`} />
          <div className="absolute inset-x-0 bottom-6 flex justify-between lg:bottom-4 lg:px-6">
            {pets.filter(p => p.stage !== 'egg').slice(0, 4).map((p, i) => (
              <span key={p.person_id} className={`w-[24%] ${i % 2 ? '-scale-x-100' : ''}`}>
                <PetSprite design={p.pet_design} stage={p.stage} state="happy" size="100%" />
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
