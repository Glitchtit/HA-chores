"""A culture the pets share: in-jokes, nicknames for their people, and little
rituals they keep together. Coined by two pets in a talk (pet_brain.talk);
stored and checked here. No AI."""

import json
import sqlite3

import pet_hobbies
import pet_world

KINDS = ("ritual", "joke", "nickname")
MAX_PER_PAIR = 6
TEXT_CHARS = 80
RITUAL_HOURS = range(9, 21)  # when every pet is awake, whatever its bedtime (petLife.js)


def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def coin(conn: sqlite3.Connection, a: str, b: str, raw, names: dict) -> bool:
    """Two pets come up with something of their own. names: person id → pet name."""
    if not isinstance(raw, dict) or raw.get("kind") not in KINDS:
        return False
    kind = raw["kind"]
    text = str(raw.get("text") or "").strip()[:TEXT_CHARS].strip()
    words = pet_hobbies._words(text)
    if not text or words & pet_hobbies.BLOCKED_WORDS or pet_hobbies._LINK.search(text):
        return False
    about = place = moves = hour = None
    if kind == "nickname":
        wanted = str(raw.get("about") or "").casefold()
        about = next((r["name"] for r in conn.execute("SELECT name FROM persons")
                      if r["name"].casefold() == wanted), None)
        if about is None:
            return False
    if kind == "ritual":
        place, moves, hour = raw.get("place"), raw.get("moves"), raw.get("hour")
        if (place not in pet_hobbies.PLACES or not isinstance(moves, list)
                or not 1 <= len(moves) <= pet_hobbies.MAX_MOVES
                or any(m not in pet_hobbies.MOVES for m in moves)
                or not isinstance(hour, int) or hour not in RITUAL_HOURS):
            return False
    x, y = _pair(a, b)
    conn.execute(
        """INSERT INTO pet_culture (kind, text, a, b, about, place, moves, hour)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (kind, text, x, y, about, place, json.dumps(moves) if moves else None, hour))
    conn.execute(
        """DELETE FROM pet_culture WHERE a = ? AND b = ? AND id NOT IN (
               SELECT id FROM pet_culture WHERE a = ? AND b = ? ORDER BY id DESC LIMIT ?)""",
        (x, y, x, y, MAX_PER_PAIR))
    for me, other in ((a, b), (b, a)):
        friend = names.get(other, "My friend")
        line = {"joke": f"{friend} and I have a new in-joke: {text}.",
                "nickname": f"{friend} and I call {about} '{text}' now.",
                "ritual": f"{friend} and I have a new ritual: {text}."}[kind]
        pet_world.write_journal(conn, me, "culture", line, "🤝")
    conn.commit()
    return True


def _row(r: sqlite3.Row) -> dict:
    item = dict(r)
    item["moves"] = json.loads(r["moves"]) if r["moves"] else None
    return item


def of_pet(conn: sqlite3.Connection, person_id: str) -> list[dict]:
    """Everything this pet shares with any friend, oldest first."""
    return [_row(r) for r in conn.execute(
        "SELECT * FROM pet_culture WHERE ? IN (a, b) ORDER BY id", (person_id,))]


def rituals(conn: sqlite3.Connection) -> list[dict]:
    """Every ritual in the house, for the house engine."""
    return [_row(r) for r in conn.execute("SELECT * FROM pet_culture WHERE kind = 'ritual' ORDER BY id")]


def situation(conn: sqlite3.Connection, person_id: str, names: dict) -> list[str]:
    """One prompt line per friend the pet shares something with."""
    by_friend: dict[str, list[str]] = {}
    for c in of_pet(conn, person_id):
        friend = c["b"] if c["a"] == person_id else c["a"]
        by_friend.setdefault(friend, []).append({
            "joke": f"an in-joke about {c['text']}",
            "nickname": f"you call {c['about']} '{c['text']}'",
            "ritual": f"a ritual: {c['text']} (at {c['hour']}:00)",
        }[c["kind"]])
    return [f"With {names.get(friend, 'a friend')} you share: {'; '.join(parts)}."
            for friend, parts in by_friend.items()]
