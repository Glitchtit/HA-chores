/**
 * What happens on screen when a chore is done.
 *
 * `triggerEffects(result, { icon, from })` after completing one: the chore's sprite flies from
 * the button into the cabin (or at the boss, or to the Today tab when no scene is on screen),
 * the XP floats up, and a level, badge or power-up gets a screen of its own.
 */
import { createContext, useContext, useState, useCallback, useRef, useEffect, useLayoutEffect } from 'react';
import { getPendingCelebrations, ackPendingCelebrations } from '../../api';
import { seasonOf } from '../../utils/art';
import Art, { artUrl } from '../Art';
import ClassPickerModal from '../ClassPickerModal';

const GameEffectsContext = createContext(null);

export function useGameEffects() {
  return useContext(GameEffectsContext);
}

let nextId = 0;
const between = (a, b) => a + Math.random() * (b - a);

const centreOf = (el) => {
  const r = el.getBoundingClientRect();
  return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
};

/* ── A screen of its own: a level, a badge, a beaten boss ─────────────────── */

function Moment({ label, stars = false, action = 'Nice', onDone, children }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el.open) el.showModal();
    return () => el.close();
  }, []);
  const [sky] = useState(() => Array.from({ length: 14 }, () => ({
    left: `${between(4, 92)}%`, top: `${between(55, 95)}%`, size: between(18, 40),
    '--ex': `${between(-40, 40)}px`, '--ey': `${between(-700, -300)}px`,
    '--star-dur': `${between(1.2, 2.4)}s`, animationDelay: `${between(0, 0.8)}s`,
  })));
  return (
    <dialog ref={ref} aria-label={label} className="moment" onCancel={e => { e.preventDefault(); onDone(); }}>
      <div className="relative flex min-h-full flex-col items-center justify-center overflow-hidden px-6 py-10 text-center">
        {stars && sky.map(({ size, ...style }, i) => (
          <span key={i} className="animate-star absolute" style={style}><Art name="star" size={size} /></span>
        ))}
        <div className="animate-level-up-enter relative w-full max-w-sm">
          {children}
          <button type="button" autoFocus onClick={onDone} className="btn-main mt-8 w-full">{action}</button>
        </div>
      </div>
    </dialog>
  );
}

const Big = ({ children }) => <h2 className="mt-4 text-5xl font-extrabold leading-none">{children}</h2>;
const Small = ({ children }) => <p className="mt-3 text-lg text-gray-300">{children}</p>;

function MonthEnd({ monthName, entries, onDone }) {
  return (
    <Moment label={`${monthName} is over`} stars onDone={onDone}>
      <Art name="trophy" size={112} className="mx-auto" />
      <Big>{entries[0]?.name} won {monthName}</Big>
      <ol className="mt-6 text-left">
        {entries.map(e => (
          <li key={e.entity_id} className="flex items-center gap-3 border-b border-gray-700 py-2.5 text-lg">
            <span className="w-6 font-extrabold text-candle">{e.rank}</span>
            <span className="min-w-0 flex-1 truncate font-semibold">{e.name}</span>
            <span className="text-gray-300">{e.xp_month} XP</span>
          </li>
        ))}
      </ol>
    </Moment>
  );
}

function ModalFor({ item, onDone }) {
  switch (item.type) {
    case 'levelup':
      return (
        <Moment label={`Level ${item.newLevel}`} stars onDone={onDone}>
          <Art name="coin" size={128} className="mx-auto" />
          <Big>Level {item.newLevel}</Big>
          <Small>Up from level {item.oldLevel}.</Small>
        </Moment>
      );
    case 'badge':
      return (
        <Moment label={`New badge: ${item.name}`} onDone={onDone}>
          <Art icon={item.icon} size={144} className="mx-auto" />
          <Big>{item.name}</Big>
          <Small>New badge. {item.description}</Small>
        </Moment>
      );
    case 'powerup':
      return (
        <Moment label={`New power-up: ${item.name}`} action="Keep it" onDone={onDone}>
          <Art icon={item.icon} size={144} className="mx-auto" />
          <Big>{item.name}</Big>
          <Small>{item.description}</Small>
          <p className="mt-1 text-gray-400">
            Good for {item.uses_remaining === 1 ? 'one use' : `${item.uses_remaining} uses`}, for 7 days.
          </p>
        </Moment>
      );
    case 'boss':
      return (
        <Moment label={`${item.boss.name} is beaten`} stars onDone={onDone}>
          <img src={artUrl(`boss-${seasonOf(item.boss.start_date)}`)} alt="" width="280" height="280"
               className="mx-auto rotate-[100deg]" />
          <Big>{item.boss.name} is beaten</Big>
          <Small>The cabin is yours again.</Small>
        </Moment>
      );
    case 'monthend':
      return <MonthEnd monthName={item.month_name} entries={item.entries} onDone={onDone} />;
    case 'classpick':
      return <ClassPickerModal personId={item.personId} onDone={onDone} />;
    default:
      return null;
  }
}

