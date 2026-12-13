"""Tests for main.resolve_timezone (WRE-675: the timezone option must win over TZ)."""

import asyncio
import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main


def _write_options(tmp_path, payload):
    path = tmp_path / "options.json"
    path.write_text(json.dumps(payload))
    return str(path)


class TestResolveTimezone:
    def test_option_wins_over_env_tz(self, tmp_path, monkeypatch):
        """The add-on 'timezone' option must beat the Supervisor-set TZ."""
        async def _no_ha():
            raise AssertionError("should not reach get_ha_timezone")
        monkeypatch.setattr(main, "get_ha_timezone", _no_ha)

        options_path = _write_options(tmp_path, {"timezone": "America/New_York"})
        env = {"TZ": "Europe/Helsinki"}

        result = asyncio.run(
            main.resolve_timezone(env=env, options_path=options_path)
        )
        assert result == "America/New_York"

    def test_option_empty_falls_back_to_tz(self, tmp_path, monkeypatch):
        async def _no_ha():
            raise AssertionError("should not reach get_ha_timezone")
        monkeypatch.setattr(main, "get_ha_timezone", _no_ha)

        options_path = _write_options(tmp_path, {"timezone": "  "})
        env = {"TZ": "Europe/Helsinki"}

        result = asyncio.run(
            main.resolve_timezone(env=env, options_path=options_path)
        )
        assert result == "Europe/Helsinki"

    def test_option_missing_falls_back_to_tz(self, tmp_path, monkeypatch):
        async def _no_ha():
            raise AssertionError("should not reach get_ha_timezone")
        monkeypatch.setattr(main, "get_ha_timezone", _no_ha)

        options_path = _write_options(tmp_path, {})
        env = {"TZ": "Europe/Helsinki"}

        result = asyncio.run(
            main.resolve_timezone(env=env, options_path=options_path)
        )
        assert result == "Europe/Helsinki"

    def test_no_option_no_tz_uses_ha(self, tmp_path, monkeypatch):
        async def _ha_tz():
            return "Europe/Berlin"
        monkeypatch.setattr(main, "get_ha_timezone", _ha_tz)

        missing = str(tmp_path / "does-not-exist.json")

        result = asyncio.run(main.resolve_timezone(env={}, options_path=missing))
        assert result == "Europe/Berlin"

    def test_no_option_no_tz_ha_raises_returns_none(self, tmp_path, monkeypatch):
        async def _ha_raises():
            raise RuntimeError("HA down")
        monkeypatch.setattr(main, "get_ha_timezone", _ha_raises)

        missing = str(tmp_path / "does-not-exist.json")

        result = asyncio.run(main.resolve_timezone(env={}, options_path=missing))
        assert result is None

    def test_bad_json_is_ignored(self, tmp_path, monkeypatch):
        """A corrupt options.json counts as 'no option', not an error."""
        async def _ha_tz():
            return "Europe/Berlin"
        monkeypatch.setattr(main, "get_ha_timezone", _ha_tz)

        path = tmp_path / "options.json"
        path.write_text("{not json")

        result = asyncio.run(main.resolve_timezone(env={}, options_path=str(path)))
        assert result == "Europe/Berlin"
    def test_mistyped_option_falls_back_to_tz(self, tmp_path, monkeypatch, caplog):
        """WRE-706: a typo in the option must not beat the Supervisor's TZ."""
        async def _no_ha():
            raise AssertionError("should not reach get_ha_timezone")
        monkeypatch.setattr(main, "get_ha_timezone", _no_ha)

        options_path = _write_options(tmp_path, {"timezone": "Europe/helsinki"})
        env = {"TZ": "Europe/Helsinki"}

        with caplog.at_level("WARNING"):
            result = asyncio.run(
                main.resolve_timezone(env=env, options_path=options_path)
            )
        assert result == "Europe/Helsinki"
        assert "Europe/helsinki" in caplog.text

    def test_mistyped_option_no_tz_uses_ha(self, tmp_path, monkeypatch):
        async def _ha_tz():
            return "Europe/Berlin"
        monkeypatch.setattr(main, "get_ha_timezone", _ha_tz)

        options_path = _write_options(tmp_path, {"timezone": "Not/AZone"})

        result = asyncio.run(main.resolve_timezone(env={}, options_path=options_path))
        assert result == "Europe/Berlin"
