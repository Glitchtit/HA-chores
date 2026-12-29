import { useEffect, useState } from 'react';
import * as api from '../api';

// Where bubbles float in the jar, [x, y, radius]; a fuller jar looks the same
const FLOATING = [[8, 25, 2.5], [15, 22, 3], [9, 17, 2], [16, 14, 1.5], [12, 28, 1.5], [6.5, 20, 1.5], [12, 12, 2], [17.5, 27, 1.5]];

/* The jar on the bookcase, between the cactus and the yarn. */
export function JarOnShelf({ count, open, onClick }) {
  const label = `Bubble jar, ${count} ${count === 1 ? 'bubble' : 'bubbles'}`;
  return (
    // padded, so it is big enough for a finger
    <button type="button" onClick={onClick} aria-expanded={open} aria-label={label} title={label}
            className="absolute left-[43.4%] top-[40.5%] w-[11%] px-[2.75%] pt-[3%] -translate-x-1/2 -translate-y-full">
      <svg viewBox="0 0 24 34" aria-hidden className="w-full drop-shadow">
        <rect x="3" y="6" width="18" height="27" rx="4" fill="#bfdbfe" fillOpacity=".28" stroke="#e0f2fe" strokeWidth="1.2" />
        <rect x="5" y="1" width="14" height="5" rx="1" fill="#a16207" stroke="#451a03" />
        {FLOATING.slice(0, count).map(([x, y, r]) => (
          <circle key={`${x}-${y}`} cx={x} cy={y} r={r} fill="#fde68a" fillOpacity=".75" stroke="#fff" strokeWidth=".5" />
        ))}
      </svg>
    </button>
  );
}

/* What is in the jar: one bubble per caught day, newest first. */
export default function PetJar({ count, nameOf }) {
  const [bubbles, setBubbles] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.getBubbles().then(setBubbles).catch(() => setError('Could not open the jar.'));
  }, [count]);

  return (
    <section aria-label="Bubble jar" className="bg-gray-800 rounded-lg p-4 space-y-3">
      <h3 className="text-sm font-semibold text-gray-300">🫧 Bubble jar</h3>
      {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
      {bubbles?.length === 0 && (
        <p className="text-sm text-gray-500">
          Empty so far. Every few evenings a pet catches the day in a bubble that never pops.
        </p>
      )}
      {bubbles?.map((b, i) => (
        <details key={`${b.day}-${b.person_id}`} open={i === 0}>
          <summary className="text-sm text-gray-300 cursor-pointer">
            {new Date(`${b.day}T12:00`).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}
            <span className="text-gray-500"> · caught by {nameOf(b.person_id)}</span>
          </summary>
          <ul className="mt-2 space-y-2 text-sm text-gray-300">
            {b.moments.map((m, j) => (
              <li key={`m${j}`} className="flex gap-2">
                <span aria-hidden className="w-5 shrink-0 text-center">{m.emoji || '•'}</span>
                <span className="flex-1 min-w-0 break-words">{m.text}</span>
              </li>
            ))}
            {b.lines.map((l, j) => (
              <li key={`l${j}`} className="flex gap-2">
                <span aria-hidden className="w-5 shrink-0 text-center">💬</span>
                <span className="flex-1 min-w-0 break-words">
                  <span className="text-gray-500">{nameOf(l.person_id)}: </span>{l.text}
                </span>
              </li>
            ))}
          </ul>
        </details>
      ))}
    </section>
  );
}
