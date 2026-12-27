"""Feelings that carry over from one moment to the next. No AI: events nudge
them, time pulls them back to the pet's baseline, and a little noise means a
mood is not always explained. The AI reads them in words; the house engine
(petLife.js) reads the numbers."""

import json
import random
import sqlite3

FEELINGS = ("lonely", "content", "curious", "restless")
BASELINE = {"lonely": 20, "content": 50, "curious": 40, "restless": 30}
MISSING_HOURS = 24          # owner away longer than this: loneliness creeps up
MISSING_LONELY = 60
PULL_PER_HOUR = 0.1         # share of the way back to baseline
NOISE = 3
EVENTS = {
    "chat":            {"lonely": -25, "content": 10},
    "talk":            {"lonely": -15, "content": 5, "curious": 5},
    "owner_home":      {"lonely": -20, "content": 10, "restless": 5},
    "owner_left":      {"lonely": 10},
    "trip":            {"curious": -25, "restless": -30, "content": 10},
    "painted":         {"content": 10, "restless": -10},
    "hobby_new":       {"curious": 10, "content": 5},
    "trick_learned":   {"content": 15},
    "wish_came_true":  {"content": 25, "curious": 10},
    "project_done":    {"content": 20, "restless": -10},
    "project_dropped": {"content": -10},
}
# (high word, low word): above 60 'quite', above 80 'very'; 10 or less 'very <low>'
_WORDS = {"lonely": ("lonely", "cherished"), "content": ("content", "glum"),
          "curious": ("curious", "bored"), "restless": ("restless", "calm")}


def feelings(conn: sqlite3.Connection, person_id: str) -> dict:
    row = conn.execute("SELECT feelings FROM pet_minds WHERE person_id = ?", (person_id,)).fetchone()
    try:
        stored = json.loads(row["feelings"]) if row and row["feelings"] else {}
    except ValueError:
        stored = {}
    return {f: int(stored[f]) if isinstance(stored.get(f), (int, float)) else BASELINE[f]
            for f in FEELINGS}


def _save(conn, person_id: str, values: dict) -> None:
    conn.execute("INSERT OR IGNORE INTO pet_minds (person_id) VALUES (?)", (person_id,))
    conn.execute("UPDATE pet_minds SET feelings = ? WHERE person_id = ?",
                 (json.dumps({f: max(0, min(100, round(values[f]))) for f in FEELINGS}), person_id))
    conn.commit()


def feel(conn: sqlite3.Connection, person_id: str, event: str) -> None:
    """Something happened to the pet."""
    change = EVENTS.get(event)
    if not change:
        return
    now = feelings(conn, person_id)
    _save(conn, person_id, {f: now[f] + change.get(f, 0) for f in FEELINGS})


def drift(conn: sqlite3.Connection, person_id: str, hours: float, owner_away_hours: float,
          noise=lambda: random.uniform(-NOISE, NOISE)) -> None:
    """Time passing: back toward the baseline, with a little unexplained wobble."""
    now = feelings(conn, person_id)
    base = dict(BASELINE)
    if owner_away_hours > MISSING_HOURS:
        base["lonely"] = MISSING_LONELY
    keep = (1 - PULL_PER_HOUR) ** hours
    _save(conn, person_id, {f: base[f] + (now[f] - base[f]) * keep + noise() for f in FEELINGS})


def words(values: dict) -> str:
    """The feelings that stand out, for the AI: 'very lonely, quite curious'."""
    out = []
    for f in FEELINGS:
        high, low = _WORDS[f]
        v = values.get(f, BASELINE[f])
        if v >= 80:
            out.append(f"very {high}")
        elif v >= 60:
            out.append(f"quite {high}")
        elif v <= 10:
            out.append(f"very {low}")
    return ", ".join(out) or "settled"
