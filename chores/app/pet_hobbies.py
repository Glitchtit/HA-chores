"""Hobbies the pets take up from what they live through, and the things they keep.
Stores and checks only; the AI that invents hobbies lives in pet_brain.py.

A hobby is data the house engine (frontend petLife.js) plays: walk to a place,
then do a few moves. Moves and places come from pet_vocabulary.json, which new
abilities shipped as code extend.
"""

import json
import os
import re
import sqlite3

import pet_world

with open(os.path.join(os.path.dirname(__file__), "pet_vocabulary.json")) as _f:
    _VOCABULARY = json.load(_f)
MOVES: list[str] = _VOCABULARY["moves"]
PLACES: list[str] = _VOCABULARY["places"]

MAX_HOBBIES = 8
MAX_MOVES = 4
START_STRENGTH = 40
TAUGHT_STRENGTH = 20
DONE_GAIN = 5
MENTION_GAIN = 15
DAILY_FADE = 3
DONE_GAP_MINUTES = 60
NAME_CHARS = 30
LINE_CHARS = 80
# Words that have no place in a family game, whatever the model thinks
BLOCKED_WORDS = {
    "kill", "killing", "knife", "gun", "guns", "blood", "bloody", "fight", "fighting", "war",
    "sex", "sexy", "naked", "drug", "drugs", "beer", "wine", "vodka", "smoke", "smoking",
    "hate", "die", "dead", "death", "suicide", "weapon", "bomb",
}
_LINK = re.compile(r"https?://|www\.", re.IGNORECASE)


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))


def check_hobby(raw, people: list[str]) -> dict | None:
    """A hobby the AI proposed, cleaned up, or None when it can't be one."""
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or "").strip()[:NAME_CHARS].strip()
    line = str(raw.get("line") or "").strip()[:LINE_CHARS].strip()
    moves = raw.get("moves")
    hobby_id = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    if (not hobby_id or raw.get("place") not in PLACES or not isinstance(moves, list)
            or not 1 <= len(moves) <= MAX_MOVES or any(m not in MOVES for m in moves)):
        return None
    words = _words(f"{name} {line}")
    if (words & BLOCKED_WORDS or _LINK.search(f"{name} {line}")
            or any(_words(person) & words for person in people if len(person.strip()) > 1)):
        return None
    return {"id": hobby_id, "name": name, "emoji": pet_world.emoji(raw.get("emoji"), "✨"),
            "place": raw["place"], "moves": list(moves), "line": line}


def _row(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "name": row["name"], "emoji": row["emoji"], "place": row["place"],
            "moves": json.loads(row["moves"]), "line": row["line"],
            "strength": row["strength"], "origin": row["origin"]}


def hobbies(conn: sqlite3.Connection, person_id: str) -> list[dict]:
    """This pet's hobbies, strongest first."""
    return [_row(r) for r in conn.execute(
        "SELECT * FROM pet_hobbies WHERE person_id = ? ORDER BY strength DESC, created_at DESC",
        (person_id,))]


