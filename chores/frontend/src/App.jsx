import { useState, useEffect, useCallback, useRef } from 'react';
import * as api from './api';
import Today from './components/Today';
import HouseholdOverview from './components/HouseholdOverview';
import ChoreList from './components/ChoreList';
import Pet from './components/Pet';
import Scores from './components/Scores';
import Settings from './components/Settings';
import Art from './components/Art';
import { ConfirmProvider } from './components/Dialog';
import PersonPickerModal from './components/PersonPickerModal';
import { GameEffectsProvider, useGameEffects } from './components/effects/GameEffects';
import WhatsNewModal from './components/WhatsNewModal';

const TABS = [
  { id: 'today',    art: 'home',   label: 'Today' },
  { id: 'chores',   art: 'list',   label: 'Chores' },
  { id: 'pets',     art: 'axo',    label: 'Pets' },
  { id: 'scores',   art: 'trophy', label: 'Scores' },
  { id: 'settings', art: 'gear',   label: 'Settings' },
];

function Toasts({ toasts, onDismiss }) {
  const ref = useRef(null);
  // Shown again for each new toast, so it lies over a dialog that opened in between
  useEffect(() => {
    const el = ref.current;
    if (!toasts.length || !el.showPopover) return;
    if (el.matches(':popover-open')) el.hidePopover();
    el.showPopover();
  }, [toasts.length]);
  return (
    <div ref={ref} popover="manual" role="status"
         className={`fixed inset-auto bottom-24 left-1/2 z-50 m-0 w-max max-w-[92vw] -translate-x-1/2 space-y-2
                     border-0 bg-transparent p-0 text-gray-100 lg:bottom-6 ${toasts.length ? '' : 'pointer-events-none'}`}>
      {toasts.map(t => (
        <button key={t.id} type="button" onClick={() => onDismiss(t.id)}
                className={`mx-auto block rounded-xl px-4 py-3 text-left font-semibold ${
                  t.type === 'error' ? 'bg-[#d8432f] text-white' : 'bg-gray-100 text-ember-ink'}`}>
          {t.message}
        </button>
      ))}
    </div>
  );
}

function MonthEndChecker({ activePerson }) {
  const { triggerMonthEnd } = useGameEffects();

  useEffect(() => {
    if (!activePerson) return;
    api.getMonthEndCheck(activePerson).then(data => {
      if (data.pending) {
        triggerMonthEnd({
          ...data,
          onSeen: () => api.markMonthEndSeen(activePerson).catch(() => {}),
        });
      }
    }).catch(() => {});
  }, [activePerson]);  // eslint-disable-line react-hooks/exhaustive-deps

  return null;
}

function Splash({ art, children }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 px-6 text-center text-lg text-gray-300">
      <Art name={art} size={112} />
      <p>{children}</p>
    </div>
  );
}

export default function App() {
  const [tab, setTab] = useState('today');
  const [ready, setReady] = useState(false);
  const [checking, setChecking] = useState(true);
  const [persons, setPersons] = useState(null); // null until we know who is here
  const [activePerson, setActivePerson] = useState(null); // null is the shared household view
  const [picking, setPicking] = useState(false);
  const [toasts, setToasts] = useState([]);
  const toastId = useRef(0);

  const addToast = useCallback((message, type = 'info') => {
    const id = ++toastId.current;
    setToasts(prev => [...prev, { id, message, type }]);
    setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), 4000);
  }, []);

  const dismissToast = useCallback((id) => {
    setToasts(prev => prev.filter(t => t.id !== id));
  }, []);

  // Health check with retry
  useEffect(() => {
    let cancelled = false;
    let tries = 0;
    const check = async () => {
      while (!cancelled && tries < 60) {
        tries++;
        try {
          await api.getHealth();
          if (!cancelled) { setReady(true); setChecking(false); }
          return;
        } catch {
          await new Promise(r => setTimeout(r, Math.min(tries * 1000, 5000)));
        }
      }
      if (!cancelled) setChecking(false);
    };
    check();
    return () => { cancelled = true; };
  }, []);

  // Load persons once ready, then find out who this is. Nobody means a shared screen.
  useEffect(() => {
    if (!ready) return;
    (async () => {
      const [people, me] = await Promise.all([
        api.getPersons().catch(() => []),
        api.getMe().catch(() => null),
      ]);
      if (me && people.some(p => p.entity_id === me.entity_id)) setActivePerson(me.entity_id);
      setPersons(people);
    })();
  }, [ready]);

  const openTab = (id) => { setTab(id); window.scrollTo(0, 0); };

  if (!checking && !ready) return <Splash art="lock">Can’t reach the Chores add-on. Check that it is running, then reload.</Splash>;
  if (!persons) return <Splash art="home">Lighting the fire…</Splash>;

  const shared = { persons, activePerson, addToast };
  const switchPerson = () => setPicking(true);

  return (
    <ConfirmProvider>
      <GameEffectsProvider>
        <MonthEndChecker activePerson={activePerson} />
        <WhatsNewModal />
        <Toasts toasts={toasts} onDismiss={dismissToast} />

        <main className="min-h-screen pb-[calc(78px+env(safe-area-inset-bottom))] lg:pb-0 lg:pl-[92px]">
          {tab === 'today' && (activePerson
            ? <Today key={activePerson} {...shared} onSwitchPerson={switchPerson} />
            : <HouseholdOverview {...shared} onSelectPerson={setActivePerson} />)}
          {tab === 'chores' && <ChoreList {...shared} />}
          {tab === 'pets' && <Pet {...shared} />}
          {tab === 'scores' && <Scores {...shared} />}
          {tab === 'settings' && (
            <Settings {...shared} setActivePerson={setActivePerson}
                      onPersonsChange={() => api.getPersons().then(setPersons)} />
          )}
        </main>

        <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-5 bg-gray-800 px-1.5
                                          pb-[env(safe-area-inset-bottom)]
                                          lg:inset-y-0 lg:right-auto lg:flex lg:w-[92px] lg:flex-col lg:gap-1.5 lg:px-2 lg:py-5">
          {TABS.map(t => (
            <button key={t.id} type="button" onClick={() => openTab(t.id)}
                    aria-current={tab === t.id ? 'page' : undefined}
                    data-today-tab={t.id === 'today' || undefined}
                    className={`flex h-[78px] flex-col items-center justify-center gap-1 rounded-2xl text-xs lg:text-[13px] ${
                      tab === t.id ? 'font-bold text-candle lg:bg-gray-700' : 'text-gray-400 hover:text-gray-100'}`}>
              <Art name={t.art} size={34} />
              {t.label}
            </button>
          ))}
        </nav>

        {picking && (
          <PersonPickerModal
            title="Who is this?" persons={persons} current={activePerson}
            onSelect={id => { setActivePerson(id); setPicking(false); }}
            onHousehold={() => { setActivePerson(null); setPicking(false); }}
            onCancel={() => setPicking(false)}
          />
        )}
      </GameEffectsProvider>
    </ConfirmProvider>
  );
}
