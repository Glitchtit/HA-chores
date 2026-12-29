"""Chores – The pets' minds: personality, thoughts, wants, memory and chat, and
the trips, tricks, friendships and growing up that pet_world.py writes down.

Everything runs on the household's own llama.cpp server (the `ai_url` option).
The model only ever returns text and a want; it has no way to act on chores or
on Home Assistant. Every answer is checked before it is stored.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import random
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone

import httpx

import pet_culture
import pet_feelings
import pet_hobbies
import pet_jar
import pet_paintings
import pet_self
import pet_senses
import pet_wishes
import pet_world
import pets
from database import get_connection
from ha_client import get_sun_state, get_weather_state
from notifications import notify_pet_message

logger = logging.getLogger(__name__)

AWAKE_HOURS = range(8, 22)
MESSAGE_HOURS = range(10, 20)
REFLECT_HOURS = range(2, 6)
THINK_EVERY_HOURS = 2
WANT_LASTS_HOURS = 72
# Chance per thought of starting a conversation, so it isn't always at 10.
MESSAGE_CHANCE = 0.4
TICK_SECONDS = 600
SENSE_SECONDS = 60
MAX_DRIFT_HOURS = 24
_last_tick_at: datetime | None = None

MAX_MEMORIES = 200
MEMORIES_IN_PROMPT = 20
MAX_FORGET_PER_NIGHT = 10
CHAT_HISTORY = 12
PICTURES_IN_PROMPT = 4       # earlier ones, shown again so they can be asked about

# Exploring: about once a day, between these hours, for a while
EXPLORE_HOURS = range(9, 19)
EXPLORE_CHANCE = 0.03       # per tick, so the time of day varies
KEEPSAKE_CHANCE = 0.5
NEW_PLACE_CHANCE = 0.6      # rather somewhere new than somewhere known
PAINT_CHANCE = 0.03         # per tick in EXPLORE_HOURS: about once a day as well
# Two pets talking to each other: at most once a day for each
TALK_CHANCE = 0.05
JOURNAL_IN_PROMPT = 5
INVENT_CHAT_LINES = 30

# How a pet speaks at each life stage
STAGE_VOICES = {
    "egg": "You are still inside your egg: you only sense the world dimly. Speak in a few"
           " sleepy, muffled words.",
    "baby": "You are a baby: use short, simple words, be full of wonder, and sometimes mix"
            " up a word.",
    "teen": "You are a teenager: lively, a bit cheeky and eager to prove yourself.",
    "adult": "You are grown up: thoughtful, you speak in full sentences and look after"
             " the younger ones.",
    "mythic": "You have become mythic: calm, wise and a little magical. You sometimes speak"
              " in gentle riddles.",
}

# Handed out in order, so pets differ: shown each other's character and asked
# to be different, the model copies it instead.
TEMPERAMENTS = (
    "dreamy and poetic, speaks slowly, easily distracted",
    "cheeky and restless, speaks in short bursts, loves small mischief",
    "grumpy on the outside and soft inside, dry one-liners",
    "endlessly curious, asks odd questions, believes wild theories",
    "proud and theatrical, speaks like minor royalty, secretly insecure",
    "shy and gentle, notices tiny details, apologises to furniture",
    "a worrier who plans for every disaster, very loyal",
    "boundlessly cheerful, overexcited by ordinary things, bad at secrets",
)

# Under nginx's 120 s even when a chat has to wait for a thought to finish.
AI_TIMEOUT = 50
PAINT_SPILLED = " …Oh no, my paint spilled! Ask me again?"
# What a chat message does; the AI picks one, so they say what they mean
ASKS_PAINTING = "asks for a new painting"
ACCEPTS_PAINTING = "says yes to the painting you offered"
PRAISES_PAINTING = "talks about a finished painting"
CHAT_SECONDS = 110           # a chat and the painting asked for in it, together
TEMPERATURE = 0.6

# One request at a time: the AI server is shared with the rest of the house.
_ai_lock = asyncio.Lock()
_ai_was_down = False


class AiUnavailable(Exception):
    """The AI server is off, busy loading, or gave an unusable answer."""


# ── AI server ─────────────────────────────────────────────────────────────────

async def _loaded_model(client: httpx.AsyncClient, url: str) -> dict:
    """The model the server has in memory. Naming any other would make it swap
    models for everyone, or fill a GPU somebody emptied on purpose."""
    resp = await client.get(f"{url}/v1/models")
    resp.raise_for_status()
    for model in resp.json()["data"]:
        # Only a server that can switch models reports a status.
        if (model.get("status") or {}).get("value", "loaded") == "loaded":
            return model
    raise AiUnavailable("no model is loaded")


def _picture(jpeg: bytes) -> dict:
    return {"type": "image_url",
            "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}}


def _for_model(messages: list[dict], model: dict) -> list[dict]:
    """The messages, without pictures when the model says it can't see: it would
    refuse the whole request, also when the picture is only in the history."""
    if "image" in (model.get("architecture") or {}).get("input_modalities", ["image"]):
        return messages
    unseen = {"type": "text", "text": "[a picture, but you cannot see pictures right now]"}
    return [
        m if isinstance(m["content"], str) else
        {**m, "content": [unseen if p["type"] == "image_url" else p for p in m["content"]]}
        for m in messages
    ]


async def _ask(messages: list[dict], properties: dict, *, reason: bool = False,
               max_tokens: int = 600) -> dict:
    """Ask the AI for a JSON object with these properties."""
    url = pets.ai_url()
    if not url:
        raise AiUnavailable("ai_url is not set")
    schema = {"type": "object", "properties": properties, "required": list(properties)}
    try:
        async with _ai_lock, httpx.AsyncClient(timeout=AI_TIMEOUT) as client:
            model = await _loaded_model(client, url)
            resp = await client.post(f"{url}/v1/chat/completions", json={
                "model": model["id"],
                "messages": _for_model(messages, model),
                "max_tokens": 3000 if reason else max_tokens,
                # At the server's 1.0 it mixes up dates and slips into Chinese.
                "temperature": TEMPERATURE,
                "chat_template_kwargs": {"enable_thinking": reason},
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "pet", "schema": schema},
                },
            })
        resp.raise_for_status()
        choice = resp.json()["choices"][0]
        if choice.get("finish_reason") == "length":
            raise AiUnavailable("the answer was cut off")
        answer = json.loads(choice["message"]["content"])
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as e:
        raise AiUnavailable(f"{type(e).__name__}: {e}") from e
    if not isinstance(answer, dict):
        raise AiUnavailable("the answer was not an object")
    return answer


def _text(value, limit: int) -> str:
    """A single clean line, at most `limit` characters."""
    if not isinstance(value, str):
        return ""
    value = " ".join(value.split())
    return value if len(value) <= limit else value[:limit - 1].rstrip() + "…"


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _local_day(utc_text: str) -> str:
    """The local date (YYYY-MM-DD) of a UTC SQLite timestamp."""
    when = datetime.fromisoformat(utc_text).replace(tzinfo=timezone.utc)
    return when.astimezone().strftime("%Y-%m-%d")


_STR = {"type": "string"}
_REMEMBER = {
    "type": "array",
    "maxItems": 3,
    "items": {
        "type": "object",
        "properties": {
            "text": _STR,
            "importance": {"type": "integer", "minimum": 1, "maximum": 5},
            "date": {"type": "string"},
        },
        "required": ["text", "importance"],
    },
}


# ── Memory ────────────────────────────────────────────────────────────────────

def _words(text: str) -> set[str]:
    # First five letters only, so inflected Finnish and Swedish words still match.
    return {w[:5] for w in re.findall(r"\w{4,}", text.lower())}


def recall(conn: sqlite3.Connection, person_id: str, about: str) -> list[sqlite3.Row]:
    """The memories worth having in mind: important, recent or on topic."""
    rows = conn.execute(
        """SELECT *, julianday('now') - julianday(created_at) AS age_days
           FROM pet_memories WHERE person_id = ?""",
        (person_id,),
    ).fetchall()
    topic = _words(about)

    def score(m) -> float:
        return m["importance"] + 3 * len(topic & _words(m["text"])) + 3 / (1 + m["age_days"])

    return sorted(rows, key=score, reverse=True)[:MEMORIES_IN_PROMPT]


def _same(a: set[str], b: set[str]) -> bool:
    """Whether two memories are the same fact in slightly different words."""
    return len(a & b) >= 0.7 * max(1, min(len(a), len(b)))


def _days_in(text: str) -> set[str]:
    return set(re.findall(r"\d{4}-\d{2}-\d{2}", text))


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", re.sub(r"\d{4}-\d{2}-\d{2}", " ", text)))


def _date_numbers(day: str) -> set[str]:
    # The numbers an ISO date spells out, so they are not taken for a changed time or amount.
    year, month, d = day.split("-")
    return {year, month, d, str(int(month)), str(int(d))}


def remember(conn: sqlite3.Connection, person_id: str, items, source: str = "") -> None:
    """Store what the AI wants to keep, then drop the least important overflow."""
    for item in _list(items)[:3]:
        if not isinstance(item, dict):
            continue
        text = _text(item.get("text"), 240)
        words = _words(text)
        numbers = _numbers(text)
        on_date = pet_self.clean_date(item.get("date"))
        if on_date and on_date < date.today().isoformat():
            on_date = None  # nothing to follow up on: it already happened
        if not text:
            continue
        # The AI often leaves the date out, so only a day the memory lacks makes it another fact.
        repeated = None
        for k in conn.execute("SELECT id, text, on_date FROM pet_memories WHERE person_id = ?",
                              (person_id,)):
            known_days = _days_in(k["text"]) | ({k["on_date"]} - {None})
            if on_date and on_date in known_days:
                # The same day: only a changed time or amount makes this another fact.
                dn = _date_numbers(on_date)
                a, b = numbers, _numbers(k["text"])
                # Only the date written out on one side counts as the same numbers.
                same_numbers = (a ^ b) <= dn and not (a - b and b - a)
            else:
                same_numbers = numbers == _numbers(k["text"])
            if (_same(words, _words(k["text"])) and same_numbers
                    and _days_in(text) <= known_days
                    and (not on_date or not known_days or on_date in known_days)):
                repeated = k
                break
        if repeated:
            if on_date and not repeated["on_date"]:
                conn.execute("UPDATE pet_memories SET on_date = ? WHERE id = ?",
                             (on_date, repeated["id"]))
            continue
        importance = item.get("importance")
        importance = min(5, max(1, importance)) if isinstance(importance, int) else 3
        conn.execute(
            "INSERT INTO pet_memories (person_id, source, text, importance, on_date) VALUES (?, ?, ?, ?, ?)",
            (person_id, source, text, importance, on_date),
        )
    conn.execute(
        """DELETE FROM pet_memories WHERE person_id = ? AND id NOT IN (
               SELECT id FROM pet_memories WHERE person_id = ?
               ORDER BY importance DESC, id DESC LIMIT ?)""",
        (person_id, person_id, MAX_MEMORIES),
    )
    conn.commit()


# ── Prompts ───────────────────────────────────────────────────────────────────

def _names(conn: sqlite3.Connection, person_id: str) -> tuple[str, str]:
    """(pet's name, owner's name)"""
    row = conn.execute(
        """SELECT p.name AS owner, ps.pet_name FROM persons p
           LEFT JOIN pet_states ps ON ps.person_id = p.entity_id
           WHERE p.entity_id = ?""",
        (person_id,),
    ).fetchone()
    return row["pet_name"] or f"{row['owner']}'s pet", row["owner"]


def _persona(conn: sqlite3.Connection, person_id: str) -> str:
    name, owner = _names(conn, person_id)
    mind = pets.mind_row(conn, person_id)
    view = pets.get_pet_view(conn, person_id)
    colour = view["pet_design"].replace("_", " and ")
    interests = ", ".join(json.loads(mind["interests"]))
    people = " and ".join(
        r["name"] for r in conn.execute("SELECT name FROM persons ORDER BY name")
    )
    lines = [
        f"You are {name}, a small {colour} axolotl at life stage '{view['stage']}'."
        f" You live in a cosy pixel-art house inside the household's chores app."
        f" {owner} is your person.",
    ]
    lines.append(STAGE_VOICES.get(view["stage"], ""))
    if mind["personality"]:
        lines.append(f"Your personality: {mind['personality']}")
    if interests:
        lines.append(f"Your interests: {interests}.")
    lines.append(
        "Always stay in character and speak as 'I'. Sound like a creature with its own"
        " opinions, never like an assistant or a reminder app. Plain spoken text only: no"
        " asterisks, no stage directions, no describing your own movements. Children may read this:"
        " keep it kind and family-friendly, with nothing sexual, hateful or frightening."
        " You can only talk and paint: never claim to have done a chore or controlled the house."
        f" The people living here are {people}. You do not know how they are related, or"
        " anything else about them that is not written here: say you do not know, and ask."
    )
    return "\n".join(lines)


def _chore_names(conn: sqlite3.Connection, where: str, params: tuple = ()) -> str:
    rows = conn.execute(
        f"""SELECT c.name, p.name AS who FROM chore_instances ci
            JOIN chores c ON c.id = ci.chore_id
            LEFT JOIN persons p ON p.entity_id = COALESCE(ci.completed_by, ci.assigned_to)
            WHERE {where} ORDER BY ci.id DESC LIMIT 10""",
        params,
    ).fetchall()
    return ", ".join(f"{r['name']} ({r['who'] or 'nobody yet'})" for r in rows) or "none"


async def _situation(conn: sqlite3.Connection, person_id: str, about: str = "") -> str:
    """What the pet can perceive right now."""
    is_day, is_raining = await asyncio.gather(get_sun_state(), get_weather_state())
    view = pets.get_pet_view(conn, person_id)
    mind = pets.mind_row(conn, person_id)
    now = datetime.now()
    today = date.today()
    # Small models get weekday arithmetic wrong, so spell the week out.
    week = ", ".join(f"{today + timedelta(days=i):%A %Y-%m-%d}" for i in range(1, 8))
    others = conn.execute(
        """SELECT p.entity_id, pm.thought FROM persons p
           LEFT JOIN pet_minds pm ON pm.person_id = p.entity_id
           WHERE p.entity_id != ? ORDER BY p.name""",
        (person_id,),
    ).fetchall()
    worn = ", ".join(c["name"] for c in view["equipped"].values()) or "nothing"
    lines = [
        f"Now: {now:%A %Y-%m-%d %H:%M}. Coming days: {week}.",
        f"Feelings (0-100): happiness {view['happiness']}, cleanliness of your corner"
        f" {view['cleanliness']}, company {pets.company_from(mind['chat_hours'])}.",
        f"Wearing and around you: {worn}.",
        "Chores done today: "
        + _chore_names(conn, "ci.status = 'completed' AND date(ci.completed_at) = ?",
                       (today.isoformat(),)),
        "Overdue chores: " + _chore_names(conn, "ci.status = 'overdue'"),
    ]
    feeling = pet_feelings.words(pet_feelings.feelings(conn, person_id))
    if feeling != "settled":
        lines.append(f"You feel {feeling}.")
    if is_day is not None:
        lines.append("Outside it is " + ("light" if is_day else "dark")
                     + (" and raining." if is_raining else "."))
    lines += pet_senses.situation(conn, person_id)
    trip = pet_world.away(conn, person_id)
    if trip:
        lines.append(f"Right now you are out exploring {trip['name']}.")
    close = pet_world.friends(conn, person_id)
    for other in others:
        pet, owner = _names(conn, other["entity_id"])
        lines.append(f"You share the house with {pet}, {owner}'s axolotl,"
                     f" {pet_world.closeness_words(close.get(other['entity_id'], 0))}."
                     + (f" {pet} is thinking: {other['thought']}" if other["thought"] else ""))
    if mind["want_text"]:
        lines.append(f"You currently want: {mind['want_text']}")
    known = pet_world.tricks(conn, person_id)
    if any(t["learned"] for t in known):
        lines.append("Tricks you can do: " + ", ".join(t["label"] for t in known if t["learned"]) + ".")
    if any(not t["learned"] for t in known):
        lines.append("Tricks you are learning: " + ", ".join(
            f"{t['label']} ({t['progress']} of {t['needed']} practices)" for t in known if not t["learned"]) + ".")
    hobbies = pet_hobbies.hobbies(conn, person_id)
    if hobbies:
        lines.append("Your hobbies: " + ", ".join(h["name"].lower() for h in hobbies) + ".")
    painted = conn.execute("SELECT title FROM pet_paintings WHERE person_id = ? ORDER BY id DESC LIMIT 3",
                           (person_id,)).fetchall()
    if painted:
        lines.append("Your latest paintings, newest first: " + ", ".join(f"'{p['title']}'" for p in painted) + ".")
    wishes = pet_wishes.open_wishes(conn, person_id)[:3]
    if wishes:
        lines.append("You wish: " + "; ".join(w["text"] for w in wishes) + ".")
    project = pet_self.project(conn, person_id)
    if project:
        lines.append(f"Your project: {project['text']} ({project['done']} of {project['steps']} done,"
                     f" hoping to finish by {project['due_on']}).")
    beliefs = pet_self.beliefs(conn, person_id)
    if beliefs:
        lines.append("What you believe: " + "; ".join(f"about {b['about']}: {b['text']}" for b in beliefs))
    pet_names = {p["entity_id"]: _names(conn, p["entity_id"])[0]
                 for p in conn.execute("SELECT entity_id FROM persons")}
    lines += pet_culture.situation(conn, person_id, pet_names)
    things = pet_world.keepsakes(conn, person_id)[:5]
    if things:
        lines.append("Keepsakes on your shelf: " + ", ".join(k["name"] for k in things) + ".")
    lines += pet_jar.situation(conn)
    days = pet_world.journal(conn, person_id, JOURNAL_IN_PROMPT)
    if days:
        lines.append("Your recent days:")
        lines += [f"- {_local_day(d['created_at'])}: {d['text']}" for d in days]
    memories = pet_self.hazy(recall(conn, person_id, about))
    if memories:
        lines.append("What you remember:")
        lines += [
            f"- {m['text']} ({_local_day(m['created_at'])}{', from ' + m['source'] if m['source'] else ''})"
            for m in memories
        ]
        if any(m["text"].endswith("(not quite sure)") for m in memories):
            lines.append("Memories marked (not quite sure) are hazy: you may hedge about them,"
                         " or get a small detail wrong.")
    return "\n".join(lines)


_REMEMBER_RULE = (
    "remember: new facts about people: their plans and appointments, likes, family, work,"
    " news. Leave it empty if you learned none. Write each as a full English sentence that"
    " names the person, with real dates instead of words like 'Monday' or 'tomorrow'."
    " Count such words from the day the line was said, not from today."
    " Never repeat something you already remember, and never store chores or your own thoughts."
    " date: only for a plan still ahead (an appointment, a trip, an exam), its day as YYYY-MM-DD;"
    " empty for anything that already happened or has no day."
)


def _recent_chat(conn: sqlite3.Connection, person_id: str, with_person: str | None = None,
                 limit: int = CHAT_HISTORY) -> list[sqlite3.Row]:
    """The pet's latest lines with everyone, or with one person only."""
    rows = conn.execute(
        """SELECT m.id, m.sender, m.created_at, p.name, pp.title AS painting,
                  TRIM(m.text || CASE WHEN EXISTS (
                      SELECT 1 FROM pet_message_images i WHERE i.message_id = m.id)
                  THEN ' [sent a picture]' ELSE '' END) AS text
           FROM pet_messages m
           LEFT JOIN persons p ON p.entity_id = m.sender
           LEFT JOIN pet_paintings pp ON pp.id = m.painting_id
           WHERE m.person_id = ? AND (? IS NULL OR m.with_person = ?)
           ORDER BY m.id DESC LIMIT ?""",
        (person_id, with_person, with_person, limit),
    ).fetchall()
    return rows[::-1]


