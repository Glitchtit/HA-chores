"""Chores – Pet state logic (happiness, cleanliness, mood, household aggregate).

Cleanliness is NOT stored; it's derived from `chore_instances.status='overdue'` on
read so it can't drift. Happiness is persisted (accumulates from bumps, decays
daily).
"""

from __future__ import annotations

import json
import os
import sqlite3

# ── Tuning constants (one-line changes for later balance work) ────────────────
HAPPINESS_BUMP = 5
HAPPINESS_OVERDUE_BONUS = 2
HAPPINESS_DAILY_DECAY = 3
CLEANLINESS_PER_OVERDUE = 10
HAPPINESS_WANT_BONUS = 10
COMPANY_LOST_PER_HOUR = 2

CATEGORIES = ("dishes", "laundry", "cleaning", "trash", "cooking", "upkeep", "other")
DESIGNS = ("orange_black", "blue_black")
DEFAULT_DESIGN = "orange_black"

# ── Evolution stages (XP thresholds, ascending) ──────────────────────────────
STAGES = ("egg", "baby", "teen", "adult", "mythic")
_STAGE_THRESHOLDS = ((200, "egg"), (800, "baby"), (2000, "teen"), (5000, "adult"))


def compute_stage(xp_total: int) -> str:
    """Map a person's lifetime XP to their pet's evolution stage."""
    xp = xp_total or 0
    for limit, name in _STAGE_THRESHOLDS:
        if xp <= limit:
            return name
    return "mythic"


def _empty_mess_counts() -> dict[str, int]:
    return {c: 0 for c in CATEGORIES}


# ── Happiness ─────────────────────────────────────────────────────────────────

def ensure_pet(conn: sqlite3.Connection, person_id: str) -> None:
    """Create a pet_states row for this person if one doesn't exist."""
    conn.execute(
        "INSERT OR IGNORE INTO pet_states (person_id) VALUES (?)",
        (person_id,),
    )
    conn.commit()


def bump_happiness(
    conn: sqlite3.Connection,
    person_id: str,
    *,
    was_overdue: bool = False,
    wanted: bool = False,
) -> int:
    """Increase this pet's happiness after a chore completion. `wanted` is
    True when the chore was the one the pet was wishing for.

    Returns the new clamped happiness value.
    """
    ensure_pet(conn, person_id)
    row = conn.execute(
        "SELECT happiness FROM pet_states WHERE person_id = ?", (person_id,)
    ).fetchone()
    current = row["happiness"] if row else 80
    delta = HAPPINESS_BUMP + (HAPPINESS_OVERDUE_BONUS if was_overdue else 0)
    if wanted:
        delta += HAPPINESS_WANT_BONUS
    new_val = min(100, current + delta)
    conn.execute(
        """UPDATE pet_states
           SET happiness = ?,
               last_bump_at = CURRENT_TIMESTAMP,
               last_tick_at = CURRENT_TIMESTAMP
           WHERE person_id = ?""",
        (new_val, person_id),
    )
    conn.commit()
    return new_val


def decay_all(conn: sqlite3.Connection) -> int:
    """Apply daily happiness decay to every pet based on elapsed whole days since
    last_tick_at. Multi-day absences decay once, not compounded.

    last_tick_at is then set to the start of the current local day (in UTC),
    not to now: the scheduler's midnight tick drifts by a few minutes, so a
    tick at 00:03 after one at 00:10 is under 24 h and would skip a night.

    Returns the number of pets that were decayed.
    """
    rows = conn.execute(
        """SELECT person_id, happiness,
                  CAST((julianday('now') - julianday(last_tick_at)) AS INTEGER) AS days_elapsed
           FROM pet_states"""
    ).fetchall()
    affected = 0
    for r in rows:
        days = max(0, int(r["days_elapsed"] or 0))
        if days < 1:
            continue
        new_val = max(0, (r["happiness"] or 0) - HAPPINESS_DAILY_DECAY * days)
        conn.execute(
            """UPDATE pet_states
               SET happiness = ?,
                   last_tick_at = datetime(date('now', 'localtime'), 'utc')
               WHERE person_id = ?""",
            (new_val, r["person_id"]),
        )
        affected += 1
    if affected:
        conn.commit()
    return affected


# ── Cleanliness (derived from chore_instances.status='overdue') ───────────────

def _mess_from_rows(rows) -> tuple[int, dict[str, int]]:
    counts = _empty_mess_counts()
    total = 0
    for r in rows:
        cat = r["category"] if "category" in r.keys() else None
        cat = cat if cat in counts else "other"
        counts[cat] += 1
        total += 1
    score = max(0, 100 - CLEANLINESS_PER_OVERDUE * total)
    return score, counts


def compute_cleanliness(
    conn: sqlite3.Connection, person_id: str
) -> tuple[int, dict[str, int]]:
    """Cleanliness score for one person. Only counts overdue instances assigned
    to them — unassigned overdue chores dirty only the shared household house."""
    rows = conn.execute(
        """SELECT c.category FROM chore_instances ci
           JOIN chores c ON ci.chore_id = c.id
           WHERE ci.status = 'overdue' AND ci.assigned_to = ?""",
        (person_id,),
    ).fetchall()
    return _mess_from_rows(rows)


