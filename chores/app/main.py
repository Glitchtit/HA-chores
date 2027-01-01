"""Chores – FastAPI application entry point."""

from __future__ import annotations
import asyncio
import json
import logging
import os
import sys
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# Ensure app directory is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database
from scheduler import (
    generate_instances,
    mark_overdue,
    get_streak_at_risk_persons,
    get_weekly_summary_data,
    check_perfect_week,
)
from routers.persons import sync_persons_from_ha
from ha_client import get_ha_timezone
from notifications import (
    notify_chore_overdue,
    notify_streak_warning,
    notify_streak_final_warning,
    notify_weekly_summary,
    notify_badge_earned,
    notify_boss,
    notify_chore_reminder,
    get_notif_config,
)

logger = logging.getLogger("chores")

# ── Version ──────────────────────────────────────────────────────────────────
VERSION = "0.0.0"
CONFIG_PATH = os.environ.get("CONFIG_PATH", "/config.json")
try:
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH) as f:
            VERSION = json.load(f).get("version", VERSION)
except Exception:
    pass


# ── Background scheduler ────────────────────────────────────────────────────

_current_day: str = ""  # tracks current day for clearing daily sets
_reminder_sent_today: set[str] = set()  # "person_id:instance_id"
_streak_warned_today: set[str] = set()  # person_id
_streak_final_warned_today: set[str] = set()  # person_id (23:30 last-chance)
_weekly_sent_today: set[str] = set()    # person_id
_last_person_sync_hour: int = -1  # tracks last hour persons were re-synced
_is_startup: bool = True  # suppress notifications on first scheduler run


def _load_sent_markers(today_str: str) -> None:
    """Refill the daily sets from a stored ``notif_sent`` row, if it belongs to today.

    Called on day rollover so a restart (or midnight) does not re-send
    reminders that were already sent earlier the same day.
    """
    try:
        row = database.get_connection().execute(
            "SELECT value FROM config WHERE key = 'notif_sent'"
        ).fetchone()
        if not row:
            return
        data = json.loads(row["value"])
        if data.get("day") != today_str:
            return
        _reminder_sent_today.update(data.get("reminder", []))
        _streak_warned_today.update(data.get("streak", []))
        _streak_final_warned_today.update(data.get("final", []))
        _weekly_sent_today.update(data.get("weekly", []))
    except Exception as e:
        logger.warning("Could not load sent markers: %s", e)


def _save_sent_markers(today_str: str) -> None:
    """Persist the daily sets so a restart does not re-send today's reminders."""
    try:
        conn = database.get_connection()
        conn.execute(
            "INSERT OR REPLACE INTO config (key, value) VALUES ('notif_sent', ?)",
            (json.dumps({
                "day": today_str,
                "reminder": sorted(_reminder_sent_today),
                "streak": sorted(_streak_warned_today),
                "final": sorted(_streak_final_warned_today),
                "weekly": sorted(_weekly_sent_today),
            }),),
        )
        conn.commit()
    except Exception as e:
        logger.warning("Could not save sent markers: %s", e)


