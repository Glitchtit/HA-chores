"""Smaller tasks inside a chore: a list on the chore, ticks on each occurrence."""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_db):
    from main import app
    with TestClient(app) as c:
        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.a', 'A')")
        tmp_db.commit()
        yield c


def _chore(client, subtasks=("Laundry", "Dishes", "Table")):
    return client.post("/api/chores/", json={"name": "Reset", "subtasks": list(subtasks)}).json()


def _schedule(client, chore_id, days=0):
    return client.post("/api/assignments/", json={
        "chore_id": chore_id, "due_date": (date.today() + timedelta(days=days)).isoformat(),
    }).json()["id"]


def _tick(client, instance_id, name, done=True):
    return client.post(f"/api/assignments/{instance_id}/subtask", json={"name": name, "done": done})


def _done(client, instance_id):
    inst = next(i for i in client.get("/api/assignments/").json() if i["id"] == instance_id)
    return {t["name"]: t["done"] for t in inst["subtasks"]}


def test_list_is_cleaned_and_kept(client):
    chore = _chore(client, ["  Laundry ", "", "Dishes", "Laundry"])
    assert chore["subtasks"] == ["Laundry", "Dishes"]
    client.put(f"/api/chores/{chore['id']}", json={"name": "Renamed"})
    assert client.get(f"/api/chores/{chore['id']}").json()["subtasks"] == ["Laundry", "Dishes"]
    client.put(f"/api/chores/{chore['id']}", json={"subtasks": []})
    assert client.get(f"/api/chores/{chore['id']}").json()["subtasks"] == []


def test_chore_without_list(client):
    chore = client.post("/api/chores/", json={"name": "Plain"}).json()
    assert chore["subtasks"] == []
    assert _done(client, _schedule(client, chore["id"])) == {}


@pytest.mark.parametrize("subtasks", [[f"t{i}" for i in range(21)], ["x" * 101]])
def test_limits(client, subtasks):
    assert client.post("/api/chores/", json={"name": "Big", "subtasks": subtasks}).status_code == 422


def test_tick_and_untick_only_this_occurrence(client):
    chore = _chore(client)
    first, second = _schedule(client, chore["id"]), _schedule(client, chore["id"], 7)
    assert _tick(client, first, "Laundry").status_code == 200
    resp = _tick(client, first, "Dishes")
    assert resp.json()["subtasks"] == [
        {"name": "Laundry", "done": True}, {"name": "Dishes", "done": True}, {"name": "Table", "done": False},
    ]
    _tick(client, first, "Laundry", False)
    assert _done(client, first) == {"Laundry": False, "Dishes": True, "Table": False}
    assert _done(client, second) == {"Laundry": False, "Dishes": False, "Table": False}
    today = client.get("/api/assignments/today").json()
    assert [t["done"] for t in today[0]["subtasks"]] == [False, True, False]


def test_all_ticked_does_not_complete(client):
    inst = _schedule(client, _chore(client, ["One"])["id"])
    assert _tick(client, inst, "One").json()["status"] == "pending"


def test_editing_the_list_keeps_other_ticks(client):
    chore = _chore(client)
    inst = _schedule(client, chore["id"])
    _tick(client, inst, "Laundry")
    _tick(client, inst, "Dishes")
    client.put(f"/api/chores/{chore['id']}", json={"subtasks": ["Washing", "Dishes"]})
    assert _done(client, inst) == {"Washing": False, "Dishes": True}
    assert _tick(client, inst, "Laundry").status_code == 400


def test_complete_unticked_then_undo_keeps_ticks(client):
    inst = _schedule(client, _chore(client)["id"])
    _tick(client, inst, "Dishes")
    resp = client.post(f"/api/assignments/{inst}/complete", json={"completed_by": "person.a"})
    assert resp.status_code == 200
    assert _tick(client, inst, "Table").status_code == 400
    assert client.post(f"/api/assignments/{inst}/undo", json={}).status_code == 200
    assert _done(client, inst) == {"Laundry": False, "Dishes": True, "Table": False}


def test_refused(client):
    inst = _schedule(client, _chore(client)["id"])
    assert _tick(client, 9999, "Laundry").status_code == 404
    assert _tick(client, inst, "Nope").status_code == 400
    client.post(f"/api/assignments/{inst}/skip")
    assert _tick(client, inst, "Laundry").status_code == 400
