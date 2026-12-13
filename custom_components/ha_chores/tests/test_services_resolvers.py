"""Pure unit tests for ha_chores service resolvers (no HA harness)."""

import os
import sys
import types
from datetime import date

# ── Stub heavy HA / voluptuous deps so services.py imports without an HA install ──
# services.py only USES these inside handlers, never at import for the resolvers.
def _install_stubs():
    if "voluptuous" not in sys.modules:
        vol = types.ModuleType("voluptuous")
        vol.Schema = lambda *a, **k: None
        vol.Required = lambda *a, **k: None
        vol.Optional = lambda *a, **k: None
        vol.Coerce = lambda *a, **k: None
        vol.All = lambda *a, **k: None
        vol.Any = lambda *a, **k: None
        vol.In = lambda *a, **k: None
        sys.modules["voluptuous"] = vol

    if "homeassistant" not in sys.modules:
        ha = types.ModuleType("homeassistant")
        core = types.ModuleType("homeassistant.core")
        core.HomeAssistant = object
        core.ServiceCall = object

        class _SupportsResponse:
            ONLY = "only"
            OPTIONAL = "optional"
            NONE = "none"

        core.SupportsResponse = _SupportsResponse
        helpers = types.ModuleType("homeassistant.helpers")
        cv_mod = types.ModuleType("homeassistant.helpers.config_validation")
        cv_mod.string = str
        cv_mod.boolean = bool
        cv_mod.ensure_list = list
        exc_mod = types.ModuleType("homeassistant.exceptions")
        exc_mod.ServiceValidationError = type("ServiceValidationError", (Exception,), {})
        sys.modules["homeassistant"] = ha
        sys.modules["homeassistant.core"] = core
        sys.modules["homeassistant.helpers"] = helpers
        sys.modules["homeassistant.helpers.config_validation"] = cv_mod
        sys.modules["homeassistant.exceptions"] = exc_mod


_install_stubs()

# Make the integration package importable as a top-level module path.
_HERE = os.path.dirname(__file__)
_PKG = os.path.abspath(os.path.join(_HERE, ".."))
sys.path.insert(0, os.path.dirname(_PKG))  # parent of ha_chores/

# const.py is a plain module with no HA imports — import services via package path.
import importlib.util

_spec = importlib.util.spec_from_file_location(
    "ha_chores_services_under_test", os.path.join(_PKG, "services.py")
)
services = importlib.util.module_from_spec(_spec)
# const.py is imported by services via "from .const import DOMAIN"; provide it.
sys.modules.setdefault("ha_chores", types.ModuleType("ha_chores"))
import importlib.util as _ilu

_const_spec = _ilu.spec_from_file_location(
    "ha_chores.const", os.path.join(_PKG, "const.py")
)
_const = _ilu.module_from_spec(_const_spec)
_const_spec.loader.exec_module(_const)
sys.modules["ha_chores.const"] = _const
# coordinator.py imports httpx + HA; stub it so "from .coordinator import ChoresCoordinator" works.
_coord = types.ModuleType("ha_chores.coordinator")


class _StubCoordinator:
    pass


_coord.ChoresCoordinator = _StubCoordinator
sys.modules["ha_chores.coordinator"] = _coord
services.__package__ = "ha_chores"
_spec.loader.exec_module(services)


CHORES = [
    {"id": 1, "name": "Vacuum"},
    {"id": 2, "name": "Wash Dishes"},
    {"id": 3, "name": "Take Out Trash"},
]

PERSONS = [
    {"entity_id": "person.thomas", "name": "Thomas"},
    {"entity_id": "person.mira", "name": "Mira"},
]

TODAY = date(2026, 6, 1)


class TestResolveChoreId:
    def test_exact_match(self):
        assert services.resolve_chore_id("Wash Dishes", CHORES) == 2

    def test_case_insensitive(self):
        assert services.resolve_chore_id("vacuum", CHORES) == 1
        assert services.resolve_chore_id("WASH DISHES", CHORES) == 2

    def test_whitespace_trimmed(self):
        assert services.resolve_chore_id("  Vacuum  ", CHORES) == 1

    def test_not_found_returns_none(self):
        assert services.resolve_chore_id("Mow Lawn", CHORES) is None

    def test_empty_list_returns_none(self):
        assert services.resolve_chore_id("Vacuum", []) is None


class TestResolvePerson:
    def test_match_by_name_returns_entity_id(self):
        assert services.resolve_person("Mira", PERSONS) == "person.mira"

    def test_case_insensitive(self):
        assert services.resolve_person("THOMAS", PERSONS) == "person.thomas"

    def test_match_by_entity_id_passthrough(self):
        # If the caller already passed an entity_id, accept it.
        assert services.resolve_person("person.thomas", PERSONS) == "person.thomas"

    def test_not_found_returns_none(self):
        assert services.resolve_person("Bob", PERSONS) is None


