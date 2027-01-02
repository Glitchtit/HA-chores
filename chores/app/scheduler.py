"""Chores – Recurring chore scheduler and rotation logic."""

from __future__ import annotations
import json
import logging
from datetime import date, datetime, timedelta, timezone

from database import get_connection

logger = logging.getLogger(__name__)


def parse_recurrence(recurrence: str) -> dict:
    """Parse a recurrence string into a structured dict.

    Formats:
      'daily'              → every day
      'weekly:mon,thu'     → every Monday and Thursday
      'monthly:1,15'       → 1st and 15th of each month
      'biweekly:even'      → every other Friday (the one of 8 Jan 2027)
      'biweekly:odd'       → every other Friday (the one of 1 Jan 2027)
      'every:3'            → every 3 days
    """
    if not recurrence:
        return {"type": "none"}

    parts = recurrence.lower().split(":")
    rtype = parts[0].strip()

    if rtype == "daily":
        return {"type": "daily"}
    elif rtype == "weekly":
        days = [d.strip() for d in parts[1].split(",")] if len(parts) > 1 else ["mon"]
        return {"type": "weekly", "days": days}
    elif rtype == "monthly":
        dom = [int(d.strip()) for d in parts[1].split(",")] if len(parts) > 1 else [1]
        return {"type": "monthly", "days_of_month": dom}
    elif rtype == "biweekly":
        parity = parts[1].strip() if len(parts) > 1 else "even"
        return {"type": "biweekly", "parity": parity}
    elif rtype == "every":
        interval = int(parts[1]) if len(parts) > 1 else 1
        return {"type": "every", "interval": interval}
    else:
        logger.warning("Unknown recurrence format: %s", recurrence)
        return {"type": "none"}


DAY_MAP = {
    "mon": 0, "tue": 1, "wed": 2, "thu": 3,
    "fri": 4, "sat": 5, "sun": 6,
}


# Monday of ISO week 1 of 2024; biweekly parity counts weeks from here.
BIWEEKLY_EPOCH = date(2024, 1, 1)


def should_schedule_on(recurrence: str, target_date: date, anchor: date | None = None) -> bool:
    """Check if a chore should have an instance on the given date."""
    spec = parse_recurrence(recurrence)
    rtype = spec["type"]

    if rtype == "none":
        return False
    elif rtype == "daily":
        return True
    elif rtype == "weekly":
        weekday = target_date.weekday()
        return any(DAY_MAP.get(d, -1) == weekday for d in spec["days"])
    elif rtype == "monthly":
        return target_date.day in spec["days_of_month"]
    elif rtype == "biweekly":
        if target_date.weekday() != 4:  # must be Friday
            return False
        # Count whole weeks from a fixed Monday, not the ISO week number: a
        # year with 53 ISO weeks (2026, 2032) goes from odd week 53 to odd
        # week 1, which would put "odd" one week apart and "even" three.
        # Week 0 is ISO week 1 of 2024, so this matches ISO parity through
        # week 53 of 2026 and stays fortnightly after it.
        weeks = (target_date - BIWEEKLY_EPOCH).days // 7
        if spec["parity"] == "even":
            return weeks % 2 == 1
        else:
            return weeks % 2 == 0
    elif rtype == "every":
        if anchor is None:
            return True
        interval = spec["interval"]
        if interval < 1:
            interval = 1
        return target_date >= anchor and (target_date - anchor).days % interval == 0
    return False


def get_next_assignee(chore_id: int, rotation_order: list[str], before: str = "9999-12-31") -> str | None:
    """Determine the next person in rotation for a chore.

    Takes whoever has the chore's latest instance due before `before` (any
    status, including pending ones generated ahead), then rotates to the
    next person.
    """
    if not rotation_order:
        return None

    conn = get_connection()
    last = conn.execute(
        """SELECT assigned_to FROM chore_instances
           WHERE chore_id = ? AND due_date < ?
           ORDER BY due_date DESC LIMIT 1""",
        (chore_id, before),
    ).fetchone()

    if not last or not last["assigned_to"]:
        return rotation_order[0]

    try:
        idx = rotation_order.index(last["assigned_to"])
        return rotation_order[(idx + 1) % len(rotation_order)]
    except ValueError:
        return rotation_order[0]


