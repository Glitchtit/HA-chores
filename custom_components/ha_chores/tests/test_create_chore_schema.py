"""The create_chore service schema accepts only known difficulty / assignment_mode values."""

import importlib.util
import os
import sys
import types

import pytest


# conftest.py pre-installs a permissive voluptuous stub (no real validation).
# The create_chore schema only means anything with the real library, so replace
# the stub before importing services.py.
_stub = None
if not hasattr(sys.modules.get("voluptuous"), "Invalid"):
    _stub = sys.modules.pop("voluptuous", None)

try:
    import voluptuous as vol  # noqa: E402
except ImportError:
    # Without the real library there is nothing to test; put the stub back
    # so the other test modules still import.
    if _stub is not None:
        sys.modules["voluptuous"] = _stub
    pytest.skip("voluptuous is not installed", allow_module_level=True)

_HERE = os.path.dirname(__file__)
_PKG = os.path.abspath(os.path.join(_HERE, ".."))

# services.py imports its package siblings; give the plain ones to import.
sys.modules.setdefault("ha_chores", types.ModuleType("ha_chores"))

_const_spec = importlib.util.spec_from_file_location(
    "ha_chores.const", os.path.join(_PKG, "const.py")
)
_const = importlib.util.module_from_spec(_const_spec)
_const_spec.loader.exec_module(_const)
sys.modules.setdefault("ha_chores.const", _const)

_coord = types.ModuleType("ha_chores.coordinator")
_coord.ChoresCoordinator = type("ChoresCoordinator", (), {})
sys.modules.setdefault("ha_chores.coordinator", _coord)

_spec = importlib.util.spec_from_file_location(
    "ha_chores_services_under_test", os.path.join(_PKG, "services.py")
)
services = importlib.util.module_from_spec(_spec)
services.__package__ = "ha_chores"
_spec.loader.exec_module(services)


class TestCreateChoreSchemaEnums:
    def test_valid_difficulty_passes_through(self):
        assert services._CREATE_CHORE_SCHEMA({"name": "x", "difficulty": "easy"})["difficulty"] == "easy"

    def test_upper_case_difficulty_is_lowered(self):
        assert services._CREATE_CHORE_SCHEMA({"name": "x", "difficulty": "Medium"})["difficulty"] == "medium"

    def test_unknown_difficulty_raises(self):
        with pytest.raises(vol.Invalid):
            services._CREATE_CHORE_SCHEMA({"name": "x", "difficulty": "normal"})

    def test_unknown_assignment_mode_raises(self):
        with pytest.raises(vol.Invalid):
            services._CREATE_CHORE_SCHEMA({"name": "x", "assignment_mode": "rotate"})

    def test_valid_assignment_modes_pass_through(self):
        for mode in ("manual", "rotation", "claim"):
            assert services._CREATE_CHORE_SCHEMA({"name": "x", "assignment_mode": mode})["assignment_mode"] == mode

    def test_upper_case_category_is_lowered(self):
        assert services._CREATE_CHORE_SCHEMA({"name": "x", "category": "Cleaning"})["category"] == "cleaning"

    def test_unknown_category_raises(self):
        assert "gardening-ish" not in services._VALID_CATEGORIES
        with pytest.raises(vol.Invalid):
            services._CREATE_CHORE_SCHEMA({"name": "x", "category": "gardening-ish"})

    def test_defaults_are_unchanged(self):
        validated = services._CREATE_CHORE_SCHEMA({"name": "x"})
        assert validated["difficulty"] == "medium"
        assert validated["assignment_mode"] == "manual"
        assert validated["category"] == "other"