# Checklist inside a chore — implementation plan

**Goal:** a chore can hold smaller tasks that are ticked off per occurrence.
**Spec:** `docs/superpowers/specs/2026-12-30-chore-checklist-design.md` (limits, rules and non-goals)
**Execution:** in one session by Claude; Thomas asked for build and release directly.

## Review focus

- The list is edited while an occurrence is open: the other ticks stay, a removed task cannot be ticked.
- Two quick ticks: both are kept. Each request changes one task, never the whole list.
- An update that does not mention `subtasks` leaves the list alone.
- Long chore names on a phone: the Done button stays beside the name.

## Task 1: backend (`app/tests/test_subtasks.py`, `database.py`, `models.py`, `routers/chores.py`, `routers/assignments.py`)

- [x] Failing tests for every rule in the spec
- [x] Columns `chores.subtasks` and `chore_instances.subtasks_done`
- [x] `ChoreCreate/ChoreUpdate/Chore.subtasks: list[str]`, cleaned by `clean_subtasks()`
- [x] `ChoreInstance.subtasks: list[{name, done}]` from the list, today and tick endpoints
- [x] `POST /api/assignments/{id}/subtask` with `{name, done}`

## Task 2: frontend (`api.js`, `components/Checklist.jsx`, `Dashboard.jsx`, `MyChores.jsx`, `ChoreList.jsx`)

- [x] `setSubtask(id, name, done)`; `<Checklist instance addToast />`, used by both screens
- [x] "Smaller tasks" box in the chore form
- [x] Look at it in a browser at phone width

## Task 3: release 0.20.0

- [x] Changelog, version, all test suites, push, umbrella pointer, update the add-on, fill in "Weekend reset"
