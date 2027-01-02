"""Chores – Assignment and completion endpoints."""

from __future__ import annotations
import json
import logging
from datetime import date, datetime, timedelta
from fastapi import APIRouter, HTTPException, BackgroundTasks, Request
from models import SubtaskTick, read_subtasks, read_ticks, ChoreInstance, InstanceCreate, InstanceComplete, InstanceClaim, InstanceUndo, CompleteResult, BadgeResult, PowerUp
from database import get_connection
from gamification import calculate_xp, update_streak, add_xp, check_and_award_badges, award_levelup_powerup, apply_powerup_to_xp
import pets
import undo
from notifications import (
    notify_chore_assigned,
    notify_badge_earned,
    notify_level_up,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/assignments", tags=["assignments"])


# Theirs, nobody's, or somebody else's with a smaller task for them.
_FOR_PERSON = """ AND (ci.assigned_to = ? OR ci.assigned_to IS NULL
    OR EXISTS (SELECT 1 FROM json_tree(c.subtasks) WHERE key = 'person' AND atom = ?))"""


def _row_to_instance(row) -> dict:
    d = {k: row[k] for k in row.keys() if k != "undo"}
    ticks = read_ticks(d.pop("subtasks_done", None))
    d["subtasks"] = [{**t, "done": t["name"] in ticks, "done_by": ticks.get(t["name"])}
                     for t in read_subtasks(d.pop("chore_subtasks", None))]
    if "undo" in row.keys():
        d["can_undo"] = (row["status"] == "completed" and bool(row["undo"])
                         and "after" in json.loads(row["undo"]))
    return d


@router.get("/", response_model=list[ChoreInstance])
async def list_instances(
    status: str | None = None,
    person: str | None = None,
    due_date: str | None = None,
    include_chore: bool = True,
):
    """List chore instances with optional filters."""
    conn = get_connection()
    query = """
        SELECT ci.*, c.name as chore_name, c.icon as chore_icon, c.difficulty as chore_difficulty, c.assignment_mode as chore_assignment_mode, c.xp_reward as chore_xp_reward, c.subtasks as chore_subtasks
        FROM chore_instances ci
        JOIN chores c ON ci.chore_id = c.id
        WHERE 1=1
    """
    params: list = []

    if status:
        statuses = status.split(",")
        placeholders = ",".join("?" for _ in statuses)
        query += f" AND ci.status IN ({placeholders})"
        params.extend(statuses)
    if person:
        # also what they did of somebody else's: it is in their history, with Undo
        query += _FOR_PERSON.replace("AND (", "AND (ci.completed_by = ? OR ", 1)
        params += [person, person, person]
    if due_date:
        query += " AND ci.due_date = ?"
        params.append(due_date)

    query += " ORDER BY ci.due_date ASC, c.name ASC"
    rows = conn.execute(query, params).fetchall()
    return [_row_to_instance(r) for r in rows]


@router.get("/today", response_model=list[ChoreInstance])
async def today_instances(person: str | None = None):
    """Get today's chore instances, including overdue ones from previous days."""
    today = date.today()
    conn = get_connection()
    query = """
        SELECT ci.*, c.name as chore_name, c.icon as chore_icon, c.difficulty as chore_difficulty,
               c.assignment_mode as chore_assignment_mode, c.xp_reward as chore_xp_reward, c.subtasks as chore_subtasks
        FROM chore_instances ci
        JOIN chores c ON ci.chore_id = c.id
        WHERE ci.status IN ('pending', 'claimed', 'overdue')
          AND (ci.due_date <= ?
               -- a follow-up is due the day after it spawns, but can be done right away
               -- shortcut: matches any instance of a follow-up chore due tomorrow, so one with
               -- its own schedule shows a day early; flag spawned instances if that ever exists
               OR (ci.due_date = ? AND ci.chore_id IN (SELECT followup_chore_id FROM chores)))
    """
    params: list = [today.isoformat(), (today + timedelta(days=1)).isoformat()]
    if person:
        query += _FOR_PERSON
        params += [person, person]
    query += " ORDER BY ci.due_date ASC, c.name ASC"
    rows = conn.execute(query, params).fetchall()
    return [_row_to_instance(r) for r in rows]


@router.post("/", response_model=ChoreInstance, status_code=201)
async def create_instance(body: InstanceCreate, bg: BackgroundTasks):
    """Manually create a chore instance."""
    conn = get_connection()
    # Verify chore exists
    chore = conn.execute("SELECT * FROM chores WHERE id = ?", (body.chore_id,)).fetchone()
    if not chore:
        raise HTTPException(404, "Chore not found")

    cursor = conn.execute(
        """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status, created_by)
           VALUES (?, ?, ?, 'pending', ?)""",
        (body.chore_id, body.due_date, body.assigned_to, body.created_by),
    )
    conn.commit()
    instance_id = cursor.lastrowid

    # Suppress the "assigned" notification when a user assigns a chore to themselves
    # (self-managed chores don't need a ping — the user already knows).
    if body.assigned_to and body.assigned_to != body.created_by:
        bg.add_task(notify_chore_assigned, body.assigned_to, chore["name"], body.due_date)

    row = conn.execute(
        """SELECT ci.*, c.name as chore_name, c.icon as chore_icon, c.difficulty as chore_difficulty, c.assignment_mode as chore_assignment_mode
           FROM chore_instances ci JOIN chores c ON ci.chore_id = c.id
           WHERE ci.id = ?""",
        (instance_id,),
    ).fetchone()
    return _row_to_instance(row)


@router.post("/{instance_id}/claim", response_model=ChoreInstance)
async def claim_instance(instance_id: int, body: InstanceClaim):
    """Claim an unassigned chore instance."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM chore_instances WHERE id = ?", (instance_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Instance not found")
    if row["status"] not in ("pending", "overdue"):
        raise HTTPException(400, "Can only claim pending instances")
    if row["assigned_to"] and row["assigned_to"] != body.person_id:
        raise HTTPException(400, "Instance already assigned to someone else")

    conn.execute(
        """UPDATE chore_instances
           SET assigned_to = ?, status = CASE WHEN status = 'overdue' THEN 'overdue' ELSE 'claimed' END,
               created_by = COALESCE(created_by, ?)
           WHERE id = ?""",
        (body.person_id, body.person_id, instance_id),
    )
    conn.commit()

    updated = conn.execute(
        """SELECT ci.*, c.name as chore_name, c.icon as chore_icon, c.difficulty as chore_difficulty, c.assignment_mode as chore_assignment_mode
           FROM chore_instances ci JOIN chores c ON ci.chore_id = c.id
           WHERE ci.id = ?""",
        (instance_id,),
    ).fetchone()
    return _row_to_instance(updated)


def _split_xp(conn, row, completed_by: str) -> tuple[int, dict[str, int]]:
    """The chore's base XP as (for whoever pressed Done, {helper: share}).

    Each task is worth an even part, rounded down; a task ticked by somebody
    else pays them, and the rest stays with whoever pressed Done.
    """
    names = [t["name"] for t in read_subtasks(row["chore_subtasks"])]
    ticks = read_ticks(row["subtasks_done"])
    counts: dict[str, int] = {}
    for name in names:
        who = ticks.get(name)
        if who and who != completed_by:
            counts[who] = counts.get(who, 0) + 1
    shares = {who: row["xp_reward"] * n // len(names) for who, n in counts.items()}
    return max(0, row["xp_reward"] - sum(shares.values())), shares


def _pay_helper(conn, instance_id: int, person_id: str, base_xp: int, now: str) -> dict | None:
    """Pay one helper: their streak bonus, a kept streak and any level-up reward."""
    person = conn.execute("SELECT * FROM persons WHERE entity_id = ?", (person_id,)).fetchone()
    if not person or base_xp <= 0:
        return None
    xp = calculate_xp(base_xp, streak=person["current_streak"])
    conn.execute(
        "INSERT INTO chore_shares (instance_id, person_id, xp) VALUES (?, ?, ?)",
        (instance_id, person_id, xp),
    )
    update_streak(person_id)
    new_total, new_level, leveled_up = add_xp(person_id, xp)
    if leveled_up:
        from classes import CLASS_PICK_LEVEL
        old_stage, new_stage = pets.compute_stage(person["xp_total"]), pets.compute_stage(new_total)
        conn.execute(
            "INSERT INTO pending_celebrations (person_id, payload) VALUES (?, ?)",
            (person_id, json.dumps({
                "old_level": person["level"],
                "new_level": new_level,
                "leveled_up": True,
                "new_badges": [],
                "powerup_earned": award_levelup_powerup(person_id, new_level),
                "pet_evolved": new_stage != old_stage,
                "old_stage": old_stage,
                "new_stage": new_stage,
                "class_pick_prompt": person["level"] < CLASS_PICK_LEVEL <= new_level
                                     and not person["class_id"],
                "source": "helper",
                "completed_at": now,
            }, default=str)),
        )
        conn.commit()
    return {"person_id": person_id, "name": person["name"], "xp": xp}


def apply_completion(
    conn,
    instance_row,
    completed_by: str,
    notes: str,
    *,
    bg: BackgroundTasks | None,
    suppress_followup: bool = False,
    remove_on_undo: bool = False,
    shown_in_app: bool = False,
    seen_by: str | None = None,
) -> dict:
    """Shared completion logic. Returns the same dict shape as CompleteResult."""
    row = instance_row
    if row["status"] == "completed":
        raise HTTPException(400, "Already completed")

    was_overdue = row["status"] == "overdue"
    undo.clear_expired(conn)
    undo_snapshot = undo.snapshot(conn, row)
    undo_snapshot["remove_on_undo"] = remove_on_undo

    person = conn.execute(
        "SELECT * FROM persons WHERE entity_id = ?", (completed_by,)
    ).fetchone()
    streak = person["current_streak"] if person else 0
    old_level = person["level"] if person else 1
    old_xp_total = person["xp_total"] if person else 0
    old_stage = pets.compute_stage(old_xp_total)

    early = date.fromisoformat(row["due_date"]) > date.today()
    claimed = row["assignment_mode"] == "claim" and row["assigned_to"] == completed_by
    try:
        chore_category = row["chore_category"]
    except (IndexError, KeyError):
        chore_category = None
    class_id = None
    if person:
        try:
            class_id = person["class_id"]
        except (IndexError, KeyError):
            class_id = None
    base_xp, shares = _split_xp(conn, row, completed_by)
    xp = calculate_xp(
        base_xp=base_xp,
        streak=streak,
        early=early,
        claimed=claimed,
        category=chore_category,
        class_id=class_id,
    )

    difficulty = row["chore_difficulty"] or "medium"
    powerup_multiplier, consumed_powerup = apply_powerup_to_xp(completed_by, difficulty)
    if powerup_multiplier != 1.0:
        xp = max(1, int(round(xp * powerup_multiplier, 6)))

    now = datetime.now().isoformat()
    conn.execute(
        """UPDATE chore_instances
           SET status = 'completed', completed_at = ?, completed_by = ?,
               xp_awarded = ?, notes = ?
           WHERE id = ?""",
        (now, completed_by, xp, notes, row["id"]),
    )
    conn.commit()

    new_streak, _ = update_streak(completed_by)
    new_total, new_level, leveled_up = add_xp(completed_by, xp)
    helpers = [h for h in (_pay_helper(conn, row["id"], who, share, now)
                           for who, share in shares.items()) if h]

    earned_powerup = None
    if leveled_up:
        try:
            earned_powerup = award_levelup_powerup(completed_by, new_level)
        except Exception as e:
            logger.warning("Failed to award level-up power-up: %s", e)

    try:
        pets.ensure_pet(conn, completed_by)
        old_happiness = conn.execute(
            "SELECT happiness FROM pet_states WHERE person_id = ?",
            (completed_by,),
        ).fetchone()
        prev_happiness = old_happiness["happiness"] if old_happiness else 80
        wanted = pets.fulfil_want(conn, completed_by, "chore", chore_category or "other")
        new_happiness = pets.bump_happiness(
            conn, completed_by, was_overdue=was_overdue, wanted=wanted
        )
        pet_delta = new_happiness - prev_happiness
        pets.grant_others_chore_want(conn, completed_by, chore_category or "other")
    except Exception as e:
        logger.warning("Failed to bump pet happiness: %s", e)
        new_happiness = None
        pet_delta = None

    new_badges = check_and_award_badges(completed_by)

    # Daily quest progress + possible bundle reward (v0.4.5)
    try:
        import quests as _quests
        chore_for_quests = {
            "category": chore_category,
            "assignment_mode": row["assignment_mode"],
        }
        quest_result = _quests.bump_on_completion(
            conn, completed_by, chore_for_quests, completed_at=datetime.fromisoformat(now)
        )
    except Exception as e:
        logger.warning("Daily quest bump failed for %s: %s", completed_by, e)
        quest_result = {"bumped": [], "bundle_awarded": False, "bundle_xp": 0, "bundle_tokens": 0}

    # Household challenge progress (v0.4.6)
    try:
        import challenges as _challenges
        challenge_completed = _challenges.bump_progress(
            conn,
            completed_by=completed_by,
            chore_category=chore_category,
            xp=xp + sum(h["xp"] for h in helpers),
        )
    except Exception as e:
        logger.warning("Challenge bump failed: %s", e)
        challenge_completed = None

    # Seasonal boss objective progress (v0.5.0)
    try:
        import bosses as _bosses
        boss_defeated = _bosses.bump_on_completion(
            conn, row["chore_id"], seen_by=seen_by)
    except Exception as e:
        logger.warning("Boss bump failed: %s", e)
        boss_defeated = None

    new_stage = pets.compute_stage(new_total)
    stage_changed = new_stage != old_stage

    # Class-pick prompt at level 5 — only if person hasn't picked one yet.
    from classes import CLASS_PICK_LEVEL as _PICK_LVL
    class_prompt = (
        leveled_up
        and old_level < _PICK_LVL <= new_level
        and not (class_id or "")
    )

    bundle_xp = int(quest_result.get("bundle_xp") or 0) if quest_result else 0
    bundle_tokens = int(quest_result.get("bundle_tokens") or 0) if quest_result else 0
    bundle_awarded = bool(quest_result and quest_result.get("bundle_awarded"))

    # A pending celebration replays the pop-ups on the next app load; when the
    # app already showed them from this response it would show them twice.
    if not shown_in_app and (
        leveled_up or new_badges or earned_powerup or stage_changed or class_prompt or bundle_awarded
    ):
        payload = {
            "old_level": old_level,
            "new_level": new_level,
            "leveled_up": leveled_up,
            "new_badges": new_badges,
            "powerup_earned": earned_powerup,
            "pet_evolved": stage_changed,
            "old_stage": old_stage if stage_changed else None,
            "new_stage": new_stage if stage_changed else None,
            "class_pick_prompt": class_prompt,
            "daily_bundle": bundle_awarded,
            "daily_bundle_xp": bundle_xp,
            "daily_bundle_tokens": bundle_tokens,
            "source": "shopping-hook" if bg is None else "assignment",
            "completed_at": now,
        }
        try:
            conn.execute(
                "INSERT INTO pending_celebrations (person_id, payload) VALUES (?, ?)",
                (completed_by, json.dumps(payload, default=str)),
            )
            conn.commit()
        except Exception as e:
            logger.warning("Failed to write pending celebration for %s: %s",
                           completed_by, e)

    if bg is not None:
        for badge in new_badges:
            bg.add_task(
                notify_badge_earned, completed_by, badge["name"], badge["icon"]
            )
        if leveled_up:
            bg.add_task(notify_level_up, completed_by, new_level)

    updated = conn.execute(
        """SELECT ci.*, c.name as chore_name, c.icon as chore_icon, c.difficulty as chore_difficulty, c.assignment_mode as chore_assignment_mode
           FROM chore_instances ci JOIN chores c ON ci.chore_id = c.id
           WHERE ci.id = ?""",
        (row["id"],),
    ).fetchone()

    followup_name: str | None = None
    followup_chore_id = row["followup_chore_id"]
    if followup_chore_id and not suppress_followup:
        followup_chore = conn.execute(
            "SELECT * FROM chores WHERE id = ? AND active = 1", (followup_chore_id,)
        ).fetchone()
        if followup_chore:
            # Follow-ups are due the next day so their reminder and deadline
            # don't land immediately after the parent chore is completed.
            followup_due = (date.today() + timedelta(days=1)).isoformat()
            already_exists = conn.execute(
                """SELECT id FROM chore_instances
                   WHERE chore_id = ? AND due_date = ? AND status IN ('pending', 'claimed')""",
                (followup_chore_id, followup_due),
            ).fetchone()
            if not already_exists:
                cur = conn.execute(
                    """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status)
                       VALUES (?, ?, NULL, 'pending')""",
                    (followup_chore_id, followup_due),
                )
                conn.commit()
                followup_name = followup_chore["name"]
                undo_snapshot["followup_instance_id"] = cur.lastrowid

    undo.record_after(conn, undo_snapshot)
    conn.execute(
        "UPDATE chore_instances SET undo = ? WHERE id = ?",
        (undo.dumps(undo_snapshot), row["id"]),
    )
    conn.commit()

    return {
        "instance": _row_to_instance(updated),
        "xp_awarded": xp,
        "helpers": helpers,
        "leveled_up": leveled_up,
        "old_level": old_level,
        "new_level": new_level,
        "new_streak": new_streak,
        "new_badges": [BadgeResult(**b) for b in new_badges],
        "powerup_consumed": PowerUp(**consumed_powerup) if consumed_powerup else None,
        "powerup_earned": PowerUp(**earned_powerup) if earned_powerup else None,
        "followup_triggered": followup_name is not None,
        "boss_defeated": boss_defeated,
        "followup_name": followup_name,
        "pet_happiness": new_happiness,
        "pet_delta": pet_delta,
        "pet_evolved": stage_changed,
        "pet_stage": new_stage,
        "class_pick_prompt": class_prompt,
    }


@router.post("/{instance_id}/complete", response_model=CompleteResult)
async def complete_instance(instance_id: int, body: InstanceComplete, bg: BackgroundTasks, request: Request):
    """Mark a chore instance as completed, awarding XP and checking badges."""
    conn = get_connection()
    row = conn.execute(
        """SELECT ci.*, c.xp_reward, c.assignment_mode, c.difficulty as chore_difficulty,
                  c.category as chore_category, c.followup_chore_id, c.subtasks as chore_subtasks
           FROM chore_instances ci JOIN chores c ON ci.chore_id = c.id
           WHERE ci.id = ?""",
        (instance_id,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Instance not found")
    # Who is looking, which on a shared screen is not who did it
    user = request.headers.get("X-Remote-User-Id", "")
    viewer = conn.execute(
        "SELECT entity_id FROM persons WHERE ha_user_id = ?", (user,)
    ).fetchone() if user and body.shown_in_app else None
    return apply_completion(
        conn, row, body.completed_by, body.notes, bg=bg,
        remove_on_undo=body.remove_on_undo, shown_in_app=body.shown_in_app,
        seen_by=viewer["entity_id"] if viewer else None,
    )


@router.post("/undo-last", status_code=200)
async def undo_last_completion():
    """Undo the newest completion, for "that was wrong" without an id."""
    row = get_connection().execute(
        "SELECT id FROM chore_instances WHERE status = 'completed' AND undo IS NOT NULL"
        " ORDER BY completed_at DESC LIMIT 1"
    ).fetchone()
    if not row:
        raise HTTPException(400, "There is no completion to undo.")
    return await undo_instance(row["id"], InstanceUndo())


@router.post("/{instance_id}/undo", status_code=200)
async def undo_instance(instance_id: int, body: InstanceUndo):
    """Take back a recent completion, or remove a chore scheduled by mistake.

    A completed instance gets what the completion itself changed put back
    (see undo.py); `remove_instance` also deletes the instance, for one that
    only existed to log the completion. An open instance is deleted, but only
    within undo.UNDO_MINUTES of being created so scheduler-made ones survive.
    """
    conn = get_connection()
    row = conn.execute(
        """SELECT ci.*, c.name AS chore_name FROM chore_instances ci
           JOIN chores c ON ci.chore_id = c.id WHERE ci.id = ?""",
        (instance_id,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Instance not found")
    # Said back to the user, so they hear what was taken back.
    what = {"instance_id": instance_id, "chore": row["chore_name"],
            "completed_by": row["completed_by"], "assigned_to": row["assigned_to"],
            "due_date": row["due_date"]}
    if row["status"] == "completed":
        if not row["undo"]:
            raise HTTPException(400, f"Only completions from the last {undo.UNDO_MINUTES} minutes can be undone.")
        try:
            snap = json.loads(row["undo"])
            remove = body.remove_instance or snap.get("remove_on_undo", False)
            # Undo takes the helpers' shares back too; say the whole amount.
            shares = conn.execute("SELECT COALESCE(SUM(xp), 0) FROM chore_shares WHERE instance_id = ?",
                                  (instance_id,)).fetchone()[0]
            undo.undo_completion(conn, instance_id, snap, remove_instance=remove)
        except ValueError as err:
            raise HTTPException(400, str(err)) from err
        return {"undone": "completion", **what, "xp_removed": (row["xp_awarded"] or 0) + shares, "removed": remove}
    recent = conn.execute(
        "SELECT created_at > datetime('now', ?) FROM chore_instances WHERE id = ?",
        (f"-{undo.UNDO_MINUTES} minutes", instance_id),
    ).fetchone()[0]
    if not recent:
        raise HTTPException(400, f"Only chores scheduled in the last {undo.UNDO_MINUTES} minutes can be undone.")
    conn.execute("DELETE FROM chore_instances WHERE id = ?", (instance_id,))
    conn.commit()
    return {"undone": "schedule", **what, "removed": True}


@router.post("/{instance_id}/skip", response_model=ChoreInstance)
async def skip_instance(instance_id: int):
    """Skip a chore instance (no XP awarded)."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM chore_instances WHERE id = ?", (instance_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Instance not found")
    if row["status"] == "completed":
        raise HTTPException(400, "Cannot skip a completed instance")

    conn.execute(
        "UPDATE chore_instances SET status = 'skipped' WHERE id = ?",
        (instance_id,),
    )
    conn.commit()

    updated = conn.execute(
        """SELECT ci.*, c.name as chore_name, c.icon as chore_icon, c.difficulty as chore_difficulty, c.assignment_mode as chore_assignment_mode
           FROM chore_instances ci JOIN chores c ON ci.chore_id = c.id
           WHERE ci.id = ?""",
        (instance_id,),
    ).fetchone()
    return _row_to_instance(updated)


@router.post("/{instance_id}/subtask", response_model=ChoreInstance)
async def tick_subtask(instance_id: int, body: SubtaskTick):
    """Tick or untick one of the chore's smaller tasks. Never completes the chore."""
    conn = get_connection()
    query = """SELECT ci.*, c.name as chore_name, c.icon as chore_icon, c.difficulty as chore_difficulty,
                      c.assignment_mode as chore_assignment_mode, c.subtasks as chore_subtasks
               FROM chore_instances ci JOIN chores c ON ci.chore_id = c.id
               WHERE ci.id = ?"""
    row = conn.execute(query, (instance_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Instance not found")
    if row["status"] in ("completed", "skipped"):
        raise HTTPException(400, f"This chore is already {row['status']}")
    names = [t["name"] for t in read_subtasks(row["chore_subtasks"])]
    if body.name not in names:
        raise HTTPException(400, "This chore no longer has that task")
    if body.person_id and not conn.execute(
        "SELECT 1 FROM persons WHERE entity_id = ?", (body.person_id,)
    ).fetchone():
        raise HTTPException(400, "Unknown person")

    ticks = read_ticks(row["subtasks_done"])
    if body.done:
        ticks.setdefault(body.name, body.person_id)  # whoever was first did it
    else:
        ticks.pop(body.name, None)
    conn.execute(
        "UPDATE chore_instances SET subtasks_done = ? WHERE id = ?",
        (json.dumps({n: ticks[n] for n in names if n in ticks}), instance_id),
    )
    conn.commit()
    return _row_to_instance(conn.execute(query, (instance_id,)).fetchone())


@router.post("/{instance_id}/assign", response_model=ChoreInstance)
async def assign_instance(instance_id: int, body: InstanceClaim, bg: BackgroundTasks):
    """Manually assign an instance to a person."""
    conn = get_connection()
    row = conn.execute(
        """SELECT ci.*, c.name as chore_name
           FROM chore_instances ci JOIN chores c ON ci.chore_id = c.id
           WHERE ci.id = ?""",
        (instance_id,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Instance not found")

    conn.execute(
        """UPDATE chore_instances
           SET assigned_to = ?, created_by = COALESCE(created_by, ?)
           WHERE id = ?""",
        (body.person_id, body.assigned_by, instance_id),
    )
    conn.commit()

    # Skip the assigned notification when the assigner is also the assignee.
    if body.person_id != body.assigned_by:
        bg.add_task(notify_chore_assigned, body.person_id, row["chore_name"], row["due_date"])

    updated = conn.execute(
        """SELECT ci.*, c.name as chore_name, c.icon as chore_icon, c.difficulty as chore_difficulty, c.assignment_mode as chore_assignment_mode
           FROM chore_instances ci JOIN chores c ON ci.chore_id = c.id
           WHERE ci.id = ?""",
        (instance_id,),
    ).fetchone()
    return _row_to_instance(updated)
