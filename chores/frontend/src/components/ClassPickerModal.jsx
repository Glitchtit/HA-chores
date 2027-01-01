import { useEffect, useState } from 'react';
import * as api from '../api';
import Art from './Art';
import Dialog from './Dialog';

export default function ClassPickerModal({ personId, onDone }) {
  const [catalog, setCatalog] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [chosen, setChosen] = useState(null);

  useEffect(() => {
    api.getClassCatalog()
      .then(setCatalog)
      .catch(() => setError('Could not load the classes'));
  }, []);

  const handlePick = async (classId) => {
    if (!personId) {
      onDone?.();
      return;
    }
    setBusy(true);
    setError(null);
    setChosen(classId);
    try {
      await api.setPersonClass(personId, classId);
      // Hold the choice briefly so the user sees the highlight, then dismiss
      setTimeout(() => onDone?.(), 400);
    } catch (e) {
      setError(e?.response?.data?.detail || 'Could not set the class');
      setBusy(false);
      setChosen(null);
    }
  };

  return (
    <Dialog title="Pick a class" onClose={() => onDone?.()} wide>
      <p className="-mt-2 mb-4 text-gray-300">
        You reached level 5. A class gives a bonus in one kind of chore, and you can switch later for free.
      </p>
      {error && <p role="alert" className="mb-3 text-late">{error}</p>}
      {!catalog && !error && <p className="py-6 text-gray-400">Loading…</p>}
      <div className="grid gap-2 sm:grid-cols-2">
        {catalog?.classes.map(c => (
          <button key={c.id} type="button" onClick={() => handlePick(c.id)} disabled={busy}
                  className={`flex items-center gap-3 rounded-2xl p-3 text-left ${
                    chosen === c.id ? 'bg-candle text-ember-ink' : 'bg-gray-700 hover:bg-gray-600 disabled:opacity-50'}`}>
            <Art icon={c.icon} />
            <span>
              <span className="block text-[17px] font-bold">{c.name}</span>
              <span className={`block text-sm ${chosen === c.id ? '' : 'text-gray-300'}`}>{c.description}</span>
            </span>
          </button>
        ))}
      </div>
      <button type="button" className="btn-plain mt-3 w-full" onClick={() => onDone?.()} disabled={busy}>Decide later</button>
    </Dialog>
  );
}
