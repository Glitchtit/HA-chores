import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import * as api from '../api';
import { artFor, CHORE_ICONS } from '../utils/art';
import { localISODate } from '../utils/date';
import { recurrenceOptions } from '../utils/recurrence';
import { errorMessage } from '../utils/errors';
import Art from './Art';
import Dialog, { useConfirm } from './Dialog';
import { useGameEffects } from './effects/GameEffects';
import PersonPickerModal from './PersonPickerModal';
import Row from './Row';

const DIFFICULTY_XP = { easy: 5, medium: 10, hard: 20 };
const CATEGORY_META = {
  dishes:   { label: 'Dishes',   art: 'dishes' },
  laundry:  { label: 'Laundry',  art: 'laundry' },
  cleaning: { label: 'Cleaning', art: 'broom' },
  trash:    { label: 'Trash',    art: 'trash' },
  cooking:  { label: 'Cooking',  art: 'pot' },
  upkeep:   { label: 'Upkeep',   art: 'wrench' },
  other:    { label: 'Other',    art: 'box' },
};
const MODE_NOTE = { rotation: 'takes turns', claim: 'up for grabs' };

const CATEGORY_ORDER = ['dishes', 'laundry', 'cleaning', 'trash', 'cooking', 'upkeep', 'other'];

export default function ChoreList({ persons, activePerson, addToast }) {
  const confirm = useConfirm();
  const { triggerEffects } = useGameEffects();
  const [category, setCategory] = useState('all');
  const [openId, setOpenId] = useState(null);
  const [askWho, setAskWho] = useState(null); // { chore, from }: done on a shared screen
  const [loaded, setLoaded] = useState(false);
  const [chores, setChores] = useState([]);
  const [showForm, setShowForm] = useState(false);
  const [editId, setEditId] = useState(null);
  const [form, setForm] = useState({
    name: '', description: '', icon: '🧹', xp_reward: 10,
    difficulty: 'medium', category: 'other', recurrence: '', estimated_minutes: '',
    assignment_mode: 'manual', rotation_order: [],
    followup_chore_id: '', subtasks: [],
  });
  const [assignChore, setAssignChore] = useState(null); // chore being assigned
  const [assignForm, setAssignForm] = useState({ person_id: '', due_date: '' });
  // True once the user has manually edited XP, so a later difficulty change
  // won't clobber their custom value (applies to both create and edit).
  const [xpTouched, setXpTouched] = useState(false);
  const [saving, setSaving] = useState(false);
  // Real double-tap guard: state updates are not synchronous, so the ref is
  // what handleSubmit actually checks; the state only drives disabled styling.
  const savingRef = useRef(false);

  const choreMap = useMemo(() => Object.fromEntries(chores.map(c => [c.id, c])), [chores]);
  const followupIds = useMemo(() => new Set(chores.map(c => c.followup_chore_id).filter(Boolean)), [chores]);
  const groupedChores = useMemo(() => {
    const groups = {};
    for (const cat of CATEGORY_ORDER) {
      groups[cat] = chores
        .filter(c => !followupIds.has(c.id) && (c.category || 'other') === cat)
        .sort((a, b) => a.xp_reward - b.xp_reward);
    }
    return groups;
  }, [chores, followupIds]);

  const load = useCallback(async () => {
    try {
      setChores(await api.getChores(false));
    } catch { addToast('Could not load the chores', 'error'); }
    setLoaded(true);
  }, [addToast]);

  useEffect(() => { load(); }, [load]);

  const resetForm = () => {
    setForm({
      name: '', description: '', icon: '🧹', xp_reward: 10,
      difficulty: 'medium', category: 'other', recurrence: '', estimated_minutes: '',
      assignment_mode: 'manual', rotation_order: [],
      followup_chore_id: '', subtasks: [],
    });
    setEditId(null);
    setShowForm(false);
    setXpTouched(false);
  };

  const addSubtask = () => setForm(f => (
    f.subtasks.length < 20 ? { ...f, subtasks: [...f.subtasks, { name: '', person: null }] } : f
  ));
  const setSubtask = (i, change) => setForm(f => ({
    ...f, subtasks: f.subtasks.map((t, j) => (j === i ? { ...t, ...change } : t)),
  }));

  const openEdit = (chore) => {
    setForm({
      name: chore.name,
      description: chore.description,
      icon: chore.icon,
      xp_reward: chore.xp_reward,
      difficulty: chore.difficulty,
      category: chore.category || 'other',
      recurrence: chore.recurrence || '',
      estimated_minutes: chore.estimated_minutes || '',
      assignment_mode: chore.assignment_mode,
      rotation_order: chore.rotation_order || [],
      followup_chore_id: chore.followup_chore_id ?? '',
      subtasks: chore.subtasks || [],
    });
    setEditId(chore.id);
    setShowForm(true);
    // Editing an existing chore always shows its stored XP; never auto-derive.
    setXpTouched(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    const data = {
      ...form,
      xp_reward: parseInt(form.xp_reward) || 10,
      estimated_minutes: form.estimated_minutes ? parseInt(form.estimated_minutes) : null,
      recurrence: form.recurrence || null,
      rotation_order: form.rotation_order.length > 0 ? form.rotation_order : null,
      followup_chore_id: form.followup_chore_id ? parseInt(form.followup_chore_id) : null,
    };
    try {
      if (editId) {
        await api.updateChore(editId, data);
        addToast('Saved', 'success');
      } else {
        await api.createChore(data);
        addToast(`${data.name} added`, 'success');
      }
      resetForm();
      load();
    } catch (e) {
      addToast(errorMessage(e, 'Could not save it'), 'error');
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  };

  const handleDelete = async (chore) => {
    const yes = await confirm({
      title: `Delete ${chore.name}?`, text: 'It goes from every list, today’s too.', action: 'Delete', danger: true,
    });
    if (!yes) return;
    try {
      await api.deleteChore(chore.id);
      addToast(`${chore.name} is deleted`, 'success');
      load();
    } catch (e) {
      // 409: it has completions, whose XP the leaderboard still counts.
      if (e?.response?.status === 409) {
        const detail = e.response.data?.detail || 'This chore has completions; deactivate it instead';
        if (!chore.active) addToast(detail, 'error');
        else if (await confirm({ title: `Pause ${chore.name} instead?`, text: 'It has been done before, and that XP still counts. A paused chore stays off every list.', action: 'Pause it' })) handleToggleActive(chore);
        return;
      }
      addToast('Could not delete it', 'error');
    }
  };

  const handleToggleActive = async (chore) => {
    try {
      await api.updateChore(chore.id, { active: !chore.active });
      load();
    } catch {
      addToast('Could not change it', 'error');
    }
  };

  const markDone = async (chore, from, personId) => {
    if (savingRef.current) return;
    savingRef.current = true;
    try {
      triggerEffects(await api.doNow(chore.id, personId), { icon: chore.icon, from });
      setOpenId(null);
    } catch (e) {
      addToast(errorMessage(e, 'Could not mark it done'), 'error');
    } finally {
      savingRef.current = false;
    }
  };

  const openAssign = (chore) => {
    setAssignChore(chore);
    setAssignForm({
      person_id: persons[0]?.entity_id || '',
      due_date: localISODate(),
    });
  };

  const handleAssign = async (e) => {
    e.preventDefault();
    try {
      await api.createInstance({
        chore_id: assignChore.id,
        due_date: assignForm.due_date,
        assigned_to: assignForm.person_id,
        created_by: activePerson,
      });
      addToast(`Assigned to ${persons.find(p => p.entity_id === assignForm.person_id)?.name || 'person'}`, 'success');
      setAssignChore(null);
    } catch {
      addToast('Could not assign it', 'error');
    }
  };

  const schedule = (c) => c.recurrence
    ? recurrenceOptions(c.recurrence).find(o => o.value === c.recurrence).label : 'When needed';

  const choreRow = (c, parent) => {
    const followup = c.followup_chore_id ? choreMap[c.followup_chore_id] : null;
    const open = openId === c.id;
    const toggle = () => setOpenId(open ? null : c.id);
    const note = [
      !c.active && 'Paused', parent ? `After ${parent.name}` : schedule(c), `${c.xp_reward} XP`, MODE_NOTE[c.assignment_mode],
      c.subtasks?.length > 0 && `${c.subtasks.length} parts`,
    ].filter(Boolean).join(', ');
    return [
      <Row key={c.id} icon={c.icon} title={c.name} note={note} faded={!c.active} open={open} onToggle={toggle}
           action={<span aria-hidden onClick={toggle}
                         className="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center text-2xl text-gray-400">{open ? '✕' : '⋯'}</span>}>
        <div className="pb-4">
          {c.description && <p className="mb-3 whitespace-pre-line text-gray-300">{c.description}</p>}
          <div className="grid grid-flow-col auto-cols-fr gap-2">
            {c.active && (
              <button type="button" className="btn-main px-2"
                      onClick={e => (activePerson ? markDone(c, e.currentTarget, activePerson) : setAskWho({ chore: c, from: e.currentTarget }))}>
                Done now
              </button>
            )}
            {c.active && <button type="button" className="btn-quiet px-2" onClick={() => openAssign(c)}>Assign</button>}
            <button type="button" className="btn-quiet px-2" onClick={() => openEdit(c)}>Edit</button>
          </div>
          <div className="mt-1 flex justify-between">
            <button type="button" className="btn-plain !text-gray-300" onClick={() => handleToggleActive(c)}>{c.active ? 'Pause' : 'Start again'}</button>
            <button type="button" className="btn-plain !text-late" onClick={() => handleDelete(c)}>Delete</button>
          </div>
        </div>
      </Row>,
      // a loop of follow-ups never starts here: only chores that follow nothing are listed
      ...(followup ? [<li key={`after-${c.id}`} className="pl-6"><ul>{choreRow(followup, c)}</ul></li>] : []),
    ];
  };

  const used = CATEGORY_ORDER.filter(cat => groupedChores[cat].length > 0);
  const filter = (id, art, label) => (
    <button key={id} type="button" aria-pressed={category === id} onClick={() => setCategory(id)}
            className={`flex w-[72px] shrink-0 flex-col items-center gap-1 rounded-xl py-2 text-[13px] font-semibold ${
              category === id ? 'bg-candle text-ember-ink' : 'bg-gray-800 text-gray-100 hover:bg-gray-700'}`}>
      <Art name={art} size={38} />{label}
    </button>
  );

  return (
    <div className="page">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-3xl font-extrabold">All chores</h1>
        <button type="button" className="btn-main" onClick={() => { resetForm(); setShowForm(true); }}>New chore</button>
      </div>

      {askWho && (
        <PersonPickerModal title="Who did it?" persons={persons} onCancel={() => setAskWho(null)}
                           onSelect={id => { setAskWho(null); markDone(askWho.chore, askWho.from, id); }} />
      )}

      {/* Form modal */}
      {showForm && (
        <Dialog title={editId ? 'Edit chore' : 'New chore'} onClose={resetForm} wide>
            <form onSubmit={handleSubmit} className="space-y-5">
              <label className="block">
                <span className="label">Name</span>
                <input value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
                       required className="field" placeholder="Vacuum the living room" />
              </label>

              <fieldset>
                <legend className="label">Picture</legend>
                <div className="grid max-h-[196px] grid-cols-[repeat(auto-fill,minmax(56px,1fr))] gap-1.5 overflow-y-auto rounded-xl bg-gray-900 p-2">
                  {CHORE_ICONS.map(([emoji, name]) => (
                    <button key={name} type="button" aria-label={name} aria-pressed={artFor(form.icon) === name}
                            onClick={() => setForm(f => ({ ...f, icon: emoji }))}
                            className={`flex h-14 items-center justify-center rounded-lg ${artFor(form.icon) === name ? 'bg-candle' : 'hover:bg-gray-700'}`}>
                      <Art name={name} size={42} />
                    </button>
                  ))}
                </div>
                <label className="mt-2 flex items-center gap-3 text-sm text-gray-300">
                  Or any emoji
                  <input value={form.icon} onChange={e => setForm(f => ({ ...f, icon: e.target.value }))} className="field !w-20 text-center" />
                </label>
              </fieldset>

              <label className="block">
                <span className="label">Notes</span>
                <textarea value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
                          className="field h-20" />
              </label>

              <fieldset className="min-w-0">
                <legend className="label">Parts, if it has any</legend>
                <div className="space-y-3">
                  {form.subtasks.map((t, i) => (
                    <div key={i} className="flex flex-wrap sm:flex-nowrap gap-2">
                      <input
                        value={t.name}
                        onChange={e => setSubtask(i, { name: e.target.value })}
                        onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); addSubtask(); } }}
                        autoFocus={!t.name}
                        maxLength={100}
                        aria-label={`Part ${i + 1}`}
                        placeholder="Clear the sofa table"
                        className="field basis-full sm:basis-0 flex-1 min-w-0"
                      />
                      <select
                        value={t.person || ''}
                        onChange={e => setSubtask(i, { person: e.target.value || null })}
                        aria-label={`Who does part ${i + 1}`}
                        className="field flex-1 min-w-0"
                      >
                        <option value="">Whoever has the chore</option>
                        {persons.map(p => <option key={p.entity_id} value={p.entity_id}>{p.name}</option>)}
                      </select>
                      <button
                        type="button"
                        onClick={() => setForm(f => ({ ...f, subtasks: f.subtasks.filter((_, j) => j !== i) }))}
                        aria-label={`Remove part ${i + 1}`}
                        className="btn-plain w-11 !text-gray-400"
                      >✕</button>
                    </div>
                  ))}
                </div>
                {form.subtasks.length < 20 && (
                  <button type="button" onClick={addSubtask}
                    className="btn-quiet mt-2">
                    Add a part
                  </button>
                )}
                {form.subtasks.length > 0 && (
                  <p className="mt-2 text-sm text-gray-400">
                    Whoever presses Done gets the XP. A part ticked by somebody else gives them an even share.
                  </p>
                )}
              </fieldset>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="label" htmlFor="chore-difficulty">Difficulty</label>
                  <select
                    id="chore-difficulty"
                    value={form.difficulty}
                    onChange={e => {
                      const diff = e.target.value;
                      setForm(f => ({
                        ...f,
                        difficulty: diff,
                        // Pre-fill XP from difficulty until the user overrides it.
                        // Never clobber a value they typed (create or edit).
                        ...(!xpTouched && { xp_reward: DIFFICULTY_XP[diff] }),
                      }));
                    }}
                    className="field"
                  >
                    <option value="easy">Easy</option>
                    <option value="medium">Medium</option>
                    <option value="hard">Hard</option>
                  </select>
                </div>
                <div>
                  <label className="label" htmlFor="chore-category">Category</label>
                  <select
                    id="chore-category"
                    value={form.category}
                    onChange={e => setForm(f => ({ ...f, category: e.target.value }))}
                    className="field"
                  >
                    <option value="dishes">Dishes</option>
                    <option value="laundry">Laundry</option>
                    <option value="cleaning">Cleaning</option>
                    <option value="trash">Trash</option>
                    <option value="cooking">Cooking</option>
                    <option value="upkeep">Upkeep</option>
                    <option value="other">Other</option>
                  </select>
                </div>
                <div>
                  <label className="label" htmlFor="chore-xp">XP</label>
                  <input
                    id="chore-xp"
                    type="number" min="1" value={form.xp_reward}
                    onChange={e => { setXpTouched(true); setForm(f => ({ ...f, xp_reward: e.target.value })); }}
                    className="field"
                  />
                </div>
              </div>

              <div>
                <label className="label" htmlFor="chore-est">Minutes it takes</label>
                <input
                  id="chore-est"
                  type="number" min="1" value={form.estimated_minutes}
                  onChange={e => setForm(f => ({ ...f, estimated_minutes: e.target.value }))}
                  className="field"
                  placeholder="15"
                />
              </div>

              <div>
                <label className="label" htmlFor="chore-schedule">Schedule</label>
                <select
                  id="chore-schedule"
                  value={form.recurrence}
                  onChange={e => setForm(f => ({ ...f, recurrence: e.target.value }))}
                  className="field"
                >
                  {recurrenceOptions(form.recurrence).map(o => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="label" htmlFor="chore-assignment">Who does it</label>
                <select
                  id="chore-assignment"
                  value={form.assignment_mode}
                  onChange={e => setForm(f => ({ ...f, assignment_mode: e.target.value }))}
                  className="field"
                >
                  <option value="manual">I assign it</option>
                  <option value="rotation">Take turns</option>
                  <option value="claim">Whoever claims it</option>
                </select>
              </div>

              {form.assignment_mode === 'rotation' && persons.length > 0 && (
                <div>
                  <span className="label">Whose turn, in this order</span>
                  <div className="space-y-1 mt-1">
                    {persons.map(p => (
                      <label key={p.entity_id} className="flex min-h-[44px] items-center gap-3">
                        <input
                          type="checkbox"
                          checked={form.rotation_order.includes(p.entity_id)}
                          onChange={(e) => {
                            setForm(f => ({
                              ...f,
                              rotation_order: e.target.checked
                                ? [...f.rotation_order, p.entity_id]
                                : f.rotation_order.filter(id => id !== p.entity_id),
                            }));
                          }}
                          className="h-6 w-6 accent-candle"
                        />
                        {p.name}
                      </label>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <label className="label" htmlFor="chore-followup">What comes after it</label>
                <select id="chore-followup"
                  value={form.followup_chore_id}
                  onChange={e => setForm(f => ({ ...f, followup_chore_id: e.target.value }))}
                  className="field"
                >
                  <option value="">Nothing</option>
                  {chores
                    .filter(c => c.active && c.id !== editId)
                    .map(c => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                </select>
                {form.followup_chore_id && (
                  <p className="mt-2 text-sm text-gray-400">
                    It turns up as soon as this one is done, up for grabs and due the next day.
                  </p>
                )}
              </div>

              <button type="submit" disabled={saving} className="btn-main w-full">{editId ? 'Save' : 'Add chore'}</button>
            </form>
        </Dialog>
      )}

      {assignChore && (
        <Dialog title={`Assign ${assignChore.name}`} onClose={() => setAssignChore(null)}>
          <form onSubmit={handleAssign} className="space-y-4">
            <label className="block">
              <span className="label">Who</span>
              <select value={assignForm.person_id} required className="field"
                      onChange={e => setAssignForm(f => ({ ...f, person_id: e.target.value }))}>
                {persons.map(p => <option key={p.entity_id} value={p.entity_id}>{p.name}</option>)}
              </select>
            </label>
            <label className="block">
              <span className="label">When</span>
              <input type="date" value={assignForm.due_date} required className="field"
                     onChange={e => setAssignForm(f => ({ ...f, due_date: e.target.value }))} />
            </label>
            <button type="submit" className="btn-main w-full">Assign</button>
          </form>
        </Dialog>
      )}

      {loaded && chores.length === 0 && (
        <div className="py-16 text-center">
          <Art name="list" size={112} className="mx-auto" />
          <p className="mt-4 text-lg text-gray-300">No chores yet. Add the first one and your pets get something to cheer for.</p>
        </div>
      )}

      {used.length > 1 && (
        <div className="strip -mx-4 mt-4 px-4 pb-1 lg:mx-0 lg:flex-wrap lg:px-0">
          {filter('all', 'home', 'All')}
          {used.map(cat => filter(cat, CATEGORY_META[cat].art, CATEGORY_META[cat].label))}
        </div>
      )}

      {used.filter(cat => !used.includes(category) || cat === category).map(cat => (
        <section key={cat} className="mt-7">
          <h2 className="text-xl font-bold">{CATEGORY_META[cat].label}</h2>
          <ul>{groupedChores[cat].map(c => choreRow(c))}</ul>
        </section>
      ))}
    </div>
  );
}