def _day_line(day: str) -> str:
    """Heads the chat lines of one day. An old "tomorrow" is otherwise read as counted
    from today, and small models get the sum wrong, so spell it out."""
    said_on = date.fromisoformat(day)
    if said_on == date.today():
        return f"[Today, {said_on:%A %Y-%m-%d}]"
    return (f"[Said on {said_on:%A %Y-%m-%d}, when 'tomorrow' meant"
            f" {said_on + timedelta(days=1):%A %Y-%m-%d}]")


def _chat_text(rows: list[sqlite3.Row], pet: str) -> str:
    """Chat lines for a prompt, under the day they were said."""
    lines, day = [], None
    for m in rows:
        if _local_day(m["created_at"]) != day:
            day = _local_day(m["created_at"])
            lines.append(_day_line(day))
        lines.append(f"{m['name'] or pet}: {m['text']}")
    return "\n".join(lines)


# ── Waking up, thinking, sleeping on it ───────────────────────────────────────

_CHARACTER_RULE = (
    "personality: two or three sentences, under 60 words in total, in the second person"
    " ('You are...'), without your name. interests: things an axolotl in a house could care"
    " about, two to four words each."
)


async def hatch(conn: sqlite3.Connection, person_id: str) -> None:
    """Give a pet its first personality and interests."""
    hatched = conn.execute(
        "SELECT COUNT(*) FROM pet_minds WHERE personality != ''"
    ).fetchone()[0]
    ask = (
        f"Invent who you are, starting from this: {TEMPERAMENTS[hatched % len(TEMPERAMENTS)]}."
        f" {_CHARACTER_RULE} Give it a way of talking, one quirk and one small flaw."
        " Pick three interests."
    )
    answer = await _ask(
        [{"role": "system", "content": _persona(conn, person_id)},
         {"role": "user", "content": ask}],
        {"personality": _STR, "interests": {"type": "array", "items": _STR, "maxItems": 3}},
        reason=True,
    )
    if not _text(answer.get("personality"), 600):
        raise AiUnavailable("no personality in the answer")
    _save_character(conn, person_id, answer)


