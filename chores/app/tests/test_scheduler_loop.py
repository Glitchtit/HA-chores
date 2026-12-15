"""Tests for the background scheduler loop's reminder state (WRE-774).

After an add-on restart the in-memory "already sent today" sets are empty,
so a restart mid-day used to re-send every reminder whose hour had passed.
The loop now persists them in the ``config`` table under ``notif_sent``.
"""

import asyncio
import json
import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class _Stop(Exception):
    pass


def _run_process(main, monkeypatch, ticks):
    """One add-on lifetime: fresh module globals, `ticks` passes of the 15-min loop."""
    main._current_day = ""
    main._reminder_sent_today = set()
    main._streak_warned_today = set()
    main._streak_final_warned_today = set()
    main._weekly_sent_today = set()
    main._is_startup = True
    n = {"i": 0}

    async def fake_sleep(_s):
        n["i"] += 1
        if n["i"] >= ticks:
            raise _Stop()

    monkeypatch.setattr(main.asyncio, "sleep", fake_sleep)
    with pytest.raises(_Stop):
        asyncio.run(main._scheduler_loop())


def _setup(monkeypatch, conn):
    """Silence all notifications, record chore reminders, add one person + daily chore."""
    import main

    sent = []

    async def rec(p, name, due, day_before):
        sent.append((p, name, due))

    async def noop(*a, **k):
        return None

    monkeypatch.setattr(main, "notify_chore_reminder", rec)
    monkeypatch.setattr(main, "notify_chore_overdue", noop)
    monkeypatch.setattr(main, "notify_streak_warning", noop)
    monkeypatch.setattr(main, "notify_streak_final_warning", noop)
    monkeypatch.setattr(main, "notify_weekly_summary", noop)
    monkeypatch.setattr(main, "sync_persons_from_ha", noop)

    conn.execute("INSERT INTO persons (entity_id, name) VALUES ('person.a', 'A')")
    conn.execute("INSERT INTO chores (name, recurrence, active) VALUES ('Dishes', 'daily', 1)")
    # reminder hour 0 so the test does not depend on the wall clock
    conn.execute(
        "INSERT OR REPLACE INTO config (key, value) VALUES ('notif_reminder', ?)",
        (json.dumps({"enabled": True, "when": "day_of", "hour": 0}),),
    )
    conn.commit()
    return main, sent


class TestSchedulerLoop:
    def test_restart_does_not_resend_todays_reminder(self, tmp_db, monkeypatch):
        """A restart on the same day must not re-send today's reminders."""
        main, sent = _setup(monkeypatch, tmp_db)

        _run_process(main, monkeypatch, ticks=2)  # add-on runs 15+ minutes, sends once
        _run_process(main, monkeypatch, ticks=2)  # add-on updated/restarted same day

        assert len(sent) == 1, "today's reminder was sent again after a restart"

    def test_stale_row_from_yesterday_does_not_suppress(self, tmp_db, monkeypatch):
        """A `notif_sent` row saved yesterday must not suppress today's reminder."""
        from datetime import date, timedelta

        yesterday = (date.today() - timedelta(days=1)).isoformat()
        tmp_db.execute(
            "INSERT OR REPLACE INTO config (key, value) VALUES ('notif_sent', ?)",
            (json.dumps({"day": yesterday, "reminder": ["person.a:1"], "streak": [],
                         "final": [], "weekly": []}),),
        )
        tmp_db.commit()

        main, sent = _setup(monkeypatch, tmp_db)
        _run_process(main, monkeypatch, ticks=2)

        assert len(sent) == 1, "yesterday's row suppressed today's reminder"