"""Chores – The pets' paintings: on the floor, in the gallery and on the wall."""

import json

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

import pet_paintings
from database import get_connection

router = APIRouter(prefix="/api/pets/paintings", tags=["pets"])


class WallUpdate(BaseModel):
    painting_id: int | None  # None: take it down


@router.get("")
async def gallery():
    """Every painting that was picked up, newest first, and how practised each painter is."""
    conn = get_connection()
    paintings = [dict(r) for r in conn.execute(
        "SELECT id, person_id, title, created_at FROM pet_paintings"
        " WHERE picked_up_at IS NOT NULL ORDER BY id DESC")]
    painters = {}
    for r in conn.execute("SELECT person_id, COUNT(*) AS made FROM pet_paintings GROUP BY person_id"):
        painters[r["person_id"]] = {"made": r["made"], "level": pet_paintings.level(r["made"]).name}
    return {"paintings": paintings, "painters": painters, "framed": pet_paintings.framed(conn)}


@router.get("/{painting_id}/image")
async def painting_image(painting_id: int):
    row = get_connection().execute(
        "SELECT title, strokes, wobble FROM pet_paintings WHERE id = ?", (painting_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Painting not found")
    return Response(
        pet_paintings.svg(row["title"], json.loads(row["strokes"]), row["wobble"], painting_id),
        media_type="image/svg+xml", headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.post("/{painting_id}/pick-up")
async def pick_up_painting(painting_id: int):
    """Take a painting from the floor to the gallery."""
    if not pet_paintings.pick_up(get_connection(), painting_id):
        raise HTTPException(404, "Painting not found")
    return {"ok": True}


@router.put("/wall")
async def set_wall(body: WallUpdate):
    """Choose what hangs in the house."""
    conn = get_connection()
    if not pet_paintings.frame(conn, body.painting_id):
        raise HTTPException(404, "Painting not found in the gallery")
    return {"framed": pet_paintings.framed(conn)}
