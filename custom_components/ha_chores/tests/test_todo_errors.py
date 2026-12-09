"""Checking off or deleting a chore in HA says why when Chores fails.

async_update_todo_item / async_delete_todo_items must turn a refused request
(4xx/5xx) or a dead connection into a HomeAssistantError with the reason,
not let the raw httpx error reach HA as 'Unknown error'. The add-on HTTP API
is faked by swapping the module's httpx.AsyncClient, as in HA-storage's
tests/test_todo_update.py.
"""

import asyncio
import enum
import importlib.util
import os
import sys
import types
from dataclasses import dataclass
from types import SimpleNamespace

import httpx
import pytest

# ── Stubs for the HA pieces todo.py imports that conftest.py does not cover ──


class _TodoItemStatus(str, enum.Enum):
    NEEDS_ACTION = "needs_action"
    COMPLETED = "completed"


@dataclass
class _TodoItem:
    uid: str | None = None
    summary: str | None = None
    status: _TodoItemStatus | None = None


class _Feature(enum.IntFlag):
    UPDATE_TODO_ITEM = 4
    DELETE_TODO_ITEM = 2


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
    "homeassistant.components.todo",
    TodoItem=_TodoItem,
    TodoItemStatus=_TodoItemStatus,
    TodoListEntity=object,
    TodoListEntityFeature=_Feature,
)
_module("homeassistant.helpers.entity_platform", AddEntitiesCallback=object)
_module("homeassistant.helpers.update_coordinator", CoordinatorEntity=_CoordinatorEntity)

# Load todo.py as a submodule of a bare package (skipping __init__.py) so its
# relative imports resolve and the services tests' "ha_chores" stub can't shadow it.
_PKG = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_PKG_NAME = "ha_chores_todo_under_test"
_pkg = types.ModuleType(_PKG_NAME)
_pkg.__path__ = [_PKG]
sys.modules[_PKG_NAME] = _pkg
_spec = importlib.util.spec_from_file_location(
    f"{_PKG_NAME}.todo", os.path.join(_PKG, "todo.py")
)
todo_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = todo_mod
_spec.loader.exec_module(todo_mod)

HomeAssistantError = todo_mod.HomeAssistantError
TodoItem = todo_mod.TodoItem
TodoItemStatus = todo_mod.TodoItemStatus

ADDON_URL = "http://chores:8099"


class _FakeClient:
    """Records the calls and answers with whatever the current test configured."""

    posts: list = []
    response: httpx.Response | None = None
    raises: Exception | None = None

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None):
        _FakeClient.posts.append((url, json))
        if _FakeClient.raises is not None:
            raise _FakeClient.raises
        return _FakeClient.response


def _response(status):
    # raise_for_status() needs a request attached, like a real httpx.Response.
    return httpx.Response(status, request=httpx.Request("POST", "http://x"))


@pytest.fixture
def entity(monkeypatch):
    _FakeClient.posts = []
    _FakeClient.response = None
    _FakeClient.raises = None
    monkeypatch.setattr(todo_mod.httpx, "AsyncClient", _FakeClient)

    refreshed = []

    async def _refresh():
        refreshed.append(True)

    coordinator = SimpleNamespace(data={}, addon_url=ADDON_URL, async_refresh=_refresh)
    ent = todo_mod.ChoresPersonTodo(
        coordinator, SimpleNamespace(entry_id="e1"), {"entity_id": "person.anna", "name": "Anna"}
    )
    ent.refreshed = refreshed
    return ent


def _done(uid="7"):
    return TodoItem(uid=uid, summary="🧹 Dishes (2026-12-09)", status=TodoItemStatus.COMPLETED)


# --- check off ---------------------------------------------------------------


def test_complete_refused_raises_with_reason(entity):
    _FakeClient.response = _response(500)
    with pytest.raises(HomeAssistantError, match="Could not complete '🧹 Dishes"):
        asyncio.run(entity.async_update_todo_item(_done()))
    assert _FakeClient.posts[0][0] == f"{ADDON_URL}/api/assignments/7/complete"
    assert entity.refreshed == []


def test_complete_connection_error_raises(entity):
    _FakeClient.raises = httpx.ConnectError("boom")
    with pytest.raises(HomeAssistantError, match="boom"):
        asyncio.run(entity.async_update_todo_item(_done()))
    assert entity.refreshed == []


def test_complete_success_refreshes(entity):
    _FakeClient.response = _response(200)
    asyncio.run(entity.async_update_todo_item(_done()))
    assert entity.refreshed == [True]


def test_unchecking_still_refused_without_a_request(entity):
    item = TodoItem(uid="7", summary="x", status=TodoItemStatus.NEEDS_ACTION)
    with pytest.raises(HomeAssistantError, match="only be checked off"):
        asyncio.run(entity.async_update_todo_item(item))
    assert _FakeClient.posts == []


# --- delete (skip) -----------------------------------------------------------


def test_skip_refused_raises_with_reason(entity):
    _FakeClient.response = _response(404)
    with pytest.raises(HomeAssistantError, match="Could not skip chores in Chores"):
        asyncio.run(entity.async_delete_todo_items(["7"]))
    assert _FakeClient.posts[0][0] == f"{ADDON_URL}/api/assignments/7/skip"
    assert entity.refreshed == []


def test_skip_connection_error_raises(entity):
    _FakeClient.raises = httpx.ConnectError("boom")
    with pytest.raises(HomeAssistantError, match="boom"):
        asyncio.run(entity.async_delete_todo_items(["7"]))
    assert entity.refreshed == []


def test_skip_success_refreshes(entity):
    _FakeClient.response = _response(200)
    asyncio.run(entity.async_delete_todo_items(["7", "8"]))
    assert [p[0] for p in _FakeClient.posts] == [
        f"{ADDON_URL}/api/assignments/7/skip",
        f"{ADDON_URL}/api/assignments/8/skip",
    ]
    assert entity.refreshed == [True]
