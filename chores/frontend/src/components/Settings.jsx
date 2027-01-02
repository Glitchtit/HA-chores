import { useState, useCallback, useEffect, useRef } from 'react';
import * as api from '../api';
import Art from './Art';
import { useConfirm } from './Dialog';
import Face from './Face';

import orangeIdle from '../assets/pets/orange_black/idle.png';
import blueIdle   from '../assets/pets/blue_black/idle.png';

const PET_DESIGNS = ['orange_black', 'blue_black'];
const PET_DESIGN_LABEL = { orange_black: 'Orange', blue_black: 'Blue' };
const PET_DESIGN_SPRITE = { orange_black: orangeIdle, blue_black: blueIdle };

const HOURS = Array.from({ length: 24 }, (_, i) => ({
  value: i,
  label: `${String(i).padStart(2, '0')}:00`,
}));

const WEEKDAYS = [
  { value: 0, label: 'Monday' },
  { value: 1, label: 'Tuesday' },
  { value: 2, label: 'Wednesday' },
  { value: 3, label: 'Thursday' },
  { value: 4, label: 'Friday' },
  { value: 5, label: 'Saturday' },
  { value: 6, label: 'Sunday' },
];

const NOTIF_DEFAULTS = {
  notif_assigned: { enabled: true },
  notif_overdue:  { enabled: true },
  notif_badge:    { enabled: true },
  notif_levelup:  { enabled: true },
  notif_pet:      { enabled: true },
  notif_boss:     { enabled: true },
  notif_reminder: { enabled: true, when: 'day_of', hour: 8 },
  notif_streak:   { enabled: true, hour: 18 },
  notif_weekly:   { enabled: true, weekday: 0, hour: 9 },
};

/* One switch, with whatever goes with it when it is on. */
function SwitchRow({ art, label, note, cfg, onChange, children }) {
  const on = cfg?.enabled ?? true;
  return (
    <li className="border-b border-gray-700 py-3">
      <label className="flex cursor-pointer items-center gap-3">
        <Art name={art} size={38} />
        <span className="min-w-0 flex-1">
          <span className="block font-semibold">{label}</span>
          {note && <span className="block text-sm text-gray-400">{note}</span>}
        </span>
        <input type="checkbox" role="switch" checked={on} onChange={e => onChange({ ...cfg, enabled: e.target.checked })} className="peer sr-only" />
        <span aria-hidden className={`relative h-8 w-14 shrink-0 rounded-lg transition-colors peer-focus-visible:outline
                                      peer-focus-visible:outline-[3px] peer-focus-visible:outline-candle ${on ? 'bg-candle' : 'bg-gray-700'}`}>
          <span className={`absolute left-1 top-1 h-6 w-6 rounded-md transition-transform ${on ? 'translate-x-6 bg-ember-ink' : 'bg-gray-400'}`} />
        </span>
      </label>
      {on && children && <div className="mt-2 flex flex-wrap items-center gap-2 pl-[50px] text-gray-300">{children}</div>}
    </li>
  );
}