def _save_character(conn: sqlite3.Connection, person_id: str, answer: dict) -> None:
    """Store personality and interests; an empty answer keeps the old ones."""
    personality = _text(answer.get("personality"), 600)
    interests = [i for i in (_text(v, 60) for v in _list(answer.get("interests"))) if i][:5]
    if personality:
        conn.execute("UPDATE pet_minds SET personality = ? WHERE person_id = ?",
                     (personality, person_id))
    if interests:
        conn.execute("UPDATE pet_minds SET interests = ? WHERE person_id = ?",
                     (json.dumps(interests, ensure_ascii=False), person_id))
    conn.commit()


def _want_options(conn: sqlite3.Connection, person_id: str) -> dict[tuple[str, str], str]:
    """Every want the app can notice being fulfilled: (kind, target) → description."""
    options = {("chat", ""): "that somebody chats with you"}
    for r in conn.execute("SELECT DISTINCT category FROM chores WHERE active = 1"):
        if r["category"] in pets.CATEGORIES and r["category"] != "other":
            options[("chore", r["category"])] = f"that somebody does a {r['category']} chore"
    for r in conn.execute(
        """SELECT id, name, slot FROM cosmetics
           WHERE hidden = 0 AND unlock_type = 'shop'
             AND id NOT IN (SELECT cosmetic_id FROM person_cosmetics WHERE person_id = ?)
           ORDER BY RANDOM() LIMIT 5""",
        (person_id,),
    ):
        options[("item", r["id"])] = f"the {r['slot']} '{r['name']}' from the shop"
    return options