def generate_instances(days_ahead: int = 7) -> int:
    """Generate chore instances for the next N days.

    Skips dates where an instance already exists. Returns count created.
    """
    conn = get_connection()
    chores = conn.execute(
        "SELECT * FROM chores WHERE active = 1 AND recurrence IS NOT NULL"
    ).fetchall()

    today = date.today()
    created = 0

    for chore in chores:
        try:
            rotation_order = None
            if chore["rotation_order"]:
                try:
                    rotation_order = json.loads(chore["rotation_order"])
                except (json.JSONDecodeError, TypeError):
                    rotation_order = None

            # If any overdue instance exists for this chore, don't schedule new pending
            # ones — the user must resolve the overdue instance first. A pending or
            # claimed one from a past day counts too: mark_overdue() runs after this
            # and will mark it overdue.
            has_overdue = bool(conn.execute(
                """SELECT id FROM chore_instances
                   WHERE chore_id = ?
                   AND (status = 'overdue'
                        OR (status IN ('pending', 'claimed') AND due_date < ?))
                   LIMIT 1""",
                (chore["id"], today.isoformat()),
            ).fetchone())

            anchor = None
            if chore["created_at"]:
                try:
                    # created_at is stored in UTC; the schedule compares with the
                    # local date, so convert instead of truncating the string.
                    dt = datetime.fromisoformat(str(chore["created_at"]))
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    anchor = dt.astimezone().date()
                except ValueError:
                    anchor = None

            if parse_recurrence(chore["recurrence"])["type"] == "biweekly":
                # Instances created ahead under the old ISO-week rule (0.21.3
                # and before) can sit on the wrong Friday after a 53-week
                # year: drop untouched ones (pending, nothing ticked) the rule
                # no longer covers.
                stale = [
                    r["id"] for r in conn.execute(
                        """SELECT id, due_date, subtasks_done FROM chore_instances
                           WHERE chore_id = ? AND status = 'pending' AND due_date >= ?""",
                        (chore["id"], today.isoformat()),
                    ).fetchall()
                    if not json.loads(r["subtasks_done"] or "{}")
                    and not should_schedule_on(chore["recurrence"], date.fromisoformat(r["due_date"]))
                ]
                conn.executemany(
                    "DELETE FROM chore_instances WHERE id = ?", [(i,) for i in stale]
                )

            for day_offset in range(days_ahead):
                target = today + timedelta(days=day_offset)
                target_str = target.isoformat()

                if not should_schedule_on(chore["recurrence"], target, anchor):
                    continue

                # Check if instance already exists for this date
                existing = conn.execute(
                    "SELECT id FROM chore_instances WHERE chore_id = ? AND due_date = ?",
                    (chore["id"], target_str),
                ).fetchone()
                if existing:
                    continue

                # Don't create a new pending instance while an overdue one is outstanding
                if has_overdue:
                    continue

                # Determine assignee
                assigned_to = None
                if chore["assignment_mode"] == "rotation" and rotation_order:
                    assigned_to = get_next_assignee(chore["id"], rotation_order, target_str)
                # manual and claim modes leave assigned_to as None

                conn.execute(
                    """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status)
                       VALUES (?, ?, ?, 'pending')""",
                    (chore["id"], target_str, assigned_to),
                )
                created += 1
        except ValueError as exc:
            # A stored rule the parser can't understand (legacy rows such as
            # "monthly:first" saved before validation existed) must not stop
            # the remaining chores from being scheduled.
            logger.warning(
                "Skipping chore '%s' (id=%s): invalid recurrence %r: %s",
                chore["name"], chore["id"], chore["recurrence"], exc,
            )
            continue

    conn.commit()
    logger.info("Generated %d chore instances for next %d days", created, days_ahead)
    return created


