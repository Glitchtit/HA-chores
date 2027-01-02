"""Chores – Person management endpoints (synced from HA)."""

from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Request
import json as _json
from models import Person, PendingCelebration, CelebrationAckBody
from database import get_connection, _seed_pet_states
from ha_client import get_persons as ha_get_persons

router = APIRouter(prefix="/api/persons", tags=["persons"])


async def sync_persons_from_ha() -> list[dict]:
    """Fetch persons from HA and upsert into local DB. Removes persons no longer in HA."""
    ha_persons = await ha_get_persons()
    conn = get_connection()
    for p in ha_persons:
        conn.execute(
            """INSERT INTO persons (entity_id, name, avatar_url, ha_user_id)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(entity_id) DO UPDATE SET
                   name       = excluded.name,
                   avatar_url = excluded.avatar_url,
                   ha_user_id = excluded.ha_user_id""",
            (p["entity_id"], p["name"], p.get("avatar_url", ""), p.get("user_id", "")),
        )
    # Remove persons that no longer exist in HA.
    # An empty list from HA is not a reason to delete the household.
    if ha_persons:
        ha_ids = [p["entity_id"] for p in ha_persons]
        placeholders = ",".join("?" * len(ha_ids))
        conn.execute(
            f"DELETE FROM persons WHERE entity_id NOT IN ({placeholders})",
            ha_ids,
        )
    conn.commit()
    _seed_pet_states(conn)
    return ha_persons


import logging as _logging
_log = _logging.getLogger(__name__)


@router.get("/me", response_model=Optional[Person])
async def whoami(request: Request):
    """Return the person matching the current HA user, or null if not found."""
    ha_user_id = request.headers.get("X-Remote-User-Id", "")
    _log.info("GET /me — X-Remote-User-Id header: %r", ha_user_id)
    if not ha_user_id:
        return None
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM persons WHERE ha_user_id = ?", (ha_user_id,)
    ).fetchone()
    if row:
        return dict(row)
    # No match — re-sync person list from HA (covers cases where link was
    # established after startup or ha_user_id was empty on first sync).
    try:
        await sync_persons_from_ha()
        row = conn.execute(
            "SELECT * FROM persons WHERE ha_user_id = ?", (ha_user_id,)
        ).fetchone()
    except Exception as e:
        _log.warning("Re-sync in /me failed: %s", e)
    return dict(row) if row else None


@router.get("/me/debug")
async def whoami_debug(request: Request):
    """Debug endpoint: shows received headers and DB person state."""
    ha_user_id = request.headers.get("X-Hass-User-ID", "")
    conn = get_connection()
    persons_db = conn.execute("SELECT entity_id, name, ha_user_id FROM persons").fetchall()
    return {
        "received_x_remote_user_id": request.headers.get("X-Remote-User-Id", ""),
        "all_ingress_headers": {k: v for k, v in request.headers.items() if "hass" in k.lower() or "ingress" in k.lower() or "remote" in k.lower() or "x-" in k.lower()},
        "persons_in_db": [{"entity_id": r["entity_id"], "name": r["name"], "ha_user_id": r["ha_user_id"]} for r in persons_db],
    }


@router.get("/me/pending-celebrations", response_model=list[PendingCelebration])
async def get_pending_celebrations(request: Request):
    """Return unseen celebration popups for the requesting HA user."""
    ha_user_id = request.headers.get("X-Remote-User-Id", "")
    if not ha_user_id:
        return []
    conn = get_connection()
    person = conn.execute(
        "SELECT entity_id FROM persons WHERE ha_user_id = ?", (ha_user_id,)
    ).fetchone()
    if not person:
        return []
    rows = conn.execute(
        """SELECT id, payload, created_at FROM pending_celebrations
           WHERE person_id = ? AND seen_at IS NULL
           ORDER BY id ASC""",
        (person["entity_id"],),
    ).fetchall()
    out = []
    for r in rows:
        try:
            payload = _json.loads(r["payload"])
        except Exception:
            payload = {}
        out.append({"id": r["id"], "payload": payload, "created_at": r["created_at"]})
    return out


@router.post("/me/pending-celebrations/ack")
async def ack_pending_celebrations(request: Request, body: CelebrationAckBody):
    """Mark the given celebration rows as seen, scoped to the requesting user."""
    ha_user_id = request.headers.get("X-Remote-User-Id", "")
    if not ha_user_id or not body.ids:
        return {"acked": 0}
    conn = get_connection()
    person = conn.execute(
        "SELECT entity_id FROM persons WHERE ha_user_id = ?", (ha_user_id,)
    ).fetchone()
    if not person:
        return {"acked": 0}
    placeholders = ",".join("?" * len(body.ids))
    from datetime import datetime as _dt
    now = _dt.now().isoformat()
    cursor = conn.execute(
        f"""UPDATE pending_celebrations
            SET seen_at = ?
            WHERE seen_at IS NULL
              AND person_id = ?
              AND id IN ({placeholders})""",
        (now, person["entity_id"], *body.ids),
    )
    conn.commit()
    return {"acked": cursor.rowcount}


@router.get("/", response_model=list[Person])
async def list_persons():
    conn = get_connection()
    rows = conn.execute(
        """SELECT p.*, COALESCE(s.pet_design, '') AS pet_design
           FROM persons p LEFT JOIN pet_states s ON s.person_id = p.entity_id
           ORDER BY p.xp_total DESC"""
    ).fetchall()
    return [dict(r) for r in rows]


@router.post("/sync", response_model=list[Person])
async def sync_persons():
    """Force re-sync persons from Home Assistant."""
    try:
        await sync_persons_from_ha()
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(502, f"Could not reach Home Assistant: {e}")
    return await list_persons()


@router.post("/{entity_id}/reset-progress")
async def reset_person_progress(entity_id: str):
    """Reset a person's XP, level, streak, badges, and completed chore instances."""
    conn = get_connection()
    row = conn.execute("SELECT entity_id FROM persons WHERE entity_id = ?", (entity_id,)).fetchone()
    if not row:
        from fastapi import HTTPException
        raise HTTPException(404, "Person not found")

    # Reset gamification stats
    conn.execute(
        """UPDATE persons SET xp_total = 0, level = 1, current_streak = 0,
           longest_streak = 0, last_completion_date = NULL, tokens = 0
           WHERE entity_id = ?""",
        (entity_id,),
    )

    # Reset cosmetics (forfeit unlocks but don't touch the catalog)
    conn.execute("DELETE FROM person_cosmetics WHERE person_id = ?", (entity_id,))

    # Remove all badges
    conn.execute("DELETE FROM person_badges WHERE person_id = ?", (entity_id,))

    # Remove all power-ups
    conn.execute("DELETE FROM person_powerups WHERE person_id = ?", (entity_id,))

    # Strip both completed_by and assigned_to on completed instances so they
    # no longer appear in the person's "My Chores" completed list
    conn.execute(
        """UPDATE chore_instances
           SET completed_by = NULL, assigned_to = NULL
           WHERE status = 'completed' AND (completed_by = ? OR assigned_to = ?)""",
        (entity_id, entity_id),
    )

    conn.commit()
    _log.info("Reset progress for person %s", entity_id)
    return {"ok": True, "entity_id": entity_id}


@router.post("/{entity_id}/test-notification")
async def test_notification(entity_id: str):
    """Send a test push notification to a person's devices."""
    from ha_client import send_notification
    sent = await send_notification(
        entity_id,
        title="🔔 Test Notification",
        message="Chores notifications are working correctly!",
    )
    if not sent:
        raise HTTPException(404, "No mobile_app device found for this person")
    return {"ok": True}
