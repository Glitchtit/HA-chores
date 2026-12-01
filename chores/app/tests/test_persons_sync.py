"""Tests: a failed Home Assistant fetch during person sync must not delete anyone."""

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import httpx
import pytest
from fastapi.testclient import TestClient

import ha_client
from routers import persons as pr

TWO_PERSONS = [
    {"entity_id": "person.a", "name": "A", "user_id": "u1"},
    {"entity_id": "person.b", "name": "B", "user_id": "u2"},
]


def _seed_two_persons(tmp_db, monkeypatch):
    """Create person.a and person.b in the local DB, with progress and a cosmetic."""
    async def _two():
        return [dict(p) for p in TWO_PERSONS]
    monkeypatch.setattr(pr, "ha_get_persons", _two)
    asyncio.run(pr.sync_persons_from_ha())
    tmp_db.execute("UPDATE persons SET xp_total = 900, level = 5, tokens = 40")
    tmp_db.execute(
        "INSERT INTO person_cosmetics (person_id, cosmetic_id) "
        "SELECT 'person.a', id FROM cosmetics LIMIT 1"
    )
    tmp_db.commit()


def _simulate_outage(monkeypatch):
    """Make the real ha_client.get_persons raise a connection error."""
    class Boom(httpx.AsyncClient):
        async def get(self, *a, **k):
            raise httpx.ConnectError("HA restarting")
    monkeypatch.setattr(ha_client.httpx, "AsyncClient", Boom)
    monkeypatch.setattr(pr, "ha_get_persons", ha_client.get_persons)


def _person_rows(tmp_db):
    return tmp_db.execute(
        "SELECT entity_id, xp_total, tokens FROM persons ORDER BY entity_id"
    ).fetchall()


def test_outage_sync_raises_and_keeps_everyone(tmp_db, monkeypatch):
    _seed_two_persons(tmp_db, monkeypatch)
    pets_before = tmp_db.execute("SELECT COUNT(*) FROM pet_states").fetchone()[0]
    _simulate_outage(monkeypatch)

    with pytest.raises(Exception):
        asyncio.run(pr.sync_persons_from_ha())

    rows = _person_rows(tmp_db)
    assert [r[0] for r in rows] == ["person.a", "person.b"]
    for r in rows:
        assert r[1] == 900 and r[2] == 40
    assert tmp_db.execute("SELECT COUNT(*) FROM person_cosmetics").fetchone()[0] == 1
    assert tmp_db.execute("SELECT COUNT(*) FROM pet_states").fetchone()[0] == pets_before


@pytest.fixture
def client(tmp_db):
    """Test client with a temporary database (like tests/test_api.py)."""
    from main import app
    with TestClient(app) as c:
        yield c


def test_outage_api_sync_returns_502_and_keeps_persons(client, tmp_db, monkeypatch):
    # Seed after the client started, since app startup also syncs from HA.
    _seed_two_persons(tmp_db, monkeypatch)
    _simulate_outage(monkeypatch)

    resp = client.post("/api/persons/sync")
    assert resp.status_code == 502

    rows = _person_rows(tmp_db)
    assert [r[0] for r in rows] == ["person.a", "person.b"]


def test_empty_ha_list_keeps_persons(tmp_db, monkeypatch):
    _seed_two_persons(tmp_db, monkeypatch)

    async def _empty():
        return []
    monkeypatch.setattr(pr, "ha_get_persons", _empty)
    asyncio.run(pr.sync_persons_from_ha())

    rows = _person_rows(tmp_db)
    assert [r[0] for r in rows] == ["person.a", "person.b"]


def test_sync_removes_person_no_longer_in_ha(tmp_db, monkeypatch):
    _seed_two_persons(tmp_db, monkeypatch)

    async def _only_a():
        return [dict(TWO_PERSONS[0])]
    monkeypatch.setattr(pr, "ha_get_persons", _only_a)
    asyncio.run(pr.sync_persons_from_ha())

    rows = _person_rows(tmp_db)
    assert [r[0] for r in rows] == ["person.a"]
