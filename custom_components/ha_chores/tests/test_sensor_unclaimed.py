"""The Chores Unclaimed sensor counts only chores that are up for grabs today.

The scheduler creates instances a week ahead, so the coordinator's instance list
holds next week's too. A daily claim chore must read 1, not 7. sensor.py is
loaded under a bare package with stubs, as in test_todo_errors.py.
"""

import importlib.util
import os
import sys
import types
from datetime import date, datetime, timedelta
from types import SimpleNamespace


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
_module("homeassistant.components.sensor", SensorEntity=object)
_module("homeassistant.helpers.entity_platform", AddEntitiesCallback=object)
_module("homeassistant.helpers.update_coordinator", CoordinatorEntity=_CoordinatorEntity)

_PKG = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_PKG_NAME = "ha_chores_sensor_under_test"
_pkg = types.ModuleType(_PKG_NAME)
_pkg.__path__ = [_PKG]
sys.modules[_PKG_NAME] = _pkg
_spec = importlib.util.spec_from_file_location(
    f"{_PKG_NAME}.sensor", os.path.join(_PKG, "sensor.py")
)
sensor_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = sensor_mod
_spec.loader.exec_module(sensor_mod)

TODAY = date(2026, 12, 25)


def _sensor(monkeypatch, instances):
    monkeypatch.setattr(
        sys.modules["homeassistant.util.dt"], "now", lambda: datetime(2026, 12, 25, 18, 0)
    )
    coordinator = SimpleNamespace(data={"instances": instances})
    return sensor_mod.ChoresUnclaimedSensor(coordinator, SimpleNamespace(entry_id="e"))


def _instance(id_, days, assigned_to=None, status="pending"):
    return {
        "id": id_,
        "chore_name": "Dishes",
        "due_date": (TODAY + timedelta(days=days)).isoformat(),
        "assigned_to": assigned_to,
        "status": status,
    }


def test_a_daily_chore_scheduled_a_week_ahead_counts_once(monkeypatch):
    sensor = _sensor(monkeypatch, [_instance(i + 1, i) for i in range(7)])

    assert sensor.native_value == 1
    assert [c["due_date"] for c in sensor.extra_state_attributes["chores"]] == ["2026-12-25"]


def test_overdue_and_today_count_but_claimed_and_future_do_not(monkeypatch):
    sensor = _sensor(monkeypatch, [
        _instance(1, 0),
        _instance(2, -2, status="overdue"),
        _instance(3, 0, assigned_to="person.anna", status="claimed"),
        _instance(4, 1),
    ])

    assert sensor.native_value == 2
    assert [c["id"] for c in sensor.extra_state_attributes["chores"]] == [2, 1]
