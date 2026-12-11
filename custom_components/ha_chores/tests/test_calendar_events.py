"""The Chores calendar shows every status, not just open chores.

async_get_events must ask the add-on for /api/calendar/events (which serves
all statuses, so past weeks are not empty), and fall back to the coordinator's
instances when the add-on is unreachable or refuses the request. The add-on
HTTP API is faked by swapping the module's httpx.AsyncClient for one using
httpx.MockTransport, as test_todo_errors.py swaps in _FakeClient.
"""

import asyncio
import importlib.util
import os
import sys
import types
from dataclasses import dataclass
from datetime import date, datetime
from types import SimpleNamespace

import httpx
import pytest

# ── Stubs for the HA pieces calendar.py imports that conftest.py does not cover ──


@dataclass
class _CalendarEvent:
    summary: str
    start: date
    end: date
    description: str | None = None


class _CoordinatorEntity:
    def __init__(self, coordinator):
        self.coordinator = coordinator


def _module(name, **attrs):
    mod = sys.modules.get(name) or types.ModuleType(name)
    for key, value in attrs.items():
        if not hasattr(mod, key):
            setattr(mod, key, value)
    sys.modules[name] = mod
    return mod


_module("homeassistant.components")
_module(
    "homeassistant.components.calendar",
    CalendarEvent=_CalendarEvent,
    CalendarEntity=object,
)
_module("homeassistant.helpers.entity_platform", AddEntitiesCallback=object)
_module("homeassistant.helpers.update_coordinator", CoordinatorEntity=_CoordinatorEntity)

# Load calendar.py as a submodule of a bare package (skipping __init__.py) so
# its relative imports resolve, the same way test_todo_errors.py loads todo.py.
_PKG = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_PKG_NAME = "ha_chores_calendar_under_test"
_pkg = types.ModuleType(_PKG_NAME)
_pkg.__path__ = [_PKG]
sys.modules[_PKG_NAME] = _pkg
_spec = importlib.util.spec_from_file_location(
    f"{_PKG_NAME}.calendar", os.path.join(_PKG, "calendar.py")
)
calendar_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = calendar_mod
_spec.loader.exec_module(calendar_mod)

ChoresCalendar = calendar_mod.ChoresCalendar


def _entity() -> ChoresCalendar:
    ent = ChoresCalendar.__new__(ChoresCalendar)
    ent.coordinator = SimpleNamespace(addon_url="http://addon", data={"instances": []})
    return ent


_REAL_ASYNC_CLIENT = httpx.AsyncClient


def _fake_http(monkeypatch, handler):
    """Make the module's httpx.AsyncClient route through handler."""

    def _client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        # The real class, not the attribute: calendar_mod.httpx is this same
        # httpx module, so reading the attribute would recurse.
        return _REAL_ASYNC_CLIENT(*args, **kwargs)

    monkeypatch.setattr(calendar_mod.httpx, "AsyncClient", _client)


def test_events_come_from_the_addon_and_include_completed(monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        body = [
            {"id": 1, "title": "🍽 Dishes", "start": "2026-11-02", "end": "2026-11-02",
             "color": "#abc123", "status": "completed", "assigned_to": "person.anna"},
            {"id": 2, "title": "🧹 Vacuum", "start": "2026-11-03", "end": "2026-11-03",
             "color": "#abc123", "status": "pending", "assigned_to": None},
        ]
        return httpx.Response(200, json=body, request=request)

    _fake_http(monkeypatch, handler)
    events = asyncio.run(
        _entity().async_get_events(None, datetime(2026, 11, 1), datetime(2026, 11, 8))
    )

    assert len(events) == 2
    by_summary = {e.summary: e for e in events}
    done = by_summary["🍽 Dishes"]
    assert done.start == date(2026, 11, 2)
    assert done.description.startswith("Status: completed")
    assert by_summary["🧹 Vacuum"].description.startswith("Status: pending")
    # The range reached the add-on unchanged.
    assert requests[0].url.params["start"] == "2026-11-01"
    assert requests[0].url.params["end"] == "2026-11-08"


def test_addon_error_falls_back_to_coordinator(monkeypatch):
    def handler(request):
        return httpx.Response(500, request=request)

    _fake_http(monkeypatch, handler)
    ent = _entity()
    ent.coordinator = SimpleNamespace(
        addon_url="http://addon",
        data={"instances": [
            {"due_date": "2026-11-04", "chore_name": "Trash", "chore_icon": "🗑",
             "status": "pending", "assigned_to": "person.anna"},
        ]},
    )
    events = asyncio.run(
        ent.async_get_events(None, datetime(2026, 11, 1), datetime(2026, 11, 8))
    )

    assert len(events) == 1
    assert events[0].summary == "🗑 Trash"
    assert events[0].start == date(2026, 11, 4)