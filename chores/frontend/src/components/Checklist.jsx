import { useState, useEffect } from 'react';
import * as api from '../api';
import { nameOf } from '../utils/people';
import Art from './Art';

/* The smaller tasks of one open chore. Ticking never completes the chore; a
 * task somebody else ticked pays them their share when Done is pressed. */
export default function Checklist({ instance, activePerson, persons, addToast }) {
  const [tasks, setTasks] = useState(instance.subtasks || []);
  useEffect(() => { setTasks(instance.subtasks || []); }, [instance.subtasks]);

  if (tasks.length === 0) return null;

  const mark = (name, done) =>
    setTasks(ts => ts.map(t => (t.name === name ? { ...t, done, done_by: done ? activePerson : null } : t)));

  const toggle = async (name, done) => {
    const before = tasks.find(t => t.name === name);
    mark(name, done);
    try {
      await api.setSubtask(instance.id, name, done, activePerson);
    } catch (e) {
      setTasks(ts => ts.map(t => (t.name === name ? before : t)));
      addToast(e?.response?.data?.detail || 'Could not save the task', 'error');
    }
  };

  return (
    <fieldset className="min-w-0 pb-2 pl-[58px]">
      <legend className="sr-only">Smaller tasks of {instance.chore_name}</legend>
      {tasks.map(t => {
        const who = t.done ? t.done_by : t.person;
        return (
          <label key={t.name} className="flex min-h-[44px] cursor-pointer items-center gap-3">
            <input type="checkbox" checked={t.done} onChange={e => toggle(t.name, e.target.checked)} className="peer sr-only" />
            <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-md peer-focus-visible:outline
                              peer-focus-visible:outline-[3px] peer-focus-visible:outline-candle ${t.done ? '' : 'border-2 border-gray-500'}`}>
              {t.done && <Art name="check" size={24} />}
            </span>
            <span className={`min-w-0 flex-1 break-words ${t.done ? 'text-gray-400' : ''}`}>{t.name}</span>
            {who && <span className="shrink-0 text-sm text-gray-400">{nameOf(persons, who)}</span>}
          </label>
        );
      })}
    </fieldset>
  );
}
