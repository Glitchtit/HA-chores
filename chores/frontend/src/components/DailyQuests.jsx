import { useCallback, useEffect, useState } from 'react';
import * as api from '../api';
import Art from './Art';

export default function DailyQuests({ personId }) {
  const [data, setData] = useState(null);

  const load = useCallback(() => {
    api.getDailyQuests(personId).then(setData).catch(() => {});
  }, [personId]);

  useEffect(() => {
    load();
    window.addEventListener('chore-completed', load);
    return () => window.removeEventListener('chore-completed', load);
  }, [load]);

  if (!data?.quests.length) return null;

  const allDone = data.quests.every(q => q.completed_at);
  const reward = `${data.bundle_xp ?? 0} XP and ${data.bundle_tokens ?? 0} coins`;

  return (
    <section>
      <h2 className="text-xl font-bold">Today’s quests</h2>
      <p className="text-sm text-gray-400">{allDone ? `All done. You got ${reward}.` : `Finish them all for ${reward}.`}</p>
      <ul className="mt-3 space-y-3.5">
        {data.quests.map(q => (
          <li key={q.id} className="grid grid-cols-[38px_1fr_auto] items-center gap-x-3 gap-y-1">
            <Art icon={q.icon || '🎯'} size={38} className="row-span-2" />
            <span className="font-semibold leading-tight">{q.label || q.quest_type}</span>
            <span className="text-sm text-gray-400">
              {q.completed_at ? `Done, ${q.coin_reward ?? 0} coins` : `${q.progress} of ${q.target}, ${q.coin_reward ?? 0} coins`}
            </span>
            <div className="bar col-span-2">
              <i style={{ width: `${q.target > 0 ? Math.min(100, (q.progress / q.target) * 100) : 0}%` }} />
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
