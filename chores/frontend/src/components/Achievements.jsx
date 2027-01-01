import { useState, useEffect } from 'react';
import * as api from '../api';
import { formatDate } from '../utils/date';
import Art from './Art';
import Dialog from './Dialog';

export default function Achievements({ activePerson, persons }) {
  const [badges, setBadges] = useState(null);
  const [who, setWho] = useState(activePerson || persons[0]?.entity_id);
  const [open, setOpen] = useState(null);

  useEffect(() => {
    if (!who) { setBadges([]); return; }
    setBadges(null);
    api.getPersonBadges(who).then(setBadges).catch(() => setBadges([]));
  }, [who]);

  const earned = (badges || []).filter(b => b.earned);
  const locked = (badges || []).filter(b => !b.earned && !b.badge.hidden);
  const hidden = (badges || []).filter(b => !b.earned && b.badge.hidden);

  const grid = (list, look = '') => (
    <div className="mt-3 grid grid-cols-3 gap-x-2 gap-y-4 sm:grid-cols-5">
      {list.map(b => (
        <button key={b.badge.id} type="button" onClick={() => setOpen(b)}
                className="flex flex-col items-center gap-1.5 rounded-2xl px-1 py-2 text-center text-sm font-semibold leading-tight hover:bg-gray-800">
          <Art icon={b.badge.icon} size={64} className={look} />
          <span className={look ? 'text-gray-400' : ''}>{b.badge.name}</span>
        </button>
      ))}
    </div>
  );

  return (
    <div className="space-y-8">
      {persons.length > 1 && (
        <label className="block">
          <span className="label">Whose badges</span>
          <select className="field" value={who || ''} onChange={e => setWho(e.target.value)}>
            {persons.map(p => <option key={p.entity_id} value={p.entity_id}>{p.name}</option>)}
          </select>
        </label>
      )}
      {!badges ? <p className="text-gray-400">Loading…</p> : badges.length > 0 && (
        <>
          <section>
            <h2 className="text-xl font-bold">{earned.length} of {badges.length} earned</h2>
            <div className="bar mt-2"><i style={{ width: `${(earned.length / badges.length) * 100}%` }} /></div>
            {earned.length > 0 && grid(earned)}
          </section>
          {locked.length > 0 && (
            <section><h2 className="text-xl font-bold">Still to earn</h2>{grid(locked, 'opacity-40 grayscale')}</section>
          )}
          {hidden.length > 0 && (
            <section className="flex items-center gap-3">
              <Art name="orb" size={64} />
              <div>
                <h2 className="text-xl font-bold">{hidden.length} secret {hidden.length === 1 ? 'badge' : 'badges'} left</h2>
                <p className="text-gray-400">You find out what they are when you get them.</p>
              </div>
            </section>
          )}
        </>
      )}
      {open && (
        <Dialog title={open.badge.name} onClose={() => setOpen(null)}>
          <div className="flex items-center gap-4">
            <Art icon={open.badge.icon} size={96} className={open.earned ? '' : 'opacity-40 grayscale'} />
            <p className="text-lg text-gray-300">
              {open.badge.description}
              <span className="mt-1 block text-base text-gray-400">
                {open.earned ? `Earned ${formatDate(open.earned_at)}${open.badge.hidden ? ', a secret badge' : ''}` : 'Not earned yet'}
              </span>
            </p>
          </div>
        </Dialog>
      )}
    </div>
  );
}
