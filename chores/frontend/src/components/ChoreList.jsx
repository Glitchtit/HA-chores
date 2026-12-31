import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import * as api from '../api';
import { localISODate } from '../utils/date';
import { recurrenceOptions } from '../utils/recurrence';
import { errorMessage } from '../utils/errors';

const DIFFICULTY_COLORS = {
  easy: 'bg-emerald-600',
  medium: 'bg-amber-600',
  hard: 'bg-red-600',
};

const DIFFICULTY_XP = { easy: 5, medium: 10, hard: 20 };
const DIFFICULTY_LABELS = { easy: '❤️', medium: '💖💖', hard: '❤️‍🔥❤️‍🔥❤️‍🔥' };

const CATEGORY_META = {
  dishes:   { label: 'Dishes',   icon: '🍽️' },
  laundry:  { label: 'Laundry',  icon: '👕' },
  cleaning: { label: 'Cleaning', icon: '🧹' },
  trash:    { label: 'Trash',    icon: '🗑️' },
  cooking:  { label: 'Cooking',  icon: '🍳' },
  upkeep:   { label: 'Upkeep',   icon: '🔧' },
  other:    { label: 'Other',    icon: '📦' },
};

const CATEGORY_ORDER = ['dishes', 'laundry', 'cleaning', 'trash', 'cooking', 'upkeep', 'other'];