async def think(conn: sqlite3.Connection, person_id: str, now: datetime) -> None:
    """One idle thought, perhaps a new want and perhaps a message to the owner."""
    name, owner = _names(conn, person_id)
    mind = pets.mind_row(conn, person_id)
    fields = {"thought": _STR, "remember": _REMEMBER}
    ask = [
        "You are alone with your thoughts for a moment.",
        "thought: what is on your mind, in English, under 15 words. Let your interests, mood,"
        " memories or surroundings lead; do not just comment on chores. Make it different"
        f" from your last thought: {mind['thought'] or 'none yet'}",
        _REMEMBER_RULE,
    ]

    options: dict[str, tuple[str, str]] = {}
    if not mind["want_kind"] or mind["want_hours"] > WANT_LASTS_HOURS:
        described = _want_options(conn, person_id)
        options = {str(i): key for i, key in enumerate(described, 1)}
        fields["want"] = {"type": "string", "enum": ["none", *options]}
        fields["want_text"] = _STR
        ask.append(
            "want: the number of the one thing you would like most right now, or none. "
            + " ".join(f"{i}) {described[key]}." for i, key in options.items())
            + " want_text: that same wish in your own words, in English, under 12 words."
        )

    due = pet_self.followups(conn, person_id, now)
    speak = (
        now.hour in MESSAGE_HOURS
        and mind["last_message_on"] != now.date().isoformat()
        and (bool(due) or random.random() < MESSAGE_CHANCE)
    )
    if due:
        ask.append("Today matters: " + "; ".join(
            f"{'wish them luck' if kind == 'luck' else 'ask how it went'}: {m['text']}" for m, kind in due)
            + ". Bring it up" + (" in your message" if speak else " in your thought") + ".")
    if speak:
        fields["message"] = _STR
        ask.append(
            f"message: something you want to tell or ask {owner} on their phone, in English,"
            " at most two short sentences. Make it personal: follow up on a memory, share"
            " your wish or an interest. Do not mention chores or anything being overdue."
            " Leave it empty if you have nothing to say."
        )

    chat = _chat_text(_recent_chat(conn, person_id), name)
    situation = await _situation(conn, person_id, mind["thought"] or "")
    answer = await _ask(
        [{"role": "system", "content": _persona(conn, person_id)},
         {"role": "user", "content": f"{situation}\n\nLatest chat:\n{chat or 'none'}\n\n"
                                     + "\n".join(ask)}],
        fields,
    )

    thought = _text(answer.get("thought"), 140)
    if not thought:
        raise AiUnavailable("no thought in the answer")
    conn.execute(
        "UPDATE pet_minds SET thought = ?, thought_at = CURRENT_TIMESTAMP WHERE person_id = ?",
        (thought, person_id),
    )
    if options:
        kind, target = options.get(answer.get("want"), (None, None))
        want_text = _text(answer.get("want_text"), 120)
        if not want_text:
            kind = target = None
        conn.execute(
            """UPDATE pet_minds SET want_kind = ?, want_target = ?, want_text = ?,
                                    want_at = CURRENT_TIMESTAMP
               WHERE person_id = ?""",
            (kind, target, want_text if kind else None, person_id),
        )
    conn.commit()
    remember(conn, person_id, answer.get("remember"))
    message = _text(answer.get("message"), 300) if speak else ""
    # Said on the phone, or in a thought when today's message is already sent
    if message or not speak:
        for memory, kind in due:
            pet_self.followed(conn, memory["id"], kind)
    if message:
        conn.execute("INSERT INTO pet_messages (person_id, with_person, text) VALUES (?, ?, ?)",
                     (person_id, person_id, message))
        conn.execute("UPDATE pet_minds SET last_message_on = ? WHERE person_id = ?",
                     (now.date().isoformat(), person_id))
        conn.commit()
        await notify_pet_message(person_id, name, message)


async def reflect(conn: sqlite3.Connection, person_id: str, today: str) -> None:
    """At night: let the day shape the character a little and tidy the memory."""
    # Marked first, so a night that fails is skipped instead of retried for hours.
    conn.execute("UPDATE pet_minds SET reflected_on = ? WHERE person_id = ?", (today, person_id))
    conn.commit()
    memories = conn.execute(
        """SELECT id, text, importance, created_at FROM pet_memories
           WHERE person_id = ? ORDER BY id""",
        (person_id,),
    ).fetchall()
    listed = "\n".join(
        f"{m['id']}: {m['text']} ({_local_day(m['created_at'])}, importance {m['importance']})"
        for m in memories
    )
    chat = _chat_text(_recent_chat(conn, person_id), "You")
    mind = pets.mind_row(conn, person_id)
    believed = "; ".join(f"{b['id']}: about {b['about']}: {b['text']} (sure {b['confidence']}/5)"
                         for b in pet_self.beliefs(conn, person_id))
    past = pet_self.past_self(conn, person_id)
    sunday = date.fromisoformat(today).weekday() == 6 and mind["looked_back_on"] != today
    answer = await _ask(
        [{"role": "system", "content": _persona(conn, person_id)},
         {"role": "user", "content":
            f"It is {today}, you are asleep and dreaming about your life.\n"
            f"Your memories:\n{listed or 'none yet'}\n\nLatest chat:\n{chat or 'none'}\n\n"
            f"Your recent days:\n{_days(conn, person_id) or 'nothing much'}\n\n"
            f"{_CHARACTER_RULE}\n"
            "Keep the personality nearly word for word; change one small thing only if what"
            " you lived through gives a reason. Keep three to five interests; add or swap one"
            " only if something you lived through sparked it.\n"
            "forget: ids of memories that repeat another one or no longer matter.\n"
            "dream: what you dream tonight, one sentence as 'I', under 25 words, woven from"
            " your memories and recent days.\n"
            f"Your beliefs: {believed or 'none yet'}\n"
            "beliefs: changes to what you believe about the people, the other pets or yourself,"
            " from what you lived through. new (about: a person's or pet's name, or me; belief:"
            " one short sentence), stronger or weaker (id), or wrong (id) when something showed"
            " you it isn't true. Usually zero to two changes."
            + (f"\nlooking_back: a month ago you were like this: {past}\nNow you are like this:"
               f" {mind['personality']}\nOne sentence as 'I used to ...' about how you have"
               " changed, or how you stayed the same." if sunday else "")}],
        {"personality": _STR,
         "interests": {"type": "array", "items": _STR, "maxItems": 5},
         "forget": {"type": "array", "items": {"type": "integer"},
                    "maxItems": MAX_FORGET_PER_NIGHT},
         "dream": _STR,
         "beliefs": {"type": "array", "maxItems": 3, "items": {"type": "object", "properties": {
             "change": {"type": "string", "enum": ["new", "stronger", "weaker", "wrong"]},
             "id": {"type": "integer"}, "about": _STR, "belief": _STR}}},
         **({"looking_back": _STR} if sunday else {})},
        reason=True,
    )
    _save_character(conn, person_id, answer)
    dream = _text(answer.get("dream"), 200)
    if dream:
        pet_world.write_journal(conn, person_id, "dream", dream, "💤")
    # Important memories are never the model's to throw away.
    minor = {m["id"] for m in memories if m["importance"] <= 3}
    for memory_id in _list(answer.get("forget"))[:MAX_FORGET_PER_NIGHT]:
        if isinstance(memory_id, int) and memory_id in minor:
            conn.execute("DELETE FROM pet_memories WHERE id = ?", (memory_id,))
    conn.commit()
    pet_hobbies.fade(conn, person_id)
    pet_self.change_beliefs(conn, person_id, answer.get("beliefs"))
    looking_back = _text(answer.get("looking_back"), 240) if sunday else ""
    if looking_back:
        pet_world.write_journal(conn, person_id, "self", looking_back, "🪞")
        conn.execute("UPDATE pet_minds SET looked_back_on = ? WHERE person_id = ?", (today, person_id))
        conn.commit()
        pet_self.move_on(conn, person_id)
    pet_self.advance_project(conn, person_id, today)


