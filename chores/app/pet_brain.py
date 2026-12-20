"""Chores – The pets' minds: personality, thoughts, wants, memory and chat.

Everything runs on the household's own llama.cpp server (the `ai_url` option).
The model only ever returns text and a want; it has no way to act on chores or
on Home Assistant. Every answer is checked before it is stored.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import sqlite3
from datetime import date, datetime, timedelta

import httpx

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

MAX_MEMORIES = 200
MEMORIES_IN_PROMPT = 20
MAX_FORGET_PER_NIGHT = 10
CHAT_HISTORY = 12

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
TEMPERATURE = 0.6

# One request at a time: the AI server is shared with the rest of the house.
_ai_lock = asyncio.Lock()
_ai_was_down = False


class AiUnavailable(Exception):
    """The AI server is off, busy loading, or gave an unusable answer."""


# ── AI server ─────────────────────────────────────────────────────────────────

async def _loaded_model(client: httpx.AsyncClient, url: str) -> str:
    """The model the server has in memory. Naming any other would make it swap
    models for everyone, or fill a GPU somebody emptied on purpose."""
    resp = await client.get(f"{url}/v1/models")
    resp.raise_for_status()
    for model in resp.json()["data"]:
        # Only a server that can switch models reports a status.
        if (model.get("status") or {}).get("value", "loaded") == "loaded":
            return model["id"]
    raise AiUnavailable("no model is loaded")


async def _ask(messages: list[dict], properties: dict, *, reason: bool = False) -> dict:
    """Ask the AI for a JSON object with these properties."""
    url = pets.ai_url()
    if not url:
        raise AiUnavailable("ai_url is not set")
    schema = {"type": "object", "properties": properties, "required": list(properties)}
    try:
        async with _ai_lock, httpx.AsyncClient(timeout=AI_TIMEOUT) as client:
            resp = await client.post(f"{url}/v1/chat/completions", json={
                "model": await _loaded_model(client, url),
                "messages": messages,
                "max_tokens": 3000 if reason else 600,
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


_STR = {"type": "string"}
_REMEMBER = {
    "type": "array",
    "maxItems": 3,
    "items": {
        "type": "object",
        "properties": {
            "text": _STR,
            "importance": {"type": "integer", "minimum": 1, "maximum": 5},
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


def remember(conn: sqlite3.Connection, person_id: str, items, source: str = "") -> None:
    """Store what the AI wants to keep, then drop the least important overflow."""
    known = [
        _words(r["text"]) for r in conn.execute(
            "SELECT text FROM pet_memories WHERE person_id = ?", (person_id,)
        )
    ]
    for item in _list(items)[:3]:
        if not isinstance(item, dict):
            continue
        text = _text(item.get("text"), 240)
        words = _words(text)
        if not text or any(_same(words, k) for k in known):
            continue
        known.append(words)
        importance = item.get("importance")
        importance = min(5, max(1, importance)) if isinstance(importance, int) else 3
        conn.execute(
            "INSERT INTO pet_memories (person_id, source, text, importance) VALUES (?, ?, ?, ?)",
            (person_id, source, text, importance),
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
    if mind["personality"]:
        lines.append(f"Your personality: {mind['personality']}")
    if interests:
        lines.append(f"Your interests: {interests}.")
    lines.append(
        "Always stay in character and speak as 'I'. Sound like a creature with its own"
        " opinions, never like an assistant or a reminder app. Plain spoken text only: no"
        " asterisks, no stage directions, no describing your own movements. Children may read this:"
        " keep it kind and family-friendly, with nothing sexual, hateful or frightening."
        " You can only talk: never claim to have done a chore or controlled the house."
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
    if is_day is not None:
        lines.append("Outside it is " + ("light" if is_day else "dark")
                     + (" and raining." if is_raining else "."))
    for other in others:
        pet, owner = _names(conn, other["entity_id"])
        lines.append(f"You share the house with {pet}, {owner}'s axolotl."
                     + (f" {pet} is thinking: {other['thought']}" if other["thought"] else ""))
    if mind["want_text"]:
        lines.append(f"You currently want: {mind['want_text']}")
    memories = recall(conn, person_id, about)
    if memories:
        lines.append("What you remember:")
        lines += [
            f"- {m['text']} ({m['created_at'][:10]}{', from ' + m['source'] if m['source'] else ''})"
            for m in memories
        ]
    return "\n".join(lines)


_REMEMBER_RULE = (
    "remember: new facts about people: their plans and appointments, likes, family, work,"
    " news. Leave it empty if you learned none. Write each as a full English sentence that"
    " names the person, with real dates instead of words like 'Monday' or 'tomorrow'."
    " Never repeat something you already remember, and never store chores or your own thoughts."
)


def _recent_chat(conn: sqlite3.Connection, person_id: str,
                 with_person: str | None = None) -> list[sqlite3.Row]:
    """The pet's latest lines with everyone, or with one person only."""
    rows = conn.execute(
        """SELECT m.sender, m.text, p.name FROM pet_messages m
           LEFT JOIN persons p ON p.entity_id = m.sender
           WHERE m.person_id = ? AND (? IS NULL OR m.with_person = ?)
           ORDER BY m.id DESC LIMIT ?""",
        (person_id, with_person, with_person, CHAT_HISTORY),
    ).fetchall()
    return rows[::-1]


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
            options[("chore", r["category"])] = f"that your person does a {r['category']} chore"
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

    speak = (
        now.hour in MESSAGE_HOURS
        and mind["last_message_on"] != now.date().isoformat()
        and random.random() < MESSAGE_CHANCE
    )
    if speak:
        fields["message"] = _STR
        ask.append(
            f"message: something you want to tell or ask {owner} on their phone, in English,"
            " at most two short sentences. Make it personal: follow up on a memory, share"
            " your wish or an interest. Do not mention chores or anything being overdue."
            " Leave it empty if you have nothing to say."
        )

    chat = "\n".join(
        f"{m['name'] or name}: {m['text']}" for m in _recent_chat(conn, person_id)
    )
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
        f"{m['id']}: {m['text']} ({m['created_at'][:10]}, importance {m['importance']})"
        for m in memories
    )
    chat = "\n".join(f"{m['name'] or 'You'}: {m['text']}" for m in _recent_chat(conn, person_id))
    answer = await _ask(
        [{"role": "system", "content": _persona(conn, person_id)},
         {"role": "user", "content":
            f"It is {today}, you are asleep and dreaming about your life.\n"
            f"Your memories:\n{listed or 'none yet'}\n\nLatest chat:\n{chat or 'none'}\n\n"
            f"{_CHARACTER_RULE}\n"
            "Keep the personality nearly word for word; change one small thing only if what"
            " you lived through gives a reason. Keep three to five interests; add or swap one"
            " only if something you lived through sparked it.\n"
            "forget: ids of memories that repeat another one or no longer matter."}],
        {"personality": _STR,
         "interests": {"type": "array", "items": _STR, "maxItems": 5},
         "forget": {"type": "array", "items": {"type": "integer"},
                    "maxItems": MAX_FORGET_PER_NIGHT}},
        reason=True,
    )
    _save_character(conn, person_id, answer)
    # Important memories are never the model's to throw away.
    minor = {m["id"] for m in memories if m["importance"] <= 3}
    for memory_id in _list(answer.get("forget"))[:MAX_FORGET_PER_NIGHT]:
        if isinstance(memory_id, int) and memory_id in minor:
            conn.execute("DELETE FROM pet_memories WHERE id = ?", (memory_id,))
    conn.commit()