def compute_household_cleanliness(
    conn: sqlite3.Connection,
) -> tuple[int, dict[str, int]]:
    """Shared-house cleanliness. Includes all overdue instances — assigned and
    unassigned. This is the 'common area' of the household view."""
    rows = conn.execute(
        """SELECT c.category FROM chore_instances ci
           JOIN chores c ON ci.chore_id = c.id
           WHERE ci.status = 'overdue'"""
    ).fetchall()
    return _mess_from_rows(rows)


# ── Mood ──────────────────────────────────────────────────────────────────────

def mood_from(happiness: int, cleanliness: int) -> str:
    """Server-side mood derivation so the HA sensor and UI agree."""
    avg = (happiness + cleanliness) / 2
    if avg >= 80:
        return "ecstatic"
    if avg >= 50:
        return "happy"
    if avg >= 30:
        return "meh"
    return "sad"


# ── Mind (written by pet_brain, v0.9.0) ───────────────────────────────────────

def option(name: str) -> str:
    """One add-on option as text; empty when unset or unreadable."""
    try:
        with open(os.environ.get("OPTIONS_PATH", "/data/options.json")) as f:
            return str(json.load(f).get(name) or "").strip()
    except (OSError, ValueError):
        return ""


def ai_url() -> str:
    """Base URL of the local AI server; empty means the pets do not think."""
    return option("ai_url").rstrip("/").removesuffix("/v1")


def mind_row(conn: sqlite3.Connection, person_id: str) -> sqlite3.Row:
    """This pet's mind and hours since its last chat, thought and want."""
    conn.execute("INSERT OR IGNORE INTO pet_minds (person_id) VALUES (?)", (person_id,))
    conn.commit()
    return conn.execute(
        """SELECT *,
                  (julianday('now') - julianday(last_chat_at)) * 24 AS chat_hours,
                  (julianday('now') - julianday(thought_at)) * 24 AS thought_hours,
                  (julianday('now') - julianday(want_at)) * 24 AS want_hours
           FROM pet_minds WHERE person_id = ?""",
        (person_id,),
    ).fetchone()


def company_from(chat_hours: float) -> int:
    return max(0, min(100, round(100 - COMPANY_LOST_PER_HOUR * chat_hours)))


def fulfil_want(
    conn: sqlite3.Connection, person_id: str, kind: str, target: str = ""
) -> bool:
    """Clear this pet's want if this is what it wished for."""
    cur = conn.execute(
        """UPDATE pet_minds
           SET want_kind = NULL, want_target = NULL, want_text = NULL, want_at = NULL
           WHERE person_id = ? AND want_kind = ? AND want_target = ?""",
        (person_id, kind, target),
    )
    conn.commit()
    return cur.rowcount > 0


def grant_others_chore_want(conn: sqlite3.Connection, completed_by: str, category: str) -> None:
    """A pet wishes for somebody to do a chore, so anyone in the house can grant it."""
    for r in conn.execute(
        """SELECT person_id FROM pet_minds
           WHERE want_kind = 'chore' AND want_target = ? AND person_id != ?""",
        (category, completed_by),
    ).fetchall():
        conn.execute(
            """UPDATE pet_states
               SET happiness = MIN(100, happiness + ?), last_bump_at = CURRENT_TIMESTAMP
               WHERE person_id = ?""",
            (HAPPINESS_WANT_BONUS, r["person_id"]),
        )
        fulfil_want(conn, r["person_id"], "chore", category)


def _want_hint(conn: sqlite3.Connection, mind: sqlite3.Row) -> str | None:
    """How to grant the want; the pet's own words can be too poetic to tell."""
    if mind["want_kind"] == "chat":
        return "Chat with your pet"
    if mind["want_kind"] == "chore":
        return f"Do a {mind['want_target']} chore"
    if mind["want_kind"] == "item":
        item = conn.execute(
            "SELECT name FROM cosmetics WHERE id = ?", (mind["want_target"],)
        ).fetchone()
        return f"Buy {item['name']} in the shop" if item else None
    return None


def _mind_view(conn: sqlite3.Connection, person_id: str) -> dict | None:
    if not ai_url():
        return None
    mind = mind_row(conn, person_id)
    seen = pet_senses.presence(conn, person_id)
    unread = conn.execute(
        """SELECT COUNT(*) FROM pet_messages
           WHERE person_id = ? AND with_person = person_id
             AND sender IS NULL AND seen_at IS NULL""",
        (person_id,),
    ).fetchone()[0]
    return {
        "personality": mind["personality"],
        "interests": json.loads(mind["interests"]),
        "thought": mind["thought"],
        "want": mind["want_text"],
        "want_hint": _want_hint(conn, mind),
        "company": company_from(mind["chat_hours"]),
        "unread": unread,
        "away": pet_world.away(conn, person_id),
        "tricks": [t["id"] for t in pet_world.tricks(conn, person_id) if t["learned"]],
        "friends": pet_world.friends(conn, person_id),
        "hobbies": [{k: h[k] for k in ("id", "name", "emoji", "place", "moves", "line", "strength")}
                    for h in pet_hobbies.hobbies(conn, person_id)],
        "feelings": pet_feelings.feelings(conn, person_id),
        "owner_home": seen["home"],
        "owner_since": seen["since"],
    }