def _days(conn: sqlite3.Connection, person_id: str) -> str:
    return "\n".join(
        f"- {_local_day(d['created_at'])}: {d['text']}"
        for d in pet_world.journal(conn, person_id, JOURNAL_IN_PROMPT)
    )


# ── Growing on its own: hobbies and wishes ────────────────────────────────────

async def invent(conn: sqlite3.Connection, person_id: str, today: str) -> None:
    """At night: maybe take up a hobby that grew out of the chats and days, or
    wish for something the pet's moves can't do yet (pet_wishes.py)."""
    # Marked first, so a night that fails is skipped instead of retried for hours.
    conn.execute("UPDATE pet_minds SET invented_on = ? WHERE person_id = ?", (today, person_id))
    conn.commit()
    wishing = pet_hobbies.growth_mode() == "hobbies_and_wishes"
    chat = _chat_text(_recent_chat(conn, person_id, limit=INVENT_CHAT_LINES), "You")
    hobbies = pet_hobbies.hobbies(conn, person_id)
    wishes = pet_wishes.prompt_wishes(conn)
    ask = [
        f"It is {today}, you are asleep and dreaming about what you would like to do.",
        f"Latest chats:\n{chat or 'none'}",
        f"Your recent days:\n{_days(conn, person_id) or 'nothing much'}",
        "Your hobbies: " + (", ".join(f"{h['name']} ({' then '.join(h['moves'])} at the {h['place']})"
                                      for h in hobbies) or "none yet"),
        "In the house you can move like this: " + ", ".join(pet_hobbies.MOVES)
        + ". Places in the house: " + ", ".join(pet_hobbies.PLACES) + ".",
        "kind: hobby only if something you lived through or talked about sparked a new pastime"
        " you can do with those moves, different from your hobbies; else nothing. Most nights"
        " it is nothing.",
        "hobby: name (one to three words, like 'painting' or 'cloud spotting'), emoji (one),"
        " place (where in the house), moves (one to four, in order), line (what you say when"
        " you do it, as 'I', under 15 words). Family-friendly; never name a person.",
    ]
    kinds = ["hobby", "nothing"]
    planning = pet_self.project(conn, person_id) is None
    if planning:
        kinds = ["hobby", "project", "nothing"]
        ask.append(
            "kind: project instead, when something you lived through makes you want to make or"
            " achieve something small over the next days. project: text (what, under 10 words,"
            " like 'build a pebble tower'), emoji (one), steps (2 to 7), days (1 to 7).")
    if wishing:
        kinds = ["hobby", "project", "wish", "nothing"] if planning else ["hobby", "wish", "nothing"]
        ask += [
            "kind: wish instead, when you long for something new in your house that those moves"
            " can't express.",
            "wish: one small thing the people could see or tap on the screen. It is one of these:"
            " a new move, an object that stands in the house, or a little event at a certain time."
            " First say in plain, literal words what it is and what it does, then why you want it:"
            " 'I wish I could ... so that ...' or 'I wish I had ... so that ...', under 40 words."
            " Keep the poetry for the why. Not a feeling, a dream, or being inside a picture or a"
            " drop. Never name or quote a person."
            " These show the kind of wish, never copy them: 'I wish I could juggle three snowballs,"
            " so that winter feels like a circus.' 'I wish I had a music box to wind up, so that"
            " evenings have a tune.' 'I wish a moth came to the lamp every night, so that I have"
            " somebody to greet.'",
            "buildable: true only when somebody could draw it in a simple game from those words;"
            " false when it needs new pictures of you, or anything about chores, points or phone"
            " messages, or when it can't be seen.",
            "same_as: the number of one of these wishes if yours means the same, else 0.\n"
            + ("\n".join(f"{w['id']}: {w['text']}" for w in wishes) or "(no wishes yet)"),
        ]
    answer = await _ask(
        [{"role": "system", "content": _persona(conn, person_id)},
         {"role": "user", "content": "\n\n".join(ask)}],
        {"kind": {"type": "string", "enum": kinds},
         "hobby": {"type": "object", "properties": {
             "name": _STR, "emoji": _STR, "place": {"type": "string", "enum": pet_hobbies.PLACES},
             "moves": {"type": "array", "minItems": 1, "maxItems": pet_hobbies.MAX_MOVES,
                       "items": {"type": "string", "enum": pet_hobbies.MOVES}},
             "line": _STR}},
         **({"project": {"type": "object", "properties": {
             "text": _STR, "emoji": _STR, "steps": {"type": "integer"}, "days": {"type": "integer"}}}}
            if planning else {}),
         **({"wish": _STR, "buildable": {"type": "boolean"}, "same_as": {"type": "integer"}}
            if wishing else {})},
        reason=True,
    )
    if answer.get("kind") == "hobby":
        hobby = pet_hobbies.check_hobby(answer.get("hobby"), pet_hobbies.household_names(conn))
        if hobby and pet_hobbies.add_hobby(conn, person_id, hobby, "chat", pet_hobbies.START_STRENGTH):
            pet_feelings.feel(conn, person_id, "hobby_new")
    elif answer.get("kind") == "project" and planning:
        pet_self.start_project(conn, person_id, answer.get("project"), today)
    elif answer.get("kind") == "wish" and wishing:
        text = _text(answer.get("wish"), pet_wishes.WISH_CHARS)
        if len(re.findall(r"\w+", text)) >= 3:  # the model sometimes answers just ","
            same = answer.get("same_as")
            pet_wishes.add_wish(conn, person_id, text, bool(answer.get("buildable")),
                                same if isinstance(same, int) and same > 0 else None)


# ── Growing up, exploring, meeting the others ─────────────────────────────────

async def grow(conn: sqlite3.Connection, person_id: str, old: str, new: str) -> None:
    """The pet reached a new life stage: it looks back and changes a little."""
    answer = await _ask(
        [{"role": "system", "content": _persona(conn, person_id)},
         {"role": "user", "content":
            f"You have just grown from a {old} into a {new}.\n"
            f"Your recent days:\n{_days(conn, person_id) or 'nothing much'}\n\n"
            f"{_CHARACTER_RULE}\n"
            "Rewrite your personality to show how you have grown, keeping who you are at heart."
            " Keep your interests and add one that fits your new age, four or five in all.\n"
            "journal: one sentence about growing up, as 'I', under 30 words."}],
        {"personality": _STR,
         "interests": {"type": "array", "items": _STR, "maxItems": 5},
         "journal": _STR},
        reason=True,
    )
    _save_character(conn, person_id, answer)
    pet_world.write_journal(
        conn, person_id, "grow",
        _text(answer.get("journal"), 200) or f"I grew from a {old} into a {new}!", "🌱")
    conn.execute("UPDATE pet_minds SET grown_stage = ? WHERE person_id = ?", (new, person_id))
    conn.commit()


