"""Chores – Pet endpoints (happiness, cleanliness, emoji customization)."""

from __future__ import annotations

import base64
import logging
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

import asyncio
import json

import pet_brain
import pet_culture
import pet_feelings
import pet_hobbies
import pet_self
import pet_wishes
import pet_world
import pets
from database import get_connection
from routers.persons import sync_persons_from_ha

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/pets", tags=["pets"])


class PetEmojiUpdate(BaseModel):
    emoji: str = Field(min_length=1, max_length=8)


class PetDesignUpdate(BaseModel):
    design: Literal["orange_black", "blue_black"]


class PetNameUpdate(BaseModel):
    name: str = Field(max_length=40)


async def _resolve_person_id(request: Request, fallback: str | None) -> str | None:
    """Resolve the viewer's person entity_id from X-Remote-User-Id, with a
    `?person_id=` fallback for testability."""
    ha_user_id = request.headers.get("X-Remote-User-Id", "")
    if ha_user_id:
        conn = get_connection()
        row = conn.execute(
            "SELECT entity_id FROM persons WHERE ha_user_id = ?", (ha_user_id,)
        ).fetchone()
        if row:
            return row["entity_id"]
        try:
            await sync_persons_from_ha()
            row = conn.execute(
                "SELECT entity_id FROM persons WHERE ha_user_id = ?", (ha_user_id,)
            ).fetchone()
            if row:
                return row["entity_id"]
        except Exception as e:
            logger.warning("Re-sync in pets/me failed: %s", e)
    return fallback


@router.get("/me")
async def get_my_pet(request: Request, person_id: str | None = None):
    """Return the viewer's pet view."""
    resolved = await _resolve_person_id(request, person_id)
    if not resolved:
        raise HTTPException(404, "No person associated with this user")
    conn = get_connection()
    exists = conn.execute(
        "SELECT 1 FROM persons WHERE entity_id = ?", (resolved,)
    ).fetchone()
    if not exists:
        raise HTTPException(404, "Person not found")
    return pets.get_pet_view(conn, resolved)


@router.get("/")
async def get_household_pets():
    """Return all pets + shared household state."""
    conn = get_connection()
    return pets.get_household_view(conn)


@router.put("/{person_id}/emoji")
async def set_pet_emoji(person_id: str, body: PetEmojiUpdate):
    """Update the emoji used to render a person's pet.

    # TODO: remove in 0.4.0 — superseded by /design in 0.3.1. Kept so cached
    # clients don't 404 during the rollout window.
    """
    conn = get_connection()
    exists = conn.execute(
        "SELECT 1 FROM persons WHERE entity_id = ?", (person_id,)
    ).fetchone()
    if not exists:
        raise HTTPException(404, "Person not found")
    pets.ensure_pet(conn, person_id)
    conn.execute(
        "UPDATE pet_states SET pet_emoji = ? WHERE person_id = ?",
        (body.emoji, person_id),
    )
    conn.commit()
    return pets.get_pet_view(conn, person_id)


class LayoutSpot(BaseModel):
    left: float = Field(ge=0, le=100)
    top: float = Field(ge=0, le=100)


class LayoutUpdate(BaseModel):
    pet_spots: list[LayoutSpot]
    mess_spots: list[LayoutSpot]


@router.get("/layout")
async def get_layout():
    """Return saved pet/mess layout positions, or null if using defaults."""
    conn = get_connection()
    row = conn.execute(
        "SELECT value FROM config WHERE key = 'pet_layout'"
    ).fetchone()
    if row:
        return json.loads(row["value"])
    return None


@router.put("/layout")
async def save_layout(body: LayoutUpdate):
    """Save custom pet/mess layout positions."""
    conn = get_connection()
    data = body.model_dump()
    conn.execute(
        "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
        ("pet_layout", json.dumps(data)),
    )
    conn.commit()
    return data


@router.delete("/layout")
async def delete_layout():
    """Delete saved layout, reverting to random placement."""
    conn = get_connection()
    conn.execute("DELETE FROM config WHERE key = 'pet_layout'")
    conn.commit()
    return {"ok": True}


