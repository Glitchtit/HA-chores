"""Looking ahead and a sense of self. No AI: the AI proposes in pet_brain.py,
this stores and checks. Follow-ups on what people told the pet, the pet's own
little projects, its beliefs (which can turn out wrong), who it used to be, and
a memory that is not perfect."""

import random
import re
import sqlite3
from datetime import date, datetime, timedelta

import pet_feelings
import pet_world

FOLLOW_FROM_HOUR = 10       # when pet_brain.MESSAGE_HOURS start: said on the phone
LUCK_BEFORE_HOUR = 15
ASK_FROM_HOUR = 17
PROJECT_CHARS = 80
MAX_STEPS = 7
MAX_DAYS = 7
PROGRESS_CHANCE = 0.6
GIVE_UP_DAYS = 2
MAX_BELIEFS = 12
PAST_DAYS = 30
HAZY_DAYS = 14
FORGET_CHANCE = 0.25
UNSURE_CHANCE = 0.15


def clean_date(value) -> str | None:
    """A YYYY-MM-DD date from the AI, or None."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        return None


# ── Follow-ups ───────────────────────────────────────────────────────────────

def followups(conn: sqlite3.Connection, person_id: str, now: datetime) -> list[tuple]:
    """Memories whose day it is: (memory, 'luck' | 'how')."""
    if now.hour < FOLLOW_FROM_HOUR:
        return []
    today = now.date().isoformat()
    yesterday = (now.date() - timedelta(days=1)).isoformat()
    due = []
    for m in conn.execute(
            """SELECT * FROM pet_memories WHERE person_id = ? AND on_date IN (?, ?)
               AND followed_up < 2 ORDER BY id""", (person_id, today, yesterday)):
        if m["on_date"] == today and now.hour < LUCK_BEFORE_HOUR and m["followed_up"] < 1:
            due.append((m, "luck"))
        elif m["on_date"] == yesterday or now.hour >= ASK_FROM_HOUR:
            due.append((m, "how"))
    return due


def followed(conn: sqlite3.Connection, memory_id: int, kind: str) -> None:
    conn.execute("UPDATE pet_memories SET followed_up = MAX(followed_up, ?) WHERE id = ?",
                 (1 if kind == "luck" else 2, memory_id))
    conn.commit()


# ── Projects ─────────────────────────────────────────────────────────────────

def project(conn: sqlite3.Connection, person_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM pet_projects WHERE person_id = ? AND status = 'active'",
                       (person_id,)).fetchone()
    return dict(row) if row else None


def start_project(conn: sqlite3.Connection, person_id: str, raw: dict, today: str) -> bool:
    """Begin a little project; False when one is going or the proposal is empty."""
    text = str((raw or {}).get("text") or "").strip()[:PROJECT_CHARS].strip()
    if not text or project(conn, person_id):
        return False

    def bounded(value, low, high):
        return min(high, max(low, value)) if isinstance(value, int) else low
    days = bounded(raw.get("days"), 1, MAX_DAYS)
    steps = min(bounded(raw.get("steps"), 2, MAX_STEPS), days + 1)  # one step a night at most
    due = (date.fromisoformat(today) + timedelta(days=days)).isoformat()
    emoji = pet_world.emoji(raw.get("emoji"), "🎯")
    conn.execute("INSERT INTO pet_projects (person_id, text, emoji, steps, due_on) VALUES (?, ?, ?, ?, ?)",
                 (person_id, text, emoji, steps, due))
    pet_world.write_journal(conn, person_id, "project", f"I started something: {text}.", emoji)
    conn.commit()
    return True


def advance_project(conn: sqlite3.Connection, person_id: str, today: str, rng=None) -> None:
    """Nightly: a step forward (more likely when content), done, or given up."""
    p = project(conn, person_id)
    if not p:
        return
    rng = rng or random.random
    feelings = pet_feelings.feelings(conn, person_id)
    chance = PROGRESS_CHANCE + (feelings["content"] - 50) / 200 - (feelings["restless"] - 30) / 200
    if rng() < chance:
        p["done"] += 1
        conn.execute("UPDATE pet_projects SET done = ? WHERE id = ?", (p["done"], p["id"]))
    if p["done"] >= p["steps"]:
        conn.execute("UPDATE pet_projects SET status = 'done' WHERE id = ?", (p["id"],))
        pet_world.write_journal(conn, person_id, "project", f"I finished it: {p['text']}!", "✅")
        conn.commit()
        pet_feelings.feel(conn, person_id, "project_done")
    elif date.fromisoformat(today) - date.fromisoformat(p["due_on"]) >= timedelta(days=GIVE_UP_DAYS):
        conn.execute("UPDATE pet_projects SET status = 'dropped' WHERE id = ?", (p["id"],))
        pet_world.write_journal(conn, person_id, "project",
                                f"I gave up on {p['text']}. Maybe another time.", p["emoji"])
        conn.commit()
        pet_feelings.feel(conn, person_id, "project_dropped")
    conn.commit()


# ── Beliefs ──────────────────────────────────────────────────────────────────

def beliefs(conn: sqlite3.Connection, person_id: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id, about, text, confidence FROM pet_beliefs WHERE person_id = ? ORDER BY id",
        (person_id,))]


def change_beliefs(conn: sqlite3.Connection, person_id: str, changes) -> None:
    """Apply the night's changes: new, stronger, weaker (gone at 0), or wrong."""
    for c in changes if isinstance(changes, list) else []:
        if not isinstance(c, dict):
            continue
        kind = c.get("change")
        if kind == "new":
            text = str(c.get("belief") or "").strip()[:160]
            if text:
                conn.execute("INSERT INTO pet_beliefs (person_id, about, text) VALUES (?, ?, ?)",
                             (person_id, str(c.get("about") or "me")[:40], text))
            continue
        row = conn.execute("SELECT * FROM pet_beliefs WHERE id = ? AND person_id = ?",
                           (c.get("id"), person_id)).fetchone()
        if not row:
            continue
        if kind == "wrong":
            conn.execute("DELETE FROM pet_beliefs WHERE id = ?", (row["id"],))
            pet_world.write_journal(conn, person_id, "self",
                                    f"I thought: {row['text'].rstrip(' .!')}. I was wrong!", "💡")
        elif kind in ("stronger", "weaker"):
            conn.execute("UPDATE pet_beliefs SET confidence = MIN(5, confidence + ?), updated_at = CURRENT_TIMESTAMP"
                         " WHERE id = ?", (1 if kind == "stronger" else -1, row["id"]))
    conn.execute("DELETE FROM pet_beliefs WHERE person_id = ? AND confidence <= 0", (person_id,))
    conn.execute(
        """DELETE FROM pet_beliefs WHERE person_id = ? AND id NOT IN (
               SELECT id FROM pet_beliefs WHERE person_id = ? ORDER BY updated_at DESC, id DESC LIMIT ?)""",
        (person_id, person_id, MAX_BELIEFS))
    conn.commit()