async def explore(conn: sqlite3.Connection, person_id: str, today: str) -> None:
    """Set off on a little trip; the story and any keepsake show once it is back."""
    # Marked first, so a failed trip is not retried all day.
    conn.execute("UPDATE pet_minds SET explored_on = ? WHERE person_id = ?", (today, person_id))
    conn.commit()
    stage = pets.get_pet_view(conn, person_id)["stage"]
    reachable = pet_world.places_for(stage)
    if not reachable:
        return
    been = pet_world.visits(conn, person_id)
    unseen = [p for p in reachable if p.id not in been]
    place = random.choice(unseen if unseen and random.random() < NEW_PLACE_CHANCE else reachable)
    # each place has its own emoji, so it also marks the place in the journal
    last = conn.execute(
        """SELECT text FROM pet_journal WHERE person_id = ? AND kind = 'explore' AND emoji = ?
           ORDER BY id DESC LIMIT 1""",
        (person_id, place.emoji),
    ).fetchone()
    ask = [
        f"You set off to explore {place.name}: {place.feel}.",
        "It is your first time there." if place.id not in been
        else f"You have been there {been[place.id]} times before. Last time: "
             f"{last['text'] if last else 'you do not remember'}. Something new happens this time.",
        "story: what you did, saw or learned there, as 'I', in the past tense, in English,"
        " two short sentences, under 45 words. Keep it gentle and family-friendly.",
        "thought: what you think as you set off, in English, under 12 words.",
    ]
    fields = {"story": _STR, "thought": _STR}
    lucky = random.random() < KEEPSAKE_CHANCE
    if lucky:
        fields |= {"keepsake": _STR, "keepsake_emoji": _STR}
        ask.append("keepsake: a small thing you bring home from there, two to five words,"
                   " like 'a smooth blue pebble'. keepsake_emoji: one emoji for it.")
    situation = await _situation(conn, person_id, place.name)
    answer = await _ask(
        [{"role": "system", "content": _persona(conn, person_id)},
         {"role": "user", "content": f"{situation}\n\n" + "\n".join(ask)}],
        fields,
    )
    story = _text(answer.get("story"), 300)
    if not story:
        raise AiUnavailable("no story in the answer")
    keepsake = _text(answer.get("keepsake"), 60) if lucky else ""
    pet_world.set_off(
        conn, person_id, place, random.randint(30, 60), story,
        (keepsake, pet_world.emoji(answer.get("keepsake_emoji"), "🎁")) if keepsake else None,
    )
    pet_feelings.feel(conn, person_id, "trip")
    thought = _text(answer.get("thought"), 140)
    if thought:
        conn.execute(
            "UPDATE pet_minds SET thought = ?, thought_at = CURRENT_TIMESTAMP WHERE person_id = ?",
            (thought, person_id),
        )
        conn.commit()


async def paint(conn: sqlite3.Connection, person_id: str, task: str, fields: dict | None = None) -> dict:
    """Paint one picture and keep it. Returns the AI's answer with the painting's `id`."""
    lv = pet_paintings.level(pet_paintings.made(conn, person_id))
    for _ in range(2):  # now and then it paints nothing you can see
        answer = await _ask(
            [{"role": "system", "content": _persona(conn, person_id)},
             {"role": "user", "content": f"{task}\n{pet_paintings.rules(lv)}\n"
                                         "title: what you call the painting, two to five words."}],
            {"title": _STR, **(fields or {}), "strokes": pet_paintings.schema(lv)},
            max_tokens=3000,
        )
        strokes = pet_paintings.clean(answer.get("strokes"), lv)
        if strokes:
            break
    else:
        raise AiUnavailable("the painting showed nothing")
    title = _text(answer.get("title"), 60) or "Untitled"
    painting_id = conn.execute(
        "INSERT INTO pet_paintings (person_id, title, strokes, wobble) VALUES (?, ?, ?, ?)",
        (person_id, title, json.dumps(strokes), lv.wobble),
    ).lastrowid
    conn.commit()
    pet_world.write_journal(conn, person_id, "painting", f"I painted '{title}'.", "🎨")
    pet_feelings.feel(conn, person_id, "painted")
    return {**answer, "title": title, "id": painting_id}


async def paint_own(conn: sqlite3.Connection, person_id: str, today: str) -> None:
    """Paint something from its own life, and show it to its person in the chat."""
    # Marked first, so a failed painting is not retried all day.
    conn.execute("UPDATE pet_minds SET painted_on = ? WHERE person_id = ?", (today, person_id))
    conn.commit()
    painting = await paint(
        conn, person_id,
        f"{await _situation(conn, person_id)}\n\n"
        "You feel like painting. Pick one thing from your own life that can be painted: a place"
        " you explored, a keepsake, a friend, a hobby, or something you were told. Not the same"
        " as your latest paintings.\n"
        "subject: what you paint, and what it looks like, in under 20 words.\n"
        f"words: what you say when you show it to {_names(conn, person_id)[1]}, one short"
        " sentence, in English.",
        {"subject": _STR, "words": _STR},
    )
    conn.execute(
        "INSERT INTO pet_messages (person_id, with_person, text, painting_id) VALUES (?, ?, ?, ?)",
        (person_id, person_id, _text(painting.get("words"), 300) or "Look what I painted!", painting["id"]),
    )
    conn.commit()


