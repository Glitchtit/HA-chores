"""A 500 from the add-on fails the update instead of reading as empty data (WRE-588).

When the Chores add-on answers 500 on /api/persons/, /api/gamification/leaderboard
or /api/assignments/, _async_update_data used to swallow it as an empty list or
dict, so HA showed no chores and "Overdue = 0" while the entities stayed
available. Each of those three responses now goes through raise_for_status(),
which the coordinator's except clause turns into UpdateFailed (entities
unavailable). /api/health stays tolerant: {} on non-200. Active challenge and
active boss stay optional, as before.
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import sys

import httpx
import pytest

_PKG = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_spec = importlib.util.spec_from_file_location(
    "ha_chores_coordinator_under_test", os.path.join(_PKG, "coordinator.py")
)
coordinator = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = coordinator
_spec.loader.exec_module(coordinator)

PERSONS = [{"entity_id": "person.anna", "name": "Anna"}]
LEADERBOARD = {"entries": [{"person": "person.anna", "xp": 10}]}
INSTANCES = [
    {"id": 1, "status": "overdue"},
    {"id": 2, "status": "claimed"},
]
CHALLENGE = {"id": "c1", "title": "Spring clean"}
BOSS = {"id": "b1", "title": "The garage"}


def _coordinator():
    """A ChoresCoordinator without __init__ (no HA event loop in these tests)."""
    c = coordinator.ChoresCoordinator.__new__(coordinator.ChoresCoordinator)
    c.addon_url = "http://addon"
    return c


def _client(monkeypatch, failing_paths):
    """Serve every endpoint with 200 JSON, except failing_paths -> 500."""

    def handler(req):
        path = req.url.path
        if path in failing_paths:
            return httpx.Response(500, json={"detail": "Internal Server Error"})
        if path == "/api/health":
            return httpx.Response(200, json={"status": "ok"})
        if path == "/api/persons/":
            return httpx.Response(200, json=PERSONS)
        if path == "/api/gamification/leaderboard":
            return httpx.Response(200, json=LEADERBOARD)
        if path == "/api/assignments/":
            return httpx.Response(200, json=INSTANCES)
        if path == "/api/challenges/active":
            return httpx.Response(200, json=CHALLENGE)
        return httpx.Response(200, json=BOSS)

    real = httpx.AsyncClient
    monkeypatch.setattr(
        coordinator.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler)),
    )


@pytest.mark.parametrize(
    "path",
    ["/api/persons/", "/api/gamification/leaderboard", "/api/assignments/"],
)
def test_error_response_raises_update_failed(monkeypatch, path):
    _client(monkeypatch, {path})
    with pytest.raises(coordinator.UpdateFailed):
        asyncio.run(_coordinator()._async_update_data())


def test_optional_endpoints_error_still_returns_data(monkeypatch):
    _client(monkeypatch, {"/api/health", "/api/challenges/active", "/api/bosses/active"})
    data = asyncio.run(_coordinator()._async_update_data())
    assert data["health"] == {}
    assert data["active_challenge"] is None
    assert data["active_boss"] is None
    assert data["instances"] == INSTANCES
    assert data["overdue_count"] == 1
    assert data["persons"] == PERSONS
    assert data["leaderboard"] == LEADERBOARD