async def tick(now: datetime) -> None:
    """Let every pet do whatever it is due for."""
    if not pets.ai_url():
        return
    conn = get_connection()
    today = now.date().isoformat()
    failed = None
    for person in conn.execute("SELECT entity_id FROM persons ORDER BY name").fetchall():
        person_id = person["entity_id"]
        mind = pets.mind_row(conn, person_id)
        try:
            if not mind["personality"]:
                await hatch(conn, person_id)
            if now.hour in REFLECT_HOURS and mind["reflected_on"] != today:
                await reflect(conn, person_id, today)
            if now.hour in AWAKE_HOURS and (
                mind["thought_hours"] is None or mind["thought_hours"] >= THINK_EVERY_HOURS
            ):
                await think(conn, person_id, now)
        except AiUnavailable as e:
            failed = e  # the other pets still get their turn
    if failed:
        raise failed


async def life_loop() -> None:
    global _ai_was_down
    while True:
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
        await asyncio.sleep(TICK_SECONDS)


# ── Chat ──────────────────────────────────────────────────────────────────────

async def chat(conn: sqlite3.Connection, person_id: str, sender: str, text: str) -> str:
    """Answer one message. Nothing is stored unless the AI answered, so a
    failed message can simply be sent again."""
    _, sender_name = _names(conn, sender)
    history = [
        {"role": "user", "content": f"{m['name'] or 'Someone'}: {m['text']}"}
        if m["sender"] else {"role": "assistant", "content": m["text"]}
        for m in _recent_chat(conn, person_id, sender)
    ]
    situation = await _situation(conn, person_id, text)
    answer = await _ask(
        [{"role": "system", "content":
            f"{_persona(conn, person_id)}\n\n{situation}\n\n"
            f"You are chatting with {sender_name}.\n"
            "reply: your answer, one to three short sentences, in the language they write in."
            " Show your personality, and be curious about them.\n" + _REMEMBER_RULE},
         *history,
         {"role": "user", "content": f"{sender_name}: {text}"}],
        {"reply": _STR, "remember": _REMEMBER},
    )
    reply = _text(answer.get("reply"), 800)
    if not reply:
        raise AiUnavailable("no reply in the answer")
    conn.execute(
        "INSERT INTO pet_messages (person_id, sender, with_person, text) VALUES (?, ?, ?, ?)",
        (person_id, sender, sender, text),
    )
    # The sender is reading along, so the reply is not unread.
    conn.execute(
        """INSERT INTO pet_messages (person_id, with_person, text, seen_at)
           VALUES (?, ?, ?, CURRENT_TIMESTAMP)""",
        (person_id, sender, reply),
    )
    conn.execute("UPDATE pet_minds SET last_chat_at = CURRENT_TIMESTAMP WHERE person_id = ?",
                 (person_id,))
    conn.commit()
    pets.fulfil_want(conn, person_id, "chat")
    remember(conn, person_id, answer.get("remember"), source=sender_name)
    return reply
