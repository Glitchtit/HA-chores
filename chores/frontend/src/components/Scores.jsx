import { useState } from 'react';
import Achievements from './Achievements';
import Leaderboard from './Leaderboard';
import Stats from './Stats';

const VIEWS = { standings: 'Standings', calendar: 'Calendar', badges: 'Badges' };

export default function Scores({ persons, activePerson }) {
  const [view, setView] = useState('standings');
  return (
    <div className="page space-y-6">
      <div>
        <h1 className="text-3xl font-extrabold">{new Date().toLocaleDateString('en-GB', { month: 'long' })}</h1>
        <div className="seg mt-3">
          {Object.entries(VIEWS).map(([id, label]) => (
            <button key={id} type="button" aria-pressed={view === id} onClick={() => setView(id)}>{label}</button>
          ))}
        </div>
      </div>
      {view === 'standings' && <Leaderboard persons={persons} />}
      {view === 'calendar' && <Stats persons={persons} />}
      {view === 'badges' && <Achievements persons={persons} activePerson={activePerson} />}
    </div>
  );
}