# ── Looking back ─────────────────────────────────────────────────────────────

def past_self(conn: sqlite3.Connection, person_id: str) -> str:
    """Who the pet was about a month ago; the first time asked, who it is now."""
    row = conn.execute("SELECT personality, past_personality FROM pet_minds WHERE person_id = ?",
                       (person_id,)).fetchone()
    if row["past_personality"]:
        return row["past_personality"]
    conn.execute("UPDATE pet_minds SET past_personality = personality, past_at = CURRENT_TIMESTAMP"
                 " WHERE person_id = ?", (person_id,))
    conn.commit()
    return row["personality"]


def move_on(conn: sqlite3.Connection, person_id: str) -> None:
    """After a month, who it is now becomes who it used to be."""
    conn.execute(
        """UPDATE pet_minds SET past_personality = personality, past_at = CURRENT_TIMESTAMP
           WHERE person_id = ? AND past_at <= datetime('now', ?)""", (person_id, f"-{PAST_DAYS} days"))
    conn.commit()


# ── Imperfect memory ─────────────────────────────────────────────────────────

def hazy(memories, rng=None) -> list[dict]:
    """Old minor memories slip away now and then, and old ones get unsure."""
    rng = rng or random.random
    kept = []
    for m in memories:
        m = dict(m)
        if m.get("age_days", 0) >= HAZY_DAYS:
            if m["importance"] <= 2 and rng() < FORGET_CHANCE:
                continue
            if rng() < UNSURE_CHANCE:
                m["text"] = f"{m['text']} (not quite sure)"
        kept.append(m)
    return kept