def mark_overdue() -> int:
    """Mark past-due pending/claimed instances as overdue. Returns count.

    A recurring chore keeps one overdue instance: the oldest open one from a
    past day. The scheduler creates instances a week ahead, so a missed chore
    would otherwise add an overdue copy every night; newer past copies are set
    'skipped'. Notification targets cover only instances that turned overdue.
    """
    conn = get_connection()
    today = date.today().isoformat()

    past_open = conn.execute(
        """SELECT ci.id, ci.chore_id, ci.status, ci.assigned_to,
                  c.name as chore_name, c.recurrence
           FROM chore_instances ci
           JOIN chores c ON ci.chore_id = c.id
           WHERE ci.status IN ('pending', 'claimed', 'overdue')
           AND ci.due_date < ?
           ORDER BY ci.due_date, ci.id""",
        (today,),
    ).fetchall()

    to_overdue = []
    to_skip = []
    kept_chores = set()
    for r in past_open:
        if r["recurrence"]:
            if r["chore_id"] in kept_chores:
                to_skip.append(r)
                continue
            kept_chores.add(r["chore_id"])
        if r["status"] != "overdue":
            to_overdue.append(r)

    conn.executemany(
        "UPDATE chore_instances SET status = 'skipped' WHERE id = ?",
        [(r["id"],) for r in to_skip],
    )
    conn.executemany(
        "UPDATE chore_instances SET status = 'overdue' WHERE id = ?",
        [(r["id"],) for r in to_overdue],
    )
    conn.commit()
    count = len(to_overdue)
    if count > 0:
        logger.info("Marked %d instances as overdue", count)
    if to_skip:
        logger.info("Skipped %d older copies of chores already overdue", len(to_skip))

    all_persons = []
    if any(r["assigned_to"] is None for r in to_overdue):
        all_persons = conn.execute("SELECT entity_id FROM persons").fetchall()

    targets = []
    for r in to_overdue:
        if r["assigned_to"]:
            targets.append({"person": r["assigned_to"], "chore_name": r["chore_name"]})
        else:
            for p in all_persons:
                targets.append({"person": p["entity_id"], "chore_name": r["chore_name"]})

    return count, targets


def get_streak_at_risk_persons() -> list[dict]:
    """Return persons who have an active streak but haven't completed today."""
    conn = get_connection()
    today = date.today().isoformat()
    rows = conn.execute(
        """SELECT entity_id, name, current_streak
           FROM persons
           WHERE current_streak > 0
           AND (last_completion_date IS NULL OR last_completion_date < ?)""",
        (today,),
    ).fetchall()
    return [{"entity_id": r["entity_id"], "name": r["name"], "streak": r["current_streak"]} for r in rows]


def get_weekly_summary_data() -> list[dict]:
    """Compute weekly summary stats for each person."""
    conn = get_connection()
    week_start = (date.today() - timedelta(days=7)).isoformat()

    persons = conn.execute("SELECT entity_id, name, xp_total FROM persons").fetchall()
    if not persons:
        return []

    # Find leader
    leader = max(persons, key=lambda p: p["xp_total"])

    summaries = []
    for p in persons:
        completed = conn.execute(
            """SELECT COUNT(*) as cnt FROM chore_instances
               WHERE completed_by = ? AND status = 'completed'
               AND due_date >= ? AND due_date < ?""",
            (p["entity_id"], week_start, date.today().isoformat()),
        ).fetchone()["cnt"]

        total = conn.execute(
            """SELECT COUNT(*) as cnt FROM chore_instances
               WHERE (assigned_to = ? OR completed_by = ?)
               AND due_date >= ? AND due_date < ?""",
            (p["entity_id"], p["entity_id"], week_start, date.today().isoformat()),
        ).fetchone()["cnt"]

        xp_earned = conn.execute(
            """SELECT COALESCE(SUM(xp), 0) as total FROM xp_earned
               WHERE person_id = ?
               AND completed_at >= ?""",
            (p["entity_id"], week_start),
        ).fetchone()["total"]

        summaries.append({
            "entity_id": p["entity_id"],
            "completed": completed,
            "total": max(total, completed),
            "xp_earned": xp_earned,
            "leader_name": leader["name"],
            "leader_xp": leader["xp_total"],
        })

    return summaries


def check_perfect_week(person_entity_id: str) -> bool:
    """Check if a person completed all assigned chores for the past 7 days."""
    conn = get_connection()
    week_start = (date.today() - timedelta(days=7)).isoformat()

    assigned = conn.execute(
        """SELECT COUNT(*) as cnt FROM chore_instances
           WHERE assigned_to = ? AND due_date >= ? AND due_date < ?""",
        (person_entity_id, week_start, date.today().isoformat()),
    ).fetchone()["cnt"]

    if assigned == 0:
        return False

    completed = conn.execute(
        """SELECT COUNT(*) as cnt FROM chore_instances
           WHERE assigned_to = ? AND due_date >= ? AND due_date < ?
           AND status = 'completed'""",
        (person_entity_id, week_start, date.today().isoformat()),
    ).fetchone()["cnt"]

    return completed >= assigned
