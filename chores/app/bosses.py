"""Chores – bosses: what grows out of chores left undone.

`arrive` lets one in when a chore is LATE_ALONE days late, or LATE_TOGETHER[0] chores are
LATE_TOGETHER[1] days late. The type of the most overdue chore decides which boss it is, and the
late chores are its health: each one done is a hit. Beaten, it pays everyone coins and a thing
for their pet; after STAYS days it leaves by itself. Then it is quiet for RESTS days.
Bosses made through the API follow the same life.
"""

from __future__ import annotations
import json
import logging
from datetime import date, datetime, timedelta

logger = logging.getLogger(__name__)

LATE_ALONE = 7
LATE_TOGETHER = (3, 3)  # chores, days
STAYS = 7
RESTS = 14
HITS = (4, 6)  # filled up to the first with chores of its type that are due, never more than the second
COINS = 30

# chore category → (name, what its pet reward is)
BOSSES = {
    "dishes":   ("Dishzilla",        "hat_teacup"),
    "laundry":  ("Laundry Ogre", "hat_basket"),
    "cleaning": ("Dust Yeti",        "bg_aurora"),
    "trash":    ("Trash Titan",      "hat_lid"),
    "cooking":  ("Old Cauldron",     "hat_saucepan"),
    "upkeep":   ("Rust Golem",       "hat_hardhat"),
    "other":    ("Moss Golem",       "hat_laurel"),
}


def get_active(conn) -> dict | None:
    """Return the currently-active boss event (within window, status='active')."""
    today_str = date.today().isoformat()
    row = conn.execute(
        """SELECT * FROM boss_events
           WHERE status = 'active' AND start_date <= ? AND end_date >= ?
           ORDER BY id DESC LIMIT 1""",
        (today_str, today_str),
    ).fetchone()
    return dict(row) if row else None


def get_with_objectives(conn, boss_id: int) -> dict | None:
    """Return a boss event row plus its objectives (with chore names and the open instance to complete)."""
    row = conn.execute("SELECT * FROM boss_events WHERE id = ?", (boss_id,)).fetchone()
    if not row:
        return None
    objs = conn.execute(
        """SELECT bo.id, bo.chore_id, bo.target_count, bo.progress, bo.sort_order,
                  c.name AS chore_name, c.icon AS chore_icon, c.category AS chore_category,
                  ci.id AS instance_id, ci.assigned_to, ci.due_date, ci.status
           FROM boss_objectives bo
           JOIN chores c ON c.id = bo.chore_id
           LEFT JOIN chore_instances ci ON ci.id = (
               SELECT id FROM chore_instances WHERE chore_id = bo.chore_id
                 AND status IN ('pending', 'claimed', 'overdue') ORDER BY due_date, id LIMIT 1)
           WHERE bo.boss_id = ?
           ORDER BY bo.sort_order, bo.id""",
        (boss_id,),
    ).fetchall()
    return {**dict(row), "objectives": [dict(o) for o in objs]}


def _tell(conn, person_id: str, news: dict) -> None:
    """Something to show this person when they next open the app."""
    conn.execute(
        "INSERT INTO pending_celebrations (person_id, payload) VALUES (?, ?)",
        (person_id, json.dumps({**news, "source": "boss", "completed_at": datetime.now().isoformat()})),
    )


def _people(conn) -> list[str]:
    return [r["entity_id"] for r in conn.execute("SELECT entity_id FROM persons").fetchall()]


def forget_arrival(conn, boss_id: int) -> None:
    """Who has not seen it come need not hear of it once it is gone."""
    # Deleted and not marked seen: undo puts back deleted rows
    conn.execute(
        "DELETE FROM pending_celebrations WHERE seen_at IS NULL AND json_extract(payload, '$.boss_arrived.id') = ?",
        (boss_id,),
    )


def _defeat_if_done(conn, boss: dict, seen_by: str | None = None) -> dict | None:
    """Beat the boss when it has no hits left: coins and its reward for everyone, and the news
    for everyone but `seen_by`, who sees it happen. Returns the boss with what was won."""
    left = conn.execute(
        "SELECT COUNT(*) AS total, COALESCE(SUM(progress < target_count), 0) AS open FROM boss_objectives WHERE boss_id = ?",
        (boss["id"],),
    ).fetchone()
    if not left["total"] or left["open"]:
        return None
    if not conn.execute(
        "UPDATE boss_events SET status = 'defeated' WHERE id = ? AND status = 'active'", (boss["id"],)
    ).rowcount:
        return None
    forget_arrival(conn, boss["id"])
    cosmetic = conn.execute(
        "SELECT id, name, slot FROM cosmetics WHERE id = ?", (boss["reward_cosmetic_id"],)
    ).fetchone()
    won = {"id": boss["id"], "name": boss["name"], "category": boss["category"], "coins": COINS, "reward": None}
    shown = won
    for pid in _people(conn):
        mine = dict(won)
        if cosmetic and conn.execute(
            "INSERT OR IGNORE INTO person_cosmetics (person_id, cosmetic_id, equipped) VALUES (?, ?, 0)",
            (pid, cosmetic["id"]),
        ).rowcount:
            mine["reward"] = dict(cosmetic)
        if boss["reward_badge_id"]:
            conn.execute(
                "INSERT OR IGNORE INTO person_badges (person_id, badge_id) VALUES (?, ?)",
                (pid, boss["reward_badge_id"]),
            )
        conn.execute("UPDATE persons SET tokens = COALESCE(tokens, 0) + ? WHERE entity_id = ?", (COINS, pid))
        if pid == seen_by or (seen_by is None and mine["reward"]):
            shown = mine
        if pid != seen_by:
            _tell(conn, pid, {"boss_defeated": mine})
    conn.commit()
    return {**boss, **shown, "status": "defeated"}