async def _scheduler_loop():
    """Periodically generate instances, mark overdue, send notifications."""
    global _current_day, _reminder_sent_today, _streak_warned_today, _streak_final_warned_today, _weekly_sent_today, _last_person_sync_hour, _is_startup

    while True:
        try:
            generate_instances(days_ahead=7)

            # Re-sync persons from HA every 6 hours to keep ha_user_id fresh
            from datetime import datetime, timedelta
            now = datetime.now()
            if now.hour % 6 == 0 and now.hour != _last_person_sync_hour:
                _last_person_sync_hour = now.hour
                try:
                    await sync_persons_from_ha()
                    logger.debug("Periodic person re-sync completed")
                except Exception as e:
                    logger.warning("Periodic person re-sync failed: %s", e)

            # Mark overdue and send notifications
            count, overdue_targets = mark_overdue()
            if not _is_startup:
                for target in overdue_targets:
                    try:
                        await notify_chore_overdue(target["person"], target["chore_name"])
                    except Exception as e:
                        logger.error("Overdue notification failed: %s", e)

            today_str = now.strftime("%Y-%m-%d")

            # Reset all per-person daily tracking sets at day rollover
            if _current_day != today_str:
                _current_day = today_str
                _reminder_sent_today.clear()
                _streak_warned_today.clear()
                _streak_final_warned_today.clear()
                _weekly_sent_today.clear()
                _load_sent_markers(today_str)
                from gamification import decay_streaks, expire_old_powerups
                try:
                    decayed = decay_streaks()
                    if decayed:
                        logger.info("Midnight streak decay applied to %d person(s)", decayed)
                except Exception as e:
                    logger.error("Streak decay failed: %s", e)
                try:
                    expire_old_powerups()
                except Exception as e:
                    logger.error("Power-up expiry failed: %s", e)
                try:
                    import pets as _pets
                    from database import get_connection as _get_conn
                    decayed_pets = _pets.decay_all(_get_conn())
                    if decayed_pets:
                        logger.info("Midnight pet happiness decay applied to %d pet(s)", decayed_pets)
                except Exception as e:
                    logger.error("Pet decay failed: %s", e)
                try:
                    import quests as _quests
                    from database import get_connection as _get_conn
                    generated = _quests.generate_for_all_today(_get_conn())
                    if generated:
                        logger.info("Daily quests generated for %d person(s)", generated)
                except Exception as e:
                    logger.error("Daily quest generation failed: %s", e)
                try:
                    import challenges as _challenges
                    from database import get_connection as _get_conn
                    tick_result = _challenges.tick(_get_conn())
                    if tick_result.get("expired") or tick_result.get("created"):
                        logger.info("Challenge tick: %s", tick_result)
                except Exception as e:
                    logger.error("Challenge tick failed: %s", e)

            try:
                import bosses as _bosses
                from database import get_connection as _get_conn
                boss_tick = _bosses.tick(_get_conn())
                if boss_tick["activated"] or boss_tick["expired"]:
                    logger.info("Boss tick: %s", boss_tick)
                # In the morning, so its notification wakes nobody; told once, also right after a start
                arrived = _bosses.arrive(_get_conn()) if now.hour >= 8 else None
                if arrived:
                    for p in _get_conn().execute("SELECT entity_id FROM persons").fetchall():
                        await notify_boss(p["entity_id"], arrived)
            except Exception as e:
                logger.error("Boss tick failed: %s", e)

            from database import get_connection
            conn = get_connection()
            all_persons = conn.execute("SELECT entity_id FROM persons").fetchall()

            _sets_before = (len(_reminder_sent_today), len(_streak_warned_today),
                            len(_streak_final_warned_today), len(_weekly_sent_today))
            if not _is_startup:
                # ── Chore reminders — per-person timing ──
                for person_row in all_persons:
                    p_id = person_row["entity_id"]
                    r_cfg = get_notif_config("notif_reminder", {"enabled": True, "when": "day_of", "hour": 8}, p_id)
                    if not r_cfg.get("enabled") or now.hour < r_cfg.get("hour", 8):
                        continue
                    when = r_cfg.get("when", "day_of")
                    target_date = today_str if when == "day_of" else (now + timedelta(days=1)).strftime("%Y-%m-%d")
                    due_instances = conn.execute(
                        """SELECT ci.id, ci.due_date, ci.assigned_to, ci.created_by, c.name as chore_name
                           FROM chore_instances ci
                           JOIN chores c ON c.id = ci.chore_id
                           WHERE ci.due_date = ?
                             AND ci.status IN ('pending', 'claimed')
                             AND (ci.assigned_to = ? OR ci.assigned_to IS NULL OR ci.assigned_to = '')""",
                        (target_date, p_id),
                    ).fetchall()
                    for inst in due_instances:
                        # Suppress reminders when this person is reminding themselves
                        # about a chore they self-claimed or self-assigned.
                        if inst["assigned_to"] == p_id and inst["created_by"] == p_id:
                            continue
                        key = f"{p_id}:{inst['id']}"
                        if key not in _reminder_sent_today:
                            try:
                                await notify_chore_reminder(p_id, inst["chore_name"], inst["due_date"], day_before=(when == "day_before"))
                                _reminder_sent_today.add(key)
                            except Exception as e:
                                logger.error("Reminder notification failed: %s", e)

                # ── Streak warnings — per-person timing ──
                at_risk_map = {p["entity_id"]: p for p in get_streak_at_risk_persons()}
                for person_row in all_persons:
                    p_id = person_row["entity_id"]
                    if p_id in _streak_warned_today:
                        continue
                    s_cfg = get_notif_config("notif_streak", {"enabled": True, "hour": 18}, p_id)
                    if not s_cfg.get("enabled") or now.hour < s_cfg.get("hour", 18):
                        continue
                    _streak_warned_today.add(p_id)
                    if p_id in at_risk_map:
                        try:
                            await notify_streak_warning(p_id, at_risk_map[p_id]["streak"])
                        except Exception as e:
                            logger.error("Streak warning failed for %s: %s", p_id, e)

                # ── Final 23:30 streak last-chance warning ──
                # Re-query so a chore completed between the evening warning and
                # now correctly removes the person from the at-risk set.
                if now.hour == 23 and now.minute >= 30:
                    final_at_risk = {p["entity_id"]: p for p in get_streak_at_risk_persons()}
                    for person_row in all_persons:
                        p_id = person_row["entity_id"]
                        if p_id in _streak_final_warned_today:
                            continue
                        if p_id not in final_at_risk:
                            continue
                        s_cfg = get_notif_config("notif_streak", {"enabled": True, "hour": 18}, p_id)
                        if not s_cfg.get("enabled"):
                            continue
                        _streak_final_warned_today.add(p_id)
                        try:
                            await notify_streak_final_warning(p_id, final_at_risk[p_id]["streak"])
                        except Exception as e:
                            logger.error("Final streak warning failed for %s: %s", p_id, e)

                    # Check perfect_week badge on same evening pass (once per person per day)
                    from gamification import check_and_award_badges
                    if check_perfect_week(p_id):
                        conn.execute(
                            "INSERT OR IGNORE INTO person_badges (person_id, badge_id) VALUES (?, 'perfect_week')",
                            (p_id,),
                        )
                conn.commit()

                # ── Weekly summary — per-person timing ──
                summaries_map = {s["entity_id"]: s for s in get_weekly_summary_data()}
                for person_row in all_persons:
                    p_id = person_row["entity_id"]
                    if p_id in _weekly_sent_today:
                        continue
                    w_cfg = get_notif_config("notif_weekly", {"enabled": True, "weekday": 0, "hour": 9}, p_id)
                    if (not w_cfg.get("enabled")
                            or now.weekday() != w_cfg.get("weekday", 0)
                            or now.hour < w_cfg.get("hour", 9)):
                        continue
                    _weekly_sent_today.add(p_id)
                    if p_id in summaries_map:
                        s = summaries_map[p_id]
                        try:
                            await notify_weekly_summary(p_id, s["completed"], s["total"], s["xp_earned"], s["leader_name"], s["leader_xp"])
                        except Exception as e:
                            logger.error("Weekly summary failed for %s: %s", p_id, e)

                # Persist only when something new was sent this pass, so an idle
                # loop does not write to the database every 15 minutes.
                if (len(_reminder_sent_today), len(_streak_warned_today),
                        len(_streak_final_warned_today), len(_weekly_sent_today)) != _sets_before:
                    _save_sent_markers(today_str)

            _is_startup = False

        except Exception as e:
            logger.error("Scheduler error: %s", e)
        await asyncio.sleep(900)  # Every 15 minutes