export default function ChoreList({ persons, activePerson, addToast, onQuickDone }) {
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
    } catch { /* ignore */ }
  }, []);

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
        addToast('Chore updated', 'success');
      } else {
        await api.createChore(data);
        addToast('Chore created', 'success');
      }
      resetForm();
      load();
    } catch (e) {
      addToast(errorMessage(e, 'Failed to save chore'), 'error');
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  };

  const handleDelete = async (chore) => {
    if (!confirm('Delete this chore and all its instances?')) return;
    try {
      await api.deleteChore(chore.id);
      addToast('Chore deleted', 'success');
      load();
    } catch (e) {
      // 409: it has completions, whose XP the leaderboard still counts.
      if (e?.response?.status === 409) {
        const detail = e.response.data?.detail || 'This chore has completions; deactivate it instead';
        if (!chore.active) addToast(detail, 'error');
        else if (confirm(`${detail}. Deactivate "${chore.name}" now?`)) handleToggleActive(chore);
        return;
      }
      addToast('Failed to delete', 'error');
    }
  };

  const handleToggleActive = async (chore) => {
    try {
      await api.updateChore(chore.id, { active: !chore.active });
      load();
    } catch {
      addToast('Failed to update', 'error');
    }
  };

  const handleQuickDone = (chore, e) => {
    if (!activePerson) { addToast('No active person selected', 'error'); return; }
    if (!confirm(`Mark "${chore.name}" as done right now?`)) return;
    const rect = e.currentTarget.getBoundingClientRect();
    onQuickDone(chore, { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 });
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
      addToast('Failed to assign chore', 'error');
    }
  };

  const renderChoreCard = (c, depth = 0) => {
    const followup = c.followup_chore_id ? choreMap[c.followup_chore_id] : null;
    return (
      <div key={c.id} className={depth > 0 ? 'mt-1 ml-5 pl-3 border-l-2 border-purple-700/50' : ''}>
        <div className={`bg-gray-800 rounded-lg p-4 ${!c.active ? 'opacity-50' : ''}`}>
          {depth > 0 && (
            <div className="flex items-center gap-1 text-xs text-purple-400 mb-2">
              <span>↳</span> follow-up
            </div>
          )}
          {/* Chore info */}
          <div className="flex items-center gap-3 min-w-0 mb-3">
            <span className="text-3xl shrink-0">{c.icon}</span>
            <div className="min-w-0">
              <div className="font-semibold text-base truncate">{c.name}</div>
              <div className="flex flex-wrap gap-2 mt-1">
                <span className={`text-xs px-2 py-0.5 rounded-full ${DIFFICULTY_COLORS[c.difficulty]}`}>
                  {DIFFICULTY_LABELS[c.difficulty] || c.difficulty}
                </span>
                <span className="text-xs text-gray-500">{c.xp_reward} XP</span>
                {c.recurrence && (
                  <span className="text-xs text-blue-400">🔄 {c.recurrence}</span>
                )}
                <span className="text-xs text-gray-500">{c.assignment_mode}</span>
                {c.followup_chore_id && (() => {
                  const fu = choreMap[c.followup_chore_id];
                  return fu ? (
                    <span className="text-xs text-purple-400">🔗 {fu.icon} {fu.name}</span>
                  ) : null;
                })()}
              </div>
            </div>
          </div>
          {/* Action buttons row */}
          <div className="flex gap-2">
            {c.active && (
              <button onClick={(e) => handleQuickDone(c, e)}
                className="flex-1 py-2.5 bg-green-700 hover:bg-green-600 rounded-lg text-base font-medium transition-colors"
                title="Quick done – mark as completed now">
                ✅ Done
              </button>
            )}
            {c.active && (
              <button onClick={() => openAssign(c)}
                className="flex-1 py-2.5 bg-gray-700 hover:bg-gray-600 rounded-lg text-base font-medium transition-colors"
                title="Assign to person">
                👤 Assign
              </button>
            )}
            <button onClick={() => openEdit(c)}
              className="flex-1 py-2.5 bg-gray-700 hover:bg-gray-600 rounded-lg text-base font-medium transition-colors"
              title="Edit">
              ✏️ Edit
            </button>
            <button onClick={() => handleToggleActive(c)}
              className="py-2.5 px-4 bg-gray-700 hover:bg-gray-600 rounded-lg text-base transition-colors"
              title={c.active ? 'Deactivate' : 'Activate'}>
              {c.active ? '⏸️' : '▶️'}
            </button>
            <button onClick={() => handleDelete(c)}
              className="py-2.5 px-4 bg-gray-700 hover:bg-red-900 rounded-lg text-base text-red-400 transition-colors"
              title="Delete">
              🗑️
            </button>
          </div>
        </div>
        {followup && renderChoreCard(followup, depth + 1)}
      </div>
    );
  };

  return (
    <div className="max-w-lg mx-auto space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">📋 Manage Chores</h2>
        <button
          onClick={() => { resetForm(); setShowForm(true); }}
          className="px-3 py-1.5 bg-amber-600 hover:bg-amber-500 rounded-lg text-sm font-medium"
        >
          + New Chore
        </button>
      </div>

      {/* Form modal */}
      {showForm && (
        <div className="fixed inset-0 bg-black/60 z-40 flex items-center justify-center p-4"
             onClick={() => resetForm()}>
          <div className="bg-gray-800 rounded-xl p-5 w-full max-w-md max-h-[90vh] overflow-auto"
               onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-semibold mb-4">
              {editId ? 'Edit Chore' : 'New Chore'}
            </h3>
            <form onSubmit={handleSubmit} className="space-y-3">
              <div className="flex gap-3">
                <div className="w-16">
                  <label className="text-xs text-gray-400">Icon</label>
                  <input
                    value={form.icon}
                    onChange={e => setForm(f => ({ ...f, icon: e.target.value }))}
                    className="w-full bg-gray-700 rounded px-2 py-2 text-center text-2xl"
                  />
                </div>
                <div className="flex-1">
                  <label className="text-xs text-gray-400">Name *</label>
                  <input
                    value={form.name}
                    onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
                    required
                    className="w-full bg-gray-700 rounded px-3 py-2"
                    placeholder="Vacuum living room"
                  />
                </div>
              </div>

              <div>
                <label className="text-xs text-gray-400">Description</label>
                <textarea
                  value={form.description}
                  onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
                  className="w-full bg-gray-700 rounded px-3 py-2 h-20"
                  placeholder="Optional details..."
                />
              </div>

              <fieldset className="min-w-0">
                <legend className="text-xs text-gray-400">
                  Smaller tasks <span className="text-gray-600">(optional)</span>
                </legend>
                <div className="space-y-3">
                  {form.subtasks.map((t, i) => (
                    <div key={i} className="flex flex-wrap sm:flex-nowrap gap-2">
                      <input
                        value={t.name}
                        onChange={e => setSubtask(i, { name: e.target.value })}
                        onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); addSubtask(); } }}
                        autoFocus={!t.name}
                        maxLength={100}
                        aria-label={`Task ${i + 1}`}
                        placeholder="Clear sofa table"
                        className="basis-full sm:basis-0 flex-1 min-w-0 bg-gray-700 rounded px-3 py-2"
                      />
                      <select
                        value={t.person || ''}
                        onChange={e => setSubtask(i, { person: e.target.value || null })}
                        aria-label={`Who does task ${i + 1}`}
                        className="flex-1 min-w-0 bg-gray-700 rounded px-2 py-2 text-sm"
                      >
                        <option value="">Whoever has the chore</option>
                        {persons.map(p => <option key={p.entity_id} value={p.entity_id}>{p.name}</option>)}
                      </select>
                      <button
                        type="button"
                        onClick={() => setForm(f => ({ ...f, subtasks: f.subtasks.filter((_, j) => j !== i) }))}
                        aria-label={`Remove task ${i + 1}`}
                        className="px-2 text-gray-400 hover:text-red-400"
                      >✕</button>
                    </div>
                  ))}
                </div>
                {form.subtasks.length < 20 && (
                  <button type="button" onClick={addSubtask}
                    className="mt-2 px-3 py-2 bg-gray-700 hover:bg-gray-600 rounded-lg text-sm">
                    Add task
                  </button>
                )}
                {form.subtasks.length > 0 && (
                  <p className="text-xs text-gray-500 mt-1">
                    Done pays the XP. Each task ticked by somebody else pays them an even share.
                  </p>
                )}
              </fieldset>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="text-xs text-gray-400">Difficulty</label>
                  <select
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
                    className="w-full bg-gray-700 rounded px-2 py-2"
                  >
                    <option value="easy">❤️ (5 XP)</option>
                    <option value="medium">💖💖 (10 XP)</option>
                    <option value="hard">❤️‍🔥❤️‍🔥❤️‍🔥 (20 XP)</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs text-gray-400">Category</label>
                  <select
                    value={form.category}
                    onChange={e => setForm(f => ({ ...f, category: e.target.value }))}
                    className="w-full bg-gray-700 rounded px-2 py-2"
                  >
                    <option value="dishes">🍽 Dishes</option>
                    <option value="laundry">👕 Laundry</option>
                    <option value="cleaning">🧹 Cleaning</option>
                    <option value="trash">🗑 Trash</option>
                    <option value="cooking">🍳 Cooking</option>
                    <option value="upkeep">🔧 Upkeep</option>
                    <option value="other">📦 Other</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs text-gray-400">XP Reward</label>
                  <input
                    type="number" min="1" value={form.xp_reward}
                    onChange={e => { setXpTouched(true); setForm(f => ({ ...f, xp_reward: e.target.value })); }}
                    className="w-full bg-gray-700 rounded px-2 py-2"
                  />
                </div>
              </div>

              <div>
                <label className="text-xs text-gray-400">Est. min</label>
                <input
                  type="number" min="1" value={form.estimated_minutes}
                  onChange={e => setForm(f => ({ ...f, estimated_minutes: e.target.value }))}
                  className="w-full bg-gray-700 rounded px-2 py-2"
                  placeholder="15"
                />
              </div>

              <div>
                <label className="text-xs text-gray-400">Schedule</label>
                <select
                  value={form.recurrence}
                  onChange={e => setForm(f => ({ ...f, recurrence: e.target.value }))}
                  className="w-full bg-gray-700 rounded px-3 py-2"
                >
                  {recurrenceOptions(form.recurrence).map(o => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs text-gray-400">Assignment Mode</label>
                <select
                  value={form.assignment_mode}
                  onChange={e => setForm(f => ({ ...f, assignment_mode: e.target.value }))}
                  className="w-full bg-gray-700 rounded px-3 py-2"
                >
                  <option value="manual">Manual</option>
                  <option value="rotation">Rotation</option>
                  <option value="claim">Claim (anyone can grab)</option>
                </select>
              </div>

              {form.assignment_mode === 'rotation' && persons.length > 0 && (
                <div>
                  <label className="text-xs text-gray-400">Rotation Order</label>
                  <div className="space-y-1 mt-1">
                    {persons.map(p => (
                      <label key={p.entity_id} className="flex items-center gap-2 text-sm">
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
                          className="rounded"
                        />
                        {p.name}
                      </label>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <label className="text-xs text-gray-400">Follow-up chore <span className="text-gray-600">(optional)</span></label>
                <select
                  value={form.followup_chore_id}
                  onChange={e => setForm(f => ({ ...f, followup_chore_id: e.target.value }))}
                  className="w-full bg-gray-700 rounded px-3 py-2"
                >
                  <option value="">— None —</option>
                  {chores
                    .filter(c => c.active && c.id !== editId)
                    .map(c => (
                      <option key={c.id} value={c.id}>{c.icon} {c.name}</option>
                    ))}
                </select>
                {form.followup_chore_id && (
                  <p className="text-xs text-gray-500 mt-1">
                    When this chore is completed, the follow-up appears right away as claimable, due the next day.
                  </p>
                )}
              </div>

              <div className="flex gap-2 pt-2">
                <button type="submit"
                  disabled={saving}
                  className="flex-1 py-2 bg-amber-600 hover:bg-amber-500 rounded-lg font-medium disabled:opacity-50">
                  {editId ? 'Update' : 'Create'}
                </button>
                <button type="button" onClick={resetForm}
                  className="px-4 py-2 bg-gray-700 hover:bg-gray-600 rounded-lg">
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Assign modal */}
      {assignChore && (
        <div className="fixed inset-0 bg-black/60 z-40 flex items-center justify-center p-4"
             onClick={() => setAssignChore(null)}>
          <div className="bg-gray-800 rounded-xl p-5 w-full max-w-sm"
               onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-semibold mb-1">Assign Chore</h3>
            <p className="text-sm text-gray-400 mb-4">{assignChore.icon} {assignChore.name}</p>
            <form onSubmit={handleAssign} className="space-y-3">
              <div>
                <label className="text-xs text-gray-400">Assign to</label>
                <select
                  value={assignForm.person_id}
                  onChange={e => setAssignForm(f => ({ ...f, person_id: e.target.value }))}
                  required
                  className="w-full bg-gray-700 rounded px-3 py-2 mt-1"
                >
                  {persons.map(p => (
                    <option key={p.entity_id} value={p.entity_id}>{p.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-xs text-gray-400">Due date</label>
                <input
                  type="date"
                  value={assignForm.due_date}
                  onChange={e => setAssignForm(f => ({ ...f, due_date: e.target.value }))}
                  required
                  className="w-full bg-gray-700 rounded px-3 py-2 mt-1"
                />
              </div>
              <div className="flex gap-2 pt-1">
                <button type="submit"
                  className="flex-1 py-2 bg-amber-600 hover:bg-amber-500 rounded-lg font-medium">
                  Assign
                </button>
                <button type="button" onClick={() => setAssignChore(null)}
                  className="px-4 py-2 bg-gray-700 hover:bg-gray-600 rounded-lg">
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Chore list – grouped by category, sorted by XP, follow-ups nested */}
      {chores.length === 0 ? (
        <div className="text-center py-12 text-gray-500">
          <div className="text-4xl mb-2">📋</div>
          <p>No chores yet. Create your first one!</p>
        </div>
      ) : (
        <div className="space-y-6">
          {CATEGORY_ORDER.map(cat => {
            const catChores = groupedChores[cat];
            if (!catChores || catChores.length === 0) return null;
            return (
              <div key={cat}>
                <div className="flex items-center gap-2 mb-2 px-1">
                  <span>{CATEGORY_META[cat].icon}</span>
                  <span className="text-xs font-semibold text-gray-400 uppercase tracking-widest">
                    {CATEGORY_META[cat].label}
                  </span>
                </div>
                <div className="space-y-2">
                  {catChores.map(c => renderChoreCard(c, 0))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