# ── Views ─────────────────────────────────────────────────────────────────────

def _pet_row(conn: sqlite3.Connection, person_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM pet_states WHERE person_id = ?", (person_id,)
    ).fetchone()


def set_design(conn: sqlite3.Connection, person_id: str, design: str) -> str:
    """Persist the chosen axolotl design for this person. Raises ValueError on
    an unknown design."""
    if design not in DESIGNS:
        raise ValueError(f"unknown pet design: {design!r}")
    ensure_pet(conn, person_id)
    conn.execute(
        "UPDATE pet_states SET pet_design = ? WHERE person_id = ?",
        (design, person_id),
    )
    conn.commit()
    return design


def set_name(conn: sqlite3.Connection, person_id: str, name: str) -> str | None:
    """Persist a custom pet name for this person. Pass empty string to clear."""
    ensure_pet(conn, person_id)
    stored = name.strip() if name else None
    conn.execute(
        "UPDATE pet_states SET pet_name = ? WHERE person_id = ?",
        (stored, person_id),
    )
    conn.commit()
    return stored


def _state_design(state: sqlite3.Row | None) -> str:
    if state is None:
        return DEFAULT_DESIGN
    # Row access via key is tolerant of missing columns on very old rows.
    try:
        val = state["pet_design"]
    except (IndexError, KeyError):
        val = None
    return val if val in DESIGNS else DEFAULT_DESIGN


def get_pet_view(conn: sqlite3.Connection, person_id: str) -> dict:
    """Build the per-person pet response."""
    ensure_pet(conn, person_id)
    state = _pet_row(conn, person_id)
    happiness = state["happiness"] if state else 80
    emoji = state["pet_emoji"] if state else "🐶"
    last_bump = state["last_bump_at"] if state else None
    pet_name = state["pet_name"] if state else None
    cleanliness, mess_counts = compute_cleanliness(conn, person_id)
    person_row = conn.execute(
        "SELECT xp_total, tokens FROM persons WHERE entity_id = ?", (person_id,)
    ).fetchone()
    xp_total = person_row["xp_total"] if person_row else 0
    tokens = (person_row["tokens"] if person_row else 0) or 0
    stage = compute_stage(xp_total)
    # Pull currently-equipped cosmetics (graceful if the table isn't there in tests)
    equipped: dict[str, dict] = {}
    try:
        rows = conn.execute(
            """SELECT c.* FROM cosmetics c
               JOIN person_cosmetics pc ON pc.cosmetic_id = c.id
               WHERE pc.person_id = ? AND pc.equipped = 1""",
            (person_id,),
        ).fetchall()
        equipped = {r["slot"]: dict(r) for r in rows}
    except sqlite3.OperationalError:
        equipped = {}
    return {
        "person_id": person_id,
        "pet_emoji": emoji,
        "pet_design": _state_design(state),
        "pet_name": pet_name,
        "stage": stage,
        "tokens": tokens,
        "equipped": equipped,
        "happiness": happiness,
        "cleanliness": cleanliness,
        "mess_counts": mess_counts,
        "mood": mood_from(happiness, cleanliness),
        "last_bump_at": last_bump,
        "mind": _mind_view(conn, person_id),
    }


def get_household_view(conn: sqlite3.Connection) -> dict:
    """Build the household response — per-person pets + shared-house aggregate."""
    persons = conn.execute(
        "SELECT entity_id FROM persons ORDER BY name ASC"
    ).fetchall()
    pets = [get_pet_view(conn, p["entity_id"]) for p in persons]
    shared_score, shared_counts = compute_household_cleanliness(conn)
    return {
        "pets": pets,
        "shared": {
            "cleanliness": shared_score,
            "mess_counts": shared_counts,
        },
        # what hangs on the wall, and the new ones still lying on the floor
        "framed": pet_paintings.framed(conn),
        "floor_paintings": pet_paintings.on_floor(conn),
        "bubbles": pet_jar.count(conn),
        # what the pets said to each other lately, when they can think at all
        "talks": pet_world.recent_talks(conn) if ai_url() else [],
        # what the pets notice of the real house, and the rituals they keep
        "house": pet_senses.latest(),
        "rituals": [{k: r[k] for k in ("id", "text", "a", "b", "place", "moves", "hour")}
                    for r in pet_culture.rituals(conn)] if ai_url() else [],
    }


import pet_world  # noqa: E402  (pet_world imports STAGES from this module)
import pet_hobbies  # noqa: E402  (same cycle as pet_world)
import pet_culture  # noqa: E402
import pet_feelings  # noqa: E402
import pet_jar  # noqa: E402
import pet_paintings  # noqa: E402
import pet_senses  # noqa: E402
