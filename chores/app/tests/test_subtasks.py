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
        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.a', 'A'), ('person.b', 'B')")
        tmp_db.commit()
        yield c


def _chore(client, subtasks=("Laundry", "Dishes", "Table")):
    return client.post("/api/chores/", json={"name": "Reset", "subtasks": list(subtasks)}).json()


def _names(client, chore):
    return [t["name"] for t in client.get(f"/api/chores/{chore['id']}").json()["subtasks"]]


def _schedule(client, chore_id, days=0):
    return client.post("/api/assignments/", json={
        "chore_id": chore_id, "due_date": (date.today() + timedelta(days=days)).isoformat(),
    }).json()["id"]


def _tick(client, instance_id, name, done=True, person=None):
    return client.post(f"/api/assignments/{instance_id}/subtask",
                       json={"name": name, "done": done, "person_id": person})


def _done(client, instance_id):
    inst = next(i for i in client.get("/api/assignments/").json() if i["id"] == instance_id)
    return {t["name"]: t["done"] for t in inst["subtasks"]}


def test_list_is_cleaned_and_kept(client):
    chore = _chore(client, ["  Laundry ", "", "Dishes", "Laundry"])
    assert _names(client, chore) == ["Laundry", "Dishes"]
    client.put(f"/api/chores/{chore['id']}", json={"name": "Renamed"})
    assert _names(client, chore) == ["Laundry", "Dishes"]
    client.put(f"/api/chores/{chore['id']}", json={"subtasks": []})
    assert _names(client, chore) == []


def test_chore_without_list(client):
    chore = client.post("/api/chores/", json={"name": "Plain"}).json()
    assert chore["subtasks"] == []
    assert _done(client, _schedule(client, chore["id"])) == {}


@pytest.mark.parametrize("subtasks", [[f"t{i}" for i in range(21)], ["x" * 101]])
def test_limits(client, subtasks):
    assert client.post("/api/chores/", json={"name": "Big", "subtasks": subtasks}).status_code == 422


def test_same_name_for_two_people_is_refused(client):
    tasks = [{"name": "Tidy room", "person": "person.a"}, {"name": "Tidy room ", "person": "person.b"}]
    r = client.post("/api/chores/", json={"name": "Rooms", "subtasks": tasks})
    assert r.status_code == 422
    assert "Each task needs its own name" in r.json()["detail"][0]["msg"]
    chore = _chore(client, ["Tidy room"])
    assert client.put(f"/api/chores/{chore['id']}", json={"subtasks": tasks}).status_code == 422
    assert _names(client, chore) == ["Tidy room"]


