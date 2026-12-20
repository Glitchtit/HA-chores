"""Chores – What the pets do with their lives besides thinking: the tricks they
learn, the places they explore and the keepsakes they bring home, their
friendships with the other pets, and the journal where it is all written down.

No AI here: pet_brain decides what happens, this module checks and stores it.
Times are SQLite UTC timestamps, like the rest of the database.
"""

from __future__ import annotations

import json
import sqlite3
from typing import NamedTuple

from pets import STAGES

# ── Tricks ────────────────────────────────────────────────────────────────────

# id → how a person would ask for it. The house animates each id (petLife.js).
TRICKS = {
    "spin": "spin around",
    "dance": "dance",
    "roll": "roll over",
    "flip": "do a backflip",
    "bow": "take a bow",
    "jump": "jump high",
}
PRACTICE_NEEDED = 3
PRACTICE_GAP_HOURS = 1


def tricks(conn: sqlite3.Connection, person_id: str) -> list[dict]:
    """Every trick this pet knows or is learning."""
    rows = conn.execute(
        "SELECT skill, progress, learned_at FROM pet_skills WHERE person_id = ? ORDER BY rowid",
        (person_id,),
    ).fetchall()
    return [
        {"id": r["skill"], "label": TRICKS[r["skill"]], "progress": r["progress"],
         "needed": PRACTICE_NEEDED, "learned": r["learned_at"] is not None}
        for r in rows if r["skill"] in TRICKS
    ]


def practise(conn: sqlite3.Connection, person_id: str, skill: str, teacher: str) -> str | None:
    """One practice session. Returns 'learned', 'practised', or None when it
    did not count: an unknown or known trick, or too soon after the last one."""
    if skill not in TRICKS:
        return None
    row = conn.execute(
        """SELECT progress, learned_at,
                  (julianday('now') - julianday(practised_at)) * 24 AS hours
           FROM pet_skills WHERE person_id = ? AND skill = ?""",
        (person_id, skill),
    ).fetchone()
    if row and (row["learned_at"] or (row["hours"] is not None and row["hours"] < PRACTICE_GAP_HOURS)):
        return None
    progress = (row["progress"] if row else 0) + 1
    learned = progress >= PRACTICE_NEEDED
    conn.execute(
        """INSERT INTO pet_skills (person_id, skill, progress, practised_at, learned_at)
           VALUES (?, ?, ?, CURRENT_TIMESTAMP, CASE WHEN ? THEN CURRENT_TIMESTAMP END)
           ON CONFLICT (person_id, skill) DO UPDATE SET
               progress = excluded.progress, practised_at = excluded.practised_at,
               learned_at = excluded.learned_at""",
        (person_id, skill, progress, learned),
    )
    conn.commit()
    if learned:
        write_journal(conn, person_id, "trick", f"I learned to {TRICKS[skill]}! {teacher} taught me.", "⭐")
        return "learned"
    return "practised"


# ── Places ────────────────────────────────────────────────────────────────────

class Place(NamedTuple):
    id: str
    name: str
    emoji: str
    stage: str  # the first stage allowed to go there
    feel: str   # what it is like, for the story


# The world opens up as a pet grows: the house first, the wide world later.
PLACES = (
    Place("under_bed", "under the big bed", "🛏️", "baby", "dim and dusty, full of lost socks and forgotten things"),
    Place("bookshelf", "behind the bookshelf", "📚", "baby", "a narrow, quiet gap that smells of old paper"),
    Place("attic", "the attic above the loft", "🕸️", "baby", "boxes, cobwebs and old toys nobody plays with"),
    Place("kitchen", "the kitchen floor", "🍳", "baby", "crumbs, warm smells and a humming fridge"),
    Place("garden", "the garden", "🌻", "teen", "flower beds, beetles and a wobbly fence"),
    Place("pond", "the pond", "🪷", "teen", "cool water, frogs and lily pads"),
    Place("shed", "the old shed", "🧰", "teen", "tools, spiders and a box nobody has opened in years"),
    Place("meadow", "the meadow beyond the fence", "🌾", "adult", "tall grass, butterflies and a wide sky"),
    Place("forest", "the edge of the forest", "🌲", "adult", "mossy stones, mushrooms and birdsong"),
    Place("lake", "the lake shore", "🏞️", "adult", "smooth pebbles, ducks and far-off boats"),
    Place("mountain", "the misty mountain", "⛰️", "mythic", "thin air, ancient stones and a view over everything"),
    Place("lighthouse", "the old lighthouse", "🗼", "mythic", "a spiral stair, the sea and a lamp that still turns"),
    Place("stars", "the edge of the stars, in a dream", "🌌", "mythic", "silence, glittering dust, feeling very small"),
)
PLACES_BY_ID = {p.id: p for p in PLACES}
MAX_KEEPSAKES = 40


def places_for(stage: str) -> list[Place]:
    """Where a pet of this stage may go. An egg goes nowhere."""
    if stage not in STAGES or stage == "egg":
        return []
    reach = STAGES.index(stage)
    return [p for p in PLACES if STAGES.index(p.stage) <= reach]


def visits(conn: sqlite3.Connection, person_id: str) -> dict[str, int]:
    return {
        r["place"]: r["visits"] for r in conn.execute(
            "SELECT place, visits FROM pet_places WHERE person_id = ?", (person_id,)
        )
    }