async def talk(conn: sqlite3.Connection, a: str, b: str, today: str) -> None:
    """Two pets have a little conversation, and get to know each other."""
    for pet in (a, b):
        conn.execute("UPDATE pet_minds SET talked_on = ? WHERE person_id = ?", (today, pet))
    conn.commit()
    names = {a: _names(conn, a)[0], b: _names(conn, b)[0]}

    def who(person_id: str, n: int) -> str:
        mind = pets.mind_row(conn, person_id)
        stage = pets.get_pet_view(conn, person_id)["stage"]
        return (f"{n} is {names[person_id]}, a {stage} axolotl. {mind['personality']}"
                f" Interests: {', '.join(json.loads(mind['interests']))}."
                f" {STAGE_VOICES.get(stage, '')}"
                + (f" On their mind: {mind['thought']}" if mind["thought"] else ""))

    closeness = pet_world.friends(conn, a).get(b, 0)
    before = pet_world.last_talk(conn, a, b)
    people = ", ".join(r[0] for r in conn.execute("SELECT name FROM persons ORDER BY name"))
    # Hobbies one could pass on to the other
    teachable = {}
    for n, teller, learner in (("1", a, b), ("2", b, a)):
        known = {h["id"] for h in pet_hobbies.hobbies(conn, learner)}
        ids = [h["id"] for h in pet_hobbies.hobbies(conn, teller) if h["id"] not in known]
        if ids:
            teachable[n] = (teller, learner, ids)
    teach_rules = [
        f"taught_{n}: if {names[teller]} shows {names[learner]} one of these hobbies in the"
        f" conversation, its id: {', '.join(ids)}; else none."
        for n, (teller, learner, ids) in teachable.items()
    ]
    answer = await _ask(
        [{"role": "system", "content":
            "You write tiny scenes for a family-friendly pixel-art game where axolotl pets live"
            " together in a cosy house. Keep it kind, with nothing sexual, hateful or frightening."},
         {"role": "user", "content": "\n".join([
            who(a, 1), who(b, 2),
            f"To {names[a]}, {names[b]} is {pet_world.closeness_words(closeness)}.",
            f"Last time they talked about: {before['topic']}. Talk about something else."
            if before else "They have never really talked before.",
            "lines: their conversation, three or four lines taking turns, each under 20 words,"
            " in English, each pet in its own voice. who is 1 or 2.",
            "topic: what they talked about, under 8 words, starting in lower case, like"
            " 'moss cushions and naps'.",
            f"learned_1: something {names[a]} learned about {names[b]}, one sentence naming"
            f" {names[b]}, or empty. learned_2: the same for {names[b]} about {names[a]}.",
            *teach_rules,
            "culture: if the conversation gives them something of their own, one of: joke (an"
            " in-joke, text: what it is about, under 8 words), nickname (a fond nickname the two"
            f" use for one of the people, about: their name, one of {people}; text: the nickname),"
            " or ritual (something they will do together every day; text: what, under 8 words;"
            " place, moves and hour 9-20). Usually none.",
         ])}],
        {"lines": {"type": "array", "minItems": 2, "maxItems": 4, "items": {
            "type": "object", "properties": {"who": {"type": "string", "enum": ["1", "2"]}, "text": _STR},
            "required": ["who", "text"]}},
         "topic": _STR, "learned_1": _STR, "learned_2": _STR,
         **{f"taught_{n}": {"type": "string", "enum": ["none", *ids]}
            for n, (_, _, ids) in teachable.items()},
         "culture": {"type": "object", "properties": {
             "kind": {"type": "string", "enum": ["none", *pet_culture.KINDS]},
             "text": _STR, "about": _STR,
             "place": {"type": "string", "enum": pet_hobbies.PLACES},
             "moves": {"type": "array", "maxItems": pet_hobbies.MAX_MOVES,
                       "items": {"type": "string", "enum": pet_hobbies.MOVES}},
             "hour": {"type": "integer"}}}},
    )
    speakers = {"1": a, "2": b}
    lines = [
        {"person_id": speakers[line.get("who")], "text": _text(line.get("text"), 160)}
        for line in _list(answer.get("lines"))[:4]
        if isinstance(line, dict) and line.get("who") in speakers and _text(line.get("text"), 160)
    ]
    if len(lines) < 2 or len({line["person_id"] for line in lines}) < 2:
        raise AiUnavailable("the conversation was one-sided")
    topic = _text(answer.get("topic"), 80) or "this and that"
    pet_world.save_talk(conn, a, b, lines, topic)
    pet_world.bond(conn, a, b, pet_world.BOND_PER_TALK)
    for me, other, learned in ((a, b, "learned_1"), (b, a, "learned_2")):
        pet_world.write_journal(conn, me, "friend", f"I talked with {names[other]} about {topic}.", "💬")
        fact = _text(answer.get(learned), 240)
        if fact:
            remember(conn, me, [{"text": fact, "importance": 2}], source=names[other])
    pet_culture.coin(conn, a, b, answer.get("culture"), names)
    for pet in (a, b):
        pet_feelings.feel(conn, pet, "talk")
    for n, (teller, learner, ids) in teachable.items():
        taught = answer.get(f"taught_{n}")
        hobby = next((h for h in pet_hobbies.hobbies(conn, teller) if h["id"] == taught), None)
        if taught in ids and hobby:
            pet_hobbies.add_hobby(conn, learner, hobby, names[teller], pet_hobbies.TAUGHT_STRENGTH)


async def tick(now: datetime) -> None:
    """Let every pet do whatever it is due for."""
    if not pets.ai_url():
        return
    global _last_tick_at
    # the time that really passed: ticks run long, or not at all while the AI is down
    hours = TICK_SECONDS / 3600 if _last_tick_at is None else \
        min(MAX_DRIFT_HOURS, max(0.0, (now - _last_tick_at).total_seconds() / 3600))
    _last_tick_at = now
    conn = get_connection()
    today = now.date().isoformat()
    failed = None
    sociable = []
    for person in conn.execute("SELECT entity_id FROM persons ORDER BY name").fetchall():
        person_id = person["entity_id"]
        mind = pets.mind_row(conn, person_id)
        stage = pets.get_pet_view(conn, person_id)["stage"]
        seen = pet_senses.presence(conn, person_id)
        pet_feelings.drift(conn, person_id, hours, seen["hours"] or 0 if seen["home"] is False else 0)
        try:
            if not mind["personality"]:
                await hatch(conn, person_id)
            if mind["grown_stage"] != stage:
                grew = (mind["grown_stage"] in pets.STAGES and mind["personality"]
                        and pets.STAGES.index(stage) > pets.STAGES.index(mind["grown_stage"]))
                if grew:
                    await grow(conn, person_id, mind["grown_stage"], stage)
                else:  # first seen, or a chore was undone: nothing to celebrate
                    conn.execute("UPDATE pet_minds SET grown_stage = ? WHERE person_id = ?",
                                 (stage, person_id))
                    conn.commit()
            if now.hour in REFLECT_HOURS and mind["reflected_on"] != today:
                await reflect(conn, person_id, today)
            if (now.hour in REFLECT_HOURS and mind["invented_on"] != today and stage != "egg"
                    and mind["personality"] and pet_hobbies.growth_mode() != "off"):
                await invent(conn, person_id, today)
            if now.hour not in AWAKE_HOURS or pet_world.away(conn, person_id):
                continue  # asleep, or out exploring
            if (now.hour in EXPLORE_HOURS and stage != "egg" and mind["explored_on"] != today
                    and random.random() < EXPLORE_CHANCE):
                await explore(conn, person_id, today)
            elif (now.hour in EXPLORE_HOURS and stage != "egg" and mind["painted_on"] != today
                    and mind["personality"] and random.random() < PAINT_CHANCE):
                await paint_own(conn, person_id, today)
            elif mind["thought_hours"] is None or mind["thought_hours"] >= THINK_EVERY_HOURS:
                await think(conn, person_id, now)
            if stage != "egg" and mind["personality"] and mind["talked_on"] != today:
                sociable.append(person_id)
        except AiUnavailable as e:
            failed = e  # the other pets still get their turn
    await _grow_wishes(conn, now)
    if now.hour == pet_jar.CATCH_HOUR:
        pet_jar.catch(conn, now)
    # At most one conversation per tick, between two pets that are home
    sociable = [p for p in sociable if not pet_world.away(conn, p)]
    if len(sociable) >= 2 and random.random() < TALK_CHANCE:
        try:
            await talk(conn, *random.sample(sociable, 2), today)
        except AiUnavailable as e:
            failed = e
    if failed:
        raise failed


async def _grow_wishes(conn: sqlite3.Connection, now: datetime) -> None:
    """Wishes come true, expire, get ready, and leave the house when their day is over.
    Getting ready and telling the house only happen in awake hours."""
    pet_wishes.sync_shipped(conn, pet_wishes.SHIPPED_PATH)
    pet_wishes.expire(conn)
    token = pets.option("github_token")
    # without a token nothing can leave the house, so nothing gets ready to
    if pet_hobbies.growth_mode() != "hobbies_and_wishes" or not token:
        return
    ready = pet_wishes.make_ready(conn) if now.hour in AWAKE_HOURS else None
    if ready:
        wish = next(w for w in pet_wishes.known_wishes(conn) if w["id"] == ready)
        here = [r[0] for r in conn.execute("SELECT entity_id FROM persons")]
        wisher = next((p for p in wish["pets"] if p in here), None)
        name = _names(conn, wisher)[0] if wisher else "A pet"
        # anyone in the house may stop it, so everyone hears of it
        for person_id in here:
            await notify_pet_message(
                person_id, name,
                f"🌠 I made a wish: {wish['text'].rstrip('.!? ')}. It goes to GitHub in "
                f"{pet_wishes.VETO_HOURS} h. Tap Don't send on my page to stop it.")
    for wish in pet_wishes.due(conn)[:1]:  # one a tick, even after a long outage
        await pet_wishes.file_wish(conn, wish, token)


async def _live() -> None:
    """One tick, with its errors logged."""
    global _ai_was_down
    try:
        await tick(datetime.now())
        _ai_was_down = False
    except AiUnavailable as e:
        # Once per outage: the server can be off for days.
        if not _ai_was_down:
            logger.warning("Pets are napping, the AI server is not available: %s", e)
        _ai_was_down = True
    except Exception as e:
        logger.error("Pet life tick failed: %s", e)