def test_tick_and_untick_only_this_occurrence(client):
    chore = _chore(client)
    first, second = _schedule(client, chore["id"]), _schedule(client, chore["id"], 7)
    assert _tick(client, first, "Laundry").status_code == 200
    resp = _tick(client, first, "Dishes")
    assert [(t["name"], t["done"]) for t in resp.json()["subtasks"]] == [
        ("Laundry", True), ("Dishes", True), ("Table", False),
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


# ── Shared tasks (0.21.0) ────────────────────────────────────────────────────

def _complete(client, instance_id, person="person.a"):
    return client.post(f"/api/assignments/{instance_id}/complete", json={"completed_by": person}).json()


def _month_xp(client):
    return {e["entity_id"]: e["xp_month"] for e in client.get("/api/gamification/leaderboard").json()["entries"]}


def _xp(conn, person):
    return conn.execute("SELECT xp_total FROM persons WHERE entity_id = ?", (person,)).fetchone()[0]


def _shared_chore(client, xp=20):
    return client.post("/api/chores/", json={"name": "Reset", "xp_reward": xp, "subtasks": [
        "Laundry", {"name": "Dishes", "person": "person.b"}, {"name": "Table", "person": ""},
    ]}).json()


def test_helper_sees_a_chore_with_a_task_for_them(client):
    chore = _shared_chore(client)
    assert [t["person"] for t in chore["subtasks"]] == [None, "person.b", None]
    client.post("/api/assignments/", json={
        "chore_id": chore["id"], "due_date": date.today().isoformat(), "assigned_to": "person.a"})
    plain = _chore(client)
    client.post("/api/assignments/", json={
        "chore_id": plain["id"], "due_date": date.today().isoformat(), "assigned_to": "person.a"})
    for path in ("/api/assignments/today", "/api/assignments/"):
        assert len(client.get(path, params={"person": "person.a"}).json()) == 2
        assert [i["chore_id"] for i in client.get(path, params={"person": "person.b"}).json()] == [chore["id"]]


def test_ticks_remember_the_first_person(client):
    inst = _schedule(client, _chore(client)["id"])
    _tick(client, inst, "Table", person="person.b")
    tasks = _tick(client, inst, "Table", person="person.a").json()["subtasks"]
    assert [t["done_by"] for t in tasks] == [None, None, "person.b"]
    assert _tick(client, inst, "Table", person="person.nobody").status_code == 400


def test_helper_gets_a_share_and_undo_takes_it_back(client, tmp_db):
    inst = _schedule(client, _shared_chore(client)["id"])
    _tick(client, inst, "Laundry", person="person.a")
    _tick(client, inst, "Dishes", person="person.b")
    result = _complete(client, inst)
    assert result["xp_awarded"] == 14
    assert result["helpers"] == [{"person_id": "person.b", "name": "B", "xp": 6}]
    assert _xp(tmp_db, "person.b") == 6
    assert _month_xp(client) == {"person.a": 14, "person.b": 6}
    streak = tmp_db.execute("SELECT current_streak FROM persons WHERE entity_id = 'person.b'").fetchone()[0]
    assert streak == 1

    assert client.post(f"/api/assignments/{inst}/undo", json={}).status_code == 200
    assert _month_xp(client) == {"person.a": 0, "person.b": 0}
    assert (_xp(tmp_db, "person.a"), _xp(tmp_db, "person.b")) == (0, 0)
    assert tmp_db.execute("SELECT count(*) FROM chore_shares").fetchone()[0] == 0
    assert _complete(client, inst)["helpers"][0]["xp"] == 6


def test_undo_says_the_helpers_xp_is_taken_back_too(client, tmp_db):
    # WRE-1356: xp_removed was the presser's 14 only.
    inst = _schedule(client, _shared_chore(client)["id"])
    _tick(client, inst, "Dishes", person="person.b")
    assert _complete(client, inst)["helpers"][0]["xp"] == 6
    assert client.post(f"/api/assignments/{inst}/undo", json={}).json()["xp_removed"] == 20
    assert _xp(tmp_db, "person.a") == _xp(tmp_db, "person.b") == 0


def test_quick_done_on_the_ticked_occurrence_pays_the_helper(client, tmp_db):
    # Quick Done finishes the open occurrence B ticked (WRE-1351), as the
    # Dashboard sends it: shown in the app, kept on undo.
    inst = _schedule(client, _shared_chore(client)["id"])
    _tick(client, inst, "Dishes", person="person.b")
    result = client.post(f"/api/assignments/{inst}/complete", json={
        "completed_by": "person.a", "remove_on_undo": False, "shown_in_app": True}).json()
    assert result["helpers"] == [{"person_id": "person.b", "name": "B", "xp": 6}]
    assert _xp(tmp_db, "person.b") == 6
    assert client.post(f"/api/assignments/{inst}/undo", json={}).json()["removed"] is False
    assert tmp_db.execute("SELECT status FROM chore_instances WHERE id = ?", (inst,)).fetchone()[0] == "pending"
    assert _done(client, inst)["Dishes"] is True


def test_own_and_nameless_ticks_pay_whoever_presses_done(client):
    inst = _schedule(client, _shared_chore(client)["id"])
    _tick(client, inst, "Laundry")
    _tick(client, inst, "Dishes", person="person.a")
    result = _complete(client, inst)
    assert (result["xp_awarded"], result["helpers"]) == (20, [])


def test_helper_did_everything(client, tmp_db):
    inst = _schedule(client, _shared_chore(client)["id"])
    for name in ("Laundry", "Dishes", "Table"):
        _tick(client, inst, name, person="person.b")
    result = _complete(client, inst)
    assert (result["xp_awarded"], _xp(tmp_db, "person.b")) == (1, 20)


def test_shares_never_add_up_to_more_than_the_chore(client, tmp_db):
    tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.c', 'C')")
    tmp_db.commit()
    chore = client.post("/api/chores/", json={"name": "Split", "xp_reward": 3, "subtasks": [
        "W", "X", "Y", "Z",
    ]}).json()
    inst = _schedule(client, chore["id"])
    for name in ("W", "X"):
        _tick(client, inst, name, person="person.b")
    for name in ("Y", "Z"):
        _tick(client, inst, name, person="person.c")
    result = _complete(client, inst)
    assert result["xp_awarded"] == 1
    assert sorted(h["xp"] for h in result["helpers"]) == [1, 1]
    assert result["xp_awarded"] + sum(h["xp"] for h in result["helpers"]) == 3


def test_three_people_split_three_xp(client, tmp_db):
    tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.c', 'C')")
    tmp_db.commit()
    chore = client.post("/api/chores/", json={"name": "Split", "xp_reward": 3, "subtasks": [
        "X", "Y", "Z",
    ]}).json()
    inst = _schedule(client, chore["id"])
    _tick(client, inst, "X")
    _tick(client, inst, "Y", person="person.b")
    _tick(client, inst, "Z", person="person.c")
    result = _complete(client, inst)
    assert result["xp_awarded"] == 1
    assert sorted(h["xp"] for h in result["helpers"]) == [1, 1]
    assert result["xp_awarded"] + sum(h["xp"] for h in result["helpers"]) == 3


def test_odd_xp_rest_goes_to_whoever_presses_done(client, tmp_db):
    chore = client.post("/api/chores/", json={"name": "Split", "xp_reward": 5, "subtasks": [
        "X", "Y",
    ]}).json()
    inst = _schedule(client, chore["id"])
    _tick(client, inst, "X", person="person.b")
    _tick(client, inst, "Y")
    result = _complete(client, inst)
    assert result["xp_awarded"] == 3
    assert result["helpers"] == [{"person_id": "person.b", "name": "B", "xp": 2}]


def test_helper_streak_bonus_and_level_up_reward(client, tmp_db):
    tmp_db.execute("UPDATE persons SET xp_total = 95, current_streak = 10 WHERE entity_id = 'person.b'")
    tmp_db.commit()
    inst = _schedule(client, _shared_chore(client)["id"])
    _tick(client, inst, "Dishes", person="person.b")
    assert _complete(client, inst)["helpers"][0]["xp"] == 12
    count = lambda table: tmp_db.execute(
        f"SELECT count(*) FROM {table} WHERE person_id = 'person.b'").fetchone()[0]
    assert (count("person_powerups"), count("pending_celebrations")) == (1, 1)
    client.post(f"/api/assignments/{inst}/undo", json={})
    assert (count("person_powerups"), count("pending_celebrations"), _xp(tmp_db, "person.b")) == (0, 0, 95)


def test_reads_lists_saved_by_0_20_0(client, tmp_db):
    chore = _chore(client)
    inst = _schedule(client, chore["id"])
    tmp_db.execute("""UPDATE chores SET subtasks = '["Laundry", "Dishes"]'""")
    tmp_db.execute("""UPDATE chore_instances SET subtasks_done = '["Dishes"]'""")
    tmp_db.commit()
    assert _names(client, chore) == ["Laundry", "Dishes"]
    assert _done(client, inst) == {"Laundry": False, "Dishes": True}
    assert client.get("/api/assignments/today", params={"person": "person.b"}).status_code == 200
    assert _complete(client, inst)["helpers"] == []


def test_renaming_a_task_keeps_its_tick_and_the_helpers_share(client):
    chore = _shared_chore(client)
    inst = _schedule(client, chore["id"])
    _tick(client, inst, "Dishes", person="person.b")
    client.put(f"/api/chores/{chore['id']}", json={"subtasks": [
        "Laundry", {"name": "Wash dishes", "person": "person.b"}, "Table",
    ]})
    assert _done(client, inst) == {"Laundry": False, "Wash dishes": True, "Table": False}
    result = _complete(client, inst)
    assert result["helpers"] == [{"person_id": "person.b", "name": "B", "xp": 6}]
    assert result["xp_awarded"] == 14


def test_capitals_follow_even_when_the_list_changes_length(client):
    chore = _chore(client)
    inst = _schedule(client, chore["id"])
    _tick(client, inst, "Dishes", person="person.b")
    _tick(client, inst, "Laundry")
    client.put(f"/api/chores/{chore['id']}", json={"subtasks": ["dishes", "Table", "Floor"]})
    assert _done(client, inst) == {"dishes": True, "Table": False, "Floor": False}


def test_a_replaced_task_in_a_longer_list_loses_its_tick(client):
    chore = _chore(client)
    inst = _schedule(client, chore["id"])
    _tick(client, inst, "Dishes")
    _tick(client, inst, "Table")
    client.put(f"/api/chores/{chore['id']}", json={"subtasks": ["Laundry", "Floor", "Table", "Bins"]})
    assert _done(client, inst) == {"Laundry": False, "Floor": False, "Table": True, "Bins": False}


def test_reordering_and_renaming_together(client):
    chore = _chore(client)
    inst = _schedule(client, chore["id"])
    _tick(client, inst, "Laundry")
    _tick(client, inst, "Table")
    client.put(f"/api/chores/{chore['id']}", json={"subtasks": ["Table", "Dishes", "Do laundry"]})
    # Table kept its name; Laundry's place now holds Table, so it is not a rename.
    assert _done(client, inst) == {"Table": True, "Dishes": False, "Do laundry": False}
    client.put(f"/api/chores/{chore['id']}", json={"subtasks": ["Table", "Wash dishes", "Do laundry"]})
    assert _done(client, inst) == {"Table": True, "Wash dishes": False, "Do laundry": False}


def test_a_finished_occurrence_keeps_its_old_ticks(client, tmp_db):
    chore = _chore(client)
    inst = _schedule(client, chore["id"])
    _tick(client, inst, "Dishes")
    _complete(client, inst)
    client.put(f"/api/chores/{chore['id']}", json={"subtasks": ["Laundry", "Wash dishes", "Table"]})
    stored = tmp_db.execute("SELECT subtasks_done FROM chore_instances WHERE id = ?", (inst,)).fetchone()[0]
    assert "Dishes" in stored and "Wash dishes" not in stored
