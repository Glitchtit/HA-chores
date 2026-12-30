import { useState, useEffect, useCallback, useRef } from 'react';
import * as api from '../api';
import { useGameEffects } from './effects/GameEffects';
import DailyQuests from './DailyQuests';
import ChallengeBanner from './ChallengeBanner';
import Checklist from './Checklist';
import BossPanel from './BossPanel';
import { localISODate } from '../utils/date';
import { pickPowerup } from '../utils/powerups';

const DIFFICULTY_LABELS = { easy: '❤️', medium: '💖💖', hard: '❤️‍🔥❤️‍🔥❤️‍🔥' };

function timeUntilExpiry(expiresAt) {
  if (!expiresAt) return null;
  const diff = new Date(expiresAt) - new Date();
  if (diff <= 0) return 'Expired';
  const days = Math.floor(diff / 86400000);
  const hours = Math.floor((diff % 86400000) / 3600000);
  if (days > 0) return `${days}d left`;
  if (hours > 0) return `${hours}h left`;
  return '<1h left';
}

export default function Dashboard({ activePerson, persons, addToast, pendingQuickDone, onClearQuickDone }) {
  const [todayChores, setTodayChores] = useState([]);
  const [optionalChores, setOptionalChores] = useState([]);
  const [stats, setStats] = useState(null);
  const [activePowerups, setActivePowerups] = useState([]);
  const [loading, setLoading] = useState(true);
  const [completingId, setCompletingId] = useState(null);
  const [poppingId, setPoppingId] = useState(null);
  const [pendingCompleteId, setPendingCompleteId] = useState(null);
  const { triggerEffects, triggerSwoop } = useGameEffects();
  const xpBarRef = useRef(null);
  const doneButtonRefs = useRef({});
  const choreTileRefs = useRef({});
  const tileRefs = useRef({});
  const todayChoresRef = useRef(null);
  const loadingRef = useRef(true);
  const quickDoneRunningRef = useRef(false);
  const completeBusyRef = useRef(new Set());
  const addBusyRef = useRef(new Set());

  const load = useCallback(async () => {
    try {
      const [chores, personStats, allChores, powerups] = await Promise.all([
        api.getTodayInstances(activePerson),
        activePerson ? api.getPersonStats(activePerson) : null,
        api.getChores(),
        activePerson ? api.getActivePowerups(activePerson) : Promise.resolve([]),
      ]);
      setTodayChores(chores);
      setStats(personStats);
      setActivePowerups(powerups);
      const scheduledIds = new Set(chores.map(c => c.chore_id));
      const followupIds = new Set(allChores.map(c => c.followup_chore_id).filter(Boolean));
      setOptionalChores(allChores.filter(c => !c.recurrence && !scheduledIds.has(c.id) && !followupIds.has(c.id)));
    } catch { /* ignore */ }
    setLoading(false);
  }, [activePerson]);

  useEffect(() => { load(); }, [load]);

  // Keep loadingRef in sync so effects can read current loading state without re-triggering
  useEffect(() => { loadingRef.current = loading; }, [loading]);

  // Effect 1: when a quick-done is pending, run the swoop → create → reload → complete sequence
  useEffect(() => {
    if (!pendingQuickDone || !activePerson) return;
    if (quickDoneRunningRef.current) return;
    quickDoneRunningRef.current = true;
    let cancelled = false;

    async function run() {
      // Wait for the initial data load to finish
      while (loadingRef.current && !cancelled) {
        await new Promise(r => setTimeout(r, 50));
      }
      if (cancelled) { quickDoneRunningRef.current = false; return; }

      // Fire swoop from the saved button coordinates to the Today's Chores heading
      triggerSwoop(pendingQuickDone.sourceCoords, todayChoresRef.current,
        pendingQuickDone.chore.icon, pendingQuickDone.chore.name);

      try {
        const today = localISODate();
        const instance = await api.createInstance({
          chore_id: pendingQuickDone.chore.id,
          due_date: today,
          assigned_to: activePerson,
          created_by: activePerson,
        });
        // Wait for swoop to land before reloading
        await new Promise(r => setTimeout(r, 600));
        if (cancelled) { quickDoneRunningRef.current = false; return; }
        await load();
        if (cancelled) { quickDoneRunningRef.current = false; return; }
        setPendingCompleteId(instance.id);
      } catch {
        addToast('Failed to record chore', 'error');
        onClearQuickDone?.();
      }
      quickDoneRunningRef.current = false;
    }

    run();
    return () => { cancelled = true; };
  }, [pendingQuickDone]); // eslint-disable-line react-hooks/exhaustive-deps

  // Effect 2: once the new instance appears in todayChores, auto-complete it
  useEffect(() => {
    if (!pendingCompleteId) return;
    const instance = todayChores.find(c => c.id === pendingCompleteId);
    if (!instance) return;

    // rAF ensures choreTileRefs / doneButtonRefs are populated after the render cycle
    const raf = requestAnimationFrame(() => {
      handleComplete(pendingCompleteId, true);
      setPendingCompleteId(null);
      onClearQuickDone?.();
    });
    return () => cancelAnimationFrame(raf);
  }, [pendingCompleteId, todayChores]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleComplete = async (instanceId, removeOnUndo = false) => {
    if (completeBusyRef.current.has(instanceId)) return;
    completeBusyRef.current.add(instanceId);
    setCompletingId(instanceId);
    try {
      const result = await api.completeInstance(instanceId, activePerson, '', removeOnUndo, true);
      if (result.helpers?.length) {
        addToast(`🤝 ${result.helpers.map(h => `${h.name} +${h.xp} XP`).join(', ')}`, 'success');
      }
      if (result.followup_triggered && result.followup_name) {
        addToast(`🔗 "${result.followup_name}" is up for grabs, due tomorrow`, 'info');
      }

      // Compute XP bar progress before reload
      const oldXPIntoLevel = stats ? stats.xp_total % 100 : 0;
      const newXP = (stats ? stats.xp_total : 0) + result.xp_awarded;
      const newXPIntoLevel = result.leveled_up ? newXP % 100 : newXP % 100;

      // Start balloon-pop animation on the tile
      setPoppingId(instanceId);

      triggerEffects(
        result,
        doneButtonRefs.current[instanceId],
        xpBarRef.current,
        oldXPIntoLevel,
        newXPIntoLevel,
        choreTileRefs.current[instanceId],
      );

      // Delay reload so the pop animation plays out
      setTimeout(() => {
        setPoppingId(null);
        load();
        completeBusyRef.current.delete(instanceId);
      }, 540);
    } catch (e) {
      addToast('Failed to complete chore', 'error');
      completeBusyRef.current.delete(instanceId);
    } finally {
      setCompletingId(null);
    }
  };

  const handleClaim = async (instanceId) => {
    try {
      await api.claimInstance(instanceId, activePerson);
      addToast('🙋 Chore claimed!', 'success');
      load();
    } catch (e) {
      addToast('Failed to claim chore', 'error');
    }
  };

  const handleAdd = async (chore) => {
    if (addBusyRef.current.has(chore.id)) return;
    addBusyRef.current.add(chore.id);
    triggerSwoop(tileRefs.current[chore.id], todayChoresRef.current, chore.icon, chore.name);
    try {
      await api.createInstance({ chore_id: chore.id, due_date: localISODate(), assigned_to: activePerson, created_by: activePerson });
      load();
    } catch {
      addToast('Failed to add chore', 'error');
    } finally {
      addBusyRef.current.delete(chore.id);
    }
  };

  const handleDiscardPowerup = async (powerupId) => {
    try {
      await api.discardPowerup(powerupId);
      setActivePowerups(prev => prev.filter(p => p.id !== powerupId));
    } catch {
      addToast('Failed to discard power-up', 'error');
    }
  };

  // The power-up a tile of this difficulty will use, same pick as the backend
  const getApplicablePowerup = (difficulty) => {
    return pickPowerup(activePowerups, difficulty);
  };

  if (loading) {
    return <div className="text-center py-12 text-gray-500">Loading...</div>;
  }

  const xpIntoLevel = stats ? stats.xp_total % 100 : 0;
  const xpProgress = xpIntoLevel;

  return (
    <div className="max-w-lg xl:max-w-7xl mx-auto flex flex-col gap-6 xl:grid xl:grid-cols-3 xl:gap-6 xl:items-start">
      {/* Seasonal boss event (v0.5.0) — full-width banner. empty:hidden keeps it
          from leaving a phantom gap on the days BossPanel renders null. */}
      <div className="order-1 xl:order-none xl:col-span-3 empty:hidden">
        <BossPanel />
      </div>

      {/* Hero: user profile — full-width and enlarged on a wide monitor (xl),
          identical to the old card on phone/tablet. */}
      {stats && (
        <div className="order-4 xl:order-none xl:col-span-3 bg-gray-800 xl:bg-gradient-to-br xl:from-gray-800 xl:to-gray-900/40 rounded-xl p-5 xl:p-8 space-y-4 xl:space-y-5">
          <div className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-4 min-w-0">
              <span className="hidden xl:flex w-16 h-16 rounded-full bg-amber-500/20 text-amber-400 items-center justify-center font-bold text-3xl shrink-0">
                {stats.name.charAt(0).toUpperCase()}
              </span>
              <div className="min-w-0">
                <h2 className="text-2xl xl:text-4xl font-bold truncate">{stats.name}</h2>
                <p className="text-gray-400 text-sm xl:text-base">Rank #{stats.rank}</p>
              </div>
            </div>
            <div className="text-right shrink-0">
              <div className="text-3xl xl:text-5xl font-bold text-amber-400">Lv {stats.level}</div>
              <div className="text-sm text-gray-400">{stats.xp_total} XP</div>
            </div>
          </div>

          {/* XP Progress bar */}
          <div>
            <div className="flex justify-between text-xs text-gray-500 mb-1">
              <span>Level {stats.level}</span>
              <span>{xpIntoLevel}/100 XP · Level {stats.level + 1}</span>
            </div>
            <div ref={xpBarRef} className="h-3 xl:h-4 bg-gray-700 rounded-full overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-brand-orange to-xp-gold rounded-full animate-xp-fill"
                style={{ width: `${Math.min(Math.max(xpProgress, 0), 100)}%` }}
              />
            </div>
          </div>

          {/* Streak & stats row */}
          <div className="flex justify-around text-center">
            <div className={stats.current_streak >= 3 ? 'animate-streak-glow rounded-lg p-2' : 'p-2'}>
              <div className="text-2xl">🔥</div>
              <div className="text-lg font-bold">{stats.current_streak}</div>
              <div className="text-xs text-gray-500">
                Streak
                {stats.current_streak > 0 && (
                  <span className="text-amber-400 ml-1">(+{Math.min(stats.current_streak * 10, 100)}%)</span>
                )}
              </div>
            </div>
            <div className="p-2">
              <div className="text-2xl">✅</div>
              <div className="text-lg font-bold">{stats.completions_count}</div>
              <div className="text-xs text-gray-500">Completed</div>
            </div>
            <div className="p-2">
              <div className="text-2xl">🎖️</div>
              <div className="text-lg font-bold">{stats.badges?.length || 0}</div>
              <div className="text-xs text-gray-500">Badges</div>
            </div>
          </div>

          {/* Recent badges */}
          {stats.badges?.length > 0 && (
            <div className="flex gap-2 flex-wrap">
              {stats.badges.slice(0, 5).map(b => (
                <span key={b.id} className="text-2xl" title={b.name}>{b.icon}</span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ── Column 1 (xl): Today's chores + optional chores ──────────────────
          `contents` on phone hoists these into the flex parent so order-* below
          reproduces the current vertical order; `xl:block` makes it a real
          column with independent height on a wide monitor. */}
      <div className="contents xl:block xl:space-y-6">

      {/* Today's chores */}
      <div className="order-6 xl:order-none">
        <h3 ref={todayChoresRef} className="text-lg font-semibold mb-3 flex items-center gap-2">
          📅 Today's Chores
          <span className="text-sm text-gray-500">({todayChores.length})</span>
        </h3>
        {todayChores.length === 0 ? (
          <div className="text-center py-8 text-gray-500">
            <div className="text-4xl mb-2">🎉</div>
            <p>All done for today!</p>
          </div>
        ) : (
          <div className="space-y-2">
            {todayChores.map(ci => {
              const activePowerup = getApplicablePowerup(ci.chore_difficulty);
              return (
                <div
                  key={ci.id}
                  ref={el => { choreTileRefs.current[ci.id] = el; }}
                  className={`rounded-lg p-4 flex flex-wrap items-center justify-between transition-colors ${
                    activePowerup ? 'animate-golden-sparkle' : 'bg-gray-800'
                  } ${ci.status === 'overdue' ? 'border border-red-500/50' : ''} ${
                    poppingId === ci.id ? 'animate-balloon-pop' : completingId === ci.id ? 'animate-complete-flash' : ''
                  }`}
                >
                  <div className="flex flex-1 min-w-0 items-center gap-3">
                    <div className="relative">
                      <span className="text-2xl">{ci.chore_icon || '🧹'}</span>
                      {activePowerup && (
                        <span className="absolute -top-1 -right-1 text-xs">⚡</span>
                      )}
                    </div>
                    <div>
                      <div className="font-medium">{ci.chore_name}</div>
                      <div className="text-xs text-gray-500 flex gap-2 items-center">
                        {ci.status === 'overdue' && <span className="text-red-400">Overdue ·</span>}
                        {ci.due_date > localISODate() && <span className="text-gray-400">Due tomorrow ·</span>}
                        <span>{DIFFICULTY_LABELS[ci.chore_difficulty] || ci.chore_difficulty}</span>
                        {activePowerup && (
                          <span className="text-yellow-400 font-black text-sm">
                            ✨ ~{Math.round((ci.chore_xp_reward ?? 0) * activePowerup.multiplier)} XP
                          </span>
                        )}
                        {ci.chore_assignment_mode === 'claim' && ['claimed', 'overdue'].includes(ci.status) && ci.assigned_to && ci.assigned_to !== activePerson && (
                          <span className="text-amber-400">· claimed</span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div>
                    {ci.status === 'completed' ? null
                      : ci.chore_assignment_mode === 'claim' && ['pending', 'overdue'].includes(ci.status) && !ci.assigned_to ? (
                        <button
                          onClick={() => handleClaim(ci.id)}
                          className="px-4 py-2 bg-blue-600 hover:bg-blue-500 rounded-lg text-sm font-medium transition-colors"
                        >
                          Claim 🙋
                        </button>
                      ) : ci.assigned_to && ci.assigned_to !== activePerson ? (
                        <span className="px-3 py-2 text-xs text-gray-400 bg-gray-700 rounded-lg">
                          👤 {persons.find(p => p.entity_id === ci.assigned_to)?.name || 'Claimed'}
                        </span>
                      ) : (
                        <button
                          ref={el => { doneButtonRefs.current[ci.id] = el; }}
                          onClick={() => handleComplete(ci.id)}
                          disabled={completingId === ci.id}
                          className="px-4 py-2 bg-orange-600 hover:bg-orange-500 disabled:opacity-50 rounded-lg text-sm font-medium transition-colors"
                        >
                          {completingId === ci.id ? '⏳' : 'Done ❔'}
                        </button>
                      )
                    }
                  </div>
                  <Checklist instance={ci} activePerson={activePerson} persons={persons} addToast={addToast} />
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* You could — easy/medium one-time chores as clickable tiles */}
      {(() => {
        const easyMedChores = optionalChores.filter(c => c.difficulty !== 'hard');
        const hardChores    = optionalChores.filter(c => c.difficulty === 'hard');
        return (
          <>
            {easyMedChores.length > 0 && (
              <div className="order-7 xl:order-none">
                <h3 className="text-lg font-semibold mb-3 flex items-center gap-2">
                  💡 You could
                  <span className="text-sm font-normal text-gray-500">({easyMedChores.length})</span>
                </h3>
                <div className="grid grid-cols-3 gap-2">
                  {easyMedChores.map(c => {
                    const activePowerup = getApplicablePowerup(c.difficulty);
                    return (
                      <button
                        key={c.id}
                        ref={el => { tileRefs.current[c.id] = el; }}
                        onClick={() => handleAdd(c)}
                        className={`rounded-lg p-3 flex flex-col items-center gap-1 text-center transition-colors hover:brightness-110 active:scale-95 ${
                          activePowerup ? 'animate-golden-sparkle' : 'bg-gray-800 hover:bg-gray-700'
                        }`}
                      >
                        <div className="relative">
                          <span className="text-2xl">{c.icon || '🧹'}</span>
                          {activePowerup && <span className="absolute -top-1 -right-1 text-xs">⚡</span>}
                        </div>
                        <div className="text-xs font-medium leading-tight line-clamp-2">{c.name}</div>
                        <div className="text-xs">
                          {activePowerup ? (
                            <span className="text-yellow-400 font-bold">✨ {Math.round(c.xp_reward * activePowerup.multiplier)} XP</span>
                          ) : (
                            <span className="text-gray-500">{c.xp_reward} XP</span>
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {hardChores.length > 0 && (
              <div className="order-8 xl:order-none">
                <h3 className="text-lg font-semibold mb-3 flex items-center gap-2">
                  💪 Feeling extra?
                  <span className="text-sm font-normal text-gray-500">({hardChores.length})</span>
                </h3>
                <div className="space-y-2">
                  {hardChores.map(c => {
                    const activePowerup = getApplicablePowerup(c.difficulty);
                    return (
                      <div key={c.id} className={`rounded-lg p-4 flex items-center justify-between ${
                        activePowerup ? 'animate-golden-sparkle' : 'bg-gray-800'
                      }`}>
                        <div className="flex items-center gap-3">
                          <div className="relative">
                            <span className="text-2xl">{c.icon || '🧹'}</span>
                            {activePowerup && <span className="absolute -top-1 -right-1 text-xs">⚡</span>}
                          </div>
                          <div>
                            <div className="font-medium">{c.name}</div>
                            <div className="text-xs text-gray-500 flex gap-1.5 items-center">
                              <span>{DIFFICULTY_LABELS[c.difficulty] || c.difficulty}</span>
                              <span>·</span>
                              {activePowerup ? (
                                <span className="text-yellow-400 font-black text-sm">
                                  ✨ ~{Math.round(c.xp_reward * activePowerup.multiplier)} XP
                                </span>
                              ) : (
                                <span>{c.xp_reward} XP</span>
                              )}
                            </div>
                          </div>
                        </div>
                        <button
                          ref={el => { tileRefs.current[c.id] = el; }}
                          onClick={() => handleAdd(c)}
                          className="px-4 py-2 bg-blue-600 hover:bg-blue-500 rounded-lg text-sm font-medium transition-colors"
                        >
                          Add
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </>
        );
      })()}

      </div>{/* ── end Column 1 ── */}

      {/* ── Column 2 (xl): weekly challenge + daily quests ──────────────────── */}
      <div className="contents xl:block xl:space-y-6">
        {/* Weekly household challenge (v0.4.6). empty:hidden avoids a phantom
            gap on weeks with no active challenge (ChallengeBanner → null). */}
        <div className="order-2 xl:order-none empty:hidden">
          <ChallengeBanner />
        </div>
        {/* Daily quests (v0.4.5) */}
        <div className="order-3 xl:order-none empty:hidden">
          <DailyQuests personId={activePerson} />
        </div>
      </div>

      {/* ── Column 3 (xl): active power-ups ─────────────────────────────────── */}
      <div className="contents xl:block xl:space-y-6">
        {activePowerups.length > 0 && (
          <div className="order-5 xl:order-none">
            <h3 className="text-lg font-semibold mb-3 flex items-center gap-2">
              ⚡ Power-ups
              <span className="text-sm text-gray-500">({activePowerups.length})</span>
            </h3>
            <div className="space-y-2">
              {activePowerups.map(p => (
                <div key={p.id} className="animate-golden-sparkle rounded-lg p-3 flex items-center gap-3">
                  <span className="text-2xl flex-shrink-0">{p.icon}</span>
                  <div className="flex-1 min-w-0">
                    <div className="font-medium text-white text-sm">{p.name}</div>
                    <div className="text-xs text-gray-400">{p.description}</div>
                    <div className="text-xs text-purple-300 mt-0.5">
                      {p.uses_remaining} use{p.uses_remaining !== 1 ? 's' : ''} remaining
                      {p.expires_at && <span className="ml-2 text-gray-500">· {timeUntilExpiry(p.expires_at)}</span>}
                    </div>
                  </div>
                  <button
                    onClick={() => handleDiscardPowerup(p.id)}
                    className="text-gray-600 hover:text-red-400 transition-colors text-lg flex-shrink-0"
                    title="Discard"
                  >🗑️</button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