const Pick = ({ label, value, options, onChange }) => (
  <select aria-label={label} className="field !w-auto" value={value} onChange={e => onChange(e.target.value)}>
    {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
  </select>
);

const Section = ({ title, note, children }) => (
  <section>
    <h2 className="text-xl font-bold">{title}</h2>
    {note && <p className="mb-2 text-gray-400">{note}</p>}
    {children}
  </section>
);

export default function Settings({ persons, activePerson, setActivePerson, addToast, onPersonsChange }) {
  const [syncing, setSyncing] = useState(false);
  const [testingNotify, setTestingNotify] = useState(false);
  const [notifCfg, setNotifCfg] = useState(NOTIF_DEFAULTS);
  const confirm = useConfirm();
  const saveTimers = useRef({});

  // Cross-app integration: chore-id pickers
  const [allChores, setAllChores] = useState([]);
  const [shoppingChoreId, setShoppingChoreId] = useState('');
  const [scanChoreId, setScanChoreId] = useState('');

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [chores, shopCfg, scanCfg] = await Promise.all([
          api.getChores(true),
          api.getConfigValue('shopping_chore_id').catch(() => ({ value: null })),
          api.getConfigValue('scan_chore_id').catch(() => ({ value: null })),
        ]);
        if (cancelled) return;
        setAllChores(chores);
        setShoppingChoreId(shopCfg?.value ?? '');
        setScanChoreId(scanCfg?.value ?? '');
      } catch (err) {
        console.warn('Failed to load chores/config:', err);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  const persistChoreId = async (key, value) => {
    await api.setConfigValue(key, String(value || ''));
  };

  // Pet state
  const [petData, setPetData] = useState(null); // { pet_design, pet_name, ... }
  const [petName, setPetName] = useState('');
  const petNameTimer = useRef(null);

  // Load notification config for the active person whenever they change
  useEffect(() => {
    if (!activePerson) { setNotifCfg(NOTIF_DEFAULTS); return; }
    api.getConfig().then(rows => {
      const loaded = { ...NOTIF_DEFAULTS };
      for (const row of rows) {
        // Keys are stored as "{cfgKey}:{person_entity_id}"
        const suffix = `:${activePerson}`;
        if (row.key.endsWith(suffix)) {
          const baseKey = row.key.slice(0, -suffix.length);
          if (baseKey in NOTIF_DEFAULTS) {
            try { loaded[baseKey] = { ...NOTIF_DEFAULTS[baseKey], ...JSON.parse(row.value) }; }
            catch { /* use default */ }
          }
        }
      }
      setNotifCfg(loaded);
    }).catch(() => {});
  }, [activePerson]);

  // Load pet data for active person
  useEffect(() => {
    if (!activePerson) { setPetData(null); setPetName(''); return; }
    api.getHouseholdPets().then(data => {
      const pet = data.pets?.find(p => p.person_id === activePerson);
      if (pet) { setPetData(pet); setPetName(pet.pet_name ?? ''); }
    }).catch(() => {});
  }, [activePerson]);

  // Debounced auto-save — key is scoped to the active person
  const updateNotifCfg = useCallback((key, value) => {
    if (!activePerson) return;
    setNotifCfg(prev => ({ ...prev, [key]: value }));
    const scopedKey = `${key}:${activePerson}`;
    clearTimeout(saveTimers.current[scopedKey]);
    saveTimers.current[scopedKey] = setTimeout(async () => {
      try {
        await api.setConfigValue(scopedKey, JSON.stringify(value));
      } catch {
        addToast('Could not save it', 'error');
      }
    }, 600);
  }, [activePerson, addToast]);

  const handlePickDesign = useCallback(async (design) => {
    if (!activePerson) return;
    setPetData(prev => prev ? { ...prev, pet_design: design } : prev);
    try {
      await api.setPetDesign(activePerson, design);
      onPersonsChange?.(); // a person has the colour of their pet
    } catch {
      addToast('Could not save the pet', 'error');
    }
  }, [activePerson, addToast, onPersonsChange]);

  const handlePetNameChange = useCallback((val) => {
    setPetName(val);
    clearTimeout(petNameTimer.current);
    petNameTimer.current = setTimeout(async () => {
      if (!activePerson) return;
      try {
        await api.setPetName(activePerson, val);
      } catch {
        addToast('Could not save the name', 'error');
      }
    }, 600);
  }, [activePerson, addToast]);

  const handleSyncPersons = useCallback(async () => {
    setSyncing(true);
    try {
      const synced = await api.syncPersons();
      addToast(`${synced.length} people synced`, 'success');
      onPersonsChange?.();
    } catch {
      addToast('Could not sync the people', 'error');
    }
    setSyncing(false);
  }, [addToast, onPersonsChange]);

  const handleTestNotification = useCallback(async () => {
    if (!activePerson) return;
    setTestingNotify(true);
    try {
      await api.testNotification(activePerson);
      addToast('Test sent', 'success');
    } catch {
      addToast('No phone found for this person', 'error');
    }
    setTestingNotify(false);
  }, [activePerson, addToast]);

  const reset = async (person) => {
    const yes = await confirm({
      title: `Start ${person.name} over?`,
      text: 'Their XP, level, streak, badges, coins, shop items, power-ups and finished chores all go. This can’t be undone.',
      action: 'Start over', danger: true,
    });
    if (!yes) return;
    try {
      await api.resetPersonProgress(person.entity_id);
      addToast(`${person.name} starts from level 1`, 'success');
      onPersonsChange?.();
    } catch {
      addToast('Could not reset the progress', 'error');
    }
  };

  const notif = (key) => ({ cfg: notifCfg[key], onChange: v => updateNotifCfg(key, v) });
  const set = (key, field) => v => updateNotifCfg(key, { ...notifCfg[key], [field]: field === 'when' ? v : Number(v) });
  const me = persons.find(p => p.entity_id === activePerson);
  const chorePick = (label, key, value, setValue) => (
    <label className="mt-3 block">
      <span className="label">{label}</span>
      <select className="field" value={value}
              onChange={async (e) => {
                setValue(e.target.value);
                try { await persistChoreId(key, e.target.value); } catch { addToast('Could not save it', 'error'); }
              }}>
        <option value="">None</option>
        {allChores.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select>
    </label>
  );

  return (
    <div className="page space-y-9">
      <h1 className="text-3xl font-extrabold">Settings</h1>

      <Section title="Who is using this?" note="Today and the pets follow this person.">
        <div className="grid gap-2 sm:grid-cols-2">
          {persons.map(p => (
            <button key={p.entity_id} type="button" aria-pressed={p.entity_id === activePerson} onClick={() => setActivePerson(p.entity_id)}
                    className={`flex items-center gap-3 rounded-2xl p-3 text-left ${
                      p.entity_id === activePerson ? 'bg-candle text-ember-ink' : 'bg-gray-800 hover:bg-gray-700'}`}>
              <Face person={p} persons={persons} />
              <span className="min-w-0">
                <span className="block truncate text-[17px] font-bold">{p.name}</span>
                <span className={`block text-sm ${p.entity_id === activePerson ? '' : 'text-gray-400'}`}>Level {p.level}, {p.xp_total} XP</span>
              </span>
            </button>
          ))}
        </div>
        {activePerson && (
          <button type="button" className="btn-plain -ml-2 mt-2" onClick={() => setActivePerson(null)}>This is a shared screen</button>
        )}
      </Section>

      {me ? (
        <>
          <Section title={`${me.name}’s pet`}>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {PET_DESIGNS.map(d => (
                <button key={d} type="button" aria-pressed={d === petData?.pet_design} onClick={() => handlePickDesign(d)}
                        className={`flex flex-col items-center gap-1 rounded-2xl py-4 font-semibold ${
                          d === petData?.pet_design ? 'bg-candle text-ember-ink' : 'bg-gray-800 hover:bg-gray-700'}`}>
                  <img src={PET_DESIGN_SPRITE[d]} alt="" width={104} height={104} className="pixelated h-[104px] w-[104px] object-contain" />
                  {PET_DESIGN_LABEL[d]}
                </button>
              ))}
            </div>
            <label className="mt-3 block">
              <span className="label">Name</span>
              <input type="text" value={petName} onChange={e => handlePetNameChange(e.target.value)} placeholder={me.name} maxLength={40} className="field" />
            </label>
          </Section>

          <Section title="Notifications" note={`What ${me.name} hears about. Saved as you go.`}>
            <ul>
              <SwitchRow art="list" label="New chore" note="When one is assigned to you" {...notif('notif_assigned')} />
              <SwitchRow art="clock" label="Overdue chore" note="When one passes its day" {...notif('notif_overdue')} />
              <SwitchRow art="medal" label="New badge" {...notif('notif_badge')} />
              <SwitchRow art="coin" label="New level" {...notif('notif_levelup')} />
              <SwitchRow art="axo" label="Your pet" note="When it has something to say, at most once a day" {...notif('notif_pet')} />
              <SwitchRow art="monster" label="A boss moves in" note="When chores have been left too long" {...notif('notif_boss')} />
              <SwitchRow art="bell" label="Chore reminder" {...notif('notif_reminder')}>
                <Pick label="Which day" value={notifCfg.notif_reminder.when} onChange={set('notif_reminder', 'when')}
                      options={[{ value: 'day_of', label: 'The same day' }, { value: 'day_before', label: 'The day before' }]} />
                at <Pick label="Time" value={notifCfg.notif_reminder.hour} options={HOURS} onChange={set('notif_reminder', 'hour')} />
              </SwitchRow>
              <SwitchRow art="flame" label="Streak about to end" {...notif('notif_streak')}>
                at <Pick label="Time" value={notifCfg.notif_streak.hour} options={HOURS} onChange={set('notif_streak', 'hour')} />
              </SwitchRow>
              <SwitchRow art="stats" label="The week in numbers" {...notif('notif_weekly')}>
                <Pick label="Weekday" value={notifCfg.notif_weekly.weekday} options={WEEKDAYS} onChange={set('notif_weekly', 'weekday')} />
                at <Pick label="Time" value={notifCfg.notif_weekly.hour} options={HOURS} onChange={set('notif_weekly', 'hour')} />
              </SwitchRow>
            </ul>
            <button type="button" className="btn-quiet mt-4" onClick={handleTestNotification} disabled={testingNotify}>
              {testingNotify ? 'Sending…' : 'Send a test'}
            </button>
          </Section>
        </>
      ) : <p className="text-gray-400">Pick a person to set up their pet and notifications.</p>}

      <Section title="Shopping" note="The chore you get credit for when a shopping trip is finished in the Stock app.">
        {chorePick('When the shopping is done', 'shopping_chore_id', shoppingChoreId, setShoppingChoreId)}
        {chorePick('When it is scanned and unpacked', 'scan_chore_id', scanChoreId, setScanChoreId)}
      </Section>

      <Section title="Household" note="People come from Home Assistant.">
        <button type="button" className="btn-quiet mt-1" onClick={handleSyncPersons} disabled={syncing}>
          {syncing ? 'Syncing…' : 'Sync people'}
        </button>
        <ul className="mt-3">
          {persons.map(p => (
            <li key={p.entity_id} className="flex min-h-[60px] items-center gap-3 border-b border-gray-700 py-2">
              <Face person={p} persons={persons} size={36} />
              <span className="min-w-0 flex-1 truncate font-semibold">{p.name}</span>
              <button type="button" className="btn-plain !text-late" onClick={() => reset(p)}>Start over</button>
            </li>
          ))}
        </ul>
      </Section>
    </div>
  );
}
