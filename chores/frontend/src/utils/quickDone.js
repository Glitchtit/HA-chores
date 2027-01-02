// Done now (api.doNow): finish an occurrence that is already open
// instead of adding a new one, so ticks on it (and the helpers' share) count.
// Takes one due today or earlier that has a tick, or is the person's own or
// nobody's; ticked first, then own or nobody's, then the oldest.
export function pickOpenInstance(instances, choreId, person, today) {
  const ticked = i => (i.subtasks || []).some(t => t.done);
  const mine = i => !i.assigned_to || i.assigned_to === person;
  const open = (instances || []).filter(i =>
    i.chore_id === choreId && ['pending', 'claimed', 'overdue'].includes(i.status)
    && i.due_date <= today && (ticked(i) || mine(i)));
  const rank = i => (ticked(i) ? 0 : 2) + (mine(i) ? 0 : 1);
  open.sort((a, b) => rank(a) - rank(b) || a.due_date.localeCompare(b.due_date));
  return open[0] || null;
}
