import { useState, useEffect } from 'react';
import * as api from '../api';
import { localISODate } from '../utils/date';
import { colorOf, firstName, nameOf } from '../utils/people';
import Art from './Art';
import Dialog from './Dialog';
import Face from './Face';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const pad = (n) => String(n).padStart(2, '0');

function MonthCalendar({ persons }) {
  const now = new Date();
  const [shown, setShown] = useState(new Date(now.getFullYear(), now.getMonth(), 1));
  const [days, setDays] = useState(null);
  const [openDay, setOpenDay] = useState(null);
  const year = shown.getFullYear();
  const month = shown.getMonth() + 1;

  useEffect(() => {
    let cancelled = false;
    setDays(null);
    api.getStatsCalendar(year, month)
      .then(d => { if (!cancelled) setDays(d.days || {}); })
      .catch(() => { if (!cancelled) setDays({}); });
    return () => { cancelled = true; };
  }, [year, month]);

  // Monday first: getDay() has Sunday = 0
  const blanks = (shown.getDay() + 6) % 7;
  const count = new Date(year, month, 0).getDate();
  const total = Object.values(days || {}).reduce((sum, list) => sum + list.length, 0);
  const move = (by) => setShown(new Date(year, month - 1 + by, 1));

  return (
    <section>
      <div className="flex items-center justify-between">
        <button type="button" aria-label="Month before" className="btn-quiet w-11 px-0 text-xl" onClick={() => move(-1)}>‹</button>
        <div className="text-center">
          <h2 className="text-xl font-bold">{shown.toLocaleDateString('en-GB', { month: 'long', year: 'numeric' })}</h2>
          <p className="text-sm text-gray-400">{days ? `${total} ${total === 1 ? 'chore' : 'chores'} done` : 'Loading…'}</p>
        </div>
        <button type="button" aria-label="Month after" className="btn-quiet w-11 px-0 text-xl" onClick={() => move(1)}>›</button>
      </div>
      <div className="mt-4 grid grid-cols-7 gap-1.5">
        {WEEKDAYS.map(d => <div key={d} className="text-center text-sm text-gray-400">{d}</div>)}
        {Array.from({ length: blanks }, (_, i) => <div key={`b${i}`} />)}
        {Array.from({ length: count }, (_, i) => {
          const key = `${year}-${pad(month)}-${pad(i + 1)}`;
          const done = days?.[key] || [];
          const today = key === localISODate();
          return (
            <button key={key} type="button" disabled={!done.length} onClick={() => setOpenDay(key)}
                    aria-label={`${i + 1}, ${done.length} done`}
                    className={`flex min-h-[60px] flex-col rounded-lg p-1.5 text-left ${done.length ? 'bg-gray-800 hover:bg-gray-700' : 'bg-gray-800/40'}
                                ${today ? 'ring-2 ring-candle' : ''}`}>
              <span className={`text-sm leading-none ${today ? 'font-bold text-candle' : 'text-gray-400'}`}>{i + 1}</span>
              <span className="mt-1.5 flex flex-wrap gap-[3px]">
                {done.slice(0, 9).map((e, j) => <i key={j} className="h-2 w-2 rounded-sm sm:h-3 sm:w-3" style={{ background: colorOf(persons, e.completed_by) }} />)}
              </span>
            </button>
          );
        })}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-gray-300">
        {persons.map(p => (
          <li key={p.entity_id} className="flex items-center gap-1.5">
            <i className="h-3 w-3 rounded-sm" style={{ background: colorOf(persons, p.entity_id) }} />{firstName(p.name)}
          </li>
        ))}
      </ul>
      {openDay && (
        <Dialog title={new Date(`${openDay}T12:00`).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}
                onClose={() => setOpenDay(null)}>
          <ul>
            {(days?.[openDay] || []).map((e, i) => (
              <li key={i} className="flex min-h-[52px] items-center gap-3 border-b border-gray-700 py-1.5 last:border-0">
                <Art icon={e.chore_icon} size={36} />
                <span className="min-w-0 flex-1 font-semibold">{e.chore_name}</span>
                <span className="text-right text-sm text-gray-400">
                  <span className="block text-gray-200">{firstName(nameOf(persons, e.completed_by))}</span>{(e.completed_at || '').slice(11, 16)}
                </span>
              </li>
            ))}
          </ul>
        </Dialog>
      )}
    </section>
  );
}

/* Who does what: how many times each person did each chore. */
function WhoDoesWhat({ persons, chores }) {
  if (!chores.length) return null;
  const total = (id) => chores.reduce((n, c) => n + (c.counts[id] || 0), 0);
  return (
    <section>
      <h2 className="text-xl font-bold">Who does what</h2>
      <div className="-mx-4 mt-3 overflow-x-auto px-4">
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th className="sticky left-0 z-10 bg-gray-900"><span className="sr-only">Chore</span></th>
              {persons.map(p => (
                <th key={p.entity_id} className="min-w-[64px] px-2 pb-2 align-bottom text-sm font-semibold">
                  <span className="flex flex-col items-center gap-1"><Face person={p} persons={persons} size={36} />{firstName(p.name)}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {chores.map(c => {
              const most = Math.max(0, ...persons.map(p => c.counts[p.entity_id] || 0));
              return (
                <tr key={c.id} className="border-t border-gray-700">
                  <th scope="row" className="sticky left-0 z-10 bg-gray-900 py-2 pr-2 text-left font-semibold">
                    <span className="flex items-center gap-2.5">
                      <Art icon={c.icon} size={32} />
                      <span className={`leading-tight ${c.active ? '' : 'text-gray-400'}`}>{c.name}{!c.active && ' (paused)'}</span>
                    </span>
                  </th>
                  {persons.map(p => {
                    const n = c.counts[p.entity_id] || 0;
                    const leads = n > 0 && n === most;
                    return (
                      <td key={p.entity_id} className="px-2 text-center text-lg">
                        <span className={leads ? 'inline-block min-w-[36px] rounded-lg px-2 font-bold text-ember-ink' : n ? '' : 'text-gray-600'}
                              style={leads ? { background: colorOf(persons, p.entity_id) } : undefined}>{n}</span>
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
          <tfoot>
            <tr className="border-t-2 border-gray-600 font-bold">
              <th scope="row" className="sticky left-0 z-10 bg-gray-900 py-3 text-left">All chores</th>
              {persons.map(p => <td key={p.entity_id} className="px-2 text-center text-lg">{total(p.entity_id)}</td>)}
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  );
}

export default function Stats({ persons }) {
  const [chores, setChores] = useState([]);
  useEffect(() => { api.getStatsMatrix().then(m => setChores(m.chores || [])).catch(() => {}); }, []);
  return (
    <div className="space-y-8">
      <MonthCalendar persons={persons} />
      <WhoDoesWhat persons={persons} chores={chores} />
    </div>
  );
}
