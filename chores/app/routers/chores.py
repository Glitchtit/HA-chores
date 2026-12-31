"""Chores – Chore CRUD endpoints."""

from __future__ import annotations
import json
from fastapi import APIRouter, HTTPException
from models import ChoreCreate, ChoreUpdate, Chore, read_subtasks, read_ticks
from database import get_connection
from scheduler import generate_instances
from gamification import validate_and_revoke_badges

router = APIRouter(prefix="/api/chores", tags=["chores"])


def _row_to_chore(row) -> dict:
    rotation = None
    if row["rotation_order"]:
        try:
            rotation = json.loads(row["rotation_order"])
        except (json.JSONDecodeError, TypeError):
            rotation = None
    return {
        **{k: row[k] for k in row.keys()},
        "rotation_order": rotation,
        "subtasks": read_subtasks(row["subtasks"]),
        "active": bool(row["active"]),
        "followup_chore_id": row["followup_chore_id"] if "followup_chore_id" in row.keys() else None,
    }


@router.get("/", response_model=list[Chore])
async def list_chores(active_only: bool = True):
    conn = get_connection()
    if active_only:
        rows = conn.execute("SELECT * FROM chores WHERE active = 1 ORDER BY name").fetchall()
    else:
        rows = conn.execute("SELECT * FROM chores ORDER BY name").fetchall()
    return [_row_to_chore(r) for r in rows]


@router.get("/{chore_id}", response_model=Chore)
async def get_chore(chore_id: int):
    conn = get_connection()
    row = conn.execute("SELECT * FROM chores WHERE id = ?", (chore_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Chore not found")
    return _row_to_chore(row)


@router.post("/", response_model=Chore, status_code=201)
async def create_chore(body: ChoreCreate):
    conn = get_connection()
    rotation_json = json.dumps(body.rotation_order) if body.rotation_order else None
    cursor = conn.execute(
        """INSERT INTO chores (name, description, icon, xp_reward, difficulty, category,
                               recurrence, estimated_minutes, assignment_mode, rotation_order,
                               followup_chore_id, subtasks)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            body.name, body.description, body.icon, body.xp_reward,
            body.difficulty, body.category, body.recurrence, body.estimated_minutes,
            body.assignment_mode, rotation_json, body.followup_chore_id,
            json.dumps([t.model_dump() for t in body.subtasks or []]),
        ),
    )
    conn.commit()
    generate_instances(days_ahead=7)
    validate_and_revoke_badges()  # new chore may invalidate all_types badges
    return await get_chore(cursor.lastrowid)


def _renamed(old: list[str], new: list[str]) -> dict[str, str]:
    """Which old task names became which new ones, so their ticks can follow.

    A name that is still there stays itself. A name that is gone follows a new
    name that differs only in capitals, or, when the list kept its length, the
    new name in its place. Anything else counts as removed.
    """
    gone = [n for n in old if n not in new]
    added = [n for n in new if n not in old]
    moves = {n: n for n in old if n in new}
    for name in gone:
        same = next((n for n in added if n.casefold() == name.casefold()), None)
        if same is None and len(old) == len(new) and new[old.index(name)] in added:
            same = new[old.index(name)]
        if same is not None:
            moves[name] = same
            added.remove(same)
    return moves


def _carry_ticks(conn, chore_id: int, old: list[str], new: list[str]) -> None:
    """Keep today's ticks (and the helper's pay) when a task is only renamed."""
    moves = _renamed(old, new)
    if all(k == v for k, v in moves.items()):
        return  # nothing renamed; ticks of removed tasks are ignored as before
    for inst in conn.execute(
        "SELECT id, subtasks_done FROM chore_instances WHERE chore_id = ? "
        "AND status IN ('pending', 'claimed', 'overdue') AND subtasks_done IS NOT NULL",
        (chore_id,),
    ).fetchall():
        ticks = read_ticks(inst["subtasks_done"])
        kept = {moves[n]: who for n, who in ticks.items() if n in moves}
        conn.execute("UPDATE chore_instances SET subtasks_done = ? WHERE id = ?",
                     (json.dumps({n: kept[n] for n in new if n in kept}), inst["id"]))


@router.put("/{chore_id}", response_model=Chore)
async def update_chore(chore_id: int, body: ChoreUpdate):
    conn = get_connection()
    existing = conn.execute("SELECT * FROM chores WHERE id = ?", (chore_id,)).fetchone()
    if not existing:
        raise HTTPException(404, "Chore not found")

    updates = {}
    for field, value in body.model_dump(exclude_unset=True).items():
        if field == "rotation_order":
            updates["rotation_order"] = json.dumps(value) if value else None
        elif field == "subtasks":
            updates["subtasks"] = json.dumps(value or [])
            _carry_ticks(conn, chore_id, [t["name"] for t in read_subtasks(existing["subtasks"])],
                         [t["name"] for t in value or []])
        elif field == "active":
            updates["active"] = 1 if value else 0
        else:
            updates[field] = value

    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [chore_id]
        conn.execute(
            f"UPDATE chores SET {set_clause}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            values,
        )
        conn.commit()

    # Revalidate revocable badges since active chore count may have changed
    if "active" in (body.model_dump(exclude_unset=True)):
        validate_and_revoke_badges()
        if not body.active:
            # A switched-off chore leaves Today, HA and the reminders: drop its
            # open instances. Completed/skipped rows stay for XP and history.
            conn.execute(
                "DELETE FROM chore_instances WHERE chore_id = ? "
                "AND status IN ('pending', 'claimed', 'overdue')",
                (chore_id,),
            )
            conn.commit()

    # If assignment mode, rotation order or recurrence changed, delete pending
    # instances so the scheduler recreates them with the correct schedule.
    sent_fields = set(body.model_dump(exclude_unset=True).keys())
    mode_changed = (
        "assignment_mode" in sent_fields
        and body.assignment_mode != existing["assignment_mode"]
    )
    recurrence_changed = (
        "recurrence" in sent_fields
        and body.recurrence != existing["recurrence"]
    )
    rotation_changed = False
    if "rotation_order" in sent_fields:
        sent_rotation = body.rotation_order or []
        try:
            stored_rotation = json.loads(existing["rotation_order"]) if existing["rotation_order"] else []
        except (json.JSONDecodeError, TypeError):
            stored_rotation = []
        rotation_changed = sent_rotation != stored_rotation
    if mode_changed or rotation_changed or recurrence_changed:
        conn.execute(
            "DELETE FROM chore_instances WHERE chore_id = ? AND status = 'pending'",
            (chore_id,),
        )
        conn.commit()
        generate_instances(days_ahead=7)

    return await get_chore(chore_id)


@router.delete("/{chore_id}", status_code=204)
async def delete_chore(chore_id: int):
    conn = get_connection()
    # Completed instances carry the XP the leaderboard counts; deleting them
    # (ON DELETE CASCADE) would take those points off this month's board.
    if conn.execute(
        "SELECT 1 FROM chore_instances WHERE chore_id = ? AND status = 'completed' LIMIT 1",
        (chore_id,),
    ).fetchone():
        raise HTTPException(409, "This chore has completions; deactivate it instead")
    conn.execute("DELETE FROM chores WHERE id = ?", (chore_id,))
    conn.commit()