@router.get("/sun")
async def get_sun():
    """Return daytime and rain status from HA entities."""
    from ha_client import get_sun_state, get_weather_state
    is_day, is_raining = await asyncio.gather(get_sun_state(), get_weather_state())
    return {
        "is_day": is_day if is_day is not None else True,
        "is_raining": is_raining if is_raining is not None else False,
    }


@router.put("/{person_id}/design")
async def set_pet_design(person_id: str, body: PetDesignUpdate):
    """Pick which axolotl design this person's pet uses."""
    conn = get_connection()
    exists = conn.execute(
        "SELECT 1 FROM persons WHERE entity_id = ?", (person_id,)
    ).fetchone()
    if not exists:
        raise HTTPException(404, "Person not found")
    pets.set_design(conn, person_id, body.design)
    return pets.get_pet_view(conn, person_id)


@router.put("/{person_id}/name")
async def set_pet_name(person_id: str, body: PetNameUpdate):
    """Set (or clear) a custom display name for this person's pet."""
    conn = get_connection()
    exists = conn.execute(
        "SELECT 1 FROM persons WHERE entity_id = ?", (person_id,)
    ).fetchone()
    if not exists:
        raise HTTPException(404, "Person not found")
    pets.set_name(conn, person_id, body.name)
    return pets.get_pet_view(conn, person_id)


# ── Living pets (v0.9.0) ─────────────────────────────────────────────────────

class PetChat(BaseModel):
    sender: str
    text: str = Field(default="", max_length=500)
    # JPEG data URLs; four of these fit in nginx's 10 MB
    images: list[Annotated[str, Field(max_length=2_000_000)]] = Field(default=[], max_length=4)


def _jpeg(data_url: str) -> bytes:
    head, _, data = data_url.partition(",")
    try:
        jpeg = base64.b64decode(data, validate=True)
    except ValueError:
        jpeg = b""
    if head != "data:image/jpeg;base64" or not jpeg.startswith(b"\xff\xd8\xff"):
        raise HTTPException(422, "Pictures must be JPEG")
    return jpeg


def _require_person(conn, person_id: str) -> None:
    if not conn.execute(
        "SELECT 1 FROM persons WHERE entity_id = ?", (person_id,)
    ).fetchone():
        raise HTTPException(404, "Person not found")


@router.get("/{person_id}/messages")
async def list_pet_messages(person_id: str, viewer: str | None = None):
    """The latest 100 lines between this pet and the viewer, oldest first."""
    rows = get_connection().execute(
        """SELECT m.id, m.sender, p.name AS sender_name, m.text, m.created_at,
                  m.painting_id, pp.title AS painting_title,
                  (SELECT json_group_array(i.id) FROM pet_message_images i
                   WHERE i.message_id = m.id) AS images
           FROM pet_messages m LEFT JOIN persons p ON p.entity_id = m.sender
           LEFT JOIN pet_paintings pp ON pp.id = m.painting_id
           WHERE m.person_id = ? AND m.with_person = ? ORDER BY m.id DESC LIMIT 100""",
        (person_id, viewer),
    ).fetchall()
    return [{**dict(r), "images": json.loads(r["images"])} for r in reversed(rows)]


