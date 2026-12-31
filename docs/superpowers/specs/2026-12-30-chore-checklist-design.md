# Checklist inside a chore — design (Chores 0.20.0)

From the list "Upgrades for Chores app": break a bigger chore, such as "Weekend reset", into smaller tasks.

**Why:** a big chore should be easier to start, and show how far along it is. (Claude's assumption, stated to Thomas and not corrected.)

## Approaches

- **A. Checklist inside the chore — picked by Thomas.** Smallest change; XP, streaks, quests and undo stay as they are. If two people share the chore, only the one who presses Done gets the XP.
- **B. Checklist with XP per task.** Fairer when shared, but streaks, quests, badges and undo all assume one person finishes a chore once. Can be built on A later.
- **C. Link existing chores together.** Reuses chores, but makes the day's list longer.

## What it does

- The chore form gets a "Smaller tasks" box, one task per line. Empty means no checklist.
- On the Dashboard (Today's Chores) and in My Chores, an open chore with tasks shows them as checkboxes, plus a count such as 2/3.
- Anyone in the household can tick or untick a task. As with the chore itself, a chore assigned to someone shows only in that person's view. Ticks are saved, and each new occurrence starts unticked.
- Done works with tasks left unticked, and ticking the last task does not complete the chore. XP goes to whoever presses Done, as today.
- Undoing a completion brings the chore back with its ticks.

## How (Claude's calls)

- `chores.subtasks`: JSON list of task names. `chore_instances.subtasks_done`: JSON list of the ticked names. Both are added by the existing column migration; existing rows have no checklist.
- An open chore shows the chore's current list. Rename a task and its tick follows when only capitals changed, or when the list kept its length and the new name is in the old one's place (0.21.3, since ticks pay helpers); otherwise its tick is lost. The other ticks stay.
- The server trims names and drops blanks and duplicates. Limits: 20 tasks, 100 characters each.
- `POST /api/assignments/{id}/subtask` with `{name, done}`. 404 for an unknown occurrence, 400 for an unknown task or a completed or skipped occurrence.
- One shared `Checklist` component for both screens. Real checkboxes with labels, so they work by keyboard and screen reader.
- Tests: saving and cleaning the list, tick and untick, a fresh list per occurrence, the refused cases, completing with unticked tasks, ticks surviving undo.

## Not included

XP per task, assigning single tasks, reordering by drag, AI breakdown, and showing tasks in the Home Assistant to-do list or actions. The integration is not changed. Saved chores are not changed either: the tasks for "Weekend reset" are added after release.

# Follow-up: shared tasks (Chores 0.21.0, integration 0.5.27)

Approved by Thomas on 2026-12-31. Replaces "Not included" above for XP per task, assigning single tasks and the to-do lists.

- **People.** A task can have a person, picked in the chore form; without one it belongs to whoever has the chore. A chore with a task for you shows in your Today and My Chores. Only its own person gets Done and Skip there.
- **XP.** Paid when Done is pressed, never at a tick (paying at the tick would mean taking level-ups back on an untick). The chore's XP is split evenly over its tasks; a task ticked by somebody else pays that person. The rest goes to whoever presses Done, and is at least 1 XP. A helper gets their own streak bonus, a leaderboard entry, a kept streak and the usual level-up reward. Quests, badges, class bonus and power-up use count only for whoever presses Done. Undo takes all of it back.
- **To-do lists.** Each open task is its own line in the list of the person it belongs to, "Clear sofa table (Weekend reset)". Checking it off ticks it for that person. It cannot be deleted there.
- **Storage.** `chores.subtasks` holds `{name, person}` and `subtasks_done` maps a name to who ticked it; both still read the 0.20.0 form. `chore_shares` keeps the helpers' XP, and the view `xp_earned` is what every XP sum reads.
- **Not included:** a reminder notification for a single task.