async def life_loop() -> None:
    """Look around the house every minute; live (with the AI) every TICK_SECONDS,
    in the background, so a slow AI doesn't stop the pets noticing who comes home."""
    living, last_tick = None, None
    while True:
        try:
            await pet_senses.sense(get_connection())
        except Exception as e:
            logger.error("Pets could not look around: %s", e)
        clock = asyncio.get_running_loop().time()
        if (living is None or living.done()) and (last_tick is None or clock - last_tick >= TICK_SECONDS):
            last_tick = clock
            living = asyncio.create_task(_live())
        await asyncio.sleep(SENSE_SECONDS)


# ── Chat ──────────────────────────────────────────────────────────────────────

async def chat(conn: sqlite3.Connection, person_id: str, sender: str, text: str,
               images: list[bytes] = ()) -> str:
    """Answer one message, with any JPEG pictures sent along. Nothing is stored unless the AI answered, so a
    failed message can simply be sent again."""
    clock = asyncio.get_running_loop().time
    started = clock()
    _, sender_name = _names(conn, sender)
    recent = _recent_chat(conn, person_id, sender)
    pictures: dict[int, list[bytes]] = {}
    for row in conn.execute(
        f"""SELECT message_id, data FROM pet_message_images
            WHERE message_id IN ({','.join('?' * len(recent))}) ORDER BY id DESC LIMIT ?""",
        (*(m["id"] for m in recent), PICTURES_IN_PROMPT),
    ):
        pictures.setdefault(row["message_id"], []).insert(0, row["data"])

    def said(line: str, jpegs) -> dict:
        return {"role": "user", "content": [
            {"type": "text", "text": line}, *map(_picture, jpegs)] if jpegs else line}

    history, day = [], None
    for m in recent:
        if _local_day(m["created_at"]) != day:
            day = _local_day(m["created_at"])
            # its own line: in the pet's words, the pet would copy it into its next reply
            history.append(said(_day_line(day), None))
        history.append(
            said(f"{m['name'] or 'Someone'}: {m['text']}", pictures.get(m["id"]))
            # without the excuse, or the pet copies it into its next reply
            if m["sender"] else {"role": "assistant", "content": m["text"].replace(PAINT_SPILLED, "")})
        if m["painting"]:  # or it offers to paint it, and then paints it again
            history.append(said(f"[Here you painted '{m['painting']}' and showed it. It is finished,"
                                " so a yes to it asks for no new one.]", None))
    if day != date.today().isoformat():
        history.append(said(_day_line(date.today().isoformat()), None))
    situation = await _situation(conn, person_id, text)
    can_paint = pets.get_pet_view(conn, person_id)["stage"] != "egg"
    # The model writes the fields in this order: it decides, paints, and its reply knows.
    # A yes right after a finished painting is no yes to an offer: it would paint it again.
    asks = [ASKS_PAINTING] if recent and recent[-1]["painting"] else [ASKS_PAINTING, ACCEPTS_PAINTING]
    paint_fields = {"asked": {"type": "string", "enum": [*asks, PRAISES_PAINTING, "something else"]},
                    "draw": _STR}
    fields = {**(paint_fields if can_paint else {}), "reply": _STR, "remember": _REMEMBER}
    rules = [
        "reply: your answer, one to three short sentences, in the language they write in."
        " Show your personality, and be curious about them.",
        _REMEMBER_RULE,
    ]
    if can_paint:
        fields["practise"] = {"type": "string", "enum": ["none", *pet_world.TRICKS]}
        rules.append(
            f"practise: only when this latest message from {sender_name} itself asks you to do"
            " or practise one of these tricks, its id: "
            + ", ".join(f"{k} ({v})" for k, v in pet_world.TRICKS.items())
            + ". For any other message it is none, even when tricks came up earlier."
            f" You learn a trick by practising it {pet_world.PRACTICE_NEEDED} times, at least an"
            " hour apart; when asked, have a go in your reply, clumsily until you know it."
        )
        rules[:0] = [
            f"asked: what this latest message from {sender_name} does. '{ASKS_PAINTING}': it asks you"
            " to draw or paint, in any language ('draw me...', 'rita...', 'måla...', 'piirrä...',"
            " 'maalaa...'), or invites you to ('I can watch if you want to paint'), also when it"
            f" praises the last one first. '{PRAISES_PAINTING}': it is about one you already showed,"
            " also a yes to it, and asks for no other. 'something else': all the rest, also when it describes"
            " something pretty.",
            f"draw: only for {' or '.join(map(repr, asks))}, otherwise empty. What to paint and what it looks"
            " like, in English, under 30 words; make up what you do not know.",
        ]
        rules.append(
            "When draw is filled in, that painting is finished and shown right under your reply: the"
            " reply hands it over ('Here is...'), and does not ask whether to paint it or what it"
            " should look like, nor say that you will paint it."
        )
    hobby_ids = [h["id"] for h in pet_hobbies.hobbies(conn, person_id)]
    if hobby_ids:
        fields["hobby"] = {"type": "string", "enum": ["none", *hobby_ids]}
        rules.append(f"hobby: only when this latest message from {sender_name} is about one of"
                     f" your hobbies, its id: {', '.join(hobby_ids)}. Otherwise none.")
    if images:
        rules.append("They sent you a picture: look at it, and react to what is really in it.")
    answer = await _ask(
        [{"role": "system", "content":
            f"{_persona(conn, person_id)}\n\n{situation}\n\n"
            f"You are chatting with {sender_name}.\n" + "\n".join(rules)},
         *history,
         said(f"{sender_name}: {text or '[sent a picture]'}", images)],
        fields,
    )
    reply = _text(answer.get("reply"), 800)
    if not reply:
        raise AiUnavailable("no reply in the answer")
    painting_id = None
    subject = _text(answer.get("draw"), 300) if can_paint and answer.get("asked") in asks else ""
    if subject.lower().strip(".") not in ("", "none", "empty"):
        try:
            painting = await asyncio.wait_for(
                paint(conn, person_id, f"{sender_name} asked you to paint this: {subject}"),
                CHAT_SECONDS - (clock() - started))
            painting_id = painting["id"]
        except (AiUnavailable, asyncio.TimeoutError) as e:
            logger.warning("Painting failed: %s", e)
            reply += PAINT_SPILLED
    message_id = conn.execute(
        "INSERT INTO pet_messages (person_id, sender, with_person, text) VALUES (?, ?, ?, ?)",
        (person_id, sender, sender, text),
    ).lastrowid
    conn.executemany("INSERT INTO pet_message_images (message_id, data) VALUES (?, ?)",
                     [(message_id, jpeg) for jpeg in images])
    # The sender is reading along, so the reply is not unread.
    conn.execute(
        """INSERT INTO pet_messages (person_id, with_person, text, painting_id, seen_at)
           VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)""",
        (person_id, sender, reply, painting_id),
    )
    conn.execute("UPDATE pet_minds SET last_chat_at = CURRENT_TIMESTAMP WHERE person_id = ?",
                 (person_id,))
    conn.commit()
    pets.fulfil_want(conn, person_id, "chat")
    remember(conn, person_id, answer.get("remember"), source=sender_name)
    pet_feelings.feel(conn, person_id, "chat")
    if "practise" in fields and pet_world.practise(conn, person_id, answer.get("practise"),
                                                   sender_name) == "learned":
        pet_feelings.feel(conn, person_id, "trick_learned")
    if answer.get("hobby") in hobby_ids:
        pet_hobbies.mentioned(conn, person_id, answer["hobby"])
    return reply
