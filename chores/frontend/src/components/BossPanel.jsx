import { useCallback, useEffect, useRef, useState } from 'react';
import * as api from '../api';
import { bossArt } from '../utils/art';
import { daysLeft } from '../utils/date';
import aurora from '../assets/pets/cosmetics/backgrounds/bg_aurora.png';
import Art, { artUrl } from './Art';
import { fightSprite, PetSprite } from './Pet';

const PIPS = 12;
const sum = (boss, key) => boss.objectives.reduce((n, o) => n + Math.min(o[key], o.target_count), 0);

const REWARDS = import.meta.glob('../assets/pets/cosmetics/{hats,backgrounds}/*.png', { eager: true, query: '?url', import: 'default' });
/* The picture of what a boss gives: a hat or a background. */
export const rewardUrl = (id) => REWARDS[`../assets/pets/cosmetics/${id.startsWith('hat_') ? 'hats' : 'backgrounds'}/${id}.png`];

/** The boss that is here now, or null. `undefined` until we know. A beaten one stays a moment, to go down. */
export function useBoss() {
  const [boss, setBoss] = useState(undefined);
  const last = useRef(null);

  const load = useCallback(async () => {
    try {
      const now = await api.getActiveBoss();
      const before = last.current;
      last.current = now;
      const beaten = before && !now && (await api.listBosses()).find(b => b.id === before.id && b.status === 'defeated');
      setBoss(b => beaten || now || (b?.status === 'defeated' ? b : null)); // a beaten one goes by its own timer
      if (beaten) setTimeout(() => setBoss(b => (b === beaten ? null : b)), 2700);
    } catch {
      setBoss(b => b ?? null);
    }
  }, []);

  useEffect(() => {
    load();
    window.addEventListener('chore-completed', load);
    window.addEventListener('chores-changed', load);
    return () => {
      window.removeEventListener('chore-completed', load);
      window.removeEventListener('chores-changed', load);
    };
  }, [load]);

  return boss;
}

/* What the boss is doing: 'idle', 'roar' now and then, 'hurt' after a hit, 'down' when beaten. */
function usePose(hits, beaten, angry) {
  const [pose, setPose] = useState(beaten ? 'down' : 'idle');
  const seen = useRef(hits);

  useEffect(() => {
    if (hits === seen.current) return undefined;
    const hurt = hits > seen.current; // an undone chore heals it
    seen.current = hits;
    if (!hurt) return undefined;
    setPose('hurt');
    const t = setTimeout(() => setPose(beaten ? 'down' : 'idle'), 650);
    return () => clearTimeout(t);
  }, [hits, beaten]);

  useEffect(() => {
    if (pose === 'roar') {
      const t = setTimeout(() => setPose('idle'), 900);
      return () => clearTimeout(t);
    }
    if (pose !== 'idle' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const t = setTimeout(() => setPose('roar'), (angry ? 3000 : 7000) + Math.random() * 3000);
    return () => clearTimeout(t);
  }, [pose, angry]);

  return pose;
}

/* The boss has taken over the cabin. */
export default function BossScene({ boss, children }) {
  const [pets, setPets] = useState([]);
  const [striker, setStriker] = useState(null); // whose pet hits; nobody's in particular: all of them
  const hits = sum(boss, 'progress');
  const total = sum(boss, 'target_count');
  const left = total ? Math.ceil(PIPS * (1 - hits / total)) : PIPS;
  const angry = left <= PIPS / 3;
  const pose = usePose(hits, boss.status === 'defeated', angry);

  useEffect(() => { api.getHouseholdPets().then(d => setPets(d.pets || [])).catch(() => {}); }, []);
  useEffect(() => {
    const onDone = (e) => setStriker(e.detail?.person_id ?? null);
    window.addEventListener('chore-completed', onDone);
    return () => window.removeEventListener('chore-completed', onDone);
  }, []);

  const fighters = pets.filter(p => p.stage !== 'egg').slice(0, 4);
  useEffect(() => {
    fighters.forEach(p => { new Image().src = fightSprite(p.pet_design, p.stage, 'strike') || ''; });
  }, [pets]); // eslint-disable-line react-hooks/exhaustive-deps
  const alone = fighters.some(p => p.person_id === striker);
  const strikes = (p) => pose === 'hurt' && (!alone || p.person_id === striker);

  return (
    <div className="relative overflow-hidden bg-[#14506b]" data-cabin data-boss>
      <img src={aurora} alt="" className="pixelated absolute inset-0 h-full w-full object-cover opacity-50" />
      <div className="relative flex h-[440px] flex-col px-4 pt-3 lg:h-auto lg:aspect-[4/3] lg:px-6 lg:pt-5">
        {children}
        <div className="mt-1 flex items-end justify-between gap-3">
          <h1 className="text-3xl font-extrabold leading-none lg:text-4xl">{boss.name}</h1>
          <span className="shrink-0 font-bold">{boss.status === 'defeated' ? 'Beaten' : daysLeft(boss.end_date)}</span>
        </div>
        <div role="img" aria-label={`${total - hits} of ${total} hits left`}
             className="mt-2 grid grid-cols-12 gap-[3px] rounded-md bg-[#0b2b3b] p-1">
          {Array.from({ length: PIPS }, (_, i) => (
            <i key={i} className={`h-3.5 bg-[#ff5f4a] shadow-[inset_0_5px_0_#ff9a7c] transition-opacity duration-500 ${i < left ? '' : 'opacity-0'}`} />
          ))}
        </div>
        <div className="relative min-h-0 flex-1">
          <div key={pose} className={`boss boss-${pose === 'idle' && angry ? 'angry' : pose} absolute inset-x-0 bottom-10 top-2 lg:bottom-12`}>
            {/* Every pose is there from the start, so none has to load in the middle of a blow */}
            {['idle', 'hurt', 'roar', 'down'].map(p => (
              <img key={p} src={artUrl(bossArt(boss, p === 'idle' ? '' : p))} alt="" hidden={p !== pose}
                   className="absolute inset-0 h-full w-full object-contain object-bottom" />
            ))}
          </div>
          {(pose === 'hurt' || pose === 'down') && (
            <div key={`poof-${pose}`} className="pointer-events-none absolute inset-0">
              {(pose === 'hurt' ? ['left-[30%] bottom-[28%]'] : ['left-[18%] bottom-[12%]', 'left-[42%] bottom-[4%]', 'right-[18%] bottom-[12%]']).map(at => (
                <span key={at} className={`poof absolute ${at}`}><Art name="poof" size={72} /></span>
              ))}
            </div>
          )}
          <div className="absolute inset-x-0 bottom-2 flex justify-between lg:bottom-4 lg:px-6">
            {fighters.map((p, i) => (
              <span key={p.person_id} className={`w-[26%] ${i > 0 && i >= fighters.length / 2 ? '-scale-x-100' : ''}`}>
                <span className={`block ${strikes(p) ? 'pet-strike' : pose === 'roar' ? 'pet-flinch' : pose === 'down' ? '' : 'pet-guard'}`}>
                  <PetSprite design={p.pet_design} stage={p.stage} size="100%"
                             state={pose === 'down' ? 'happy' : strikes(p) ? 'strike' : 'guard'} />
                </span>
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
