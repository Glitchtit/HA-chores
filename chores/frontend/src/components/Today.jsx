import { useState, useEffect, useCallback, useRef } from 'react';
import * as api from '../api';
import { dueText, formatDate, localISODate } from '../utils/date';
import { errorMessage } from '../utils/errors';
import { colorOf, firstName, nameOf } from '../utils/people';
import { pickPowerup } from '../utils/powerups';
import Art from './Art';
import BossScene, { useBoss } from './BossPanel';
import ChallengeBanner from './ChallengeBanner';
import Checklist from './Checklist';
import DailyQuests from './DailyQuests';
import { useConfirm } from './Dialog';
import { useGameEffects } from './effects/GameEffects';
import Pet from './Pet';
import Row from './Row';

const NUMBERS = ['Nothing', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine'];
const HISTORY_STEP = 30;

function expiresIn(expiresAt) {
  const hours = Math.floor((new Date(expiresAt) - new Date()) / 3600000);
  if (hours < 1) return 'gone within the hour';
  return hours < 24 ? `${hours} hours left` : `${Math.floor(hours / 24)} days left`;
}

/* Level and streak, over the scene. The level is also where you say who you are. */
function Hud({ stats, onSwitchPerson }) {
  return (
    <div className="flex items-center justify-between font-bold lg:text-lg">
      <button type="button" onClick={onSwitchPerson} disabled={!stats} aria-label="Switch person"
              className="-ml-1 flex min-h-[44px] items-center gap-2 rounded-xl px-1 text-left">
        <Art name="coin" size={30} />
        {stats && (
          <span>
            <span className="block leading-tight">{firstName(stats.name)}, level {stats.level}</span>
            <span role="img" aria-label={`${stats.xp_total % 100} of 100 XP to the next level`}
                  className="bar mt-1 block !h-2 w-32"><i style={{ width: `${stats.xp_total % 100}%` }} /></span>
          </span>
        )}
      </button>
      {stats?.current_streak > 0 && (
        <span className="flex items-center gap-1.5" title={`${Math.min(stats.current_streak * 10, 100)}% more XP`}>
          <Art name="flame" size={28} />
          {stats.current_streak} {stats.current_streak === 1 ? 'day' : 'days'}
        </span>
      )}
    </div>
  );
}

/* Everything this person finished, newest first. Undo works for an hour. */
function History({ activePerson, refresh, onUndone, addToast }) {
  const [rows, setRows] = useState(null);
  const [shown, setShown] = useState(HISTORY_STEP);
  const confirm = useConfirm();

  useEffect(() => {
    api.getInstances({ status: 'completed,skipped', person: activePerson }).then(all => {
      const when = (ci) => ci.completed_at || ci.due_date;
      setRows(all
        .filter(ci => ci.completed_by === activePerson || (!ci.completed_by && ci.assigned_to === activePerson))
        .sort((a, b) => when(b).localeCompare(when(a))));
    }).catch(() => addToast('Could not load what is done', 'error'));
  }, [activePerson, refresh, addToast]);

  // Mirrors undo.UNDO_MINUTES in the add-on; the server still has the final say.
  const undoable = (ci) =>
    ci.can_undo && ci.completed_at && Date.now() - new Date(ci.completed_at).getTime() < 60 * 60 * 1000;

  const undo = async (ci) => {
    const yes = await confirm({
      title: `Undo ${ci.chore_name}?`, text: `The ${ci.xp_awarded} XP and anything it earned are taken back.`, action: 'Undo',
    });
    if (!yes) return;
    try {
      await api.undoInstance(ci.id);
      window.dispatchEvent(new Event('chores-changed')); // the boss gets its health back
      addToast(`${ci.chore_name} is open again`);
      onUndone();
    } catch (e) {
      addToast(errorMessage(e, 'Could not undo it'), 'error');
    }
  };

  const today = localISODate();
  const note = (ci) => {
    if (ci.status === 'skipped') return `Skipped, ${formatDate(ci.due_date)}`;
    const day = ci.completed_at.slice(0, 10) === today ? 'Today' : formatDate(ci.completed_at);
    return `${day} at ${ci.completed_at.slice(11, 16)}, ${ci.xp_awarded} XP`;
  };

  if (!rows) return <p className="py-4 text-gray-400">Loading…</p>;
  if (!rows.length) return <p className="py-4 text-gray-400">Nothing here yet. Your first finished chore will be.</p>;
  return (
    <>
      <ul>
        {rows.slice(0, shown).map(ci => (
          <Row key={ci.id} icon={ci.chore_icon} title={ci.chore_name} note={note(ci)} faded
               action={undoable(ci) && <button type="button" className="btn-quiet" onClick={() => undo(ci)}>Undo</button>} />
        ))}
      </ul>
      {rows.length > shown && (
        <button type="button" className="btn-plain -ml-2" onClick={() => setShown(n => n + HISTORY_STEP)}>Show older</button>
      )}
    </>
  );
}

export default function Today({ activePerson, persons, addToast, onSwitchPerson }) {
  const [data, setData] = useState(null); // { chores, stats, all, powerups, upcoming, doneToday }
  const [failed, setFailed] = useState(false);
  const [opened, setOpened] = useState({});
  const [leaving, setLeaving] = useState(null);
  const [showHistory, setShowHistory] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const { triggerEffects, fly } = useGameEffects();
  const confirm = useConfirm();
  const boss = useBoss();
  const listRef = useRef(null);
  // State updates are not synchronous, so this is what stops a double tap
  const busy = useRef(new Set());

  const load = useCallback(async () => {
    const today = localISODate();
    try {
      const [chores, stats, all, powerups, open, month] = await Promise.all([
        api.getTodayInstances(activePerson),
        api.getPersonStats(activePerson),
        api.getChores(),
        api.getActivePowerups(activePerson),
        api.getInstances({ status: 'pending,claimed', person: activePerson }),
        api.getStatsCalendar(Number(today.slice(0, 4)), Number(today.slice(5, 7))),
      ]);
      const listed = new Set(chores.map(c => c.id));
      setData({
        chores, stats, all, powerups,
        upcoming: open.filter(ci => ci.due_date > today && !listed.has(ci.id) &&
          (ci.assigned_to === activePerson || ci.subtasks?.some(t => t.person === activePerson))),
        doneToday: (month.days?.[today] || []).filter(e => e.completed_by === activePerson).length,
      });
      setFailed(false);
      setRefresh(n => n + 1);
    } catch {
      setFailed(true);
    }
  }, [activePerson]);

  useEffect(() => { load(); }, [load]);

  const once = async (key, action) => {
    if (busy.current.has(key)) return;
    busy.current.add(key);
    try { await action(); } finally { busy.current.delete(key); }
  };

  const finish = (key, icon, button, complete) => once(key, async () => {
    try {
      const result = await complete();
      (result.helpers || []).forEach(h => addToast(`${h.name} helped: ${h.xp} XP`, 'success'));
      if (result.followup_triggered && result.followup_name) {
        addToast(`${result.followup_name} is up for grabs, due tomorrow`);
      }
      triggerEffects(result, { icon, from: button });
      setLeaving(key);
      await new Promise(r => setTimeout(r, 540));
      await load();
      setLeaving(null);
    } catch (e) {
      addToast(errorMessage(e, 'Could not mark it done'), 'error');
    }
  });

  const act = (id, call, message, failure) => once(id, async () => {
    try {
      await call();
      if (message) addToast(message, 'success');
      await load();
    } catch (e) {
      addToast(errorMessage(e, failure), 'error');
    }
  });

  const add = (chore, e) => {
    fly(chore.icon, e.currentTarget, listRef.current);
    act(`add-${chore.id}`, () => api.createInstance({
      chore_id: chore.id, due_date: localISODate(), assigned_to: activePerson, created_by: activePerson,
    }), `${chore.name} is on your list`, 'Could not add it');
  };

  const discard = async (p) => {
    const yes = await confirm({ title: `Throw away ${p.name}?`, text: 'You won’t get it back.', action: 'Throw away', danger: true });
    if (yes) act(`power-${p.id}`, () => api.discardPowerup(p.id), null, 'Could not throw it away');
  };

  const scene = boss
    ? <BossScene boss={boss}><Hud stats={data?.stats} onSwitchPerson={onSwitchPerson} /></BossScene>
    : boss === null
      ? <Pet sceneOnly activePerson={activePerson} persons={persons}><Hud stats={data?.stats} onSwitchPerson={onSwitchPerson} /></Pet>
      : <div className="relative"><div className="hud"><Hud stats={data?.stats} onSwitchPerson={onSwitchPerson} /></div><div className="room-frame"><div className="room" /></div></div>;

  if (!data) {
    return (
      <div className="scene-page">
        {scene}
        <div className="sheet min-h-[40vh]">
          {failed
            ? <><p className="mb-3 text-lg">Could not load your chores.</p><button type="button" className="btn-main" onClick={load}>Try again</button></>
            : <p className="text-gray-400">Loading…</p>}
        </div>
      </div>
    );
  }

  const { chores, stats, all, powerups, doneToday } = data;
  const now = new Date().getHours() >= 17 ? 'Tonight' : 'Today';
  const mine = (ci) => !ci.assigned_to || ci.assigned_to === activePerson;
  const reward = (xp, difficulty) => Math.round((xp ?? 0) * (pickPowerup(powerups, difficulty)?.multiplier ?? 1));

  const row = (ci, bossNote) => {
    const late = ci.status === 'overdue';
    const free = !ci.assigned_to;
    const claimFirst = free && ci.chore_assignment_mode === 'claim';
    const tasks = ci.subtasks || [];
    const isOpen = opened[ci.id] ?? tasks.length > 0;
    const power = pickPowerup(powerups, ci.chore_difficulty);
    const notes = [
      bossNote,
      (late || !bossNote) && dueText(ci.due_date, undefined, now)[bossNote ? 'toLowerCase' : 'toString'](),
      free && 'up for grabs',
      tasks.length > 0 && `${tasks.filter(t => t.done).length} of ${tasks.length} parts done`,
      power && mine(ci) && `${power.multiplier}×\u00a0XP`,
    ].filter(Boolean);
    const done = (e) => finish(ci.id, ci.chore_icon, e.currentTarget, () => api.completeInstance(ci.id, activePerson, '', false, true));
    const claim = () => act(ci.id, () => api.claimInstance(ci.id, activePerson), `${ci.chore_name} is yours`, 'Could not claim it');
    return (
      <Row key={ci.id} icon={ci.chore_icon} title={ci.chore_name} note={notes.join(', ')} late={late}
           leaving={leaving === ci.id} open={isOpen}
           onToggle={mine(ci) || tasks.length ? () => setOpened(o => ({ ...o, [ci.id]: !isOpen })) : undefined}
           action={!mine(ci)
             ? <span className="w-24 shrink-0 truncate text-center font-semibold" style={{ color: colorOf(persons, ci.assigned_to) }}>{firstName(nameOf(persons, ci.assigned_to))}</span>
             : claimFirst
               ? <button type="button" className="btn-quiet min-w-[96px] shrink-0" onClick={claim}>Claim</button>
               : <button type="button" className="btn-main min-w-[96px] shrink-0" onClick={done}>Done +{reward(ci.chore_xp_reward, ci.chore_difficulty)}</button>}>
        <Checklist instance={ci} activePerson={activePerson} persons={persons} addToast={addToast} />
        {mine(ci) && (
          <div className="flex gap-4 pb-2 pl-[50px]">
            {free && !claimFirst && <button type="button" className="btn-plain" onClick={claim}>Claim it</button>}
            <button type="button" className="btn-plain !text-gray-400"
                    onClick={() => act(ci.id, () => api.skipInstance(ci.id).then(() => window.dispatchEvent(new Event('chores-changed'))), `${ci.chore_name} is skipped`, 'Could not skip it')}>Skip this time</button>
          </div>
        )}
      </Row>
    );
  };

  // The boss first: its chores, on the list already or not
  const targets = (boss?.objectives || []).filter(o => o.progress < o.target_count);
  const hitNote = (o) => (o.target_count > 1 ? `${o.progress} of ${o.target_count} hits` : '');
  const targetIds = new Set(targets.map(o => o.chore_id));
  const rest = chores.filter(ci => !targetIds.has(ci.chore_id));
  const upcoming = data.upcoming.filter(ci => !targetIds.has(ci.chore_id));
  const own = rest.filter(mine);
  const left = chores.filter(mine).length;

  const listed = new Set(chores.map(c => c.chore_id));
  const followups = new Set(all.map(c => c.followup_chore_id).filter(Boolean));
  const optional = all
    .filter(c => !c.recurrence && !listed.has(c.id) && !followups.has(c.id) && !targetIds.has(c.id))
    .sort((a, b) => a.xp_reward - b.xp_reward);

  const title = left === 0 ? `All done ${now === 'Tonight' ? 'for tonight' : 'for today'}` : `${NUMBERS[left] ?? left} left ${now.toLowerCase()}`;
  const byName = (c) => all.find(x => x.id === c);

  return (
    <div className="scene-page">
      {scene}
      <div className="sheet space-y-8">
        <section>
          {targets.length > 0 && (
            <>
              <h1 className="text-[27px] font-extrabold leading-tight">These hurt {boss.name}</h1>
              {boss.description && <p className="mt-1 text-gray-300">It moved in because {boss.description}.</p>}
              <ul className="mb-7 mt-1">
                {targets.map(o => {
                  const open = chores.filter(ci => ci.chore_id === o.chore_id);
                  if (open.length) return open.map(ci => row(ci, hitNote(o)));
                  const chore = byName(o.chore_id);
                  const key = `boss-${o.chore_id}`;
                  const note = [hitNote(o), o.assigned_to && `${firstName(nameOf(persons, o.assigned_to))}’s chore`,
                    o.due_date && dueText(o.due_date, undefined, now)[o.assigned_to ? 'toLowerCase' : 'toString']()].filter(Boolean).join(', ');
                  return chore && (
                    <Row key={key} icon={chore.icon} title={chore.name} note={note} late={o.status === 'overdue'}
                         action={<button type="button" className="btn-main min-w-[96px] shrink-0"
                                         onClick={e => finish(key, chore.icon, e.currentTarget, () => (o.instance_id
                                           ? api.completeInstance(o.instance_id, activePerson, '', false, true)
                                           : api.doNow(chore.id, activePerson)))}>
                           Done +{reward(chore.xp_reward, chore.difficulty)}</button>} />
                  );
                })}
              </ul>
            </>
          )}
          {targets.length > 0
            ? rest.length > 0 && <h2 ref={listRef} className="text-xl font-bold">Also {now.toLowerCase()}</h2>
            : <h1 ref={listRef} className="text-[27px] font-extrabold leading-tight">{title}</h1>}
          <ul className="mt-1">{[...own, ...rest.filter(ci => !mine(ci))].map(ci => row(ci))}</ul>
          {left === 0 && !targets.length && (
            <p className="mt-1 text-gray-300">{optional.length ? 'Put your feet up, or earn a little extra below.' : 'Put your feet up.'}</p>
          )}
          <button type="button" className="btn-plain -ml-2 mt-1" aria-expanded={showHistory} onClick={() => setShowHistory(v => !v)}>
            {showHistory ? 'Hide what’s done' : doneToday ? `Show ${doneToday} done today` : 'Show what you’ve done'}
          </button>
          {showHistory && <History activePerson={activePerson} refresh={refresh} onUndone={load} addToast={addToast} />}
        </section>

        {powerups.length > 0 && (
          <section>
            <h2 className="text-xl font-bold">Your power-ups</h2>
            <ul>
              {powerups.map(p => (
                <Row key={p.id} icon={p.icon} title={p.name}
                     note={[p.description, p.uses_remaining > 1 && `${p.uses_remaining} uses`, p.expires_at && expiresIn(p.expires_at)].filter(Boolean).join(', ')}
                     action={<button type="button" aria-label={`Throw away ${p.name}`} onClick={() => discard(p)}
                                     className="btn-plain w-11 shrink-0 text-xl !text-gray-400">✕</button>} />
              ))}
            </ul>
          </section>
        )}

        {optional.length > 0 && (
          <section>
            <h2 className="text-xl font-bold">You could also</h2>
            <div className="mt-3 grid grid-cols-3 gap-x-2 gap-y-4 lg:grid-cols-[repeat(auto-fill,minmax(100px,1fr))]">
              {optional.map(c => (
                <button key={c.id} type="button" onClick={e => add(c, e)}
                        className="flex flex-col items-center gap-1 rounded-2xl px-1 py-2 text-center text-sm font-semibold leading-tight hover:bg-gray-800">
                  <Art icon={c.icon} size={60} />
                  <span className="break-words">{c.name}</span>
                  <span className={pickPowerup(powerups, c.difficulty) ? 'text-candle' : 'text-gray-400'}>{reward(c.xp_reward, c.difficulty)} XP</span>
                </button>
              ))}
            </div>
          </section>
        )}

        {upcoming.length > 0 && (
          <section>
            <h2 className="text-xl font-bold">Coming up</h2>
            <ul>{upcoming.map(ci => row(ci))}</ul>
          </section>
        )}
      </div>
      <div className="side space-y-8 px-4 pb-10 lg:px-0 lg:pb-0 lg:pt-7">
        <DailyQuests personId={activePerson} />
        <ChallengeBanner />
      </div>
    </div>
  );
}
