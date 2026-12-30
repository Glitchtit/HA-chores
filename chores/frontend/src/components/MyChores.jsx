import { useState, useEffect, useCallback, useRef } from 'react';
import * as api from '../api';
import { useGameEffects } from './effects/GameEffects';
import Checklist from './Checklist';
import { formatDateTime } from '../utils/date';

export default function MyChores({ activePerson, persons, addToast }) {
  const [instances, setInstances] = useState([]);
  const [filter, setFilter] = useState('active');
  const [loading, setLoading] = useState(true);
  const [completingIds, setCompletingIds] = useState(() => new Set());
  const { triggerEffects } = useGameEffects();
  const doneButtonRefs = useRef({});
  // Real double-tap guard: state updates are not synchronous, so the ref is
  // what handleComplete actually checks; the state only drives the button's
  // disabled styling.
  const completeBusyRef = useRef(new Set());

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const statusFilter = filter === 'active'
        ? 'pending,claimed,overdue'
        : filter === 'completed'
        ? 'completed'
        : 'pending,claimed,overdue,completed,skipped';
      const data = await api.getInstances({
        status: statusFilter,
        person: activePerson,
      });
      // Only show chores actually assigned/claimed/completed by this person
      const mine = data.filter(ci =>
        ci.assigned_to === activePerson || ci.completed_by === activePerson ||
        // somebody else's open chore with a smaller task for me
        (['pending', 'claimed', 'overdue'].includes(ci.status) &&
          ci.subtasks?.some(t => t.person === activePerson))
      );
      // Completed view: newest completion first (completed_at is ISO, so a
      // lexicographic compare orders chronologically).
      if (filter === 'completed') {
        mine.sort((a, b) => (b.completed_at || '').localeCompare(a.completed_at || ''));
      }
      setInstances(mine);
    } catch { /* ignore */ }
    setLoading(false);
  }, [activePerson, filter]);

  useEffect(() => { load(); }, [load]);

  const handleComplete = async (id) => {
    if (completeBusyRef.current.has(id)) return;
    completeBusyRef.current.add(id);
    setCompletingIds(prev => new Set(prev).add(id));
    try {
      // Duplicate-attribution guard: warn if this person already completed
      // any chore in the last hour. A lookup failure must never block
      // completion — fall through silently.
      if (activePerson) {
        const recent = await api.getRecentCompletions(activePerson).catch(() => []);
        if (Array.isArray(recent) && recent.length > 0) {
          const last = recent[0];
          const mins = last.minutes_ago ?? '?';
          const ok = window.confirm(
            `You completed "${last.chore_name}" ${mins} min ago.\n` +
            `Mark another chore done?`
          );
          if (!ok) return;
        }
      }
      const statsBeforePromise = activePerson ? api.getPersonStats(activePerson).catch(() => null) : Promise.resolve(null);
      const [result, statsBefore] = await Promise.all([
        api.completeInstance(id, activePerson, '', false, true),
        statsBeforePromise,
      ]);
      addToast(`✅ +${result.xp_awarded} XP${result.leveled_up ? ' · LEVEL UP! 🎉' : ''}${(result.helpers || []).map(h => ` · 🤝 ${h.name} +${h.xp} XP`).join('')}`, 'success');
      const oldXP = statsBefore ? statsBefore.xp_total % 100 : 0;
      const newXP = ((statsBefore ? statsBefore.xp_total : 0) + result.xp_awarded) % 100;
      triggerEffects(result, doneButtonRefs.current[id], null, oldXP, newXP);
      load();
    } catch {
      addToast('Failed to complete', 'error');
    } finally {
      completeBusyRef.current.delete(id);
      setCompletingIds(prev => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
    }
  };

  const handleClaim = async (id) => {
    try {
      await api.claimInstance(id, activePerson);
      addToast('🙋 Chore claimed!', 'success');
      load();
    } catch {
      addToast('Failed to claim', 'error');
    }
  };

  const handleSkip = async (id) => {
    try {
      await api.skipInstance(id);
      addToast('Chore skipped', 'info');
      load();
    } catch {
      addToast('Failed to skip', 'error');
    }
  };

  // Mirrors undo.UNDO_MINUTES in the add-on; the server still has the final say.
  const undoable = (ci) =>
    ci.can_undo && ci.completed_at &&
    Date.now() - new Date(ci.completed_at).getTime() < 60 * 60 * 1000;

  const handleUndo = async (ci) => {
    if (!window.confirm(`Undo "${ci.chore_name}"? The ${ci.xp_awarded} XP and anything it earned are taken back.`)) return;
    try {
      await api.undoInstance(ci.id);
      addToast(`↩️ Undid ${ci.chore_name}`, 'info');
      load();
    } catch (e) {
      addToast(e?.response?.data?.detail || 'Failed to undo', 'error');
    }
  };

  const personName = (entityId) =>
    persons.find(p => p.entity_id === entityId)?.name || entityId || 'Unassigned';

  const statusBadge = (status) => {
    const colors = {
      pending: 'bg-blue-600',
      claimed: 'bg-amber-600',
      completed: 'bg-emerald-600',
      overdue: 'bg-red-600',
      skipped: 'bg-gray-600',
    };
    return (
      <span className={`text-xs px-2 py-0.5 rounded-full ${colors[status] || 'bg-gray-600'}`}>
        {status}
      </span>
    );
  };

  return (
    <div className="max-w-lg mx-auto space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">✅ My Chores</h2>
        <div className="flex gap-1 bg-gray-800 rounded-lg p-1">
          {['active', 'completed', 'all'].map(f => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={`px-3 py-1 text-xs rounded-md transition-colors ${
                filter === f ? 'bg-amber-600 text-white' : 'text-gray-400 hover:text-white'
              }`}
            >
              {f.charAt(0).toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="text-center py-12 text-gray-500">Loading...</div>
      ) : instances.length === 0 ? (
        <div className="text-center py-12 text-gray-500">
          <div className="text-4xl mb-2">{filter === 'active' ? '🎉' : '📭'}</div>
          <p>{filter === 'active' ? 'No chores pending!' : 'No chores found'}</p>
        </div>
      ) : (
        <div className="space-y-2">
          {instances.map(ci => (
            <div key={ci.id}
              className={`bg-gray-800 rounded-lg p-4 ${
                ci.status === 'overdue' ? 'border border-red-500/50' : ''
              }`}
            >
              <div className="flex items-start gap-3">
                <span className="text-3xl flex-shrink-0 mt-0.5">{ci.chore_icon || '🧹'}</span>
                <div className="flex-1 min-w-0">
                  <div className="font-medium">{ci.chore_name}</div>
                  <div className="flex flex-wrap gap-2 mt-1">
                    {statusBadge(ci.status)}
                    <span className="text-xs text-gray-500">
                      📅 {formatDateTime(ci.status === 'completed' && ci.completed_at
                        ? ci.completed_at
                        : ci.due_date)}
                    </span>
                    {ci.assigned_to && (
                      <span className="text-xs text-gray-400">
                        👤 {personName(ci.assigned_to)}
                      </span>
                    )}
                    {ci.xp_awarded > 0 && (
                      <span className="text-xs text-amber-400">+{ci.xp_awarded} XP</span>
                    )}
                  </div>

                  {ci.status !== 'completed' && ci.status !== 'skipped' && (
                    <Checklist instance={ci} activePerson={activePerson} persons={persons} addToast={addToast} />
                  )}

                  {/* Actions — not on somebody else's chore I only have a task in */}
                  {ci.status !== 'completed' && ci.status !== 'skipped' &&
                    (!ci.assigned_to || ci.assigned_to === activePerson) && (
                    <div className="flex gap-2 mt-3">
                      {!ci.assigned_to && (
                        <button
                          onClick={() => handleClaim(ci.id)}
                          className="flex-1 py-2.5 bg-blue-600 hover:bg-blue-500 rounded-lg text-base font-medium transition-colors"
                        >
                          🙋 Claim
                        </button>
                      )}
                      <button
                        ref={el => { doneButtonRefs.current[ci.id] = el; }}
                        onClick={() => handleComplete(ci.id)}
                        disabled={completingIds.has(ci.id)}
                        className="flex-1 py-2.5 bg-emerald-600 hover:bg-emerald-500 rounded-lg text-base font-medium transition-colors disabled:opacity-50"
                      >
                        ✅ Done
                      </button>
                      <button
                        onClick={() => handleSkip(ci.id)}
                        className="flex-1 py-2.5 bg-gray-700 hover:bg-gray-600 rounded-lg text-base font-medium transition-colors"
                      >
                        ⏭️ Skip
                      </button>
                    </div>
                  )}
                </div>
                {undoable(ci) && (
                  <button
                    onClick={() => handleUndo(ci)}
                    className="self-center flex-shrink-0 px-3 py-2 bg-gray-700 hover:bg-gray-600 rounded-xl text-sm font-medium transition-colors"
                  >
                    ↩️ Undo
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