/* Level first, then badges, then the power-up. */
function momentsOf(result, personId) {
  return [
    ...(result.leveled_up ? [{ type: 'levelup', oldLevel: result.old_level, newLevel: result.new_level }] : []),
    ...(result.new_badges || []).map(b => ({ ...b, type: 'badge' })),
    ...(result.powerup_earned ? [{ ...result.powerup_earned, type: 'powerup' }] : []),
    ...(result.class_pick_prompt ? [{ type: 'classpick', personId }] : []),
  ].map(m => ({ ...m, key: ++nextId }));
}

/* ── Provider ─────────────────────────────────────────────────────────────── */

export function GameEffectsProvider({ children }) {
  const [sprites, setSprites] = useState([]); // flying chores and floating XP
  const [queue, setQueue] = useState([]);

  const show = useCallback((sprite, ms) => {
    const id = ++nextId;
    setSprites(prev => [...prev, { ...sprite, id }]);
    setTimeout(() => setSprites(prev => prev.filter(s => s.id !== id)), ms);
  }, []);

  const fly = useCallback((icon, from, to) => {
    if (!from || !to) return;
    const a = centreOf(from);
    const b = centreOf(to);
    show({ icon, x: a.x, y: a.y, dx: b.x - a.x, dy: Math.max(b.y, -60) - a.y }, 560);
  }, [show]);

  const dismissModal = useCallback(() => {
    queue[0]?.onSeen?.();
    setQueue(prev => prev.slice(1));
  }, [queue]);

  // Celebrations recorded while nobody was looking (a shopping hook, or done outside the app)
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const rows = await getPendingCelebrations();
        if (cancelled || !rows?.length) return;
        setQueue(prev => [...prev, ...rows.flatMap(row => momentsOf(row.payload || {}, null))]);
        // Acked now and not when dismissed, so a remount does not show them again
        ackPendingCelebrations(rows.map(row => row.id)).catch(() => {});
      } catch (err) {
        console.warn('Failed to load pending celebrations:', err);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  const triggerEffects = useCallback((result, { icon, from }) => {
    if (from) {
      fly(icon, from, document.querySelector('[data-cabin]') || document.querySelector('[data-today-tab]'));
      const r = from.getBoundingClientRect();
      if (result.xp_awarded > 0) show({ xp: result.xp_awarded, x: r.left + r.width / 2, y: r.top }, 1100);
    }
    // The pets, the boss and the quests listen; the sprite is there by now
    setTimeout(() => window.dispatchEvent(new CustomEvent('chore-completed', {
      detail: { person_id: result.instance?.completed_by ?? null },
    })), 450);
    const moments = momentsOf(result, result.instance?.completed_by ?? null);
    if (moments.length) setTimeout(() => setQueue(prev => [...prev, ...moments]), 1300);
  }, [fly, show]);

  const triggerMonthEnd = useCallback((data) => {
    setQueue(prev => [...prev, { ...data, type: 'monthend', key: ++nextId }]);
  }, []);
  const triggerBossDefeat = useCallback((boss) => {
    setQueue(prev => [...prev, { type: 'boss', boss, key: ++nextId }]);
  }, []);

  return (
    <GameEffectsContext.Provider value={{ triggerEffects, triggerMonthEnd, triggerBossDefeat, fly }}>
      {children}
      <div aria-hidden className="pointer-events-none">
        {sprites.map(s => (s.xp ? (
          <div key={s.id} className="fixed z-[60] -translate-x-1/2" style={{ left: s.x, top: s.y }}>
            <div className="animate-float-xp whitespace-nowrap text-2xl font-extrabold text-candle
                            [text-shadow:0_2px_0_#24151d]">+{s.xp} XP</div>
          </div>
        ) : (
          <div key={s.id} className="fixed z-[60]"
               style={{ left: s.x - 32, top: s.y - 32, '--dx': `${s.dx}px`, '--dy': `${s.dy}px` }}>
            <div className="fly"><div className="fly-y"><div className="fly-size"><Art icon={s.icon} size={64} /></div></div></div>
          </div>
        )))}
      </div>
      {queue[0] && <ModalFor key={queue[0].key} item={queue[0]} onDone={dismissModal} />}
    </GameEffectsContext.Provider>
  );
}
