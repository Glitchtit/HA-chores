"""The bubble jar: every few evenings one pet catches the day in a bubble that
never pops, and people open it again by tapping the jar in the house. No AI: a
bubble is a copy of what the journal and the pets' talk already say, so it
outlives both."""

import json
import random
import sqlite3
from datetime import datetime, timedelta

import pet_hobbies
import pet_world

KIND = "bubble"          # in pet_things, by day (YYYY-MM-DD)
CATCH_HOUR = 21          # the last awake hour, when the day is nearly whole
EVERY_DAYS = 3
MAX_MOMENTS = 5
NOT_LIVED = ("dream", "wish")


def bubbles(conn: sqlite3.Connection) -> list[dict]:
    """Every bubble in the house, newest first."""
    return [{"day": r["key"], "person_id": r["person_id"], **json.loads(r["value"])}
            for r in conn.execute("SELECT person_id, key, value FROM pet_things WHERE kind = ?"
                                  " ORDER BY key DESC", (KIND,))]


def count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM pet_things WHERE kind = ?", (KIND,)).fetchone()[0]


def _day_of(conn: sqlite3.Connection, person_id: str, day: str) -> dict | None:
    """What this pet lived through that local day, or None when nothing happened."""
    moments = [{"emoji": r["emoji"], "text": r["text"]} for r in conn.execute(
        f"""SELECT emoji, text FROM pet_journal
            WHERE person_id = ? AND date(created_at, 'localtime') = ? AND created_at <= CURRENT_TIMESTAMP
              AND kind NOT IN ({','.join('?' * len(NOT_LIVED))})
            ORDER BY created_at DESC, id DESC LIMIT ?""", (person_id, day, *NOT_LIVED, MAX_MOMENTS))]
    talk = conn.execute(
        """SELECT lines FROM pet_talks WHERE ? IN (a, b) AND date(created_at, 'localtime') = ?
           ORDER BY id DESC LIMIT 1""", (person_id, day)).fetchone()
    lines = json.loads(talk["lines"]) if talk else []
    return {"moments": moments[::-1], "lines": lines} if moments or lines else None


def catch(conn: sqlite3.Connection, now: datetime) -> str | None:
    """Put today in the jar, unless there is a bubble from the last days. Returns whose pet did."""
    today = now.date()
    latest = conn.execute("SELECT MAX(key) FROM pet_things WHERE kind = ?", (KIND,)).fetchone()[0]
    if latest and latest > (today - timedelta(days=EVERY_DAYS)).isoformat():
        return None
    days = {r["entity_id"]: _day_of(conn, r["entity_id"], today.isoformat())
            for r in conn.execute("SELECT entity_id FROM persons").fetchall()}
    lived = [p for p, day in days.items() if day]
    if not lived:
        return None
    # the pets take turns
    person_id = min(lived, key=lambda p: (len(pet_hobbies.things(conn, p, KIND)), random.random()))
    pet_hobbies.put_thing(conn, person_id, KIND, today.isoformat(), days[person_id])
    pet_world.write_journal(conn, person_id, "self",
                            "I caught today in a bubble and put it in the jar, where it never pops.", "🫧")
    return person_id


def situation(conn: sqlite3.Connection) -> list[str]:
    """The jar, for the pets' prompts."""
    kept = bubbles(conn)
    if not kept:
        return []
    return [f"On the shelf stands the jar where you pets keep bubbles that never pop, each with a day"
            f" inside: {len(kept)} so far, the latest from {kept[0]['day']}. People tap the jar to look."]