class TestFindOpenInstance:
    def _instances(self):
        return [
            {"id": 10, "chore_id": 1, "status": "pending", "assigned_to": None, "due_date": "2026-05-26"},
            {"id": 11, "chore_id": 1, "status": "pending", "assigned_to": "person.mira", "due_date": "2026-05-25"},
            {"id": 12, "chore_id": 2, "status": "claimed", "assigned_to": "person.thomas", "due_date": "2026-05-25"},
        ]

    def test_prefers_instance_assigned_to_person(self):
        # chore 1 has an unassigned (id 10) and a mira-assigned (id 11) instance.
        assert services.find_open_instance(1, "person.mira", self._instances(), TODAY) == 11

    def test_falls_back_to_unassigned(self):
        # chore 1 for thomas: no thomas-assigned instance, fall back to unassigned id 10.
        assert services.find_open_instance(1, "person.thomas", self._instances(), TODAY) == 10

    def test_matches_assigned_person_for_other_chore(self):
        assert services.find_open_instance(2, "person.thomas", self._instances(), TODAY) == 12

    def test_no_match_returns_none(self):
        assert services.find_open_instance(99, "person.mira", self._instances(), TODAY) is None

    def test_earliest_due_date_wins_among_assigned(self):
        instances = [
            {"id": 20, "chore_id": 5, "status": "pending", "assigned_to": "person.mira", "due_date": "2026-06-01"},
            {"id": 21, "chore_id": 5, "status": "overdue", "assigned_to": "person.mira", "due_date": "2026-05-20"},
        ]
        assert services.find_open_instance(5, "person.mira", instances, TODAY) == 21

    def test_ignores_chore_id_mismatch_even_if_assigned(self):
        instances = [
            {"id": 30, "chore_id": 7, "status": "pending", "assigned_to": "person.mira", "due_date": "2026-05-25"},
        ]
        assert services.find_open_instance(8, "person.mira", instances, TODAY) is None

    def test_overdue_unassigned_beats_next_weeks_assigned(self):
        # Mira is assigned next week's instance (id 41), but an overdue
        # unassigned one (id 40) is what today's "I did it" means.
        instances = [
            {"id": 40, "chore_id": 3, "status": "overdue", "assigned_to": None, "due_date": "2026-05-30"},
            {"id": 41, "chore_id": 3, "status": "pending", "assigned_to": "person.mira", "due_date": "2026-06-08"},
        ]
        assert services.find_open_instance(3, "person.mira", instances, TODAY) == 40

    def test_only_future_instance_returns_none(self):
        # Nothing due yet: the caller logs the work as done today instead.
        instances = [
            {"id": 50, "chore_id": 4, "status": "pending", "assigned_to": "person.mira", "due_date": "2026-06-08"},
        ]
        assert services.find_open_instance(4, "person.mira", instances, TODAY) is None

    def test_today_assigned_beats_yesterday_unassigned(self):
        # The date filter keeps today's instance, so the assigned-today preference
        # still applies over yesterday's unassigned one.
        instances = [
            {"id": 60, "chore_id": 6, "status": "overdue", "assigned_to": None, "due_date": "2026-05-31"},
            {"id": 61, "chore_id": 6, "status": "pending", "assigned_to": "person.mira", "due_date": "2026-06-01"},
        ]
        assert services.find_open_instance(6, "person.mira", instances, TODAY) == 61


def test_unknown_chore_message_lists_real_names():
    msg = services.unknown_chore_message(
        "vacuumed", [{"name": "Vacuum a bit"}, {"name": "Clean toilet "}]
    )
    assert "'vacuumed'" in msg
    assert msg.endswith("Vacuum a bit, Clean toilet")


def test_followup_is_named_as_a_next_step_not_an_id():
    chores = [
        {"id": 5, "name": "Laundry (clothes)", "followup_chore_id": 29},
        {"id": 29, "name": "Empty washing machine", "followup_chore_id": None},
    ]
    out = services.describe_followups(chores)
    assert "followup_chore_id" not in out[0] and "followup_chore_id" not in out[1]
    assert out[0]["after_done_adds"].startswith("Empty washing machine")
    assert "not a prerequisite" in out[0]["after_done_adds"]
    assert "after_done_adds" not in out[1]
    assert chores[0]["followup_chore_id"] == 29  # caller's list left alone