# ── Lifespan ─────────────────────────────────────────────────────────────────
async def resolve_timezone(env=os.environ, options_path=None) -> str | None:
    """Determine the timezone: add-on option first, then TZ, then the HA API.

    The Supervisor always sets TZ in add-on containers, so the documented
    ``timezone`` option must win over it.
    """
    if options_path is None:
        options_path = env.get("OPTIONS_PATH", "/data/options.json")
    try:
        with open(options_path) as f:
            tz = (json.load(f).get("timezone") or "").strip()
    except Exception:
        tz = ""
    if tz:
        try:
            ZoneInfo(tz)
            return tz
        except Exception:
            logger.warning(
                "Ignoring timezone option %r: not a known timezone "
                "(names are case-sensitive, e.g. Europe/Helsinki)", tz
            )
    tz = env.get("TZ")
    if tz:
        return tz
    try:
        return await get_ha_timezone()
    except Exception:
        return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(
        level=logging.DEBUG if os.environ.get("DEBUG") == "1" else logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )
    logger.info("Chores API v%s starting...", VERSION)

    # Apply timezone from HA config so date.today() returns local time
    import time as _time
    tz = await resolve_timezone()
    if tz:
        os.environ["TZ"] = tz
        _time.tzset()
        logger.info("Timezone set to %s", tz)
    else:
        logger.warning("Could not determine timezone; using system default (may be UTC)")

    # Initialize database
    db_tables = database.initialize()
    logger.info("Database ready (%d tables)", db_tables)

    # Drop undo snapshots past the undo window; they can no longer be undone
    try:
        import undo
        cleared = undo.clear_expired(database.get_connection())
        if cleared:
            logger.info("Cleared %d expired undo snapshot(s) at startup", cleared)
    except Exception as e:
        logger.warning("Failed to clear expired undo snapshots: %s", e)

    # Sync persons from HA on startup
    try:
        persons = await sync_persons_from_ha()
        logger.info("Synced %d persons from HA", len(persons))
    except Exception as e:
        logger.warning("Could not sync persons on startup: %s", e)

    # Generate initial instances
    try:
        # Chores switched off before 0.8.26 kept their open instances (WRE-733).
        conn = database.get_connection()
        conn.execute(
            "DELETE FROM chore_instances WHERE status IN ('pending', 'claimed', 'overdue') "
            "AND chore_id IN (SELECT id FROM chores WHERE active = 0)"
        )
        conn.commit()
        created = generate_instances(days_ahead=7)
        count, _ = mark_overdue()
        logger.info("Generated %d initial chore instances, marked %d overdue", created, count)
    except Exception as e:
        logger.warning("Initial instance generation failed: %s", e)

    # Start background scheduler
    scheduler_task = asyncio.create_task(_scheduler_loop())
    # Separate task: a slow AI answer must not hold up chore reminders
    import pet_brain
    pets_task = asyncio.create_task(pet_brain.life_loop())

    yield

    scheduler_task.cancel()
    pets_task.cancel()
    database.close_connection()
    logger.info("Chores API shutdown")