def bump_on_completion(conn, chore_id: int, seen_by: str | None = None) -> dict | None:
    """A chore is done: a hit if it is one of the boss's. Returns the boss when that beat it."""
    boss = get_active(conn)
    if not boss:
        return None
    hit = conn.execute(
        """UPDATE boss_objectives SET progress = progress + 1
           WHERE boss_id = ? AND chore_id = ? AND progress < target_count""",
        (boss["id"], chore_id),
    ).rowcount
    conn.commit()
    return _defeat_if_done(conn, boss, seen_by) if hit else None


def tick(conn, today: date | None = None) -> dict:
    """Start planned bosses, let go of chores that were switched off, and see off bosses whose time is up."""
    today_str = (today or date.today()).isoformat()
    # A switched-off or deleted chore can't be done any more: without this the boss could not be beaten
    conn.execute(
        """DELETE FROM boss_objectives WHERE progress < target_count
           AND boss_id IN (SELECT id FROM boss_events WHERE status = 'active')
           AND chore_id IN (SELECT id FROM chores WHERE active = 0)"""
    )
    expired = 0
    for row in conn.execute("SELECT * FROM boss_events WHERE status = 'active'").fetchall():
        boss = dict(row)
        empty = not conn.execute("SELECT 1 FROM boss_objectives WHERE boss_id = ?", (boss["id"],)).fetchone()
        if not empty and _defeat_if_done(conn, boss):
            continue
        if empty or boss["end_date"] < today_str:
            conn.execute("UPDATE boss_events SET status = 'expired' WHERE id = ?", (boss["id"],))
            forget_arrival(conn, boss["id"])
            if not empty:
                for pid in _people(conn):
                    _tell(conn, pid, {"boss_left": {k: boss[k] for k in ("id", "name", "category")}})
            expired += 1
    expired += conn.execute(
        "UPDATE boss_events SET status = 'expired' WHERE status = 'upcoming' AND end_date < ?", (today_str,)
    ).rowcount
    activated = conn.execute(
        "UPDATE boss_events SET status = 'active' WHERE status = 'upcoming' AND start_date <= ?", (today_str,)
    ).rowcount
    conn.commit()
    return {"activated": activated, "expired": expired}


def arrive(conn, today: date | None = None) -> dict | None:
    """Let a boss in if chores have been left too long (see the top of the file). Returns the new boss."""
    today = today or date.today()
    end = (today + timedelta(days=STAYS - 1)).isoformat()
    last = conn.execute(
        "SELECT MAX(end_date) AS day FROM boss_events WHERE status IN ('defeated', 'expired')"
    ).fetchone()["day"]
    if last and today <= date.fromisoformat(last[:10]) + timedelta(days=RESTS):
        return None
    if conn.execute(
        "SELECT 1 FROM boss_events WHERE status = 'active' OR (status = 'upcoming' AND start_date <= ?)", (end,)
    ).fetchone():
        return None
    late = conn.execute(
        """SELECT c.id, c.name, c.category,
                  CAST(julianday(?) - julianday(MIN(ci.due_date)) AS INTEGER) AS days
           FROM chore_instances ci JOIN chores c ON c.id = ci.chore_id
           WHERE ci.status = 'overdue' AND c.active = 1
           GROUP BY c.id ORDER BY days DESC, c.id""",
        (today.isoformat(),),
    ).fetchall()
    many, days = LATE_TOGETHER
    if not late or (late[0]["days"] < LATE_ALONE and sum(r["days"] >= days for r in late) < many):
        return None

    worst = late[0]
    category = worst["category"] if worst["category"] in BOSSES else "other"
    name, reward = BOSSES[category]
    chores = [r["id"] for r in late[:HITS[1]]]
    if len(chores) < HITS[0]:
        marks = ",".join("?" * len(chores))
        chores += [r["id"] for r in conn.execute(
            f"""SELECT c.id FROM chore_instances ci JOIN chores c ON c.id = ci.chore_id
                WHERE ci.status IN ('pending', 'claimed') AND ci.due_date <= ? AND c.active = 1
                  AND c.category = ? AND c.id NOT IN ({marks})
                GROUP BY c.id ORDER BY MIN(ci.due_date), c.id LIMIT ?""",
            (end, worst["category"], *chores, HITS[0] - len(chores)),
        ).fetchall()]
    boss_id = conn.execute(
        """INSERT INTO boss_events (name, description, category, start_date, end_date, status, reward_cosmetic_id)
           VALUES (?, ?, ?, ?, ?, 'active', (SELECT id FROM cosmetics WHERE id = ?))""",
        (name, f"{worst['name']} was {worst['days']} days late", category, today.isoformat(), end, reward),
    ).lastrowid
    conn.executemany(
        "INSERT INTO boss_objectives (boss_id, chore_id, target_count, sort_order) VALUES (?, ?, 1, ?)",
        [(boss_id, c, i) for i, c in enumerate(chores)],
    )
    boss = get_with_objectives(conn, boss_id)
    news = {**{k: boss[k] for k in ("id", "name", "category", "description")}, "hits": len(chores)}
    for pid in _people(conn):
        _tell(conn, pid, {"boss_arrived": news})
    conn.commit()
    logger.info("Boss arrived: %s (%s)", name, boss["description"])
    return boss
