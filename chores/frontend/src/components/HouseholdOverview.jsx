import { useState, useEffect, useCallback } from 'react';
import * as api from '../api';
import { dueText, localISODate } from '../utils/date';
import { errorMessage } from '../utils/errors';
import { firstName, nameOf } from '../utils/people';
import BossScene, { useBoss } from './BossPanel';
import ChallengeBanner from './ChallengeBanner';
import { useGameEffects } from './effects/GameEffects';
import Face from './Face';
import PersonPickerModal from './PersonPickerModal';
import Pet from './Pet';
import Row from './Row';

/* Today on a screen everybody shares: who has what, and who did it. */
export default function HouseholdOverview({ persons, addToast, onSelectPerson }) {
  const [data, setData] = useState(null); // { people, chores, done }
  const [asking, setAsking] = useState(null); // { ci, from, action: 'claim'|'complete' }
  const { triggerEffects } = useGameEffects();
  const boss = useBoss();

  const load = useCallback(async () => {
    try {
      const [board, chores, done] = await Promise.all([
        api.getLeaderboard(),
        api.getTodayInstances(),
        api.getInstances({ status: 'completed', due_date: localISODate() }),
      ]);
      setData({ people: board.entries || [], chores, done: done.length });
    } catch {
      setData(d => d || { people: [], chores: [], done: 0 });
      addToast('Could not load the household', 'error');
    }
  }, [addToast]);

  useEffect(() => { load(); }, [load]);

  const answer = async (personId) => {
    const { ci, from, action } = asking;
    setAsking(null);
    try {
      if (action === 'claim') {
        await api.claimInstance(ci.id, personId);
        addToast(`${ci.chore_name} is ${nameOf(persons, personId)}’s`, 'success');
      } else {
        triggerEffects(await api.completeInstance(ci.id, personId, '', false, true), { icon: ci.chore_icon, from });
      }
      await load();
    } catch (e) {
      addToast(errorMessage(e, 'That did not work'), 'error');
    }
  };

  const hud = <p className="flex min-h-[44px] items-center text-lg font-bold">The whole household</p>;
  const scene = boss
    ? <BossScene boss={boss}>{hud}</BossScene>
    : <Pet sceneOnly activePerson={null} persons={persons}>{hud}</Pet>;

  if (!data) return <div className="scene-page">{scene}<div className="sheet min-h-[40vh] text-gray-400">Loading…</div></div>;

  const { people, chores, done } = data;
  const total = chores.length + done;
  const now = new Date().getHours() >= 17 ? 'Tonight' : 'Today';

  return (
    <div className="scene-page">
      {scene}
      <div className="sheet space-y-8">
        <section>
          <h1 className="text-[27px] font-extrabold leading-tight">Who are you?</h1>
          <div className="mt-3 grid grid-cols-2 gap-2">
            {people.map(p => {
              const open = chores.filter(ci => ci.assigned_to === p.entity_id).length;
              return (
                <button key={p.entity_id} type="button" onClick={() => onSelectPerson(p.entity_id)}
                        className="flex items-center gap-3 rounded-2xl bg-gray-800 p-3 text-left hover:bg-gray-700">
                  <Face person={p} persons={persons} />
                  <span className="min-w-0">
                    <span className="block truncate text-[17px] font-bold">{p.name}</span>
                    <span className="block text-sm text-gray-400">{open ? `${open} to do` : 'Nothing to do'}</span>
                    <span className="block text-sm text-gray-400">Level {p.level}{p.current_streak > 0 && `, ${p.current_streak} day streak`}</span>
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        <section>
          <h2 className="text-xl font-bold">{chores.length ? now : 'All done for today'}</h2>
          {total > 0 && (
            <>
              <p className="text-sm text-gray-400">{done} of {total} done</p>
              <div className="bar mt-2"><i style={{ width: `${(done / total) * 100}%` }} /></div>
            </>
          )}
          <ul className="mt-2">
            {chores.map(ci => {
              const late = ci.status === 'overdue';
              const claimFirst = !ci.assigned_to && ci.chore_assignment_mode === 'claim';
              const who = ci.assigned_to ? firstName(nameOf(persons, ci.assigned_to)) : 'Up for grabs';
              const ask = (e) => setAsking({ ci, from: e.currentTarget, action: claimFirst ? 'claim' : 'complete' });
              return (
                <Row key={ci.id} icon={ci.chore_icon} title={ci.chore_name} late={late}
                     note={`${who}, ${dueText(ci.due_date, undefined, now).toLowerCase()}`}
                     action={<button type="button" onClick={ask} className={`${claimFirst ? 'btn-quiet' : 'btn-main'} min-w-[96px] shrink-0`}>
                       {claimFirst ? 'Claim' : `Done +${ci.chore_xp_reward ?? 0}`}</button>} />
              );
            })}
          </ul>
        </section>
      </div>
      <div className="side px-4 pb-10 lg:px-6 lg:pt-7 [&>section]:max-w-2xl"><ChallengeBanner /></div>

      {asking && (
        <PersonPickerModal
          title={asking.action === 'claim' ? 'Who takes it?' : 'Who did it?'}
          persons={persons} onSelect={answer} onCancel={() => setAsking(null)}
        />
      )}
    </div>
  );
}
