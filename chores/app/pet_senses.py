"""What the pets notice of the real house, through Home Assistant: who is home,
whether music is playing, whether the lights are on. No AI; runs every minute.
Nothing read here leaves the add-on."""

import logging
import sqlite3
from datetime import datetime, timezone

import pet_feelings
from ha_client import get_states

logger = logging.getLogger(__name__)

# The latest view of the house, for the household view and the prompts
_house = {"music": False, "lights_on": 0, "lights": 0}


def read_house(states: list[dict]) -> dict:
    """Who is home, whether any player plays music, and how many lights are on."""
    people, music, lights_on, lights = {}, False, 0, 0
    for s in states:
        entity, state = s.get("entity_id", ""), s.get("state")
        if entity.startswith("person."):
            if state not in ("unknown", "unavailable"):  # a tracker that hiccups is not someone leaving
                people[entity] = state == "home"
        elif (entity.startswith("media_player.") and state == "playing"
              and (s.get("attributes") or {}).get("media_content_type") == "music"):
            music = True  # music only: not the TV
        elif entity.startswith("light.") and state in ("on", "off"):
            lights += 1
            lights_on += state == "on"
    # nobody home: the music is playing somewhere else, like on a phone
    return {"people": people, "music": music and any(people.values()), "lights_on": lights_on, "lights": lights}


def update_presence(conn: sqlite3.Connection, people: dict) -> list[tuple[str, str]]:
    """Store who is home; returns (person_id, 'arrived' | 'left') for each change.
    The first sighting of someone is not a change."""
    known = {r["person_id"]: bool(r["home"]) for r in conn.execute("SELECT * FROM pet_presence")}
    household = {r[0] for r in conn.execute("SELECT entity_id FROM persons")}
    events = []
    for person_id, home in people.items():
        if person_id not in household:
            continue
        if person_id not in known:
            # someone already away is missed from now on; someone home has been home "always"
            conn.execute("INSERT INTO pet_presence (person_id, home, since) VALUES (?, ?, ?)",
                         (person_id, int(home), None if home else datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")))
        elif known[person_id] != home:
            conn.execute("UPDATE pet_presence SET home = ?, since = CURRENT_TIMESTAMP WHERE person_id = ?",
                         (int(home), person_id))
            events.append((person_id, "arrived" if home else "left"))
    conn.commit()
    return events


def presence(conn: sqlite3.Connection, person_id: str) -> dict:
    """{home, since (UTC), hours}; all None when unknown."""
    row = conn.execute(
        """SELECT home, since, (julianday('now') - julianday(since)) * 24 AS hours
           FROM pet_presence WHERE person_id = ?""", (person_id,)).fetchone()
    if not row:
        return {"home": None, "since": None, "hours": None}
    return {"home": bool(row["home"]), "since": row["since"], "hours": row["hours"]}


def latest() -> dict:
    return dict(_house)


async def sense(conn: sqlite3.Connection) -> None:
    """Look around the house once; the pets react to people coming and going."""
    global _house
    states = await get_states()
    if states is None:
        return  # Home Assistant unreachable: keep the last view
    house = read_house(states)
    _house = {k: house[k] for k in ("music", "lights_on", "lights")}
    names = {r["entity_id"]: r["name"] for r in conn.execute("SELECT entity_id, name FROM persons")}
    for person_id, event in update_presence(conn, house["people"]):
        if event == "arrived":
            conn.execute("INSERT OR IGNORE INTO pet_minds (person_id) VALUES (?)", (person_id,))
            conn.execute("UPDATE pet_minds SET thought = ?, thought_at = CURRENT_TIMESTAMP WHERE person_id = ?",
                         (f"{names[person_id]} is home!", person_id))
            conn.commit()
            pet_feelings.feel(conn, person_id, "owner_home")
        else:
            pet_feelings.feel(conn, person_id, "owner_left")


def _away_words(hours: float) -> str:
    if hours >= 24:
        return "for more than a day" if hours < 48 else f"for {int(hours // 24)} days"
    return "for a few hours" if hours >= 2 else "for a little while"


def situation(conn: sqlite3.Connection, person_id: str) -> list[str]:
    """What the pet notices, as lines for its prompt."""
    lines = []
    for row in conn.execute("SELECT entity_id, name FROM persons ORDER BY name"):
        seen = presence(conn, row["entity_id"])
        if seen["home"] is None:
            continue
        who = f"{row['name']} (your person)" if row["entity_id"] == person_id else row["name"]
        if seen["home"]:
            lines.append(f"{who} is home.")
        elif seen["hours"] is None:
            lines.append(f"{who} is out.")
        else:
            lines.append(f"{who} has been away {_away_words(seen['hours'])}.")
    if _house["music"]:
        lines.append("Music is playing in the house.")
    if _house["lights"] and not _house["lights_on"]:
        lines.append("All the lights are off.")
    return lines