# ── App ──────────────────────────────────────────────────────────────────────
app = FastAPI(title="Chores", version=VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Ingress path rewrite middleware ──────────────────────────────────────────
@app.middleware("http")
async def ingress_strip(request: Request, call_next):
    ingress_path = request.headers.get("X-Ingress-Path", "")
    if ingress_path and request.url.path.startswith(ingress_path):
        scope = request.scope
        scope["path"] = request.url.path[len(ingress_path):]
    return await call_next(request)


# ── Global error handler ────────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled error: %s %s → %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": str(exc)},
    )


# ── Register routers ────────────────────────────────────────────────────────

def mount_pet_routers(app: FastAPI, folder) -> list[str]:
    """Mount every routers/pet_*.py, so a new pet ability can bring its own
    endpoints without touching this file. Returns the module names mounted."""
    import importlib.util
    from pathlib import Path

    mounted = []
    for path in sorted(Path(folder).glob("pet_*.py")):
        spec = importlib.util.spec_from_file_location(f"routers.{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if hasattr(module, "router"):
            app.include_router(module.router)
            mounted.append(path.stem)
    return mounted


from routers import health, chores, persons, assignments, gamification, config, calendar, powerups, pets as pets_router, shopping_hook, cosmetics, classes as classes_router, quests as quests_router, challenges as challenges_router, bosses as bosses_router, completions, stats

app.include_router(health.router)
app.include_router(chores.router)
app.include_router(persons.router)
app.include_router(assignments.router)
app.include_router(gamification.router)
app.include_router(config.router)
app.include_router(calendar.router)
app.include_router(powerups.router)
app.include_router(pets_router.router)
app.include_router(shopping_hook.router)
app.include_router(cosmetics.router)
app.include_router(classes_router.router)
app.include_router(quests_router.router)
app.include_router(challenges_router.router)
app.include_router(bosses_router.router)
app.include_router(completions.router)
app.include_router(stats.router)
mount_pet_routers(app, os.path.join(os.path.dirname(os.path.abspath(__file__)), "routers"))


# ── Entry point ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Dual-stack socket: sibling add-ons resolve our hostname to IPv4 and IPv6; IPv4-only made their nginx log connection-refused
    import socket
    sock = socket.create_server(("", 8100), family=socket.AF_INET6, dualstack_ipv6=True)
    uvicorn.Server(uvicorn.Config(app, log_level="info")).run(sockets=[sock])
