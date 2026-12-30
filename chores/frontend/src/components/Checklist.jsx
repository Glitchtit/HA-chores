import { useState, useEffect } from 'react';
import * as api from '../api';

/* The smaller tasks of one open chore. Ticking never completes the chore; a
 * task somebody else ticked pays them their share when Done is pressed. */
export default function Checklist({ instance, activePerson, persons, addToast }) {
  const [tasks, setTasks] = useState(instance.subtasks || []);
  useEffect(() => { setTasks(instance.subtasks || []); }, [instance.subtasks]);

  if (tasks.length === 0) return null;

  const mark = (name, done) =>
    setTasks(ts => ts.map(t => (t.name === name ? { ...t, done, done_by: done ? activePerson : null } : t)));
  const personName = (id) => persons.find(p => p.entity_id === id)?.name;

  const toggle = async (name, done) => {
    const before = tasks.find(t => t.name === name);
    mark(name, done);
    try {
      await api.setSubtask(instance.id, name, done, activePerson);
    } catch (e) {
      setTasks(ts => ts.map(t => (t.name === name ? before : t)));
      addToast(e?.response?.data?.detail || 'Failed to save the task', 'error');
    }
  };

  return (
    <fieldset className="basis-full mt-3 min-w-0">
      <legend className="text-xs text-gray-400">
        Smaller tasks · {tasks.filter(t => t.done).length}/{tasks.length}
      </legend>
      {tasks.map(t => (
        <label key={t.name} className="flex items-center gap-3 py-2 text-sm cursor-pointer">
          <input
            type="checkbox"
            checked={t.done}
            onChange={e => toggle(t.name, e.target.checked)}
            className="w-5 h-5 flex-shrink-0 accent-emerald-600"
          />
          <span className={`min-w-0 break-words ${t.done ? 'line-through text-gray-500' : ''}`}>{t.name}</span>
          <span className="ml-auto flex-shrink-0 text-xs text-gray-400">
            {personName(t.done ? t.done_by : t.person)}
          </span>
        </label>
      ))}
    </fieldset>
  );
}