def test_complete_logs_a_chore_nothing_was_scheduled_for(monkeypatch):
    """"I just vacuumed" with no open instance: create today's, then complete it."""
    import asyncio
    from types import SimpleNamespace

    handlers = {}
    hass = SimpleNamespace(
        services=SimpleNamespace(
            has_service=lambda domain, service: False,
            async_register=lambda d, name, handler, **kw: handlers.__setitem__(name, handler),
        )
    )

    async def refresh():
        return None

    answers = {
        "/api/persons/": [{"entity_id": "person.thomas", "name": "Thomas"}],
        "/api/chores/": [{"id": 46, "name": "Vacuum a bit"}],
        "/api/assignments/": [],
    }
    posts = []

    async def fake_get(coord, path, params=None):
        return answers[path]

    async def fake_post(coord, path, payload):
        posts.append((path, payload))
        return {"id": 77}

    monkeypatch.setattr(
        services, "_coordinators",
        lambda hass: [SimpleNamespace(async_request_refresh=refresh)],
    )
    monkeypatch.setattr(services, "_get", fake_get)
    monkeypatch.setattr(services, "_post", fake_post)

    services.async_register_services(hass)
    call = SimpleNamespace(data={"chore": "vacuum a bit", "completed_by": "Thomas"})
    asyncio.run(handlers["complete_chore"](call))

    (create_path, created), (complete_path, completed) = posts
    assert create_path == "/api/assignments/"
    assert created["chore_id"] == 46
    assert created["assigned_to"] == created["created_by"] == "person.thomas"
    assert complete_path == "/api/assignments/77/complete"
    assert completed["completed_by"] == "person.thomas"


def _complete_with(monkeypatch, chores, instances, spoken):
    """Run complete_chore on 2026-06-01 against fixed add-on answers; return the posts."""
    import asyncio
    from datetime import datetime
    from types import SimpleNamespace

    handlers = {}
    hass = SimpleNamespace(
        services=SimpleNamespace(
            has_service=lambda domain, service: False,
            async_register=lambda d, name, handler, **kw: handlers.__setitem__(name, handler),
        )
    )

    async def refresh():
        return None

    answers = {
        "/api/persons/": [{"entity_id": "person.thomas", "name": "Thomas"}],
        "/api/chores/": chores,
        "/api/assignments/": instances,
    }
    posts = []

    async def fake_get(coord, path, params=None):
        return answers[path]

    async def fake_post(coord, path, payload):
        posts.append((path, payload))
        return {"id": 77}

    monkeypatch.setattr(
        services, "_coordinators",
        lambda hass: [SimpleNamespace(async_request_refresh=refresh)],
    )
    monkeypatch.setattr(services, "_get", fake_get)
    monkeypatch.setattr(services, "_post", fake_post)
    monkeypatch.setattr(services.dt_util, "now", lambda: datetime(2026, 6, 1, 18, 0))

    services.async_register_services(hass)
    call = SimpleNamespace(data={"chore": spoken, "completed_by": "Thomas"})
    asyncio.run(handlers["complete_chore"](call))
    return posts


def test_complete_ticks_off_tomorrows_followup(monkeypatch):
    """"I emptied the machine": the follow-up laundry spawned is due tomorrow,
    but /today shows it now, so that instance is the one completed."""
    chores = [
        {"id": 5, "name": "Laundry (clothes)", "followup_chore_id": 29},
        {"id": 29, "name": "Empty washing machine", "followup_chore_id": None},
    ]
    instances = [
        {"id": 90, "chore_id": 29, "status": "pending", "assigned_to": "person.thomas", "due_date": "2026-06-02"},
    ]
    posts = _complete_with(monkeypatch, chores, instances, "empty washing machine")
    assert posts == [("/api/assignments/90/complete", posts[0][1])]


def test_complete_ignores_tomorrows_ordinary_chore(monkeypatch):
    """Not a follow-up: tomorrow's instance stays, today's work is logged anew."""
    chores = [{"id": 46, "name": "Vacuum a bit", "followup_chore_id": None}]
    instances = [
        {"id": 91, "chore_id": 46, "status": "pending", "assigned_to": "person.thomas", "due_date": "2026-06-02"},
    ]
    posts = _complete_with(monkeypatch, chores, instances, "vacuum a bit")
    assert [path for path, _ in posts] == ["/api/assignments/", "/api/assignments/77/complete"]
    assert posts[0][1]["due_date"] == "2026-06-01"


def test_complete_with_chores_not_set_up_is_an_error_not_a_silent_success(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    import pytest

    handlers = {}
    hass = SimpleNamespace(
        services=SimpleNamespace(
            has_service=lambda domain, service: False,
            async_register=lambda d, name, handler, **kw: handlers.__setitem__(name, handler),
        )
    )
    monkeypatch.setattr(services, "_coordinators", lambda hass: [])
    services.async_register_services(hass)
    call = SimpleNamespace(data={"chore": "Vacuum a bit", "completed_by": "Thomas"})
    with pytest.raises(services.HomeAssistantError, match="not set up"):
        asyncio.run(handlers["complete_chore"](call))


def test_a_refusal_carries_the_add_on_reason():
    import httpx

    request = httpx.Request("POST", "http://chores/api/assignments/5/complete")
    response = httpx.Response(400, json={"detail": "Already completed"}, request=request)
    err = httpx.HTTPStatusError("400 Bad Request", request=request, response=response)
    assert "Already completed" in str(services._failure(err))
    assert "boom" in str(services._failure(httpx.ConnectError("boom")))