def add_hobby(conn: sqlite3.Connection, person_id: str, hobby: dict, origin: str,
              strength: int) -> bool:
    """Take up a checked hobby; False when the pet already has it. A full set
    loses its weakest. origin is 'chat', 'self', or the name of the pet who taught it."""
    if conn.execute("SELECT 1 FROM pet_hobbies WHERE person_id = ? AND id = ?",
                    (person_id, hobby["id"])).fetchone():
        return False
    weakest = conn.execute(
        """SELECT id FROM pet_hobbies WHERE person_id = ?
           ORDER BY strength DESC, created_at DESC LIMIT -1 OFFSET ?""",
        (person_id, MAX_HOBBIES - 1)).fetchall()
    for row in weakest:
        conn.execute("DELETE FROM pet_hobbies WHERE person_id = ? AND id = ?", (person_id, row["id"]))
    conn.execute(
        """INSERT INTO pet_hobbies (person_id, id, name, emoji, place, moves, line, strength, origin)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (person_id, hobby["id"], hobby["name"], hobby["emoji"], hobby["place"],
         json.dumps(hobby["moves"]), hobby["line"], strength, origin),
    )
    name = hobby["name"].lower()
    text = (f"New hobby: {name}." if origin in ("chat", "self") else f"{origin} taught me a new hobby: {name}.")
    pet_world.write_journal(conn, person_id, "hobby", text, hobby["emoji"])
    conn.commit()
    return True


def _gain(conn, person_id: str, hobby_id: str, amount: int, column: str) -> None:
    conn.execute(
        f"""UPDATE pet_hobbies SET strength = MIN(100, strength + ?), {column} = CURRENT_TIMESTAMP
            WHERE person_id = ? AND id = ?""",
        (amount, person_id, hobby_id),
    )
    conn.commit()


def did_hobby(conn: sqlite3.Connection, person_id: str, hobby_id: str) -> bool:
    """The pet did it in the house. Counts once an hour; False when it didn't count."""
    row = conn.execute(
        """SELECT done_at IS NULL OR done_at <= datetime('now', ?) AS due
           FROM pet_hobbies WHERE person_id = ? AND id = ?""",
        (f"-{DONE_GAP_MINUTES} minutes", person_id, hobby_id)).fetchone()
    if not row or not row["due"]:
        return False
    _gain(conn, person_id, hobby_id, DONE_GAIN, "done_at")
    return True


def mentioned(conn: sqlite3.Connection, person_id: str, hobby_id: str) -> None:
    """Someone talked with the pet about it."""
    _gain(conn, person_id, hobby_id, MENTION_GAIN, "mentioned_at")


def fade(conn: sqlite3.Connection, person_id: str) -> None:
    """Nightly: a hobby nobody did or talked about for a day weakens, and at 0 is forgotten."""
    conn.execute(
        """UPDATE pet_hobbies SET strength = strength - ?
           WHERE person_id = ? AND created_at <= datetime('now', '-1 day')
             AND COALESCE(done_at, '') <= datetime('now', '-1 day')
             AND COALESCE(mentioned_at, '') <= datetime('now', '-1 day')""",
        (DAILY_FADE, person_id),
    )
    for row in conn.execute("SELECT id, name, emoji FROM pet_hobbies WHERE person_id = ? AND strength <= 0",
                            (person_id,)).fetchall():
        conn.execute("DELETE FROM pet_hobbies WHERE person_id = ? AND id = ?", (person_id, row["id"]))
        pet_world.write_journal(conn, person_id, "hobby",
                                f"I don't do much {row['name'].lower()} any more.", row["emoji"])
    conn.commit()


def growth_mode() -> str:
    """What the pets may grow on their own: off, hobbies, or hobbies_and_wishes."""
    import pets  # pets imports pet_world; imported here to keep this module light
    mode = pets.option("pet_growth") or "hobbies_and_wishes"
    return mode if mode in ("off", "hobbies", "hobbies_and_wishes") else "hobbies_and_wishes"


def household_names(conn: sqlite3.Connection) -> list[str]:
    """Names of the people and their pets, which must not leave the house."""
    return [r[0] for r in conn.execute(
        """SELECT name FROM persons WHERE COALESCE(name, '') != ''
           UNION SELECT pet_name FROM pet_states WHERE COALESCE(pet_name, '') != ''""")]


# ── Things: what new abilities keep (a drawing, a collection, …) ─────────────

def put_thing(conn: sqlite3.Connection, person_id: str, kind: str, key: str, value) -> None:
    conn.execute(
        """INSERT INTO pet_things (person_id, kind, key, value) VALUES (?, ?, ?, ?)
           ON CONFLICT (person_id, kind, key) DO UPDATE SET value = excluded.value""",
        (person_id, kind, key, json.dumps(value)),
    )
    conn.commit()


def get_thing(conn: sqlite3.Connection, person_id: str, kind: str, key: str):
    row = conn.execute("SELECT value FROM pet_things WHERE person_id = ? AND kind = ? AND key = ?",
                       (person_id, kind, key)).fetchone()
    return json.loads(row["value"]) if row else None


def things(conn: sqlite3.Connection, person_id: str, kind: str) -> dict:
    return {r["key"]: json.loads(r["value"]) for r in conn.execute(
        "SELECT key, value FROM pet_things WHERE person_id = ? AND kind = ? ORDER BY created_at",
        (person_id, kind))}