@router.get("/{person_id}/messages/images/{image_id}")
async def get_pet_message_image(person_id: str, image_id: int):
    row = get_connection().execute(
        """SELECT i.data FROM pet_message_images i JOIN pet_messages m ON m.id = i.message_id
           WHERE i.id = ? AND m.person_id = ?""",
        (image_id, person_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Picture not found")
    return Response(row["data"], media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.post("/{person_id}/messages")
async def send_pet_message(person_id: str, body: PetChat):
    """Say something to a pet and get its reply."""
    conn = get_connection()
    _require_person(conn, person_id)
    _require_person(conn, body.sender)
    text = body.text.strip()
    images = [_jpeg(i) for i in body.images]
    if not text and not images:
        raise HTTPException(422, "Write something first")
    try:
        return {"reply": await pet_brain.chat(conn, person_id, body.sender, text, images)}
    except pet_brain.AiUnavailable as e:
        logger.warning("Pet chat failed: %s", e)
        raise HTTPException(503, "The pet is napping. Try again in a moment.")


@router.put("/{person_id}/messages/seen")
async def mark_pet_messages_seen(person_id: str):
    """The owner opened the chat, so nothing from their pet is unread."""
    conn = get_connection()
    conn.execute(
        """UPDATE pet_messages SET seen_at = CURRENT_TIMESTAMP
           WHERE person_id = ? AND with_person = person_id AND seen_at IS NULL""",
        (person_id,),
    )
    conn.commit()
    return {"ok": True}


@router.get("/{person_id}/memories")
async def list_pet_memories(person_id: str):
    """Everything this pet remembers, newest first."""
    rows = get_connection().execute(
        """SELECT id, source, text, importance, created_at FROM pet_memories
           WHERE person_id = ? ORDER BY id DESC""",
        (person_id,),
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/{person_id}/journal")
async def get_pet_journal(person_id: str):
    """The pet's life so far: journal, keepsakes, tricks, places and friends."""
    conn = get_connection()
    _require_person(conn, person_id)
    stage = pets.get_pet_view(conn, person_id)["stage"]
    been = pet_world.visits(conn, person_id)
    close = pet_world.friends(conn, person_id)
    feelings = pet_feelings.feelings(conn, person_id)
    names = {r["entity_id"]: r["pet_name"] or f"{r['name']}'s pet" for r in conn.execute(
        """SELECT p.entity_id, p.name, ps.pet_name FROM persons p
           LEFT JOIN pet_states ps ON ps.person_id = p.entity_id""")}
    return {
        "journal": pet_world.journal(conn, person_id),
        "keepsakes": pet_world.keepsakes(conn, person_id),
        "tricks": pet_world.tricks(conn, person_id),
        "can_learn": stage != "egg",
        "all_tricks": pet_world.TRICKS,
        "places": [
            {"id": p.id, "name": p.name, "emoji": p.emoji, "visits": been.get(p.id, 0)}
            for p in pet_world.places_for(stage)
        ],
        "places_total": len(pet_world.PLACES),
        "friends": sorted(
            ({"person_id": k, "name": names.get(k, k), "closeness": v}
             for k, v in close.items() if k in names),
            key=lambda f: -f["closeness"],
        ),
        "hobbies": pet_hobbies.hobbies(conn, person_id),
        "wishes": pet_wishes.wishes_of(conn, person_id),
        "feelings": feelings,
        "feeling_words": pet_feelings.words(feelings),
        "project": pet_self.project(conn, person_id),
        "beliefs": pet_self.beliefs(conn, person_id),
        "culture": [
            {**c, "with": names.get(c["b"] if c["a"] == person_id else c["a"], "")}
            for c in pet_culture.of_pet(conn, person_id)],
    }


@router.post("/{person_id}/hobbies/{hobby_id}/done")
async def pet_did_hobby(person_id: str, hobby_id: str):
    """The house engine saw the pet do a hobby; it counts once an hour."""
    conn = get_connection()
    if not any(h["id"] == hobby_id for h in pet_hobbies.hobbies(conn, person_id)):
        raise HTTPException(404, "Hobby not found")
    return {"counted": pet_hobbies.did_hobby(conn, person_id, hobby_id)}


@router.post("/wishes/{wish_id}/veto")
async def veto_pet_wish(wish_id: int):
    """Someone in the house doesn't want this wish sent."""
    if not pet_wishes.veto(get_connection(), wish_id):
        raise HTTPException(409, "This wish is not waiting to be sent")
    return {"ok": True}


@router.delete("/{person_id}/memories/{memory_id}")
async def delete_pet_memory(person_id: str, memory_id: int):
    """Make this pet forget one thing."""
    conn = get_connection()
    conn.execute(
        "DELETE FROM pet_memories WHERE id = ? AND person_id = ?", (memory_id, person_id)
    )
    conn.commit()
    return {"ok": True}