def set_off(conn: sqlite3.Connection, person_id: str, place: Place, minutes: int,
            story: str, keepsake: tuple[str, str] | None) -> None:
    """The pet leaves for `place`; its story and keepsake show once it is back."""
    back = f"+{int(minutes)} minutes"
    conn.execute(
        """UPDATE pet_minds SET away_place = ?, away_until = datetime('now', ?)
           WHERE person_id = ?""",
        (place.id, back, person_id),
    )
    conn.execute(
        """INSERT INTO pet_places (person_id, place, visits, first_at) VALUES (?, ?, 1, datetime('now', ?))
           ON CONFLICT (person_id, place) DO UPDATE SET visits = visits + 1""",
        (person_id, place.id, back),
    )
    write_journal(conn, person_id, "explore", story, place.emoji, delay=back)
    if keepsake:
        conn.execute(
            """INSERT INTO pet_keepsakes (person_id, name, emoji, place, found_at)
               VALUES (?, ?, ?, ?, datetime('now', ?))""",
            (person_id, keepsake[0], keepsake[1], place.id, back),
        )
        conn.execute(
            """DELETE FROM pet_keepsakes WHERE person_id = ? AND id NOT IN (
                   SELECT id FROM pet_keepsakes WHERE person_id = ? ORDER BY id DESC LIMIT ?)""",
            (person_id, person_id, MAX_KEEPSAKES),
        )
    conn.commit()


def away(conn: sqlite3.Connection, person_id: str) -> dict | None:
    """Where the pet is exploring right now, or None when it is home."""
    row = conn.execute(
        """SELECT away_place, away_until FROM pet_minds
           WHERE person_id = ? AND away_until > CURRENT_TIMESTAMP""",
        (person_id,),
    ).fetchone()
    place = row and PLACES_BY_ID.get(row["away_place"])
    if not place:
        return None
    return {"place": place.id, "name": place.name, "emoji": place.emoji, "until": row["away_until"]}


def keepsakes(conn: sqlite3.Connection, person_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT id, name, emoji, place, found_at FROM pet_keepsakes
           WHERE person_id = ? AND found_at <= CURRENT_TIMESTAMP ORDER BY id DESC""",
        (person_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def emoji(value, fallback: str) -> str:
    """One emoji from the AI, or the fallback when it sent words instead."""
    if not isinstance(value, str):
        return fallback
    value = value.strip()
    if not value or len(value) > 8 or any(c.isalnum() or c.isspace() for c in value):
        return fallback
    return value


# ── Friends ───────────────────────────────────────────────────────────────────

BOND_PER_TALK = 10
TALKS_SHOWN_HOURS = 3


def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def bond(conn: sqlite3.Connection, a: str, b: str, amount: int) -> None:
    a, b = _pair(a, b)
    conn.execute(
        """INSERT INTO pet_bonds (a, b, closeness) VALUES (?, ?, MIN(100, ?))
           ON CONFLICT (a, b) DO UPDATE SET closeness = MIN(100, closeness + excluded.closeness)""",
        (a, b, amount),
    )
    conn.commit()


def friends(conn: sqlite3.Connection, person_id: str) -> dict[str, int]:
    """How close this pet is to each pet it knows, 0-100."""
    return {
        (r["b"] if r["a"] == person_id else r["a"]): r["closeness"]
        for r in conn.execute(
            "SELECT a, b, closeness FROM pet_bonds WHERE a = ? OR b = ?", (person_id, person_id)
        )
    }


def closeness_words(closeness: int) -> str:
    if closeness >= 80:
        return "your best friend"
    if closeness >= 50:
        return "a good friend"
    if closeness >= 20:
        return "a friend"
    return "someone you barely know yet"


def save_talk(conn: sqlite3.Connection, a: str, b: str, lines: list[dict], topic: str) -> None:
    conn.execute(
        "INSERT INTO pet_talks (a, b, lines, topic) VALUES (?, ?, ?, ?)",
        (a, b, json.dumps(lines, ensure_ascii=False), topic),
    )
    conn.commit()


def last_talk(conn: sqlite3.Connection, a: str, b: str) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT * FROM pet_talks WHERE (a = ? AND b = ?) OR (a = ? AND b = ?)
           ORDER BY id DESC LIMIT 1""",
        (a, b, b, a),
    ).fetchone()


def recent_talks(conn: sqlite3.Connection) -> list[dict]:
    """Conversations between pets from the last few hours, newest first."""
    rows = conn.execute(
        """SELECT id, a, b, lines, topic, created_at FROM pet_talks
           WHERE created_at > datetime('now', ?) ORDER BY id DESC LIMIT 3""",
        (f"-{TALKS_SHOWN_HOURS} hours",),
    ).fetchall()
    return [{**dict(r), "lines": json.loads(r["lines"])} for r in rows]


# ── Journal ───────────────────────────────────────────────────────────────────

JOURNAL_KINDS = ("explore", "trick", "friend", "grow", "dream", "hobby", "wish", "project", "self", "culture")
JOURNAL_KEPT = 200


def write_journal(conn: sqlite3.Connection, person_id: str, kind: str, text: str,
                  emoji_: str = "", delay: str = "+0 minutes") -> None:
    conn.execute(
        """INSERT INTO pet_journal (person_id, kind, text, emoji, created_at)
           VALUES (?, ?, ?, ?, datetime('now', ?))""",
        (person_id, kind, text, emoji_, delay),
    )
    conn.execute(
        """DELETE FROM pet_journal WHERE person_id = ? AND id NOT IN (
               SELECT id FROM pet_journal WHERE person_id = ? ORDER BY id DESC LIMIT ?)""",
        (person_id, person_id, JOURNAL_KEPT),
    )
    conn.commit()


def journal(conn: sqlite3.Connection, person_id: str, limit: int = 40) -> list[dict]:
    """The latest entries that have happened, newest first."""
    rows = conn.execute(
        """SELECT id, kind, text, emoji, created_at FROM pet_journal
           WHERE person_id = ? AND created_at <= CURRENT_TIMESTAMP
           ORDER BY created_at DESC, id DESC LIMIT ?""",
        (person_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]
