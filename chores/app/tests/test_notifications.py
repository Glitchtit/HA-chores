"""Tests for notification message text."""

import asyncio
import sys, os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import notifications


@pytest.fixture
def sent(monkeypatch):
    """Capture the message passed to send_notification, always enabled."""
    seen = {}

    async def fake(pid, title, message):
        seen["pid"] = pid
        seen["title"] = title
        seen["message"] = message

    monkeypatch.setattr(notifications, "send_notification", fake)
    monkeypatch.setattr(notifications, "get_notif_config", lambda *a, **k: {"enabled": True})
    return seen


class TestMessageDates:
    def test_assigned_message_uses_dd_mm_yyyy(self, sent):
        asyncio.run(notifications.notify_chore_assigned("person.a", "Dishes", "2026-12-28"))
        assert sent["message"] == "Dishes has been assigned to you! Due 28/12/2026"

    def test_reminder_message_uses_dd_mm_yyyy(self, sent):
        asyncio.run(notifications.notify_chore_reminder("person.a", "Dishes", "2026-12-28", day_before=True))
        assert sent["message"] == "Don't forget: Dishes is due tomorrow (28/12/2026)"


class TestFormatDate:
    def test_timestamp_keeps_the_date_part(self):
        assert notifications._format_date("2026-12-28T08:00:00") == "28/12/2026"

    def test_empty_is_returned_unchanged(self):
        assert notifications._format_date("") == ""

    def test_unparseable_is_returned_unchanged(self):
        assert notifications._format_date("garbage") == "garbage"