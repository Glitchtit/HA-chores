/**
 * What happens on screen when a chore is done.
 *
 * `triggerEffects(result, { icon, from })` after completing one: the chore's sprite flies from
 * the button into the cabin (or at the boss, or to the Today tab when no scene is on screen),
 * the XP floats up, and a beaten boss, level, badge or power-up gets a screen of its own. Several at once share one.
 */
import { createContext, useContext, useState, useCallback, useRef, useEffect, useLayoutEffect } from 'react';
import { getPendingCelebrations, ackPendingCelebrations } from '../../api';
import { bossArt } from '../../utils/art';
import { spoilsText, summaryRows, usesText } from '../../utils/moments';
import Art, { artUrl } from '../Art';
import { COSMETIC_IMG } from '../../utils/cosmetics';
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
  const button = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el.open) el.showModal();
    button.current.focus(); // the browser would pick a scrolling list before it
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
          <button ref={button} type="button" onClick={onDone} className="btn-main mt-8 w-full">{action}</button>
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

/* More than one thing at once: all of it on one page. */
function Summary({ items, onDone }) {
  return (
    <Moment label="What you earned" stars onDone={onDone}>
      <h2 className="text-4xl font-extrabold leading-none">Look at all this</h2>
      <ul className="mt-6 max-h-[60vh] overflow-y-auto text-left">
        {summaryRows(items).map(({ key, title, note, art, icon }) => (
          <li key={key} className="flex items-center gap-4 border-b border-gray-700 py-3 last:border-0">
            <Art name={art} icon={icon} size={56} className="shrink-0" />
            <div className="min-w-0">
              <h3 className="text-xl font-bold leading-tight">{title}</h3>
              <p className="mt-0.5 text-gray-300">{note}</p>
            </div>
          </li>
        ))}
      </ul>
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
            {usesText(item)}
          </p>
        </Moment>
      );
    case 'boss':
      return (
        <Moment label={`${item.boss.name} is beaten`} stars onDone={onDone}>
          <img src={artUrl(bossArt(item.boss, 'down'))} alt="" className="mx-auto h-56 max-w-full object-contain" />
          <Big>{item.boss.name} is beaten</Big>
          {item.boss.reward && <img src={COSMETIC_IMG[item.boss.reward.id]} alt="" className="pixelated mx-auto mt-5 h-20 rounded-lg object-contain" />}
          <Small>{spoilsText(item.boss)}</Small>
          {item.boss.reward && <p className="mt-1 text-gray-400">You find it in the pet’s wardrobe.</p>}
        </Moment>
      );
    case 'bossarrived':
      return (
        <Moment label={`${item.boss.name} moved in`} action="Let’s fight" onDone={onDone}>
          <img src={artUrl(bossArt(item.boss, 'roar'))} alt="" className="boss-stomp mx-auto h-64 max-w-full object-contain" />
          <Big>{item.boss.name} moved in</Big>
          <Small>{item.boss.description}.</Small>
          <p className="mt-1 text-gray-400">
            {item.boss.hits === 1 ? 'Do its chore' : `Do its ${item.boss.hits} chores`} within a week to drive it out and win a prize for everyone.
          </p>
        </Moment>
      );
    case 'bossleft':
      return (
        <Moment label={`${item.boss.name} wandered off`} onDone={onDone}>
          <img src={artUrl(bossArt(item.boss))} alt="" className="mx-auto h-56 max-w-full object-contain" />
          <Big>{item.boss.name} wandered off</Big>
          <Small>Nobody drove it out, so there is no prize. If its chores stay undone, it may be back.</Small>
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

/* The boss first, then the level, badges and the power-up. */
function momentsOf(result, personId) {
  const boss = [['boss', 'boss_defeated'], ['bossarrived', 'boss_arrived'], ['bossleft', 'boss_left']];
  return [
    ...boss.filter(([, key]) => result[key]).map(([type, key]) => ({ type, boss: result[key] })),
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

  // Picking a class is a question, not news: it waits for its own turn
  const news = queue.filter(m => m.type !== 'classpick');
  const showing = news.length ? news : queue.slice(0, 1);
  const dismiss = () => {
    showing.forEach(m => m.onSeen?.());
    setQueue(prev => prev.filter(m => !showing.includes(m)));
  };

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
    // A boss on screen gets the time to go down first
    const wait = result.boss_defeated && document.querySelector('[data-boss]') ? 2900 : 1300;
    if (moments.length) setTimeout(() => setQueue(prev => [...prev, ...moments]), wait);
  }, [fly, show]);

  const triggerMonthEnd = useCallback((data) => {
    setQueue(prev => [...prev, { ...data, type: 'monthend', key: ++nextId }]);
  }, []);

  return (
    <GameEffectsContext.Provider value={{ triggerEffects, triggerMonthEnd, fly }}>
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
      {showing.length > 1
        ? <Summary items={showing} onDone={dismiss} />
        : showing[0] && <ModalFor key={showing[0].key} item={showing[0]} onDone={dismiss} />}
    </GameEffectsContext.Provider>
  );
}
