import { useCallback, useEffect, useState } from 'react';
import * as api from '../api';
import { daysLeft } from '../utils/date';
import Art from './Art';

/* This week's goal for the whole household. */
export default function ChallengeBanner() {
  const [challenge, setChallenge] = useState(null);

  const load = useCallback(() => {
    api.getActiveChallenge().then(setChallenge).catch(() => {});
  }, []);

  useEffect(() => {
    load();
    window.addEventListener('chore-completed', load);
    return () => window.removeEventListener('chore-completed', load);
  }, [load]);

  if (!challenge) return null;

  const { progress, goal_value: goal } = challenge;
  const done = challenge.status === 'completed';

  return (
    <section className="flex items-center gap-3">
      <Art name="chest" size={64} />
      <div className="min-w-0 flex-1">
        <h2 className="text-xl font-bold leading-tight">{challenge.name}</h2>
        <p className="text-sm text-gray-400">
          {done
            ? `Done with ${progress} of ${goal}. Everyone got ${challenge.reward_tokens ?? 30} coins and ${challenge.reward_multiplier}× XP for ${challenge.reward_hours} hours.`
            : `${challenge.description ? `${challenge.description.replace(/\.$/, '')}. ` : ''}${progress} of ${goal}, ${daysLeft(challenge.period_end.slice(0, 10)).toLowerCase()}.`}
        </p>
        <div className="bar mt-2"><i style={{ width: `${goal > 0 ? Math.min(100, (progress / goal) * 100) : 0}%` }} /></div>
      </div>
    </section>
  );
}
